"""
PMIS Case C Constrained Quota-Aware Replacement Repository (`CONSTRAINED_QUOTA_REFILL`)
======================================================================================
Implements Batch 10A approved policy (`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`):
- POL-C-01: Unmatched waitlist candidates only (never upgrade/supersede existing OFFERED).
- POL-C-02: Exhausted reserved vacancies stay EXHAUSTED (no auto Case B during Case C).
- POL-C-03: Enforces max_replacement_waves (default 2), replacement_ttl_hours (default 72),
            and explicit replacement_cutoff_at boundary clamping.
- POL-C-04: Preserves original compartment quotas and permanently freezes ACCEPTED/OFFERED holds.
- POL-C-05: Frozen AllocationSnapshot eligibility + optional onboarding profile guard.
- Batch Rule: Evaluates simultaneous pending vacancies together via constrained Quota DA
              submarket matching (never sequentially by UUID order).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.allocation.eligibility import EligibilityEngine
from src.allocation.internship_priority import InternshipPriorityEngine
from src.allocation.quota_policy import (
    QuotaChoiceFunction,
    QuotaDeferredAcceptanceEngine,
    compute_horizontal_targets,
    is_pwd_candidate,
    is_woman_candidate,
)
from src.allocation.schemas import (
    AllocationScenario,
    CandidateProfile,
    InternshipListing,
    SocialCategory,
)
from src.database.errors import APIError
from src.database.models import (
    AllocationOffer,
    AllocationResult,
    AllocationRun,
    CompatibilityScoreRecord,
    OfferAuditEvent,
    OfferVacancy,
    OutboxEvent,
    StudentProfile,
    ValidationReportRecord,
    generate_uuid,
    utc_now,
)
from src.workers.snapshot_validator import deserialize_snapshot, verify_snapshot_integrity


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class _PinnedScoreProvider:
    """Reads pinned compatibility scores persisted for the run without re-running ML inference."""

    def __init__(
        self,
        score_map: Dict[Tuple[str, str], float],
        fallback_provider: Optional[Any] = None,
    ):
        self.score_map = score_map
        self.fallback_provider = fallback_provider

    def get_compatibility_score(self, candidate: CandidateProfile, internship: InternshipListing) -> float:
        key = (candidate.candidate_id, internship.internship_id)
        if key in self.score_map:
            return float(self.score_map[key])
        if self.fallback_provider is not None:
            return float(self.fallback_provider.get_compatibility_score(candidate, internship))
        return 0.0


@dataclass
class ReplacementBatchSummary:
    run_id: str
    replacement_mode: str
    processed_vacancies: int
    filled_count: int
    exhausted_count: int
    issued_offer_ids: List[str] = field(default_factory=list)
    filled_vacancy_ids: List[str] = field(default_factory=list)
    exhausted_vacancy_ids: List[str] = field(default_factory=list)


class CaseCReplacementRepository:
    """
    Executes concurrency-safe Transaction T2 Case C backfill under strict PostgreSQL
    lock DAG ordering (`allocation_runs -> offer_vacancies -> allocation_offers`).
    """

    def __init__(self, session: Session):
        self.session = session

    def _is_postgresql(self) -> bool:
        bind = self.session.get_bind()
        return bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql"

    def list_vacancies(self, run_id: str) -> List[OfferVacancy]:
        stmt = (
            select(OfferVacancy)
            .where(OfferVacancy.run_id == run_id)
            .order_by(OfferVacancy.wave_number.asc(), OfferVacancy.opened_at.asc(), OfferVacancy.source_offer_id.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def _load_effective_quotas(
        self,
        run: AllocationRun,
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> Dict[str, Dict[str, int]]:
        stats = run.summary_statistics or {}
        stored = stats.get("effective_quotas")
        if isinstance(stored, dict) and stored:
            parsed: Dict[str, Dict[str, int]] = {}
            for int_id, listing in internships.items():
                raw = stored.get(int_id)
                if isinstance(raw, dict):
                    parsed[int_id] = {SocialCategory.normalize(k): int(v) for k, v in raw.items() if int(v) >= 0}
                else:
                    parsed[int_id] = self._quotas_from_listing(listing, scenario)
            return parsed
        return {int_id: self._quotas_from_listing(lst, scenario) for int_id, lst in internships.items()}

    @staticmethod
    def _quotas_from_listing(listing: InternshipListing, scenario: AllocationScenario) -> Dict[str, int]:
        if not scenario.enforce_social_reservations:
            return {"GEN": int(listing.total_openings)}
        qb = QuotaChoiceFunction.extract_quotas(listing)
        out = {"GEN": int(qb.open_merit)}
        for k, v in qb.category_quotas.items():
            if int(v) > 0:
                out[k] = int(v)
        return out

    def _passes_optional_onboarding_check(
        self,
        eligibility_engine: EligibilityEngine,
        candidate_id: str,
        snapshot_cand: CandidateProfile,
        listing: InternshipListing,
    ) -> bool:
        db_prof = self.session.execute(
            select(StudentProfile).where(StudentProfile.student_id == candidate_id)
        ).scalar_one_or_none()
        if db_prof is None:
            return True
        if (
            db_prof.age is None
            or db_prof.annual_family_income_inr is None
            or not db_prof.highest_education_level
        ):
            return False
        live_cand = CandidateProfile(
            candidate_id=snapshot_cand.candidate_id,
            age=int(db_prof.age),
            annual_family_income_inr=float(db_prof.annual_family_income_inr),
            govt_job_family_member=bool(db_prof.govt_job_family_member),
            highest_education_level=str(db_prof.highest_education_level),
            institution_type=str(db_prof.institution_type or "Normal"),
            degree_name=db_prof.degree_name,
            social_category=str(db_prof.social_category or "GEN"),
            is_aspirational_district=snapshot_cand.is_aspirational_district,
            willing_to_relocate=bool(db_prof.willing_to_relocate),
            home_state=db_prof.home_state,
            home_district=db_prof.home_district,
            gender=snapshot_cand.gender,
            pwd_status=snapshot_cand.pwd_status,
            pwd_type=snapshot_cand.pwd_type,
            primary_skills=tuple(db_prof.primary_skills or []),
            experience_months=int(db_prof.experience_months),
            gpa_or_percentage=(
                float(db_prof.gpa_or_percentage)
                if db_prof.gpa_or_percentage is not None
                else None
            ),
            role_family_preference=db_prof.role_family_preference,
        )
        return bool(eligibility_engine.check_pair_eligibility(live_cand, listing).is_eligible)

    @staticmethod
    def _mark_vacancy_exhausted(
        session: Session,
        vacancy: OfferVacancy,
        *,
        reason: str,
        now: datetime,
    ) -> None:
        vacancy.status = "EXHAUSTED"
        vacancy.exhaustion_reason = reason
        vacancy.resolved_at = now
        session.add(
            OutboxEvent(
                event_id=generate_uuid(),
                run_id=vacancy.run_id,
                event_type="REPLACEMENT_EXHAUSTED",
                payload={
                    "vacancy_id": vacancy.vacancy_id,
                    "run_id": vacancy.run_id,
                    "source_offer_id": vacancy.source_offer_id,
                    "internship_id": vacancy.internship_id,
                    "allocated_category": vacancy.allocated_category,
                    "wave_number": vacancy.wave_number,
                    "reason": reason,
                    "resolved_at": now.isoformat(),
                },
                status="PENDING",
                created_at=now,
            )
        )

    def process_pending_vacancies(
        self,
        run_id: str,
        *,
        actor_role: str = "SYSTEM_WORKER",
        actor_user_id: str = "case-c-worker",
        enable_onboarding_recheck: bool = False,
        raise_if_disabled: bool = False,
        now: Optional[datetime] = None,
        auto_commit: bool = True,
    ) -> ReplacementBatchSummary:
        """
        Atomically evaluates and fills all PENDING OfferVacancies for `run_id`
        together in a single constrained Quota DA submarket pass.
        """
        current_time = _ensure_utc(now) or utc_now()
        is_pg = self._is_postgresql()

        # Lock 1: AllocationRun (serializes concurrent replacement workers per run_id)
        run_stmt = select(AllocationRun).where(AllocationRun.run_id == run_id)
        if is_pg:
            run_stmt = run_stmt.with_for_update()
        run = self.session.execute(run_stmt).scalar_one_or_none()
        if run is None:
            raise APIError(
                message=f"Allocation run '{run_id}' not found.",
                status_code=int(HTTPStatus.NOT_FOUND),
                code="RUN_NOT_FOUND",
            )
        if run.status != "COMPLETED":
            raise APIError(
                message=f"Allocation run '{run_id}' is in status '{run.status}'; replacement requires COMPLETED run.",
                status_code=int(HTTPStatus.BAD_REQUEST),
                code="RUN_NOT_COMPLETED",
            )

        mode = str(getattr(run, "replacement_mode", "DISABLED") or "DISABLED").upper()
        if mode != "CONSTRAINED_QUOTA_REFILL":
            if raise_if_disabled:
                raise APIError(
                    message=f"Case C replacement is DISABLED for allocation run '{run_id}'.",
                    status_code=int(HTTPStatus.CONFLICT),
                    code="CASE_C_DISABLED",
                )
            return ReplacementBatchSummary(
                run_id=run_id,
                replacement_mode=mode,
                processed_vacancies=0,
                filled_count=0,
                exhausted_count=0,
            )

        # Lock 2: PENDING vacancies for run_id
        vac_stmt = (
            select(OfferVacancy)
            .where(OfferVacancy.run_id == run_id, OfferVacancy.status == "PENDING")
            .order_by(
                OfferVacancy.wave_number.asc(),
                OfferVacancy.opened_at.asc(),
                OfferVacancy.source_offer_id.asc(),
            )
        )
        if is_pg:
            vac_stmt = vac_stmt.with_for_update()
        pending_vacancies = list(self.session.execute(vac_stmt).scalars().all())
        if not pending_vacancies:
            return ReplacementBatchSummary(
                run_id=run_id,
                replacement_mode=mode,
                processed_vacancies=0,
                filled_count=0,
                exhausted_count=0,
            )

        # Lock 3: All AllocationOffer rows for run_id ordered deterministically by offer_id ASC
        off_stmt = (
            select(AllocationOffer)
            .where(AllocationOffer.run_id == run_id)
            .order_by(AllocationOffer.offer_id.asc())
        )
        if is_pg:
            off_stmt = off_stmt.with_for_update()
        all_offers = list(self.session.execute(off_stmt).scalars().all())

        cutoff_at = _ensure_utc(run.replacement_cutoff_at)
        max_waves = int(getattr(run, "max_replacement_waves", 2) or 2)
        ttl_hours = int(getattr(run, "replacement_ttl_hours", 72) or 72)

        exhausted_ids: List[str] = []

        # POL-C-03 strict cutoff & wave bounds
        if cutoff_at is None or current_time >= cutoff_at:
            reason = "MISSING_CUTOFF" if cutoff_at is None else "CUTOFF_ELAPSED"
            for vac in pending_vacancies:
                self._mark_vacancy_exhausted(self.session, vac, reason=reason, now=current_time)
                exhausted_ids.append(vac.vacancy_id)
            if auto_commit:
                self.session.commit()
            return ReplacementBatchSummary(
                run_id=run_id,
                replacement_mode=mode,
                processed_vacancies=len(pending_vacancies),
                filled_count=0,
                exhausted_count=len(exhausted_ids),
                exhausted_vacancy_ids=exhausted_ids,
            )

        actionable_vacancies: List[OfferVacancy] = []
        for vac in pending_vacancies:
            if int(vac.wave_number) > max_waves:
                self._mark_vacancy_exhausted(self.session, vac, reason="MAX_WAVES_REACHED", now=current_time)
                exhausted_ids.append(vac.vacancy_id)
            else:
                actionable_vacancies.append(vac)

        if not actionable_vacancies:
            if auto_commit:
                self.session.commit()
            return ReplacementBatchSummary(
                run_id=run_id,
                replacement_mode=mode,
                processed_vacancies=len(pending_vacancies),
                filled_count=0,
                exhausted_count=len(exhausted_ids),
                exhausted_vacancy_ids=exhausted_ids,
            )

        # Load frozen snapshot and pinned EXP-09 CompatibilityScoreRecord rows
        snapshot = run.snapshot
        if snapshot is None:
            raise APIError(
                message=f"Snapshot missing for run '{run_id}'.",
                status_code=int(HTTPStatus.INTERNAL_SERVER_ERROR),
                code="SNAPSHOT_MISSING",
            )
        verify_snapshot_integrity(snapshot)
        candidates, internships, preferences, scenario = deserialize_snapshot(snapshot)

        master_seed = 42
        if isinstance(snapshot.snapshot_payload, dict):
            scen_raw = snapshot.snapshot_payload.get("scenario") or {}
            if isinstance(scen_raw, dict) and scen_raw.get("master_seed") is not None:
                master_seed = int(scen_raw["master_seed"])

        score_rows = self.session.execute(
            select(CompatibilityScoreRecord).where(CompatibilityScoreRecord.run_id == run_id)
        ).scalars().all()
        score_map: Dict[Tuple[str, str], float] = {}
        elig_score_map: Dict[Tuple[str, str], bool] = {}
        for sr in score_rows:
            pair = (sr.candidate_id, sr.internship_id)
            score_map[pair] = float(sr.compatibility_score)
            elig_score_map[pair] = bool(sr.is_eligible)

        effective_quotas = self._load_effective_quotas(run, internships, scenario)
        eligibility_engine = EligibilityEngine()
        priority_engine = InternshipPriorityEngine(
            compatibility_provider=_PinnedScoreProvider(score_map),
            master_seed=master_seed,
        )

        # Held seats (OFFERED or ACCEPTED) remain frozen (POL-C-01 / POL-C-04)
        held_per_int: Dict[str, int] = {}
        held_per_int_comp: Dict[Tuple[str, str], int] = {}
        offered_or_decided_cands = set()
        for off in all_offers:
            offered_or_decided_cands.add(off.candidate_id)
            if off.status in ("OFFERED", "ACCEPTED"):
                held_per_int[off.internship_id] = held_per_int.get(off.internship_id, 0) + 1
                comp_norm = SocialCategory.normalize(off.allocated_category)
                held_per_int_comp[(off.internship_id, comp_norm)] = (
                    held_per_int_comp.get((off.internship_id, comp_norm), 0) + 1
                )

        # Group actionable PENDING vacancies by (internship_id, allocated_category),
        # guarding physical internship capacity and compartment ceiling.
        open_vacancies_by_slot: Dict[Tuple[str, str], List[OfferVacancy]] = {}
        planned_int_adds: Dict[str, int] = {}
        for vac in actionable_vacancies:
            int_id = vac.internship_id
            comp_norm = SocialCategory.normalize(vac.allocated_category)
            listing = internships.get(int_id)
            if listing is None:
                self._mark_vacancy_exhausted(self.session, vac, reason="UNKNOWN_INTERNSHIP", now=current_time)
                exhausted_ids.append(vac.vacancy_id)
                continue

            cur_slot_list = open_vacancies_by_slot.get((int_id, comp_norm), [])
            comp_cap = effective_quotas.get(int_id, {}).get(comp_norm, 0)
            total_cap = int(listing.total_openings)

            if (
                held_per_int_comp.get((int_id, comp_norm), 0) + len(cur_slot_list) + 1 > comp_cap
                or held_per_int.get(int_id, 0) + planned_int_adds.get(int_id, 0) + 1 > total_cap
            ):
                self._mark_vacancy_exhausted(self.session, vac, reason="QUOTA_CAPACITY_REACHED", now=current_time)
                exhausted_ids.append(vac.vacancy_id)
                continue

            open_vacancies_by_slot.setdefault((int_id, comp_norm), []).append(vac)
            planned_int_adds[int_id] = planned_int_adds.get(int_id, 0) + 1

        if not open_vacancies_by_slot:
            if auto_commit:
                self.session.commit()
            return ReplacementBatchSummary(
                run_id=run_id,
                replacement_mode=mode,
                processed_vacancies=len(pending_vacancies),
                filled_count=0,
                exhausted_count=len(exhausted_ids),
                exhausted_vacancy_ids=exhausted_ids,
            )

        # Build synthetic constrained submarket internships matching exact open compartment slots
        open_slots_by_int: Dict[str, Dict[str, int]] = {}
        for (int_id, comp_norm), vac_list in open_vacancies_by_slot.items():
            open_slots_by_int.setdefault(int_id, {})[comp_norm] = len(vac_list)

        sub_internships: Dict[str, InternshipListing] = {}
        has_reserved_slot = False
        for int_id, slot_map in open_slots_by_int.items():
            base = internships[int_id]
            total_vac = sum(slot_map.values())
            if any(k != SocialCategory.GEN.value and v > 0 for k, v in slot_map.items()):
                has_reserved_slot = True
            explicit_quotas = {SocialCategory.GEN.value: int(slot_map.get(SocialCategory.GEN.value, 0))}
            for k, v in slot_map.items():
                if k != SocialCategory.GEN.value and v > 0:
                    explicit_quotas[k] = int(v)
            sub_internships[int_id] = InternshipListing(
                internship_id=base.internship_id,
                organization_name=base.organization_name,
                min_education_tier=base.min_education_tier,
                total_openings=int(total_vac),
                work_location_district=base.work_location_district,
                work_location_state=base.work_location_state,
                is_remote=base.is_remote,
                required_skills=base.required_skills,
                social_category_quotas=explicit_quotas,
                women_reservation_pct=base.women_reservation_pct,
                pwd_reservation_pct=base.pwd_reservation_pct,
                monthly_stipend_inr=base.monthly_stipend_inr,
                role_family=base.role_family,
            )

        # Build strictly unmatched eligible waitlist candidates (POL-C-01 & POL-C-05)
        raw_prefs_by_cand: Dict[str, List[Tuple[int, str]]] = {}
        for p in preferences:
            if p.candidate_id in offered_or_decided_cands:
                continue
            if p.internship_id not in sub_internships:
                continue
            raw_prefs_by_cand.setdefault(p.candidate_id, []).append((int(p.preference_rank), p.internship_id))

        sub_candidates: Dict[str, CandidateProfile] = {}
        sub_prefs: Dict[str, List[str]] = {}
        for cand_id, ranked_items in raw_prefs_by_cand.items():
            cand = candidates.get(cand_id)
            if cand is None:
                continue
            seen_ints = set()
            eligible_list: List[str] = []
            for _rank, int_id in sorted(ranked_items, key=lambda x: x[0]):
                if int_id in seen_ints:
                    continue
                seen_ints.add(int_id)
                listing = internships[int_id]
                if not eligibility_engine.check_pair_eligibility(cand, listing).is_eligible:
                    continue
                if elig_score_map.get((cand_id, int_id), True) is False:
                    continue
                sc = score_map.get((cand_id, int_id), 0.0)
                if sc < scenario.min_compatibility_cutoff:
                    continue
                if enable_onboarding_recheck and not self._passes_optional_onboarding_check(
                    eligibility_engine, cand_id, cand, listing
                ):
                    continue
                eligible_list.append(int_id)

            if eligible_list:
                sub_candidates[cand_id] = cand
                sub_prefs[cand_id] = eligible_list

        # Execute deterministic Quota-Extended DA across all open submarket vacancies simultaneously
        sub_scenario = AllocationScenario(
            scenario_id=scenario.scenario_id,
            scenario_name=scenario.scenario_name,
            enforce_social_reservations=True if has_reserved_slot or scenario.enforce_social_reservations else False,
            enforce_gender_reservations=scenario.enforce_gender_reservations,
            enforce_horizontal_reservations=scenario.enforce_horizontal_reservations,
            enforce_district_priority=scenario.enforce_district_priority,
            min_compatibility_cutoff=scenario.min_compatibility_cutoff,
            objective_weight_compatibility=scenario.objective_weight_compatibility,
            objective_weight_diversity=scenario.objective_weight_diversity,
            objective_weight_preference=scenario.objective_weight_preference,
            max_allocations_per_candidate=1,
        )
        quota_da = QuotaDeferredAcceptanceEngine(priority_engine=priority_engine)
        sub_result = quota_da.run_matching(
            candidate_preferences=sub_prefs,
            candidates=sub_candidates,
            internships=sub_internships,
            scenario=sub_scenario,
        )

        # Pair deterministic submarket matches to open vacancies & commit atomically
        records_by_slot: Dict[Tuple[str, str], List[Any]] = {}
        for rec in sorted(
            sub_result.allocation_records,
            key=lambda r: (r.internship_id, SocialCategory.normalize(r.quota_compartment), r.candidate_id),
        ):
            slot_key = (rec.internship_id, SocialCategory.normalize(rec.quota_compartment))
            records_by_slot.setdefault(slot_key, []).append(rec)

        issued_offer_ids: List[str] = []
        filled_vacancy_ids: List[str] = []

        unclamped_expiry = current_time + timedelta(hours=ttl_hours)
        replacement_expires_at = unclamped_expiry if unclamped_expiry <= cutoff_at else cutoff_at

        for (int_id, comp_norm), vac_list in sorted(open_vacancies_by_slot.items()):
            matched_recs = records_by_slot.get((int_id, comp_norm), [])
            vac_iter = iter(vac_list)

            for rec in matched_recs:
                vac = next(vac_iter, None)
                if vac is None:
                    break
                if rec.candidate_id in offered_or_decided_cands:
                    raise APIError(
                        message=(
                            f"Invariant violation: candidate '{rec.candidate_id}' already has an offer "
                            f"in run '{run_id}'."
                        ),
                        status_code=int(HTTPStatus.CONFLICT),
                        code="DUPLICATE_CANDIDATE_OFFER",
                    )

                res_row = AllocationResult(
                    run_id=run_id,
                    candidate_id=rec.candidate_id,
                    internship_id=int_id,
                    allocated_category=comp_norm,
                    is_reassigned=True,
                    created_at=current_time,
                )
                self.session.add(res_row)
                self.session.flush()

                new_offer_id = generate_uuid()
                new_offer = AllocationOffer(
                    offer_id=new_offer_id,
                    run_id=run_id,
                    result_id=res_row.result_id,
                    candidate_id=rec.candidate_id,
                    internship_id=int_id,
                    allocated_category=comp_norm,
                    status="OFFERED",
                    expires_at=replacement_expires_at,
                    wave_number=int(vac.wave_number),
                    replaced_from_offer_id=vac.source_offer_id,
                    version=1,
                    created_at=current_time,
                    updated_at=current_time,
                )
                self.session.add(new_offer)

                vac.status = "FILLED"
                vac.replacement_offer_id = new_offer_id
                vac.resolved_at = current_time

                self.session.add(
                    OfferAuditEvent(
                        offer_id=new_offer_id,
                        run_id=run_id,
                        candidate_id=rec.candidate_id,
                        internship_id=int_id,
                        event_type="REPLACEMENT_OFFER_ISSUED",
                        previous_status=None,
                        new_status="OFFERED",
                        actor_role=actor_role,
                        actor_user_id=actor_user_id,
                        reason=(
                            f"Case C constrained quota replacement for vacated offer "
                            f"{vac.source_offer_id}."
                        ),
                        metadata_json={
                            "allocated_category": comp_norm,
                            "wave_number": int(vac.wave_number),
                            "replaced_from_offer_id": vac.source_offer_id,
                            "vacancy_id": vac.vacancy_id,
                            "priority_score": float(rec.priority_score),
                            "preference_rank": int(rec.preference_rank),
                            "expires_at": replacement_expires_at.isoformat(),
                        },
                        created_at=current_time,
                    )
                )
                self.session.add(
                    OutboxEvent(
                        event_id=generate_uuid(),
                        run_id=run_id,
                        event_type="OFFER_ISSUED",
                        payload={
                            "offer_id": new_offer_id,
                            "run_id": run_id,
                            "candidate_id": rec.candidate_id,
                            "internship_id": int_id,
                            "allocated_category": comp_norm,
                            "status": "OFFERED",
                            "is_replacement": True,
                            "wave_number": int(vac.wave_number),
                            "replaced_from_offer_id": vac.source_offer_id,
                            "vacancy_id": vac.vacancy_id,
                            "expires_at": replacement_expires_at.isoformat(),
                        },
                        status="PENDING",
                        created_at=current_time,
                    )
                )

                offered_or_decided_cands.add(rec.candidate_id)
                issued_offer_ids.append(new_offer_id)
                filled_vacancy_ids.append(vac.vacancy_id)

            # POL-C-02: Remaining unfilled compartment vacancies transition to EXHAUSTED
            for leftover_vac in vac_iter:
                self._mark_vacancy_exhausted(
                    self.session,
                    leftover_vac,
                    reason="NO_ELIGIBLE_CANDIDATE",
                    now=current_time,
                )
                exhausted_ids.append(leftover_vac.vacancy_id)

        # Preserve Wave-1 horizontal_quota_report untouched; append distinct post-replacement
        # wave horizontal deficit metadata when horizontal enforcement is enabled (D6).
        if scenario.enforce_horizontal_reservations:
            self.session.flush()
            val_rep = self.session.execute(
                select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_id)
            ).scalar_one_or_none()
            if val_rep is not None:
                active_offers = list(
                    self.session.execute(
                        select(AllocationOffer).where(
                            AllocationOffer.run_id == run_id,
                            AllocationOffer.status.in_(("OFFERED", "ACCEPTED")),
                        )
                    )
                    .scalars()
                    .all()
                )
                post_internships: Dict[str, Any] = {}
                for int_id in sorted(sub_internships.keys()):
                    base = internships[int_id]
                    qi = QuotaChoiceFunction.extract_quotas(base)
                    comp_seats_map: Dict[str, int] = {SocialCategory.GEN.value: qi.open_merit}
                    for cat, seats in qi.category_quotas.items():
                        if seats > 0:
                            comp_seats_map[cat] = seats
                    int_audit: Dict[str, Any] = {}
                    for comp_name, seats in comp_seats_map.items():
                        w_tgt, d_tgt = compute_horizontal_targets(
                            seats, base.women_reservation_pct, base.pwd_reservation_pct
                        )
                        comp_cands = [
                            candidates[off.candidate_id]
                            for off in active_offers
                            if off.internship_id == int_id
                            and SocialCategory.normalize(off.allocated_category) == comp_name
                            and off.candidate_id in candidates
                        ]
                        w_held = sum(1 for c in comp_cands if is_woman_candidate(c))
                        d_held = sum(1 for c in comp_cands if is_pwd_candidate(c))
                        overlap_held = sum(
                            1 for c in comp_cands if is_woman_candidate(c) and is_pwd_candidate(c)
                        )
                        int_audit[comp_name] = {
                            "compartment_seats": seats,
                            "active_offer_count": len(comp_cands),
                            "women_target": w_tgt,
                            "women_held": w_held,
                            "women_shortfall": max(0, w_tgt - w_held),
                            "pwd_target": d_tgt,
                            "pwd_held": d_held,
                            "pwd_shortfall": max(0, d_tgt - d_held),
                            "dual_eligible_overlap_held": overlap_held,
                        }
                    post_internships[int_id] = int_audit

                existing_details = (
                    dict(val_rep.validation_details)
                    if isinstance(val_rep.validation_details, dict)
                    else {}
                )
                wave_audits = list(existing_details.get("replacement_wave_horizontal_audits") or [])
                wave_audits.append(
                    {
                        "recorded_at": current_time.isoformat(),
                        "wave_numbers": sorted({int(v.wave_number) for v in pending_vacancies}),
                        "enforced": True,
                        "rounding_policy": "floor(compartment_seats * pct / 100)",
                        "overlap_policy": "overlapping_woman_and_pwd_count_for_both",
                        "shortfall_policy": "same_compartment_merit_fallback_no_spillover",
                        "filled_vacancy_ids": list(filled_vacancy_ids),
                        "exhausted_vacancy_ids": list(exhausted_ids),
                        "submarket_horizontal_audit": sub_result.horizontal_quota_audit,
                        "post_replacement_internships": post_internships,
                    }
                )
                existing_details["replacement_wave_horizontal_audits"] = wave_audits
                val_rep.validation_details = existing_details

        if auto_commit:
            self.session.commit()

        return ReplacementBatchSummary(
            run_id=run_id,
            replacement_mode=mode,
            processed_vacancies=len(pending_vacancies),
            filled_count=len(filled_vacancy_ids),
            exhausted_count=len(exhausted_ids),
            issued_offer_ids=issued_offer_ids,
            filled_vacancy_ids=filled_vacancy_ids,
            exhausted_vacancy_ids=exhausted_ids,
        )
