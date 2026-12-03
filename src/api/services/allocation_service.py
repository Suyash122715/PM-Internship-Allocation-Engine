"""
Allocation API Application Service Layer
========================================
Encapsulates all business logic for allocation run submission, lifecycle querying,
paginated result retrieval, candidate-facing explanation generation, and validation audits.
"""

from __future__ import annotations
import math
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import select, func
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from src.database.models import (
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    CandidateExplanationRecord,
    ValidationReportRecord,
    generate_uuid,
    utc_now,
)
from src.database.repository import AllocationRepository
from src.api.schemas.allocation import (
    AllocationRunSubmitRequest,
    AllocationRunSubmissionResponse,
    AllocationRunStatusResponse,
    AllocationResultItem,
    AllocationResultsResponse,
    CandidateExplanationResponse,
    AllocationValidationResponse,
)
from src.api.schemas.common import PaginationMetadata
from src.api.security import UserPrincipal, Role
from src.api.errors import (
    RunNotFoundError,
    RunStillInProgressError,
    RunFailedError,
    RunConflictError,
)


class AllocationApiService:
    """Application service for orchestrating allocation run API workflows."""

    def __init__(self, session: Session):
        self.session = session
        self.repo = AllocationRepository(session)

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
                return AllocationRunSubmissionResponse(
                    run_id=existing.run_id,
                    status=existing.status,
                    submitted_at=existing.created_at.isoformat(),
                    status_url=f"/api/v1/allocations/runs/{existing.run_id}",
                    idempotency_key=idempotency_key,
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
        )
        self.session.commit()

        return AllocationRunSubmissionResponse(
            run_id=run.run_id,
            status=run.status,
            submitted_at=run.created_at.isoformat(),
            status_url=f"/api/v1/allocations/runs/{run.run_id}",
            idempotency_key=idempotency_key,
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

        return AllocationRunStatusResponse(
            run_id=run.run_id,
            status=run.status,
            progress_percent=progress,
            submitted_at=run.created_at.isoformat(),
            started_at=run.heartbeat_at.isoformat() if run.heartbeat_at else None,
            completed_at=run.completed_at.isoformat() if run.completed_at else None,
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
            InternshipListingRecord,
        )

        # Build results query
        stmt = select(AllocationResult).where(AllocationResult.run_id == run_id)

        # Role-based scoping: EMPLOYER can only view results for their organization's internships
        if principal.role == Role.EMPLOYER:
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
            allowed_ids = owned_ids | legacy_ids

            if internship_id:
                if internship_id in owned_ids:
                    stmt = stmt.where(AllocationResult.internship_id == internship_id)
                elif internship_id == principal.organization_id and principal.organization_id in legacy_ids:
                    stmt = stmt.where(AllocationResult.internship_id.in_(sorted(allowed_ids)))
                else:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail="Forbidden: You cannot access results for an internship belonging to another organization.",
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

        results_items = [
            AllocationResultItem(
                candidate_id=r.candidate_id,
                internship_id=r.internship_id,
                preference_rank=pref_rank_map.get(r.candidate_id) if principal.role != Role.EMPLOYER else None,
                compatibility_score=score_map.get((r.candidate_id, r.internship_id)),
                quota_compartment=r.allocated_category,
                is_reassigned=r.is_reassigned,
                allocated_at=r.created_at.isoformat() if r.created_at else None,
            )
            for r in db_results
        ]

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

        return CandidateExplanationResponse(
            candidate_id=candidate_id,
            run_id=run_id,
            is_matched=is_matched,
            assigned_internship_id=assigned_internship_id,
            assigned_organization=assigned_org,
            assigned_preference_rank=assigned_rank,
            quota_compartment=quota_comp,
            compatibility_score=compat_score,
            narrative=rec.narrative,
            rejection_details=rejection_details,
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

        return AllocationValidationResponse(
            run_id=run.run_id,
            is_valid=rep.is_valid,
            is_quota_compliant=rep.is_quota_compliant,
            is_stable=rep.is_stable,
            has_blocking_pairs=rep.has_blocking_pairs,
            blocking_pair_count=rep.blocking_pair_count,
            quota_violations_count=rep.quota_violations_count,
            validation_details=rep.validation_details,
        )
