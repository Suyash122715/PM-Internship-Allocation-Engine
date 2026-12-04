"""
PMIS M6 Persistence Repository Layer
====================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Encapsulates single-transaction atomic run creation, conditional fencing updates,
mandatory zero-row rollback enforcement, and transactional outbox management.
"""

from __future__ import annotations
import hashlib
import json
import os
from datetime import datetime, timezone, timedelta
from typing import Any, Dict, List, Optional, Sequence, cast

from sqlalchemy import select, update, func, text
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from src.database.models import (
    AllocationOffer,
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    CompatibilityScoreRecord,
    ValidationReportRecord,
    CandidateExplanationRecord,
    OfferAuditEvent,
    OutboxEvent,
    DeadLetterEvent,
    generate_uuid,
    utc_now,
)


class DatabaseRepositoryError(Exception):
    """Base exception for persistence operations."""
    pass


class RunNotFoundError(DatabaseRepositoryError):
    """Raised when an allocation run is not found in the database."""
    pass


class StaleWorkerFencingError(DatabaseRepositoryError):
    """
    Raised when a worker attempts to commit results or renew a lease with an
    invalid fencing token or after lease expiration.
    """
    pass


class AllocationRepository:
    """
    Repository managing allocation run lifecycle, immutable snapshots,
    fencing assertions, and atomic multi-table commit operations.
    """

    def __init__(self, session: Session):
        self.session = session

    @staticmethod
    def compute_payload_sha256(payload: Dict[str, Any]) -> str:
        """Computes deterministic SHA-256 digest of a JSON-serializable dictionary."""
        canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    def create_run_with_snapshot(
        self,
        candidate_count: int,
        internship_count: int,
        scenario_id: str,
        snapshot_payload: Dict[str, Any],
        run_id: Optional[str] = None,
        *,
        replacement_mode: str = "DISABLED",
        max_replacement_waves: int = 2,
        replacement_ttl_hours: int = 72,
        replacement_cutoff_at: Optional[datetime] = None,
    ) -> AllocationRun:
        """
        Creates an AllocationRun, an immutable AllocationSnapshot, and an initial
        ALLOCATION_REQUESTED OutboxEvent within the current transaction.
        """
        norm_mode = str(replacement_mode or "DISABLED").upper().strip()
        if norm_mode not in ("DISABLED", "CONSTRAINED_QUOTA_REFILL"):
            raise ValueError(f"Unsupported replacement_mode '{replacement_mode}'.")
        if norm_mode == "CONSTRAINED_QUOTA_REFILL" and replacement_cutoff_at is None:
            raise ValueError("POL-C-03 requires an explicit replacement_cutoff_at when Case C replacement is enabled.")

        active_run_id = run_id or generate_uuid()
        input_sha256 = self.compute_payload_sha256(snapshot_payload)

        run = AllocationRun(
            run_id=active_run_id,
            status="PENDING",
            replacement_mode=norm_mode,
            max_replacement_waves=int(max_replacement_waves),
            replacement_ttl_hours=int(replacement_ttl_hours),
            replacement_cutoff_at=replacement_cutoff_at,
            created_at=utc_now(),
        )
        self.session.add(run)

        snapshot = AllocationSnapshot(
            snapshot_id=generate_uuid(),
            run_id=active_run_id,
            input_sha256=input_sha256,
            candidate_count=candidate_count,
            internship_count=internship_count,
            scenario_id=scenario_id,
            snapshot_payload=snapshot_payload,
            created_at=utc_now(),
        )
        self.session.add(snapshot)

        outbox_event = OutboxEvent(
            event_id=generate_uuid(),
            run_id=active_run_id,
            event_type="ALLOCATION_REQUESTED",
            payload={"run_id": active_run_id, "scenario_id": scenario_id, "input_sha256": input_sha256},
            status="PENDING",
            created_at=utc_now(),
        )
        self.session.add(outbox_event)

        self.session.flush()
        return run

    def get_run(self, run_id: str) -> Optional[AllocationRun]:
        """Retrieves an AllocationRun by its unique run_id."""
        stmt = select(AllocationRun).where(AllocationRun.run_id == run_id)
        return self.session.execute(stmt).scalar_one_or_none()

    def claim_run(
        self,
        run_id: str,
        worker_id: str,
        fencing_token: int,
        lease_seconds: int = 30,
        now: Optional[datetime] = None,
    ) -> bool:
        """
        Atomically attempts to claim an allocation run for execution.
        Succeeds only if run is PENDING/QUEUED or if an existing lease has expired.
        Uses database clock_timestamp() on PostgreSQL to avoid worker clock skew.
        Returns True if claimed, False otherwise.
        """
        bind = self.session.get_bind()
        is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

        if is_pg and now is None:
            clock_now = func.clock_timestamp()
            lease_expiry: Any = func.clock_timestamp() + text(f"INTERVAL '{int(lease_seconds)} SECONDS'")
            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    (AllocationRun.status.in_(["PENDING", "QUEUED"])) |
                    (AllocationRun.leased_until < clock_now)
                )
                .values(
                    status="RUNNING",
                    worker_id=worker_id,
                    fencing_token=fencing_token,
                    leased_until=lease_expiry,
                    heartbeat_at=clock_now,
                )
            )
        else:
            current_time = now or utc_now()
            if current_time.tzinfo is None:
                current_time = current_time.replace(tzinfo=timezone.utc)
            lease_expiry = current_time + timedelta(seconds=lease_seconds)

            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    (AllocationRun.status.in_(["PENDING", "QUEUED"])) |
                    (AllocationRun.leased_until < current_time)
                )
                .values(
                    status="RUNNING",
                    worker_id=worker_id,
                    fencing_token=fencing_token,
                    leased_until=lease_expiry,
                    heartbeat_at=current_time,
                )
            )
        result = cast(CursorResult[Any], self.session.execute(stmt))
        if result.rowcount == 1:
            self.session.expire_all()
            return True
        return False

    def renew_lease(
        self,
        run_id: str,
        worker_id: str,
        fencing_token: int,
        lease_seconds: int = 30,
        now: Optional[datetime] = None,
    ) -> bool:
        """
        Renews an active worker's lease if the worker still holds the valid fencing token.
        Uses database clock_timestamp() on PostgreSQL to eliminate client clock drift.
        Returns True if renewed, False otherwise.
        """
        bind = self.session.get_bind()
        is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

        if is_pg and now is None:
            clock_now = func.clock_timestamp()
            lease_expiry: Any = func.clock_timestamp() + text(f"INTERVAL '{int(lease_seconds)} SECONDS'")
            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    AllocationRun.worker_id == worker_id,
                    AllocationRun.fencing_token == fencing_token,
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until > clock_now,
                )
                .values(
                    leased_until=lease_expiry,
                    heartbeat_at=clock_now,
                )
            )
        else:
            current_time = now or utc_now()
            if current_time.tzinfo is None:
                current_time = current_time.replace(tzinfo=timezone.utc)
            lease_expiry = current_time + timedelta(seconds=lease_seconds)

            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    AllocationRun.worker_id == worker_id,
                    AllocationRun.fencing_token == fencing_token,
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until > current_time,
                )
                .values(
                    leased_until=lease_expiry,
                    heartbeat_at=current_time,
                )
            )
        result = cast(CursorResult[Any], self.session.execute(stmt))
        if result.rowcount == 1:
            self.session.expire_all()
            return True
        return False

    def commit_allocation_results(
        self,
        run_id: str,
        fencing_token: int,
        results_data: Sequence[Dict[str, Any]],
        scores_data: Sequence[Dict[str, Any]],
        validation_data: Dict[str, Any],
        explanations_data: Sequence[Dict[str, Any]],
        timing_metrics: Dict[str, Any],
        summary_statistics: Dict[str, Any],
        now: Optional[datetime] = None,
    ) -> None:
        """
        The authoritative atomic commit method.
        Executes inside a single transaction:
        1. Executes conditional update asserting: run_id, fencing_token, and lease freshness.
        2. Mandates cursor.rowcount == 1. If 0, rolls back and raises StaleWorkerFencingError.
        3. Bulk inserts allocation results, scores, validation reports, explanations, and outbox event.
        Uses PostgreSQL clock_timestamp() when running on PostgreSQL and now is None.
        """
        bind = self.session.get_bind()
        is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

        current_time = now or utc_now()
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)

        # Step 1: Assert Fencing Token and Lease Validity
        if is_pg and now is None:
            clock_now = func.clock_timestamp()
            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    AllocationRun.fencing_token == fencing_token,
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until > clock_now,
                )
                .values(
                    status="COMPLETED",
                    completed_at=clock_now,
                    timing_metrics=timing_metrics,
                    summary_statistics=summary_statistics,
                )
            )
        else:
            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    AllocationRun.fencing_token == fencing_token,
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until > current_time,
                )
                .values(
                    status="COMPLETED",
                    completed_at=current_time,
                    timing_metrics=timing_metrics,
                    summary_statistics=summary_statistics,
                )
            )
        result = cast(CursorResult[Any], self.session.execute(stmt))

        # Step 2: Immediate Zero-Row Rollback Guard
        if result.rowcount != 1:
            self.session.rollback()
            raise StaleWorkerFencingError(
                f"Commit rejected: Run '{run_id}' fencing token '{fencing_token}' is invalid "
                f"or lease has expired at {current_time.isoformat()}."
            )

        # Step 3: Insert Derived Entities inside the same transaction
        result_rows: List[AllocationResult] = []
        for r in results_data:
            res_row = AllocationResult(
                run_id=run_id,
                candidate_id=r["candidate_id"],
                internship_id=r["internship_id"],
                allocated_category=r["allocated_category"],
                is_reassigned=r.get("is_reassigned", False),
                created_at=current_time,
            )
            self.session.add(res_row)
            result_rows.append(res_row)

        if result_rows:
            self.session.flush()
            ttl_hours = int(os.getenv("PMIS_DEFAULT_OFFER_TTL_HOURS", "168"))
            expires_at = current_time + timedelta(hours=ttl_hours) if ttl_hours > 0 else None
            for res_row in result_rows:
                offer_id = generate_uuid()
                self.session.add(
                    AllocationOffer(
                        offer_id=offer_id,
                        run_id=run_id,
                        result_id=res_row.result_id,
                        candidate_id=res_row.candidate_id,
                        internship_id=res_row.internship_id,
                        allocated_category=res_row.allocated_category,
                        status="OFFERED",
                        expires_at=expires_at,
                        wave_number=1,
                        version=1,
                        created_at=current_time,
                        updated_at=current_time,
                    )
                )
                self.session.add(
                    OfferAuditEvent(
                        offer_id=offer_id,
                        run_id=run_id,
                        candidate_id=res_row.candidate_id,
                        internship_id=res_row.internship_id,
                        event_type="OFFER_ISSUED",
                        previous_status=None,
                        new_status="OFFERED",
                        actor_role="SYSTEM_WORKER",
                        actor_user_id="allocation-worker",
                        reason="Offer issued upon atomic allocation commit.",
                        metadata_json={
                            "allocated_category": res_row.allocated_category,
                            "expires_at": expires_at.isoformat() if expires_at else None,
                            "wave_number": 1,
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
                            "offer_id": offer_id,
                            "run_id": run_id,
                            "candidate_id": res_row.candidate_id,
                            "internship_id": res_row.internship_id,
                            "status": "OFFERED",
                            "wave_number": 1,
                            "is_replacement": False,
                            "expires_at": expires_at.isoformat() if expires_at else None,
                        },
                        status="PENDING",
                        created_at=current_time,
                    )
                )

        for s in scores_data:
            self.session.add(
                CompatibilityScoreRecord(
                    run_id=run_id,
                    candidate_id=s["candidate_id"],
                    internship_id=s["internship_id"],
                    compatibility_score=s["compatibility_score"],
                    raw_score=s["raw_score"],
                    is_eligible=s["is_eligible"],
                    eligibility_reasons=s.get("eligibility_reasons"),
                    created_at=current_time,
                )
            )

        self.session.add(
            ValidationReportRecord(
                run_id=run_id,
                is_valid=validation_data["is_valid"],
                is_quota_compliant=validation_data["is_quota_compliant"],
                is_stable=validation_data["is_stable"],
                has_blocking_pairs=validation_data["has_blocking_pairs"],
                blocking_pair_count=validation_data.get("blocking_pair_count", 0),
                quota_violations_count=validation_data.get("quota_violations_count", 0),
                validation_details=validation_data.get("validation_details"),
                verified_at=current_time,
            )
        )

        for e in explanations_data:
            self.session.add(
                CandidateExplanationRecord(
                    run_id=run_id,
                    candidate_id=e["candidate_id"],
                    allocated_internship_id=e.get("allocated_internship_id"),
                    preference_rank=e.get("preference_rank"),
                    narrative=e["narrative"],
                    rejection_reasons=e.get("rejection_reasons"),
                    created_at=current_time,
                )
            )

        # Outbox completion notification
        self.session.add(
            OutboxEvent(
                event_id=generate_uuid(),
                run_id=run_id,
                event_type="ALLOCATION_COMPLETED",
                payload={"run_id": run_id, "summary_statistics": summary_statistics},
                status="PENDING",
                created_at=current_time,
            )
        )

        self.session.flush()
        self.session.expire_all()

    def sync_fencing_sequence(self, min_token: int = 1000) -> Optional[int]:
        """
        Synchronizes allocation_fencing_seq with the maximum persisted fencing token in allocation_runs.
        Safe for PostgreSQL; guarantees sequence will not issue tokens <= max(fencing_token).
        Never moves an already-advanced sequence backward.
        Returns the synchronized target token, or None if dialect is not PostgreSQL.
        """
        bind = self.session.get_bind()
        is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")
        if not is_pg:
            return None

        # Ensure sequence exists (idempotent)
        self.session.execute(text(f"CREATE SEQUENCE IF NOT EXISTS allocation_fencing_seq START WITH {int(min_token)}"))

        min_baseline = max(int(min_token) - 1, 0)
        sync_sql = text(f"""
        WITH seq_info AS (
            SELECT
                last_value,
                is_called,
                CASE WHEN is_called THEN last_value ELSE last_value - 1 END AS curr_val
            FROM allocation_fencing_seq
        ),
        run_info AS (
            SELECT COALESCE(MAX(fencing_token), 0) AS max_persisted
            FROM allocation_runs
        ),
        calc AS (
            SELECT
                GREATEST(r.max_persisted, s.curr_val, {min_baseline}) AS target_val,
                s.curr_val
            FROM seq_info s CROSS JOIN run_info r
        )
        SELECT
            CASE
                WHEN target_val > curr_val THEN setval('allocation_fencing_seq', target_val, true)
                ELSE curr_val
            END AS synced_val
        FROM calc;
        """)
        synced_val = self.session.execute(sync_sql).scalar()
        return int(synced_val) if synced_val is not None else None


