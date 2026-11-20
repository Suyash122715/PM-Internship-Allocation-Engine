"""
PMIS Allocation Benchmark and Scenario Evaluation Runner
========================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Executes controlled evaluation across standardized scenarios and outputs full metrics.
"""

import json
import time
import sys
from pathlib import Path
from typing import Dict, List, Any, Tuple

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

import pandas as pd
import numpy as np

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CompanyVeto,
    CandidatePreference,
    EducationTier,
    SocialCategory,
)
from src.allocation.eligibility import EligibilityEngine
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.internship_priority import InternshipPriorityEngine, MockCompatibilityProvider
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine
from src.allocation.replacement import DeReservationManager, ReplacementManager
from src.allocation.validators import AllocationValidator
from src.allocation.explanations import ExplanationGenerator


def create_scenario_cohort(
    scenario_row: Dict[str, Any],
    master_seed: int = 42,
) -> Tuple[Dict[str, CandidateProfile], Dict[str, InternshipListing], List[CandidatePreference], AllocationScenario]:
    """Generates a controlled, statistically representative cohort for a scenario."""
    rng = np.random.default_rng(master_seed)
    n_cands = int(scenario_row["cohort_size_candidates"])
    n_vacancies = int(scenario_row["total_vacancies"])
    scen_id = str(scenario_row["scenario_id"])

    # 1. Build Scenario Object
    scen = AllocationScenario(
        scenario_id=scen_id,
        scenario_name=str(scenario_row["scenario_name"]),
        enforce_social_reservations=bool(scenario_row["enforce_social_reservations"]),
        enforce_gender_reservations=bool(scenario_row["enforce_gender_reservations"]),
        enforce_district_priority=bool(scenario_row["enforce_district_priority"]),
        min_compatibility_cutoff=float(scenario_row["min_compatibility_cutoff"]),
        objective_weight_compatibility=float(scenario_row["objective_weight_compatibility"]),
        objective_weight_diversity=float(scenario_row["objective_weight_diversity"]),
        objective_weight_preference=float(scenario_row["objective_weight_preference"]),
    )

    # 2. Build Internships (aggregate capacity = n_vacancies)
    # Average 2-5 openings per internship
    internships: Dict[str, InternshipListing] = {}
    remaining_seats = n_vacancies
    int_idx = 1
    tiers = [
        EducationTier.GRADUATE_TECHNICAL.value,
        EducationTier.GRADUATE_GENERAL.value,
        EducationTier.POLYTECHNIC_DIPLOMA.value,
        EducationTier.ITI.value,
    ]
    districts = ["Bengaluru", "Pune", "Hyderabad", "Gurugram", "Chennai", "Jaipur", "Lucknow", "Bhopal"]

    while remaining_seats > 0:
        int_id = f"int_{int_idx:04d}"
        cap = int(rng.integers(1, 5))
        if cap > remaining_seats:
            cap = remaining_seats
        remaining_seats -= cap

        # Quotas
        if scen.enforce_social_reservations and cap >= 2:
            gen_q = int(np.ceil(cap * 0.50))
            obc_q = int(np.floor(cap * 0.27))
            sc_q = cap - gen_q - obc_q
            quotas = {"GEN": gen_q, "OBC_NCL": obc_q, "SC": max(0, sc_q)}
        else:
            quotas = {"GEN": cap}

        internships[int_id] = InternshipListing(
            internship_id=int_id,
            organization_name=f"Enterprise Partner {int_idx}",
            min_education_tier=str(rng.choice(tiers)),
            total_openings=cap,
            work_location_district=str(rng.choice(districts)),
            social_category_quotas=quotas,
            required_skills=("Python", "Analytics", "Operations")[: rng.integers(1, 3)],
        )
        int_idx += 1

    # 3. Build Candidates
    candidates: Dict[str, CandidateProfile] = {}
    categories = [
        SocialCategory.GEN.value,
        SocialCategory.OBC_NCL.value,
        SocialCategory.SC.value,
        SocialCategory.ST.value,
        SocialCategory.EWS.value,
    ]
    cat_probs = [0.40, 0.30, 0.15, 0.08, 0.07]

    for i in range(1, n_cands + 1):
        cand_id = f"cand_{i:04d}"

        # Inject intentional ineligibilities in edge case scenario
        if scen_id == "pmis_scen_edge_case_ineligibility" and i <= 20:
            age = 29 if i <= 10 else 22
            income = 1200000.0 if (10 < i <= 15) else 300000.0
            govt_fam = True if i > 15 else False
            inst = "IIT Delhi" if i == 1 else "Normal"
        else:
            age = int(rng.integers(21, 25))
            income = float(rng.uniform(100000.0, 750000.0))
            govt_fam = False
            inst = "Normal"

        is_asp = bool(rng.random() < (0.45 if scen_id == "pmis_scen_aspirational_stress" else 0.15))
        cat = str(rng.choice(categories, p=cat_probs))
        edu = str(rng.choice(tiers))

        candidates[cand_id] = CandidateProfile(
            candidate_id=cand_id,
            age=age,
            annual_family_income_inr=income,
            govt_job_family_member=govt_fam,
            highest_education_level=edu,
            institution_type=inst,
            social_category=cat,
            is_aspirational_district=is_asp,
            home_district=str(rng.choice(districts)),
            primary_skills=("Python", "Analytics", "Operations")[: rng.integers(1, 3)],
        )

    # 4. Generate Preferences (3 to 5 choices per candidate)
    raw_prefs: List[CandidatePreference] = []
    int_ids = list(internships.keys())

    for cand_id in candidates:
        n_choices = int(rng.integers(3, 6))
        chosen_ints = rng.choice(int_ids, size=min(n_choices, len(int_ids)), replace=False)
        for rank_idx, int_id in enumerate(chosen_ints):
            raw_prefs.append(CandidatePreference(candidate_id=cand_id, internship_id=str(int_id), preference_rank=rank_idx + 1))

    return candidates, internships, raw_prefs, scen


