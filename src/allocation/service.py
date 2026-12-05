"""
PMIS M6 Stage 2: Integrated Allocation Service
=============================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Connects EXP-09 CompatibilityScoringService with M3.2 Deferred Acceptance,
quota-aware choice functions, invariant validation, and explainability.

Implements the strict Option A architectural contract:
1. Accepts candidate profiles, internship listings, stated choices, and scenario.
2. Extracts canonical 12 features for all stated choices (sparse evaluation).
3. Scores all stated choices (including education-ineligible pairs) using EXP-09.
4. Preserves continuous compatibility scores and statutory eligibility separately.
5. Applies the hard statutory eligibility filter.
6. Constructs candidate preference lists using ONLY eligible choices.
7. Executes M3.2 Deferred Acceptance (Quota-aware with Case B de-reservation).
8. Preserves affirmative action quotas and deterministic tie-breaking.
9. Runs mathematical invariant and stability validators.
10. Produces certified allocations and natural-language decision explanations.
"""

from __future__ import annotations
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Sequence, Any

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
    MatchResult,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import (
    PreferenceBuildResult,
    PrunedPreferenceRecord,
)
from src.allocation.internship_priority import (
    InternshipPriorityEngine,
)
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine
from src.allocation.replacement import DeReservationManager, DeReservationEvent
from src.allocation.validators import AllocationValidator, AllocationValidationReport
from src.allocation.explanations import ExplanationGenerator, CandidateExplanation
from src.models.inference_service import (
    CompatibilityScoringService,
    ScoredPairResult,
)


@dataclass(frozen=True)
class PipelineTimingMetrics:
    """Detailed high-resolution latency profile of the integrated allocation pipeline."""
    feature_generation_seconds: float
    model_inference_seconds: float
    eligibility_and_preference_seconds: float
    allocation_matching_seconds: float
    validation_seconds: float
    explanation_seconds: float
    total_pipeline_seconds: float
    stated_choices_scored: int
    candidates_count: int
    internships_count: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "feature_generation_seconds": round(self.feature_generation_seconds, 6),
            "model_inference_seconds": round(self.model_inference_seconds, 6),
            "eligibility_and_preference_seconds": round(self.eligibility_and_preference_seconds, 6),
            "allocation_matching_seconds": round(self.allocation_matching_seconds, 6),
            "validation_seconds": round(self.validation_seconds, 6),
            "explanation_seconds": round(self.explanation_seconds, 6),
            "total_pipeline_seconds": round(self.total_pipeline_seconds, 6),
            "stated_choices_scored": self.stated_choices_scored,
            "candidates_count": self.candidates_count,
            "internships_count": self.internships_count,
            "throughput_pairs_per_sec": round(
                self.stated_choices_scored / max(1e-6, self.total_pipeline_seconds), 2
            ),
        }


@dataclass
class IntegratedAllocationResult:
    """Consolidated end-to-end result of the integrated PMIS allocation pipeline."""
    match_result: MatchResult
    validation_report: Optional[AllocationValidationReport]
    scored_choices: Dict[Tuple[str, str], ScoredPairResult]
    preference_build_result: PreferenceBuildResult
    timing_metrics: PipelineTimingMetrics
    market_report: Optional[Dict[str, Any]] = None
    candidate_explanations: Optional[Dict[str, CandidateExplanation]] = None
    dereservation_events: List[DeReservationEvent] = field(default_factory=list)
    effective_internships: Dict[str, InternshipListing] = field(default_factory=dict)


