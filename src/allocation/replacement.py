"""
PMIS Vacancy Conversion (Case B) and Replacement Engine (Case C)
================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements audited de-reservation of unfilled quotas (with Round-2 Rematching)
and Case C candidate replacement (Mode A localized refill vs Mode B full rematching).
"""

from __future__ import annotations
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass, field
from datetime import datetime, timezone

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    AllocationRecord,
    AuditLogEntry,
    MatchResult,
    SocialCategory,
    ReplacementMode,
)
from src.allocation.internship_priority import InternshipPriorityEngine, ApplicantPriority
from src.allocation.quota_policy import QuotaChoiceFunction, QuotaDeferredAcceptanceEngine
from src.allocation.deferred_acceptance import DeferredAcceptanceEngine


@dataclass
class DeReservationEvent:
    internship_id: str
    original_category: str
    converted_seats: int
    beneficiary_candidate_id: Optional[str]
    justification: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class ReplacementEvent:
    internship_id: str
    departing_candidate_id: str
    reason: str  # WITHDRAWAL, VERIFICATION_FAILURE, INELIGIBILITY
    replacement_candidate_id: Optional[str]
    seat_restored: bool
    mode: str = "FULL_REMATCH"  # LOCAL_REFILL or FULL_REMATCH
    stability_guaranteed: bool = True
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DeReservationManager:
    """
    Manages Case B: De-reservation and conversion of unfilled reserved category seats.
    M3.2 Corrective Implementation:
    - Converts unfilled category quotas to Open Merit (GEN) seats.
    - Reconstructs active seat configuration.
    - By default (mode="rematch"), re-runs Deferred Acceptance with active converted quotas,
      allowing previously rejected candidates who preferred this opening to propose.
      This eliminates justified envy and guarantees global stability.
    - Also supports mode="local_refill" when administrative finality without rematching is chosen.
    """

    def __init__(self, priority_engine: Optional[InternshipPriorityEngine] = None):
        self.priority_engine = priority_engine or InternshipPriorityEngine()
        self.last_active_internships: Dict[str, InternshipListing] = {}

    def execute_dereservation(
        self,
        current_result: MatchResult,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
        mode: str = "rematch",  # "rematch" (globally stable default) or "local_refill"
    ) -> Tuple[MatchResult, List[DeReservationEvent]]:
        """
        Executes Case B De-reservation.

        Args:
            current_result: Primary matching outcome.
            candidate_preferences: Candidate preference rankings.
            candidates: Dict of CandidateProfile objects.
            internships: Dict of original InternshipListing objects.
            scenario: Configuration scenario.
            mode: "rematch" for full Round-2 Deferred Acceptance (stable),
                  "local_refill" for localized administrative refill (fast, non-disruptive).

        Returns:
            Tuple of (updated MatchResult, List of DeReservationEvent).
            The updated MatchResult includes active_internships reflecting converted quotas.
        """
        if (
            not scenario.enforce_social_reservations
            or not getattr(scenario, "enable_case_b_dereservation", True)
        ):
            self.last_active_internships = dict(internships)
            return current_result, []

        events: List[DeReservationEvent] = []
        active_internships: Dict[str, InternshipListing] = dict(internships)
        conversions_occurred = False

        # Pre-aggregate actual assigned seats per (internship_id, quota_compartment) from AllocationRecord
        # so reserved-category candidates admitted on Open Merit ("GEN") do NOT mask reserved shortfalls (POL-B-04).
        compartment_counts_by_int: Dict[str, Dict[str, int]] = {}
        records_present_by_int: Dict[str, int] = {}
        for rec in current_result.allocation_records:
            comp_norm = SocialCategory.normalize(getattr(rec, "quota_compartment", SocialCategory.GEN.value))
            int_counts = compartment_counts_by_int.setdefault(rec.internship_id, {})
            int_counts[comp_norm] = int_counts.get(comp_norm, 0) + 1
            records_present_by_int[rec.internship_id] = records_present_by_int.get(rec.internship_id, 0) + 1

        # 1. Identify unfilled reserved seats and update active seat configurations
        for int_id, vacant_count in current_result.vacant_seats.items():
            if vacant_count <= 0:
                continue

            listing = internships[int_id]
            quota_info = QuotaChoiceFunction.extract_quotas(listing)
            current_held = set(current_result.internship_allocations.get(int_id, []))

            # Copy current quotas for modification
            updated_quotas = dict(quota_info.category_quotas)
            total_converted_for_int = 0
            rec_count_for_int = records_present_by_int.get(int_id, 0)
            if current_held and rec_count_for_int != len(current_held):
                raise ValueError(
                    f"Integrity error in Case B shortfall accounting for internship '{int_id}': "
                    f"held candidate count ({len(current_held)}) does not match AllocationRecord count "
                    f"({rec_count_for_int})."
                )
            int_comp_counts = compartment_counts_by_int.get(int_id, {})

            for cat, target_seats in quota_info.category_quotas.items():
                cat_norm = SocialCategory.normalize(cat)
                if cat_norm == SocialCategory.GEN.value or target_seats <= 0:
                    continue
                held_in_cat = int_comp_counts.get(cat_norm, 0) if current_held else 0
                shortfall = target_seats - held_in_cat
                if shortfall > 0:
                    updated_quotas[cat] = max(0, target_seats - shortfall)
                    total_converted_for_int += shortfall
                    conversions_occurred = True
                    events.append(
                        DeReservationEvent(
                            internship_id=int_id,
                            original_category=cat,
                            converted_seats=shortfall,
                            beneficiary_candidate_id=None,
                            justification=(
                                f"Zero qualified {cat} applicants remaining for {shortfall} seat(s). "
                                f"Converted to Open Merit to eliminate deadweight vacancy loss."
                            ),
                        )
                    )

            if total_converted_for_int > 0:
                # Add converted seats to GEN
                new_gen_seats = quota_info.open_merit + total_converted_for_int
                updated_quotas[SocialCategory.GEN.value] = new_gen_seats

                # Reconstruct internship listing with active converted quotas
                active_internships[int_id] = InternshipListing(
                    internship_id=listing.internship_id,
                    organization_name=listing.organization_name,
                    min_education_tier=listing.min_education_tier,
                    total_openings=listing.total_openings,
                    work_location_district=listing.work_location_district,
                    work_location_state=listing.work_location_state,
                    is_remote=listing.is_remote,
                    required_skills=listing.required_skills,
                    social_category_quotas=updated_quotas,
                    women_reservation_pct=listing.women_reservation_pct,
                    pwd_reservation_pct=listing.pwd_reservation_pct,
                    monthly_stipend_inr=listing.monthly_stipend_inr,
                    role_family=listing.role_family,
                )

        if not conversions_occurred:
            self.last_active_internships = dict(internships)
            return current_result, []

        self.last_active_internships = dict(active_internships)

        # 2. Execution depending on mode
        if mode == "rematch":
            # Mode: Full Round-2 Deferred Acceptance on reconstructed active market
            # Guarantees global stability with respect to active converted quotas
            engine = QuotaDeferredAcceptanceEngine(priority_engine=self.priority_engine)
            rematch_res = engine.run_matching(candidate_preferences, candidates, active_internships, scenario)

            # Preserve history: combine primary audit log + de-reservation events + round-2 proposals
            combined_audit = list(current_result.audit_log)
            step_counter = len(combined_audit)

            for ev in events:
                step_counter += 1
                combined_audit.append(
                    AuditLogEntry(
                        step=step_counter,
                        round_num=current_result.rounds_count + 1,
                        event_type="DE_RESERVATION",
                        candidate_id=ev.beneficiary_candidate_id or "SYSTEM",
                        internship_id=ev.internship_id,
                        details=(
                            f"Case B De-reservation: Converted {ev.converted_seats} unfilled {ev.original_category} "
                            f"seat(s) to Open Merit. Re-running Round-2 Deferred Acceptance."
                        ),
                    )
                )

            for entry in rematch_res.audit_log:
                step_counter += 1
                combined_audit.append(
                    AuditLogEntry(
                        step=step_counter,
                        round_num=current_result.rounds_count + 1 + entry.round_num,
                        event_type=entry.event_type,
                        candidate_id=entry.candidate_id,
                        internship_id=entry.internship_id,
                        details=f"[Round 2 Post-Conversion] {entry.details}",
                    )
                )

            # Link beneficiaries in events
            for ev in events:
                held_post = rematch_res.internship_allocations.get(ev.internship_id, [])
                held_pre = current_result.internship_allocations.get(ev.internship_id, [])
                new_admitted = [c for c in held_post if c not in held_pre]
                if new_admitted:
                    ev.beneficiary_candidate_id = new_admitted[0]

            final_result = MatchResult(
                allocations=rematch_res.allocations,
                internship_allocations=rematch_res.internship_allocations,
                allocation_records=rematch_res.allocation_records,
                unmatched_candidates=rematch_res.unmatched_candidates,
                vacant_seats=rematch_res.vacant_seats,
                audit_log=combined_audit,
                runtime_seconds=round(current_result.runtime_seconds + rematch_res.runtime_seconds, 4),
                rounds_count=current_result.rounds_count + rematch_res.rounds_count,
                total_proposals=current_result.total_proposals + rematch_res.total_proposals,
                category_counts=rematch_res.category_counts,
                active_internships=active_internships,
                horizontal_quota_audit=rematch_res.horizontal_quota_audit,
            )
            return final_result, events

        else:
            # Mode: Localized Refill (Administrative Mode)
            # Fills strictly from unallocated candidates; does not disrupt existing allocations
            allocations = dict(current_result.allocations)
            internship_allocations = {j: list(cands) for j, cands in current_result.internship_allocations.items()}
            allocation_records = list(current_result.allocation_records)
            audit_log = list(current_result.audit_log)
            step_counter = len(audit_log)

            for ev in events:
                int_id = ev.internship_id
                listing = active_internships[int_id]
                cap = listing.total_openings

                # Find unallocated eligible candidates who listed this internship
                waitlist: List[ApplicantPriority] = []
                for cand_id, prefs in candidate_preferences.items():
                    if allocations[cand_id] is not None:
                        continue
                    if int_id in prefs:
                        cand = candidates[cand_id]
                        rank = prefs.index(int_id) + 1
                        p = self.priority_engine.compute_priority_score(cand, listing, rank, scenario)
                        if p.compatibility_score >= scenario.min_compatibility_cutoff:
                            waitlist.append(p)

                waitlist.sort(key=lambda x: (x.priority_score, x.tie_breaker), reverse=True)

                for p in waitlist[: ev.converted_seats]:
                    if len(internship_allocations[int_id]) >= cap:
                        break
                    cand_id = p.candidate_id
                    allocations[cand_id] = int_id
                    internship_allocations[int_id].append(cand_id)
                    ev.beneficiary_candidate_id = cand_id

                    allocation_records.append(
                        AllocationRecord(
                            candidate_id=cand_id,
                            internship_id=int_id,
                            preference_rank=p.preference_rank,
                            priority_score=p.priority_score,
                            compatibility_score=p.compatibility_score,
                            quota_compartment="DERESERVED_OPEN",
                            is_aspirational=p.is_aspirational,
                        )
                    )

                    step_counter += 1
                    audit_log.append(
                        AuditLogEntry(
                            step=step_counter,
                            round_num=current_result.rounds_count + 1,
                            event_type="DE_RESERVATION",
                            candidate_id=cand_id,
                            internship_id=int_id,
                            details=(
                                f"Case B Localized Refill: Converted {ev.original_category} seat awarded to {cand_id}. "
                                f"Note: Global stability is not guaranteed under localized refill."
                            ),
                        )
                    )

            new_unmatched = [c for c, j in allocations.items() if j is None]
            new_vacant = {j: internships[j].total_openings - len(internship_allocations[j]) for j in internships}

            refill_result = MatchResult(
                allocations=allocations,
                internship_allocations=internship_allocations,
                allocation_records=allocation_records,
                unmatched_candidates=new_unmatched,
                vacant_seats=new_vacant,
                audit_log=audit_log,
                runtime_seconds=current_result.runtime_seconds,
                rounds_count=current_result.rounds_count + 1,
                total_proposals=current_result.total_proposals,
                category_counts={
                    cat: sum(
                        1
                        for c, j in allocations.items()
                        if j is not None and candidates[c].social_category == cat
                    )
                    for cat in {candidates[c].social_category for c in candidates}
                },
                active_internships=active_internships,
            )
            return refill_result, events