class OutboxRepository:
    """
    Repository managing transactional outbox event lifecycle, polling, and dispatch.
    """

    def __init__(self, session: Session):
        self.session = session

    def claim_pending_events(
        self,
        batch_size: int = 10,
        lease_seconds: int = 30,
        now: Optional[datetime] = None,
    ) -> List[OutboxEvent]:
        """
        Polls and claims pending or expired outbox events.
        Sets status to CLAIMED with an updated lease_until.
        Uses PostgreSQL FOR UPDATE SKIP LOCKED and clock_timestamp() when running on PostgreSQL.
        """
        bind = self.session.get_bind()
        is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

        if is_pg and now is None:
            clock_now = func.clock_timestamp()
            lease_expiry: Any = func.clock_timestamp() + text(f"INTERVAL '{int(lease_seconds)} SECONDS'")
            stmt = (
                select(OutboxEvent)
                .where(
                    (OutboxEvent.status == "PENDING") |
                    ((OutboxEvent.status == "CLAIMED") & (OutboxEvent.leased_until < clock_now))
                )
                .order_by(OutboxEvent.created_at.asc())
                .limit(batch_size)
                .with_for_update(skip_locked=True)
            )
        else:
            current_time = now or utc_now()
            if current_time.tzinfo is None:
                current_time = current_time.replace(tzinfo=timezone.utc)
            lease_expiry = current_time + timedelta(seconds=lease_seconds)

            stmt = (
                select(OutboxEvent)
                .where(
                    (OutboxEvent.status == "PENDING") |
                    ((OutboxEvent.status == "CLAIMED") & (OutboxEvent.leased_until < current_time))
                )
                .order_by(OutboxEvent.created_at.asc())
                .limit(batch_size)
            )

        events = list(self.session.execute(stmt).scalars().all())

        for ev in events:
            ev.status = "CLAIMED"
            ev.leased_until = lease_expiry
            ev.retry_count += 1

        self.session.flush()
        return events

    def mark_dispatched(self, event_id: str, now: Optional[datetime] = None) -> bool:
        """Marks an outbox event as successfully dispatched."""
        current_time = now or utc_now()
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        stmt = (
            update(OutboxEvent)
            .where(OutboxEvent.event_id == event_id)
            .values(status="DISPATCHED", dispatched_at=current_time)
        )
        res = cast(CursorResult[Any], self.session.execute(stmt))
        if res.rowcount == 1:
            self.session.expire_all()
            return True
        return False

    def route_to_dead_letter(
        self,
        event_id: str,
        failure_reason: str,
        now: Optional[datetime] = None,
    ) -> None:
        """Moves an unprocessable outbox event into dead_letter_events and marks FAILED."""
        current_time = now or utc_now()
        if current_time.tzinfo is None:
            current_time = current_time.replace(tzinfo=timezone.utc)
        stmt = select(OutboxEvent).where(OutboxEvent.event_id == event_id)
        ev = self.session.execute(stmt).scalar_one_or_none()
        if not ev:
            return

        ev.status = "FAILED"
        dlq = DeadLetterEvent(
            event_id=ev.event_id,
            run_id=ev.run_id,
            failure_reason=failure_reason,
            retry_attempts=ev.retry_count,
            payload=ev.payload,
            failed_at=current_time,
        )
        self.session.add(dlq)
        self.session.flush()
        self.session.expire_all()