class AllocationService:
    """
    Production-grade allocation service orchestrating model inference with M3.2 matching.
    
    Guarantees:
    - Zero Cartesian expansion: Evaluates only stated candidate preferences.
    - Option A fidelity: Stated choices are scored prior to pruning to preserve
      feature parity, negative education tier splits, and auditability.
    - Statutory firewall: No statutorily ineligible choice can ever enter candidate
      proposal lists or consume internship capacity.
    - Independent employer priority: Preference rank does not alter priority score
      (w_pref = 0), protecting strategy-proofness.
    - Determinism: Bitwise reproducible allocations for identical inputs.
    """

    def __init__(
        self,
        scoring_service: Optional[CompatibilityScoringService] = None,
        eligibility_engine: Optional[EligibilityEngine] = None,
        priority_engine: Optional[InternshipPriorityEngine] = None,
        validator: Optional[AllocationValidator] = None,
        master_seed: int = 42,
        dereservation_mode: Optional[str] = None,
    ):
        """
        Initializes the integrated allocation service.

        Args:
            scoring_service: EXP-09 inference service instance. If None, initialized with
                approved models and SHA-256 cryptographic verification.
            eligibility_engine: Statutory eligibility engine.
            priority_engine: Internship priority generator. If None, instantiated with
                scoring_service as its compatibility provider.
            validator: Mathematical invariant and stability validator.
            master_seed: Deterministic random seed for tie-breaking.
            dereservation_mode: Optional override ("rematch" or "local_refill").
                When None, reads `scenario.dereservation_mode` (default "rematch").
        """
        self.master_seed = master_seed
        self._explicit_dereservation_mode: Optional[str] = dereservation_mode
        self.dereservation_mode: str = (
            dereservation_mode if dereservation_mode is not None else "rematch"
        )

        self.scoring_service = scoring_service or CompatibilityScoringService(verify_hashes=True)
        self.eligibility_engine = eligibility_engine or EligibilityEngine()
        self.priority_engine = priority_engine or InternshipPriorityEngine(
            compatibility_provider=self.scoring_service,
            master_seed=self.master_seed,
        )
        self.validator = validator or AllocationValidator(
            eligibility_engine=self.eligibility_engine,
            priority_engine=self.priority_engine,
        )

    def score_and_filter_stated_choices(
        self,
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        raw_preferences: Sequence[CandidatePreference],
        max_choices: int = 5,
    ) -> Tuple[Dict[Tuple[str, str], ScoredPairResult], PreferenceBuildResult, float, float, float]:
        """
        Option A Core Workflow:
        1. Checks statutory eligibility for each stated choice.
        2. Extracts canonical 12 features for all stated choices (eligible and ineligible).
        3. Vectorized batch scoring via EXP-09 CatBoost regressor.
        4. Applies hard statutory filter to construct clean candidate preference lists.
        
        Returns:
            Tuple of (scored_choices_dict, preference_build_result, t_feat_gen, t_infer, t_filter)
        """
        t0 = time.perf_counter()

        # Group raw preferences by candidate and sort by stated rank
        cand_raw: Dict[str, List[CandidatePreference]] = {}
        for pref in raw_preferences:
            cand_raw.setdefault(pref.candidate_id, []).append(pref)

        pruned_records: List[PrunedPreferenceRecord] = []
        batch_items: List[Tuple[str, str, Dict[str, float], bool, Sequence[str]]] = []
        valid_stated_pairs: List[Tuple[str, str, int, bool, Tuple[str, ...]]] = []
        seen_pairs_by_cand: Dict[str, set] = {}

        for cand_id, prefs in cand_raw.items():
            if cand_id not in candidates:
                for p in prefs:
                    pruned_records.append(
                        PrunedPreferenceRecord(
                            candidate_id=cand_id,
                            internship_id=p.internship_id,
                            preference_rank=p.preference_rank,
                            rejection_reasons=("Candidate profile not registered in database",),
                        )
                    )
                continue

            candidate = candidates[cand_id]
            sorted_prefs = sorted(prefs, key=lambda x: x.preference_rank)[:max_choices]
            seen_internships = seen_pairs_by_cand.setdefault(cand_id, set())

            for p in sorted_prefs:
                int_id = p.internship_id
                if int_id not in internships:
                    pruned_records.append(
                        PrunedPreferenceRecord(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            preference_rank=p.preference_rank,
                            rejection_reasons=("Internship listing not found or inactive",),
                        )
                    )
                    continue

                if int_id in seen_internships:
                    continue  # Deduplicate duplicate choices
                seen_internships.add(int_id)

                internship = internships[int_id]
                elig = self.eligibility_engine.check_pair_eligibility(candidate, internship)
                feat_dict = self.scoring_service.extract_features(candidate, internship)

                batch_items.append((cand_id, int_id, feat_dict, elig.is_eligible, elig.failure_reasons))
                valid_stated_pairs.append((cand_id, int_id, p.preference_rank, elig.is_eligible, elig.failure_reasons))

        t_feat_gen = time.perf_counter() - t0

        # Vectorized Model Inference via EXP-09
        t_infer_start = time.perf_counter()
        scored_choices = self.scoring_service.score_batch(batch_items)
        t_infer = time.perf_counter() - t_infer_start

        # Hard Eligibility Filtering & Preference List Construction
        t_filter_start = time.perf_counter()
        candidate_preferences: Dict[str, List[str]] = {c: [] for c in candidates}
        total_accepted = 0

        for cand_id, int_id, pref_rank, is_elig, failure_reasons in valid_stated_pairs:
            if is_elig:
                candidate_preferences[cand_id].append(int_id)
                total_accepted += 1
            else:
                pruned_records.append(
                    PrunedPreferenceRecord(
                        candidate_id=cand_id,
                        internship_id=int_id,
                        preference_rank=pref_rank,
                        rejection_reasons=failure_reasons,
                    )
                )

        pref_build_result = PreferenceBuildResult(
            candidate_preferences=candidate_preferences,
            pruned_records=pruned_records,
            total_raw_preferences=len(raw_preferences),
            total_accepted_preferences=total_accepted,
            total_pruned_preferences=len(pruned_records),
        )
        t_filter = time.perf_counter() - t_filter_start

        return scored_choices, pref_build_result, t_feat_gen, t_infer, t_filter

    def run_allocation_pipeline(
        self,
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        raw_preferences: Sequence[CandidatePreference],
        scenario: AllocationScenario,
        generate_explanations: bool = True,
        validate_matching: bool = True,
        max_choices: int = 5,
    ) -> IntegratedAllocationResult:
        """
        Executes the complete, certified PMIS allocation pipeline.
        
        Args:
            candidates: Dict of CandidateProfile objects.
            internships: Dict of InternshipListing objects.
            raw_preferences: Stated preference choices from applicants.
            scenario: Policy scenario configuring quotas, weights, and cutoffs.
            generate_explanations: Whether to generate natural language explanations.
            validate_matching: Whether to run full invariant and stability validation.
            max_choices: Statutory limit on choices per candidate (default 5).
            
        Returns:
            IntegratedAllocationResult containing allocations, audit logs, validation
            status, scored choices, explanations, and microsecond timing metrics.
        """
        pipeline_start = time.perf_counter()

        with self.scoring_service.run_scope():
            # Handle empty market edge cases immediately
            if not candidates or not internships or not raw_preferences:
                scored_choices, pref_build_result, t_fg, t_inf, t_filt = self.score_and_filter_stated_choices(
                    candidates, internships, raw_preferences, max_choices
                )
                empty_allocations: Dict[str, Optional[str]] = {c: None for c in candidates}
                empty_int_allocations: Dict[str, List[str]] = {j: [] for j in internships}
                empty_vacancies = {j: internships[j].total_openings for j in internships}
                empty_match = MatchResult(
                    allocations=empty_allocations,
                    internship_allocations=empty_int_allocations,
                    allocation_records=[],
                    unmatched_candidates=list(candidates.keys()),
                    vacant_seats=empty_vacancies,
                    audit_log=[],
                    runtime_seconds=0.0,
                    rounds_count=0,
                    total_proposals=0,
                    category_counts={},
                )
                timing = PipelineTimingMetrics(
                    feature_generation_seconds=t_fg,
                    model_inference_seconds=t_inf,
                    eligibility_and_preference_seconds=t_filt,
                    allocation_matching_seconds=0.0,
                    validation_seconds=0.0,
                    explanation_seconds=0.0,
                    total_pipeline_seconds=time.perf_counter() - pipeline_start,
                    stated_choices_scored=0,
                    candidates_count=len(candidates),
                    internships_count=len(internships),
                )
                return IntegratedAllocationResult(
                    match_result=empty_match,
                    validation_report=None,
                    scored_choices=scored_choices,
                    preference_build_result=pref_build_result,
                    timing_metrics=timing,
                    market_report=None,
                    candidate_explanations=None,
                    dereservation_events=[],
                    effective_internships=dict(internships),
                )

            # 1. Option A: Score Stated Choices & Apply Eligibility Filter
            scored_choices, pref_build_result, t_feat_gen, t_infer, t_filter = self.score_and_filter_stated_choices(
                candidates=candidates,
                internships=internships,
                raw_preferences=raw_preferences,
                max_choices=max_choices,
            )

            # 2. Matching Engine Execution (Deferred Acceptance)
            t_match_start = time.perf_counter()
            deres_events: List[DeReservationEvent] = []
            is_quota_mode = scenario.enforce_social_reservations

            if is_quota_mode:
                quota_engine = QuotaDeferredAcceptanceEngine(priority_engine=self.priority_engine)
                primary_result = quota_engine.run_matching(
                    candidate_preferences=pref_build_result.candidate_preferences,
                    candidates=candidates,
                    internships=internships,
                    scenario=scenario,
                )
                if getattr(scenario, "enable_case_b_dereservation", True):
                    # Immediate post-Round-1 DA Case B conversion when enabled (POL-B-02)
                    effective_mode = (
                        self._explicit_dereservation_mode
                        if self._explicit_dereservation_mode is not None
                        else getattr(scenario, "dereservation_mode", self.dereservation_mode)
                    )
                    deres_manager = DeReservationManager(priority_engine=self.priority_engine)
                    match_result, deres_events = deres_manager.execute_dereservation(
                        current_result=primary_result,
                        candidate_preferences=pref_build_result.candidate_preferences,
                        candidates=candidates,
                        internships=internships,
                        scenario=scenario,
                        mode=effective_mode,
                    )
                else:
                    match_result = primary_result
            else:
                standard_engine = DeferredAcceptanceEngine(priority_engine=self.priority_engine)
                match_result = standard_engine.run_matching(
                    candidate_preferences=pref_build_result.candidate_preferences,
                    candidates=candidates,
                    internships=internships,
                    scenario=scenario,
                )
            t_matching = time.perf_counter() - t_match_start

            effective_internships = match_result.active_internships if match_result.active_internships else internships

            # 3. Allocation Invariant and Stability Validation
            val_report: Optional[AllocationValidationReport] = None
            t_val = 0.0
            if validate_matching:
                t_val_start = time.perf_counter()
                val_report = self.validator.validate_full_matching(
                    result=match_result,
                    candidate_preferences=pref_build_result.candidate_preferences,
                    candidates=candidates,
                    internships=effective_internships,
                    scenario=scenario,
                    is_quota_mode=is_quota_mode,
                )
                t_val = time.perf_counter() - t_val_start

            # 4. Explainability and Audit Narrative Generation
            market_report: Optional[Dict[str, Any]] = None
            candidate_explanations: Optional[Dict[str, CandidateExplanation]] = None
            t_expl = 0.0

            if generate_explanations:
                t_expl_start = time.perf_counter()
                explainer = ExplanationGenerator(candidates, effective_internships, scenario)
                market_report = explainer.generate_market_report(match_result, val_report)
                market_report["case_b_dereservations"] = len(deres_events)

                raw_prefs_dict: Dict[str, List[str]] = {}
                for p in raw_preferences:
                    raw_prefs_dict.setdefault(p.candidate_id, []).append(p.internship_id)

                candidate_explanations = {
                    c_id: explainer.explain_candidate(c_id, match_result, pref_build_result, raw_prefs_dict)
                    for c_id in candidates
                }
                t_expl = time.perf_counter() - t_expl_start

            total_time = time.perf_counter() - pipeline_start

            timing = PipelineTimingMetrics(
                feature_generation_seconds=t_feat_gen,
                model_inference_seconds=t_infer,
                eligibility_and_preference_seconds=t_filter,
                allocation_matching_seconds=t_matching,
                validation_seconds=t_val,
                explanation_seconds=t_expl,
                total_pipeline_seconds=total_time,
                stated_choices_scored=len(scored_choices),
                candidates_count=len(candidates),
                internships_count=len(internships),
            )

            return IntegratedAllocationResult(
                match_result=match_result,
                validation_report=val_report,
                scored_choices=scored_choices,
                preference_build_result=pref_build_result,
                timing_metrics=timing,
                market_report=market_report,
                candidate_explanations=candidate_explanations,
                dereservation_events=deres_events,
                effective_internships=dict(effective_internships),
            )