class ReplacementManager:
    """
    Manages Case C: Candidate withdrawal, verification failure, and replacement.
    M3.2 Corrective Implementation:
    Supports two explicitly named modes:
    - Mode A: ReplacementMode.LOCAL_REFILL
      Refills vacancy strictly from unallocated candidates. Preserves existing allocations.
      Does not guarantee global stability.
    - Mode B: ReplacementMode.FULL_REMATCH (Default)
      Reconstructs active matching market without departing candidate and re-runs Deferred Acceptance.
      Guarantees global stability under the matching model.
    """

    def __init__(self, priority_engine: Optional[InternshipPriorityEngine] = None):
        self.priority_engine = priority_engine or InternshipPriorityEngine()

    def process_cancellation_and_refill(
        self,
        current_result: MatchResult,
        departing_candidate_id: str,
        reason: str,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
        mode: ReplacementMode = ReplacementMode.FULL_REMATCH,
    ) -> Tuple[MatchResult, ReplacementEvent]:
        """
        Executes Case C Replacement under explicitly configured mode.
        """
        int_id = current_result.allocations.get(departing_candidate_id)
        if int_id is None:
            raise ValueError(f"Candidate {departing_candidate_id} is not currently allocated to any internship.")

        if mode == ReplacementMode.LOCAL_REFILL:
            # Mode A — Localized replacement
            listing = internships[int_id]
            allocations = dict(current_result.allocations)
            internship_allocations = {j: list(cands) for j, cands in current_result.internship_allocations.items()}
            allocation_records = [
                r for r in current_result.allocation_records if r.candidate_id != departing_candidate_id
            ]
            audit_log = list(current_result.audit_log)
            step_counter = len(audit_log)

            allocations[departing_candidate_id] = None
            internship_allocations[int_id].remove(departing_candidate_id)

            step_counter += 1
            audit_log.append(
                AuditLogEntry(
                    step=step_counter,
                    round_num=current_result.rounds_count + 1,
                    event_type="REPLACEMENT",
                    candidate_id=departing_candidate_id,
                    internship_id=int_id,
                    details=f"Mode A (Localized): Candidate removed due to {reason}. Existing matches preserved.",
                )
            )

            # Refill from unallocated waitlist
            waitlist: List[ApplicantPriority] = []
            for cand_id, prefs in candidate_preferences.items():
                if allocations[cand_id] is not None or cand_id == departing_candidate_id:
                    continue
                if int_id in prefs:
                    cand = candidates[cand_id]
                    rank = prefs.index(int_id) + 1
                    p = self.priority_engine.compute_priority_score(cand, listing, rank, scenario)
                    if p.compatibility_score >= scenario.min_compatibility_cutoff:
                        waitlist.append(p)

            waitlist.sort(key=lambda x: (x.priority_score, x.tie_breaker), reverse=True)
            replacement_id = None

            if waitlist:
                best_cand = waitlist[0]
                replacement_id = best_cand.candidate_id
                allocations[replacement_id] = int_id
                internship_allocations[int_id].append(replacement_id)

                allocation_records.append(
                    AllocationRecord(
                        candidate_id=replacement_id,
                        internship_id=int_id,
                        preference_rank=best_cand.preference_rank,
                        priority_score=best_cand.priority_score,
                        compatibility_score=best_cand.compatibility_score,
                        quota_compartment="LOCAL_REFILL",
                        is_aspirational=best_cand.is_aspirational,
                    )
                )

                step_counter += 1
                audit_log.append(
                    AuditLogEntry(
                        step=step_counter,
                        round_num=current_result.rounds_count + 1,
                        event_type="REPLACEMENT",
                        candidate_id=replacement_id,
                        internship_id=int_id,
                        details=(
                            f"Mode A: Refilled vacancy with unallocated candidate {replacement_id}. "
                            f"Global stability is not guaranteed."
                        ),
                    )
                )

            new_unmatched = [c for c, j in allocations.items() if j is None]
            new_vacant = {j: internships[j].total_openings - len(internship_allocations[j]) for j in internships}

            updated_res = MatchResult(
                allocations=allocations,
                internship_allocations=internship_allocations,
                allocation_records=allocation_records,
                unmatched_candidates=new_unmatched,
                vacant_seats=new_vacant,
                audit_log=audit_log,
                runtime_seconds=current_result.runtime_seconds,
                rounds_count=current_result.rounds_count + 1,
                total_proposals=current_result.total_proposals,
                category_counts={
                    cat: sum(
                        1
                        for c, j in allocations.items()
                        if j is not None and candidates[c].social_category == cat
                    )
                    for cat in {candidates[c].social_category for c in candidates}
                },
                active_internships=current_result.active_internships or internships,
            )
            event = ReplacementEvent(
                internship_id=int_id,
                departing_candidate_id=departing_candidate_id,
                reason=reason,
                replacement_candidate_id=replacement_id,
                seat_restored=replacement_id is not None,
                mode=ReplacementMode.LOCAL_REFILL.value,
                stability_guaranteed=False,
            )
            return updated_res, event

        else:
            # Mode B — Full rematching (Default)
            # Reconstruct active matching market without departing candidate
            active_candidates = {cid: cand for cid, cand in candidates.items() if cid != departing_candidate_id}
            active_prefs = {cid: prefs for cid, prefs in candidate_preferences.items() if cid != departing_candidate_id}
            active_ints = current_result.active_internships if current_result.active_internships else internships

            engine: QuotaDeferredAcceptanceEngine | DeferredAcceptanceEngine
            if scenario.enforce_social_reservations:
                engine = QuotaDeferredAcceptanceEngine(priority_engine=self.priority_engine)
            else:
                engine = DeferredAcceptanceEngine(priority_engine=self.priority_engine)

            rematch_res = engine.run_matching(active_prefs, active_candidates, active_ints, scenario)

            # Combined audit log preserving history
            combined_audit = list(current_result.audit_log)
            step_counter = len(combined_audit)

            step_counter += 1
            combined_audit.append(
                AuditLogEntry(
                    step=step_counter,
                    round_num=current_result.rounds_count + 1,
                    event_type="REPLACEMENT",
                    candidate_id=departing_candidate_id,
                    internship_id=int_id,
                    details=(
                        f"Mode B (Rematching): Candidate departed due to {reason}. "
                        "Re-running full Deferred Acceptance."
                    ),
                )
            )

            for entry in rematch_res.audit_log:
                step_counter += 1
                combined_audit.append(
                    AuditLogEntry(
                        step=step_counter,
                        round_num=current_result.rounds_count + 1 + entry.round_num,
                        event_type=entry.event_type,
                        candidate_id=entry.candidate_id,
                        internship_id=entry.internship_id,
                        details=f"[Rematch] {entry.details}",
                    )
                )

            # Insert departing candidate as unmatched in final record
            final_allocations = dict(rematch_res.allocations)
            final_allocations[departing_candidate_id] = None
            final_unmatched = list(rematch_res.unmatched_candidates)
            if departing_candidate_id not in final_unmatched:
                final_unmatched.append(departing_candidate_id)

            # Identify who filled the departed candidate's position
            held_post = rematch_res.internship_allocations.get(int_id, [])
            held_pre = [c for c in current_result.internship_allocations.get(int_id, []) if c != departing_candidate_id]
            newly_placed = [c for c in held_post if c not in held_pre]
            replacement_id = newly_placed[0] if newly_placed else None

            final_res = MatchResult(
                allocations=final_allocations,
                internship_allocations=rematch_res.internship_allocations,
                allocation_records=rematch_res.allocation_records,
                unmatched_candidates=final_unmatched,
                vacant_seats=rematch_res.vacant_seats,
                audit_log=combined_audit,
                runtime_seconds=round(current_result.runtime_seconds + rematch_res.runtime_seconds, 4),
                rounds_count=current_result.rounds_count + rematch_res.rounds_count,
                total_proposals=current_result.total_proposals + rematch_res.total_proposals,
                category_counts=rematch_res.category_counts,
                active_internships=active_ints,
            )
            event = ReplacementEvent(
                internship_id=int_id,
                departing_candidate_id=departing_candidate_id,
                reason=reason,
                replacement_candidate_id=replacement_id,
                seat_restored=(
                    len(rematch_res.internship_allocations.get(int_id, []))
                    == len(current_result.internship_allocations.get(int_id, []))
                ),
                mode=ReplacementMode.FULL_REMATCH.value,
                stability_guaranteed=True,
            )
            return final_res, event
