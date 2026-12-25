"""
Allocation API Application Service Layer
========================================
Encapsulates all business logic for allocation run submission, lifecycle querying,
paginated result retrieval, candidate-facing explanation generation, and validation audits.
"""

from __future__ import annotations
import math
import uuid
from datetime import datetime
from typing import Dict, Optional, Tuple

from sqlalchemy import select, func
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from src.database.models import (
    AllocationOffer,
    AllocationRun,
    AllocationResult,
    CandidateExplanationRecord,
    InternshipListingRecord,
    ValidationReportRecord,
    generate_uuid,
)
from src.database.offer_repository import OfferRepository
from src.database.replacement_repository import CaseCReplacementRepository
from src.database.repository import AllocationRepository
from src.api.schemas.allocation import (
    AllocationOfferResponse,
    AllocationRunSubmitRequest,
    AllocationRunSubmissionResponse,
    AllocationRunStatusResponse,
    AllocationResultItem,
    AllocationResultsResponse,
    CandidateExplanationResponse,
    AllocationValidationResponse,
    OfferAuditEventResponse,
    OfferAuditTrailResponse,
    OfferExpirySweepResponse,
    OfferVacancyListResponse,
    OfferVacancyResponse,
    ReplacementProcessResponse,
)
from src.api.schemas.common import PaginationMetadata
from src.api.security import UserPrincipal, Role
from src.api.errors import (
    RunNotFoundError,
    RunStillInProgressError,
    RunFailedError,
)