def main():
    print("=" * 80)
    print("PMIS: ALLOCATION ENGINE SCENARIO EVALUATION")
    print("=" * 80)

    out_dir = WORKSPACE_ROOT / "experiments" / "allocation"
    out_dir.mkdir(parents=True, exist_ok=True)

    # Load canonical scenarios table
    canon_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    scen_df = pd.read_parquet(canon_dir / "allocation_scenarios.parquet")
    print(f"Loaded {len(scen_df)} standardized scenarios from canonical dataset.\n")

    benchmark_reports: List[Dict[str, Any]] = []

    for _, row in scen_df.iterrows():
        scen_id = row["scenario_id"]
        scen_name = row["scenario_name"]
        print("-" * 80)
        print(f"Executing Benchmark: {scen_name} [{scen_id}]")
        print(f"Cohort Size: {row['cohort_size_candidates']} candidates | Vacancies: {row['total_vacancies']} seats")
        print(f"Social Quotas: {row['enforce_social_reservations']} | District Priority: {row['enforce_district_priority']}")

        candidates, internships, raw_prefs, scenario = create_scenario_cohort(row.to_dict())

        # Step 1: Statutory Eligibility & Preference Pruning
        pb = PreferenceBuilder()
        pref_build_result = pb.build_preferences(raw_prefs, candidates, internships)
        print(f"Preferences: {pref_build_result.total_raw_preferences} raw -> {pref_build_result.total_accepted_preferences} eligible ({pref_build_result.total_pruned_preferences} pruned)")

        # Step 2: Matching Execution
        if scenario.enforce_social_reservations:
            engine = QuotaDeferredAcceptanceEngine()
            is_quota_mode = True
        else:
            engine = DeferredAcceptanceEngine()
            is_quota_mode = False

        res = engine.run_matching(pref_build_result.candidate_preferences, candidates, internships, scenario)

        # Step 3: Case B De-reservation if scenario enables it
        deres_events = []
        if scenario.enforce_social_reservations:
            dm = DeReservationManager()
            res, deres_events = dm.execute_dereservation(
                res, pref_build_result.candidate_preferences, candidates, internships, scenario
            )

        # Step 4: Invariant and Stability Validation
        validator = AllocationValidator()
        val_report = validator.validate_full_matching(
            res, pref_build_result.candidate_preferences, candidates, internships, scenario, is_quota_mode=is_quota_mode
        )

        # Step 5: Executive Report Generation
        raw_prefs_dict = {}
        for p in raw_prefs:
            raw_prefs_dict.setdefault(p.candidate_id, []).append(p.internship_id)

        explainer = ExplanationGenerator(candidates, internships, scenario)
        market_report = explainer.generate_market_report(res, val_report)
        market_report["case_b_dereservations"] = len(deres_events)

        # Sample candidate narrative
        sample_cand_id = next(c for c, j in res.allocations.items() if j is not None)
        sample_expl = explainer.explain_candidate(sample_cand_id, res, pref_build_result, raw_prefs_dict)
        market_report["sample_explanation"] = {
            "candidate_id": sample_cand_id,
            "narrative": sample_expl.narrative,
            "rejections": sample_expl.rejection_details,
        }

        benchmark_reports.append(market_report)

        # Print summary
        ms = market_report["market_summary"]
        av = market_report["audit_and_validation"]
        print(f"Allocated: {ms['total_allocated']}/{ms['total_available_seats']} seats ({ms['seat_utilization_pct']}%) | Unmatched: {ms['total_unmatched']}")
        print(f"Runtime: {ms['runtime_seconds']}s | Rounds: {ms['algorithm_rounds']} | Proposals: {ms['total_proposals']}")
        print(f"Validation: {val_report.summary}")
        print(f"Sample Narrative: {sample_expl.narrative[:120]}...\n")

    # Save benchmark report to disk
    out_file = out_dir / "allocation_benchmark_results.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(benchmark_reports, f, indent=2)

    print("=" * 80)
    print("ALL 5 STANDARDIZED SCENARIOS COMPLETED SUCCESSFULLY")
    print(f"Results saved to: {out_file}")
    print("=" * 80)


if __name__ == "__main__":
    main()