class AllocationApiService:
    """Application service for orchestrating allocation run API workflows."""

    def __init__(self, session: Session):
        self.session = session
        self.repo = AllocationRepository(session)
        self.offer_repo = OfferRepository(session)
        self.replacement_repo = CaseCReplacementRepository(session)

    def _get_allowed_employer_internship_ids(
        self, principal: UserPrincipal
    ) -> Tuple[set[str], set[str], set[str]]:
        if not principal.organization_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Employer principal lacks organization_id context.",
            )
        owned_ids = set(
            self.session.execute(
                select(InternshipListingRecord.internship_id).where(
                    InternshipListingRecord.organization_id == principal.organization_id
                )
            )
            .scalars()
            .all()
        )
        collision_org = self.session.execute(
            select(InternshipListingRecord.organization_id).where(
                InternshipListingRecord.internship_id == principal.organization_id
            )
        ).scalar_one_or_none()
        legacy_ids = (
            {principal.organization_id}
            if (collision_org is None or collision_org == principal.organization_id)
            else set()
        )
        return owned_ids, legacy_ids, (owned_ids | legacy_ids)

    def _resolve_organization_name(self, run: AllocationRun, internship_id: str) -> Optional[str]:
        if run.snapshot and isinstance(run.snapshot.snapshot_payload, dict):
            for item in run.snapshot.snapshot_payload.get("internships") or []:
                if isinstance(item, dict) and item.get("internship_id") == internship_id:
                    if item.get("organization_name"):
                        return str(item.get("organization_name"))
                    break
        return self.session.execute(
            select(InternshipListingRecord.organization_name).where(
                InternshipListingRecord.internship_id == internship_id
            )
        ).scalar_one_or_none()

    def _to_offer_response(self, run: AllocationRun, offer: AllocationOffer) -> AllocationOfferResponse:
        return AllocationOfferResponse(
            offer_id=offer.offer_id,
            run_id=offer.run_id,
            candidate_id=offer.candidate_id,
            internship_id=offer.internship_id,
            organization_name=self._resolve_organization_name(run, offer.internship_id),
            allocated_category=offer.allocated_category,
            status=offer.status,
            expires_at=offer.expires_at.isoformat() if offer.expires_at else None,
            decided_at=offer.decided_at.isoformat() if offer.decided_at else None,
            decision_reason=offer.decision_reason,
            superseded_by_offer_id=offer.superseded_by_offer_id,
            wave_number=int(getattr(offer, "wave_number", 1) or 1),
            replaced_from_offer_id=getattr(offer, "replaced_from_offer_id", None),
            version=offer.version,
            created_at=offer.created_at.isoformat(),
            updated_at=offer.updated_at.isoformat(),
        )

    @staticmethod
    def _extract_case_b_config(run: AllocationRun) -> Tuple[str, bool]:
        snap = getattr(run, "snapshot", None)
        payload = getattr(snap, "snapshot_payload", None) if snap is not None else None
        scen = payload.get("scenario") if isinstance(payload, dict) else None
        if not isinstance(scen, dict):
            return "rematch", True
        mode = str(scen.get("dereservation_mode") or "rematch").lower().strip()
        raw_enabled = scen.get("enable_case_b_dereservation")
        enabled = True if raw_enabled is None else bool(raw_enabled)
        return mode, enabled

    def submit_allocation_run(
        self,
        request: AllocationRunSubmitRequest,
        idempotency_key: Optional[str] = None,
    ) -> AllocationRunSubmissionResponse:
        """
        Submits an allocation run into the durable queue and outbox.
        Supports idempotency: repeated submissions with the same idempotency key
        return the existing run without duplicate processing.
        """
        # Determine deterministic run_id if idempotency_key is provided
        if idempotency_key:
            target_run_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"pmis://run/{idempotency_key}"))
            existing = self.repo.get_run(target_run_id)
            if existing:
                ex_mode, ex_enabled = self._extract_case_b_config(existing)
                return AllocationRunSubmissionResponse(
                    run_id=existing.run_id,
                    status=existing.status,
                    submitted_at=existing.created_at.isoformat(),
                    status_url=f"/api/v1/allocations/runs/{existing.run_id}",
                    idempotency_key=idempotency_key,
                    dereservation_mode=ex_mode,
                    enable_case_b_dereservation=ex_enabled,
                )
        else:
            target_run_id = generate_uuid()

        from src.api.services.snapshot_builder import build_market_payload_from_request

        # Build market state payload for immutable snapshotting
        market = build_market_payload_from_request(
            self.session,
            data_source=request.data_source,
            candidates=request.candidates,
            internships=request.internships,
            preferences=request.preferences,
            candidate_ids_filter=request.candidate_ids_filter,
            internship_ids_filter=request.internship_ids_filter,
        )
        candidates_raw = market.candidates
        internships_raw = market.internships
        preferences_raw = market.preferences

        scenario_dict = {
            "scenario_id": request.scenario_id,
            "scenario_name": request.scenario_id,
            "min_compatibility_cutoff": request.min_compatibility_cutoff,
            "objective_weight_compatibility": request.objective_weight_compatibility,
            "objective_weight_diversity": request.objective_weight_diversity,
            "objective_weight_preference": request.objective_weight_preference,
            "dereservation_mode": request.dereservation_mode,
            "enable_case_b_dereservation": request.enable_case_b_dereservation,
            "enforce_horizontal_reservations": request.enforce_horizontal_reservations,
            "master_seed": request.master_seed,
            "generate_explanations": request.generate_explanations,
            "validate_matching": request.validate_matching,
        }
        if request.scenario_overrides:
            scenario_dict.update(request.scenario_overrides)

        payload = {
            "data_source": market.data_source,
            "candidates": candidates_raw,
            "internships": internships_raw,
            "preferences": preferences_raw,
            "scenario": scenario_dict,
        }

        # Create run and snapshot atomically in the database
        run = self.repo.create_run_with_snapshot(
            candidate_count=len(candidates_raw),
            internship_count=len(internships_raw),
            scenario_id=request.scenario_id,
            snapshot_payload=payload,
            run_id=target_run_id,
            replacement_mode=request.replacement_mode,
            max_replacement_waves=request.max_replacement_waves,
            replacement_ttl_hours=request.replacement_ttl_hours,
            replacement_cutoff_at=request.replacement_cutoff_at,
        )
        self.session.commit()

        return AllocationRunSubmissionResponse(
            run_id=run.run_id,
            status=run.status,
            submitted_at=run.created_at.isoformat(),
            status_url=f"/api/v1/allocations/runs/{run.run_id}",
            idempotency_key=idempotency_key,
            dereservation_mode=request.dereservation_mode,
            enable_case_b_dereservation=request.enable_case_b_dereservation,
        )

    def get_run_status(self, run_id: str) -> AllocationRunStatusResponse:
        """Retrieves current execution status, phase progress, and timing metrics for a run."""
        run = self.repo.get_run(run_id)
        if not run:
            raise RunNotFoundError(run_id)

        # Calculate progress percent based on status
        progress_map = {
            "PENDING": 5,
            "QUEUED": 10,
            "RUNNING": 50,
            "VALIDATING": 85,
            "COMPLETED": 100,
            "FAILED": 0,
        }
        progress = progress_map.get(run.status, 25)

        phase_progress = None
        if run.status == "COMPLETED":
            phase_progress = {
                "scoring": {"status": "COMPLETED"},
                "matching": {"status": "COMPLETED"},
                "validation": {"status": "COMPLETED"},
                "explanations": {"status": "COMPLETED"},
            }
        elif run.status == "RUNNING":
            phase_progress = {
                "scoring": {"status": "IN_PROGRESS"},
                "matching": {"status": "PENDING"},
                "validation": {"status": "PENDING"},
                "explanations": {"status": "PENDING"},
            }

        deres_mode, enable_case_b = self._extract_case_b_config(run)

        return AllocationRunStatusResponse(
            run_id=run.run_id,
            status=run.status,
            progress_percent=progress,
            submitted_at=run.created_at.isoformat(),
            started_at=run.heartbeat_at.isoformat() if run.heartbeat_at else None,
            completed_at=run.completed_at.isoformat() if run.completed_at else None,
            dereservation_mode=deres_mode,
            enable_case_b_dereservation=enable_case_b,
            phase_progress=phase_progress,
            timing_metrics=run.timing_metrics,
            error_message=run.error_message,
        )

    def get_run_results(
        self,
        run_id: str,
        principal: UserPrincipal,
        page: int = 1,
        page_size: int = 50,
        internship_id: Optional[str] = None,
        quota_compartment: Optional[str] = None,
    ) -> AllocationResultsResponse:
        """
        Retrieves committed allocation outcomes with role-based scoping and pagination.
        Raises error if run is still in progress or failed.
        """
        run = self.repo.get_run(run_id)
        if not run:
            raise RunNotFoundError(run_id)

        if run.status == "FAILED":
            raise RunFailedError(run_id, run.error_message)
        if run.status != "COMPLETED":
            raise RunStillInProgressError(run_id, run.status)

        from src.database.models import (
            CandidateExplanationRecord,
            CompatibilityScoreRecord,
        )

        # Build results query
        stmt = select(AllocationResult).where(AllocationResult.run_id == run_id)

        # Role-based scoping: EMPLOYER can only view results for their organization's internships
        allowed_ids: Optional[set[str]] = None
        if principal.role == Role.EMPLOYER:
            owned_ids, legacy_ids, allowed_ids = self._get_allowed_employer_internship_ids(principal)

            if internship_id:
                if internship_id in owned_ids:
                    stmt = stmt.where(AllocationResult.internship_id == internship_id)
                elif internship_id == principal.organization_id and principal.organization_id in legacy_ids:
                    stmt = stmt.where(AllocationResult.internship_id.in_(sorted(allowed_ids)))
                else:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=(
                            "Forbidden: You cannot access results for an internship belonging to "
                            "another organization."
                        ),
                    )
            else:
                stmt = stmt.where(AllocationResult.internship_id.in_(sorted(allowed_ids)))
        elif internship_id:
            stmt = stmt.where(AllocationResult.internship_id == internship_id)

        if quota_compartment:
            stmt = stmt.where(AllocationResult.allocated_category == quota_compartment)

        # Count total records matching criteria
        count_stmt = select(func.count()).select_from(stmt.subquery())
        total_records = self.session.execute(count_stmt).scalar() or 0

        # Pagination calculations
        total_pages = math.ceil(total_records / page_size) if total_records > 0 else 0
        offset = (page - 1) * page_size

        # Paginated query
        paged_stmt = stmt.order_by(AllocationResult.candidate_id.asc()).offset(offset).limit(page_size)
        db_results = list(self.session.execute(paged_stmt).scalars().all())

        result_pairs = {(r.candidate_id, r.internship_id) for r in db_results}
        score_map: Dict[Tuple[str, str], float] = {}
        pref_rank_map: Dict[str, Optional[int]] = {}
        if result_pairs:
            cand_ids = sorted({cid for cid, _ in result_pairs})
            int_ids = sorted({iid for _, iid in result_pairs})
            score_rows = self.session.execute(
                select(
                    CompatibilityScoreRecord.candidate_id,
                    CompatibilityScoreRecord.internship_id,
                    CompatibilityScoreRecord.compatibility_score,
                ).where(
                    CompatibilityScoreRecord.run_id == run_id,
                    CompatibilityScoreRecord.candidate_id.in_(cand_ids),
                    CompatibilityScoreRecord.internship_id.in_(int_ids),
                )
            ).all()
            score_map = {(cid, iid): float(sc) for cid, iid, sc in score_rows}

            if principal.role != Role.EMPLOYER:
                exp_rows = self.session.execute(
                    select(
                        CandidateExplanationRecord.candidate_id,
                        CandidateExplanationRecord.preference_rank,
                    ).where(
                        CandidateExplanationRecord.run_id == run_id,
                        CandidateExplanationRecord.candidate_id.in_(cand_ids),
                    )
                ).all()
                pref_rank_map = {cid: rank for cid, rank in exp_rows}

        all_run_offers = self.offer_repo.get_offers_for_run(run_id)
        for off in all_run_offers:
            self.offer_repo.sync_expiry_if_overdue(off)
        offer_by_cand = {o.candidate_id: o for o in all_run_offers}

        results_items = []
        for r in db_results:
            off = offer_by_cand.get(r.candidate_id)
            results_items.append(
                AllocationResultItem(
                    candidate_id=r.candidate_id,
                    internship_id=r.internship_id,
                    preference_rank=pref_rank_map.get(r.candidate_id) if principal.role != Role.EMPLOYER else None,
                    compatibility_score=score_map.get((r.candidate_id, r.internship_id)),
                    quota_compartment=r.allocated_category,
                    is_reassigned=r.is_reassigned,
                    allocated_at=r.created_at.isoformat() if r.created_at else None,
                    offer_id=off.offer_id if off else None,
                    offer_status=off.status if off else None,
                    offer_expires_at=off.expires_at.isoformat() if off and off.expires_at else None,
                    offer_decided_at=off.decided_at.isoformat() if off and off.decided_at else None,
                    offer_wave_number=int(getattr(off, "wave_number", 1) or 1) if off else None,
                    replaced_from_offer_id=getattr(off, "replaced_from_offer_id", None) if off else None,
                )
            )

        scoped_offers = (
            [o for o in all_run_offers if allowed_ids is not None and o.internship_id in allowed_ids]
            if principal.role == Role.EMPLOYER
            else all_run_offers
        )
        offer_summary = OfferRepository.summarize_statuses(scoped_offers) if scoped_offers else None

        # Extract summary statistics from run or compute accurately from snapshot
        stats = run.summary_statistics or {}
        snapshot = run.snapshot
        total_candidates = stats.get(
            "total_candidates",
            snapshot.candidate_count if snapshot else total_records,
        )
        matched_candidates = stats.get(
            "matched_candidates",
            stats.get("total_allocated", total_records),
        )
        unmatched_candidates = stats.get(
            "unmatched_candidates",
            stats.get("total_unmatched", max(total_candidates - matched_candidates, 0)),
        )
        snapshot_openings = 0
        if snapshot and isinstance(snapshot.snapshot_payload, dict):
            snapshot_openings = sum(
                int(i.get("total_openings") or i.get("capacity") or 0)
                for i in (snapshot.snapshot_payload.get("internships") or [])
                if isinstance(i, dict)
            )
        elif snapshot:
            snapshot_openings = snapshot.internship_count
        total_openings = stats.get("total_openings", snapshot_openings)
        vacant_seats = stats.get("vacant_seats", max(total_openings - matched_candidates, 0))

        return AllocationResultsResponse(
            run_id=run.run_id,
            total_candidates=total_candidates,
            matched_candidates=matched_candidates,
            unmatched_candidates=unmatched_candidates,
            total_openings=total_openings,
            vacant_seats=vacant_seats,
            offer_summary=offer_summary,
            results=results_items,
            pagination=PaginationMetadata(
                current_page=page,
                page_size=page_size,
                total_pages=total_pages,
                total_records=total_records,
            ),
        )

    def get_candidate_explanation(
        self,
        run_id: str,
        candidate_id: str,
        principal: UserPrincipal,
    ) -> CandidateExplanationResponse:
        """
        Retrieves personalized candidate explanation while enforcing strict privacy rules.
        Applicants may only query their own candidate_id.
        """
        # Privacy check: APPLICANT can only access their own record
        if principal.role == Role.APPLICANT and principal.user_id != candidate_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: You are not authorized to access explanations for candidate '{candidate_id}'.",
            )

        run = self.repo.get_run(run_id)
        if not run:
            raise RunNotFoundError(run_id)

        if run.status == "FAILED":
            raise RunFailedError(run_id, run.error_message)
        if run.status != "COMPLETED":
            raise RunStillInProgressError(run_id, run.status)

        stmt = select(CandidateExplanationRecord).where(
            CandidateExplanationRecord.run_id == run_id,
            CandidateExplanationRecord.candidate_id == candidate_id,
        )
        rec = self.session.execute(stmt).scalar_one_or_none()
        if not rec:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Explanation for candidate '{candidate_id}' not found in run '{run_id}'.",
            )

        # Check if candidate was allocated
        assigned_internship_id = rec.allocated_internship_id
        assigned_rank = rec.preference_rank
        quota_comp = None

        # Cross-reference with AllocationResult for authoritative match details
        alloc_stmt = select(AllocationResult).where(
            AllocationResult.run_id == run_id,
            AllocationResult.candidate_id == candidate_id,
        )
        alloc_res = self.session.execute(alloc_stmt).scalar_one_or_none()
        if alloc_res:
            assigned_internship_id = assigned_internship_id or alloc_res.internship_id
            quota_comp = alloc_res.allocated_category

        from src.database.models import CompatibilityScoreRecord, InternshipListingRecord

        is_matched = assigned_internship_id is not None
        assigned_org: Optional[str] = None
        compat_score: Optional[float] = None

        if assigned_internship_id:
            if run.snapshot and isinstance(run.snapshot.snapshot_payload, dict):
                for item in run.snapshot.snapshot_payload.get("internships") or []:
                    if isinstance(item, dict) and item.get("internship_id") == assigned_internship_id:
                        assigned_org = item.get("organization_name")
                        break
            if not assigned_org:
                assigned_org = self.session.execute(
                    select(InternshipListingRecord.organization_name).where(
                        InternshipListingRecord.internship_id == assigned_internship_id
                    )
                ).scalar_one_or_none()

            score_val = self.session.execute(
                select(CompatibilityScoreRecord.compatibility_score).where(
                    CompatibilityScoreRecord.run_id == run_id,
                    CompatibilityScoreRecord.candidate_id == candidate_id,
                    CompatibilityScoreRecord.internship_id == assigned_internship_id,
                )
            ).scalar_one_or_none()
            if score_val is not None:
                compat_score = float(score_val)

        rejection_details = []
        if rec.rejection_reasons:
            if isinstance(rec.rejection_reasons, list):
                rejection_details = [{"reason": str(r)} for r in rec.rejection_reasons]
            elif isinstance(rec.rejection_reasons, dict):
                rejection_details = [{"key": k, "value": v} for k, v in rec.rejection_reasons.items()]

        offer = self.offer_repo.get_offer(run_id, candidate_id)
        if offer is not None:
            self.offer_repo.sync_expiry_if_overdue(offer)
            if assigned_internship_id is None:
                assigned_internship_id = offer.internship_id
                quota_comp = quota_comp or offer.allocated_category
                is_matched = True

        # Re-hydrate org / score / preference rank if student received a Case C replacement offer
        if assigned_internship_id and not assigned_org:
            if run.snapshot and isinstance(run.snapshot.snapshot_payload, dict):
                for item in run.snapshot.snapshot_payload.get("internships") or []:
                    if isinstance(item, dict) and item.get("internship_id") == assigned_internship_id:
                        assigned_org = item.get("organization_name")
                        break
            if not assigned_org:
                assigned_org = self.session.execute(
                    select(InternshipListingRecord.organization_name).where(
                        InternshipListingRecord.internship_id == assigned_internship_id
                    )
                ).scalar_one_or_none()

        if assigned_internship_id and compat_score is None:
            score_val = self.session.execute(
                select(CompatibilityScoreRecord.compatibility_score).where(
                    CompatibilityScoreRecord.run_id == run_id,
                    CompatibilityScoreRecord.candidate_id == candidate_id,
                    CompatibilityScoreRecord.internship_id == assigned_internship_id,
                )
            ).scalar_one_or_none()
            if score_val is not None:
                compat_score = float(score_val)

        if assigned_internship_id and assigned_rank is None:
            if run.snapshot and isinstance(run.snapshot.snapshot_payload, dict):
                for pref_item in run.snapshot.snapshot_payload.get("preferences") or []:
                    if (
                        isinstance(pref_item, dict)
                        and pref_item.get("candidate_id") == candidate_id
                        and pref_item.get("internship_id") == assigned_internship_id
                        and pref_item.get("preference_rank") is not None
                    ):
                        assigned_rank = int(pref_item["preference_rank"])
                        break

        narrative_text = rec.narrative
        if offer is not None and int(getattr(offer, "wave_number", 1) or 1) > 1:
            narrative_text = (
                f"Case C Replacement Wave {int(offer.wave_number)}: Assigned to {assigned_internship_id} "
                f"({assigned_org or 'organization'}) under {quota_comp or offer.allocated_category} compartment "
                f"(refilled from vacated offer {offer.replaced_from_offer_id})."
            )

        return CandidateExplanationResponse(
            candidate_id=candidate_id,
            run_id=run_id,
            is_matched=is_matched,
            assigned_internship_id=assigned_internship_id,
            assigned_organization=assigned_org,
            assigned_preference_rank=assigned_rank,
            quota_compartment=quota_comp,
            compatibility_score=compat_score,
            offer_id=offer.offer_id if offer else None,
            offer_status=offer.status if offer else None,
            offer_expires_at=offer.expires_at.isoformat() if offer and offer.expires_at else None,
            offer_decided_at=offer.decided_at.isoformat() if offer and offer.decided_at else None,
            offer_wave_number=int(getattr(offer, "wave_number", 1) or 1) if offer else None,
            replaced_from_offer_id=getattr(offer, "replaced_from_offer_id", None) if offer else None,
            offer_decision_reason=offer.decision_reason if offer else None,
            narrative=narrative_text,
            rejection_details=rejection_details,
        )

    def _require_completed_run(self, run_id: str) -> AllocationRun:
        run = self.repo.get_run(run_id)
        if not run:
            raise RunNotFoundError(run_id)
        if run.status == "FAILED":
            raise RunFailedError(run_id, run.error_message)
        if run.status != "COMPLETED":
            raise RunStillInProgressError(run_id, run.status)
        return run

    def get_offer_for_principal(
        self,
        run_id: str,
        candidate_id: str,
        principal: UserPrincipal,
    ) -> AllocationOfferResponse:
        if principal.role == Role.APPLICANT and principal.user_id != candidate_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: You are not authorized to access offers for candidate '{candidate_id}'.",
            )
        run = self._require_completed_run(run_id)
        offer = self.offer_repo.get_offer(run_id, candidate_id)
        if offer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No offer found for candidate '{candidate_id}' in run '{run_id}'.",
            )
        if principal.role == Role.EMPLOYER:
            _, _, allowed_ids = self._get_allowed_employer_internship_ids(principal)
            if offer.internship_id not in allowed_ids:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: You cannot access an offer belonging to another organization.",
                )
        self.offer_repo.sync_expiry_if_overdue(offer)
        return self._to_offer_response(run, offer)

    def accept_student_offer(
        self,
        run_id: str,
        principal: UserPrincipal,
        *,
        now: Optional[datetime] = None,
    ) -> AllocationOfferResponse:
        if principal.role != Role.APPLICANT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the allocated applicant can accept an offer.",
            )
        run = self._require_completed_run(run_id)
        offer, _ = self.offer_repo.accept_offer(
            run_id=run_id,
            candidate_id=principal.user_id,
            actor_role=principal.role.value,
            actor_user_id=principal.user_id,
            now=now,
        )
        return self._to_offer_response(run, offer)

    def decline_student_offer(
        self,
        run_id: str,
        principal: UserPrincipal,
        *,
        reason: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> AllocationOfferResponse:
        if principal.role != Role.APPLICANT:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Only the allocated applicant can decline an offer.",
            )
        run = self._require_completed_run(run_id)
        offer, _ = self.offer_repo.decline_offer(
            run_id=run_id,
            candidate_id=principal.user_id,
            actor_role=principal.role.value,
            actor_user_id=principal.user_id,
            reason=reason,
            now=now,
        )
        return self._to_offer_response(run, offer)

    def get_offer_audit_for_principal(
        self,
        run_id: str,
        candidate_id: str,
        principal: UserPrincipal,
    ) -> OfferAuditTrailResponse:
        if principal.role == Role.APPLICANT and principal.user_id != candidate_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Forbidden: You are not authorized to access offer audit logs for '{candidate_id}'.",
            )
        self._require_completed_run(run_id)
        events = self.offer_repo.get_audit_trail(run_id, candidate_id)
        if principal.role == Role.EMPLOYER:
            _, _, allowed_ids = self._get_allowed_employer_internship_ids(principal)
            if not events or any(ev.internship_id not in allowed_ids for ev in events):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Forbidden: You cannot access offer audit logs belonging to another organization.",
                )
        return OfferAuditTrailResponse(
            run_id=run_id,
            candidate_id=candidate_id,
            events=[
                OfferAuditEventResponse(
                    audit_id=ev.audit_id,
                    offer_id=ev.offer_id,
                    run_id=ev.run_id,
                    candidate_id=ev.candidate_id,
                    internship_id=ev.internship_id,
                    event_type=ev.event_type,
                    previous_status=ev.previous_status,
                    new_status=ev.new_status,
                    actor_role=ev.actor_role,
                    actor_user_id=ev.actor_user_id,
                    reason=ev.reason,
                    metadata_json=ev.metadata_json,
                    created_at=ev.created_at.isoformat(),
                )
                for ev in events
            ],
        )

    def expire_overdue_offers_for_run(
        self,
        run_id: str,
        principal: UserPrincipal,
        *,
        now: Optional[datetime] = None,
    ) -> OfferExpirySweepResponse:
        self._require_completed_run(run_id)
        expired = self.offer_repo.expire_overdue_offers(
            run_id=run_id,
            actor_role=principal.role.value,
            actor_user_id=principal.user_id,
            now=now,
        )
        return OfferExpirySweepResponse(
            run_id=run_id,
            expired_count=len(expired),
            expired_offer_ids=[o.offer_id for o in expired],
        )

    def list_run_vacancies(self, run_id: str) -> OfferVacancyListResponse:
        run = self._require_completed_run(run_id)
        vacancies = self.replacement_repo.list_vacancies(run_id)
        return OfferVacancyListResponse(
            run_id=run.run_id,
            replacement_mode=str(getattr(run, "replacement_mode", "DISABLED") or "DISABLED"),
            max_replacement_waves=int(getattr(run, "max_replacement_waves", 2) or 2),
            replacement_ttl_hours=int(getattr(run, "replacement_ttl_hours", 72) or 72),
            replacement_cutoff_at=run.replacement_cutoff_at.isoformat() if run.replacement_cutoff_at else None,
            vacancies=[
                OfferVacancyResponse(
                    vacancy_id=v.vacancy_id,
                    run_id=v.run_id,
                    source_offer_id=v.source_offer_id,
                    internship_id=v.internship_id,
                    allocated_category=v.allocated_category,
                    trigger_event=v.trigger_event,
                    wave_number=int(v.wave_number),
                    status=v.status,
                    replacement_offer_id=v.replacement_offer_id,
                    exhaustion_reason=v.exhaustion_reason,
                    opened_at=v.opened_at.isoformat(),
                    resolved_at=v.resolved_at.isoformat() if v.resolved_at else None,
                )
                for v in vacancies
            ],
        )

    def process_run_replacements(
        self,
        run_id: str,
        principal: UserPrincipal,
        *,
        enable_onboarding_recheck: bool = False,
        now: Optional[datetime] = None,
    ) -> ReplacementProcessResponse:
        self._require_completed_run(run_id)
        res = self.replacement_repo.process_pending_vacancies(
            run_id=run_id,
            actor_role=principal.role.value,
            actor_user_id=principal.user_id,
            enable_onboarding_recheck=enable_onboarding_recheck,
            raise_if_disabled=True,
            now=now,
        )
        return ReplacementProcessResponse(
            run_id=res.run_id,
            replacement_mode=res.replacement_mode,
            processed_vacancies=res.processed_vacancies,
            filled_count=res.filled_count,
            exhausted_count=res.exhausted_count,
            issued_offer_ids=res.issued_offer_ids,
            filled_vacancy_ids=res.filled_vacancy_ids,
            exhausted_vacancy_ids=res.exhausted_vacancy_ids,
        )

    def get_run_validation(self, run_id: str) -> AllocationValidationResponse:
        """Retrieves formal audit validation report for a completed run."""
        run = self.repo.get_run(run_id)
        if not run:
            raise RunNotFoundError(run_id)

        if run.status == "FAILED":
            raise RunFailedError(run_id, run.error_message)
        if run.status != "COMPLETED":
            raise RunStillInProgressError(run_id, run.status)

        stmt = select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_id)
        rep = self.session.execute(stmt).scalar_one_or_none()
        if not rep:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Validation report for run '{run_id}' not found.",
            )

        details = rep.validation_details if isinstance(rep.validation_details, dict) else None
        horiz_report = details.get("horizontal_quota_report") if details else None
        if isinstance(horiz_report, dict) and horiz_report.get("enforced"):
            scope_text = (
                "Vertical Social Category Quotas (GEN/SC/ST/OBC_NCL/EWS) and "
                "compartmentalized Horizontal Reservations (Women/PwD; floor rounding, "
                "overlapping eligibility, same-compartment merit fallback on shortfall)."
            )
        else:
            scope_text = (
                "Vertical Social Category Quotas (GEN/SC/ST/OBC_NCL/EWS) only. "
                "Horizontal reservations (Women, PwD) are deferred and not yet operationalized."
            )

        return AllocationValidationResponse(
            run_id=run.run_id,
            is_valid=rep.is_valid,
            is_quota_compliant=rep.is_quota_compliant,
            is_stable=rep.is_stable,
            has_blocking_pairs=rep.has_blocking_pairs,
            blocking_pair_count=rep.blocking_pair_count,
            quota_violations_count=rep.quota_violations_count,
            statutory_reservation_scope=scope_text,
            validation_details=rep.validation_details,
        )
