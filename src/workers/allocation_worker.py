"""
PMIS M6 Background Allocation Worker
====================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Worker daemon executing end-to-end allocation pipelines from immutable snapshots,
enforcing Option A scoring, in-memory isolation, and atomic fencing verification.
"""

from __future__ import annotations
import dataclasses
import uuid
from typing import Any, Dict, List, Optional, Tuple
from datetime import datetime, timezone

from sqlalchemy import select, update, func, text
from sqlalchemy.orm import sessionmaker, Session

from src.logging_config import get_logger
from src.database.models import (
    AllocationRun,
    DeadLetterEvent,
    OutboxEvent,
    utc_now,
    generate_uuid,
)
from src.database.repository import (
    AllocationRepository,
    StaleWorkerFencingError,
    RunNotFoundError,
)
from src.models.inference_service import CompatibilityScoringService
from src.allocation.service import AllocationService, IntegratedAllocationResult
from src.workers.exceptions import (
    SnapshotIntegrityError,
    StaleWorkerError,
    PayloadDeserializationError,
)
from src.workers.snapshot_validator import (
    verify_snapshot_integrity,
    deserialize_snapshot,
)
from src.workers.lease_manager import LeaseWatchdog

_log = get_logger("pmis.workers.allocation_worker")


def generate_worker_id() -> str:
    """Generates unique worker instance identifier."""
    return f"worker-{uuid.uuid4().hex[:12]}"


class AllocationWorker:
    """
    Worker daemon instance responsible for claiming runs, validating snapshots,
    invoking the core allocation engine in memory, and executing atomic commits.
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        scoring_service: Optional[CompatibilityScoringService] = None,
        allocation_service: Optional[AllocationService] = None,
        worker_id: Optional[str] = None,
    ):
        self.session_factory = session_factory
        self.worker_id = worker_id or generate_worker_id()
        self.scoring_service = scoring_service or CompatibilityScoringService(verify_hashes=True)
        self.allocation_service = allocation_service or AllocationService(self.scoring_service)

    def _get_next_fencing_token(self, session: Session) -> int:
        """
        Generates a strictly monotonic fencing token.
        Uses PostgreSQL sequence if available; falls back to max(fencing_token) + 1 for SQLite.
        """
        bind = session.get_bind()
        if bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql":
            # Native PostgreSQL monotonic sequence
            token = session.execute(text("SELECT nextval('allocation_fencing_seq')")).scalar()
            return int(token)

        # Portable / SQLite fallback: monotonic max + 1
        max_token = session.execute(select(func.max(AllocationRun.fencing_token))).scalar()
        return (max_token or 100) + 1

    def claim_next_run(self, lease_seconds: int = 30) -> Optional[Tuple[str, int]]:
        """
        Finds the next pending, queued, or expired run and claims it.
        Uses PostgreSQL FOR UPDATE SKIP LOCKED to prevent worker collisions under concurrent load.
        Returns (run_id, fencing_token) if claimed, or None if no runs are available.
        """
        with self.session_factory() as session:
            repo = AllocationRepository(session)
            bind = session.get_bind()
            is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

            stmt = select(AllocationRun.run_id)
            if is_pg:
                clock_now = func.clock_timestamp()
                stmt = (
                    stmt.where(
                        (AllocationRun.status.in_(["PENDING", "QUEUED"])) |
                        ((AllocationRun.status == "RUNNING") & (AllocationRun.leased_until < clock_now))
                    )
                    .order_by(AllocationRun.created_at.asc())
                    .limit(1)
                    .with_for_update(skip_locked=True)
                )
            else:
                now = datetime.now(timezone.utc)
                stmt = (
                    stmt.where(
                        (AllocationRun.status.in_(["PENDING", "QUEUED"])) |
                        ((AllocationRun.status == "RUNNING") & (AllocationRun.leased_until < now))
                    )
                    .order_by(AllocationRun.created_at.asc())
                    .limit(1)
                )

            candidate_run_id = session.execute(stmt).scalar_one_or_none()
            if not candidate_run_id:
                return None

            token = self._get_next_fencing_token(session)
            claimed = repo.claim_run(
                run_id=candidate_run_id,
                worker_id=self.worker_id,
                fencing_token=token,
                lease_seconds=lease_seconds,
            )
            if claimed:
                session.commit()
                _log.info(
                    "Worker claimed allocation run",
                    run_id=candidate_run_id,
                    worker_id=self.worker_id,
                    fencing_token=token,
                    lease_seconds=lease_seconds,
                    dialect="postgresql" if is_pg else "sqlite",
                )
                return candidate_run_id, token
            else:
                session.rollback()
                _log.debug(
                    "Worker claim lost (race condition)",
                    run_id=candidate_run_id,
                    worker_id=self.worker_id,
                )
                return None

    def execute_run(
        self,
        run_id: str,
        fencing_token: int,
        now: Optional[datetime] = None,
        enable_watchdog: bool = True,
        heartbeat_interval_seconds: float = 10.0,
        lease_duration_seconds: int = 30,
    ) -> Dict[str, Any]:
        """
        Executes an allocation run in-memory from its immutable snapshot:
        1. Loads and cryptographically verifies the snapshot SHA-256.
        2. Deserializes candidates, internships, stated choices, and scenario.
        3. Executes the allocation pipeline within an isolated run_scope().
        4. Keeps lease active throughout via LeaseWatchdog.
        5. Atomically commits all results, scores, validations, and explanations.
        6. If deterministic failure occurs (tampered/invalid snapshot), fails run immediately.
        7. If fencing assertion fails, rolls back and raises StaleWorkerError.
        """
        current_time = now or datetime.now(timezone.utc)
        _log.info(
            "Worker starting run execution",
            run_id=run_id,
            worker_id=self.worker_id,
            fencing_token=fencing_token,
        )

        # Step 1 & 2: Load, Verify Digest, and Deserialize Snapshot
        try:
            with self.session_factory() as session:
                repo = AllocationRepository(session)
                run = repo.get_run(run_id)
                if not run:
                    raise RunNotFoundError(f"Allocation run '{run_id}' not found.")

                snapshot = run.snapshot
                if not snapshot:
                    raise SnapshotIntegrityError(f"No immutable snapshot attached to run '{run_id}'.")

                # Enforce Snapshot Immutability & SHA-256 Digest Verification
                verify_snapshot_integrity(snapshot)

                # Deserialise Domain Objects
                candidates, internships, preferences, scenario = deserialize_snapshot(snapshot)
        except (SnapshotIntegrityError, PayloadDeserializationError) as e:
            # Deterministic fatal error: do not wait for sweeper timeouts.
            # Mark FAILED and record dead letter event immediately (fenced by token).
            self._handle_deterministic_failure(run_id, fencing_token, str(e))
            raise

        # Start LeaseWatchdog to renew lease during computation and commit
        watchdog: Optional[LeaseWatchdog] = None
        if enable_watchdog:
            watchdog = LeaseWatchdog(
                session_factory=self.session_factory,
                run_id=run_id,
                worker_id=self.worker_id,
                fencing_token=fencing_token,
                heartbeat_interval_seconds=heartbeat_interval_seconds,
                lease_duration_seconds=lease_duration_seconds,
            )
            watchdog.start()

        try:
            # Step 3: Execute In-Memory Allocation Pipeline (Isolated ContextVar Cache)
            with self.scoring_service.run_scope():
                pipeline_result: IntegratedAllocationResult = self.allocation_service.run_allocation_pipeline(
                    candidates=candidates,
                    internships=internships,
                    raw_preferences=preferences,
                    scenario=scenario,
                    generate_explanations=True,
                    validate_matching=True,
                )

            # Step 4: Format Results for Multi-Table Atomic Commit
            results_data = [
                {
                    "candidate_id": record.candidate_id,
                    "internship_id": record.internship_id,
                    "allocated_category": getattr(
                        record, "quota_compartment", getattr(record, "allocated_category", "GEN")
                    ),
                    "is_reassigned": getattr(record, "is_reassigned", False),
                }
                for record in pipeline_result.match_result.allocation_records
            ]

            scores_data = [
                {
                    "candidate_id": pair[0],
                    "internship_id": pair[1],
                    "compatibility_score": scored.compatibility_score,
                    "raw_score": scored.raw_score,
                    "is_eligible": scored.is_eligible,
                    "eligibility_reasons": list(scored.eligibility_reasons) if scored.eligibility_reasons else [],
                }
                for pair, scored in pipeline_result.scored_choices.items()
            ]

            val = pipeline_result.validation_report
            is_quota_ok = (
                getattr(val, "is_quota_compliant", getattr(val, "capacity_satisfied", True))
                if val
                else True
            )
            has_bp = (
                getattr(val, "has_blocking_pairs", len(val.blocking_pairs) > 0)
                if val and hasattr(val, "blocking_pairs")
                else False
            )
            quota_violations_cnt = (
                len(getattr(val, "quota_violations", getattr(val, "violations", [])))
                if val
                else 0
            )
            details_payload: Dict[str, Any] = {}
            if val and hasattr(val, "violations"):
                details_payload["violations"] = val.violations
            horiz_report = getattr(val, "horizontal_quota_report", None) if val else None
            if horiz_report is not None:
                details_payload["horizontal_quota_report"] = horiz_report
            validation_data = {
                "is_valid": val.is_valid if val else True,
                "is_quota_compliant": is_quota_ok,
                "is_stable": val.is_stable if val else True,
                "has_blocking_pairs": has_bp,
                "blocking_pair_count": len(val.blocking_pairs) if val and val.blocking_pairs else 0,
                "quota_violations_count": quota_violations_cnt,
                "validation_details": details_payload if details_payload else None,
            }

            explanations_data = []
            if pipeline_result.candidate_explanations:
                for c_id, exp in pipeline_result.candidate_explanations.items():
                    assigned_id = (
                        getattr(exp, "allocated_internship_id", None)
                        or getattr(exp, "assigned_internship_id", None)
                    )
                    pref_rank = getattr(exp, "preference_rank", None) or getattr(exp, "assigned_preference_rank", None)
                    rejections = getattr(exp, "rejection_reasons", None) or getattr(exp, "rejection_details", {})
                    explanations_data.append({
                        "candidate_id": c_id,
                        "allocated_internship_id": assigned_id,
                        "preference_rank": pref_rank,
                        "narrative": getattr(exp, "narrative", str(exp)),
                        "rejection_reasons": rejections,
                    })

            timing_metrics = (
                dataclasses.asdict(pipeline_result.timing_metrics)
                if dataclasses.is_dataclass(pipeline_result.timing_metrics)
                else {}
            )

            total_openings = sum(int(i.total_openings) for i in internships.values())
            matched_count = len(pipeline_result.match_result.allocation_records)
            unmatched_count = len(pipeline_result.match_result.unmatched_candidates)
            vacant_count = max(total_openings - matched_count, 0)

            from src.allocation.quota_policy import QuotaChoiceFunction

            effective_quotas: Dict[str, Dict[str, int]] = {}
            eff_map = pipeline_result.effective_internships or internships
            for int_id, lst in eff_map.items():
                if scenario.enforce_social_reservations:
                    qb = QuotaChoiceFunction.extract_quotas(lst)
                    effective_quotas[int_id] = {
                        "GEN": int(qb.open_merit),
                        **{k: int(v) for k, v in qb.category_quotas.items() if int(v) > 0},
                    }
                else:
                    effective_quotas[int_id] = {"GEN": int(lst.total_openings)}

            summary_statistics = {
                "total_candidates": len(candidates),
                "total_internships": len(internships),
                "total_openings": total_openings,
                "total_allocated": matched_count,
                "matched_candidates": matched_count,
                "total_unmatched": unmatched_count,
                "unmatched_candidates": unmatched_count,
                "vacant_seats": vacant_count,
                "effective_quotas": effective_quotas,
            }

            # Check if watchdog encountered an error (e.g. lease lost / fencing token superseded)
            if watchdog is not None and watchdog.last_error is not None:
                raise StaleWorkerError(
                    f"Worker '{self.worker_id}' lease renewal failed during execution on run '{run_id}': "
                    f"{watchdog.last_error}"
                ) from watchdog.last_error

            # Step 5: Atomic Commit with Fencing Verification
            with self.session_factory() as session:
                repo = AllocationRepository(session)
                try:
                    repo.commit_allocation_results(
                        run_id=run_id,
                        fencing_token=fencing_token,
                        results_data=results_data,
                        scores_data=scores_data,
                        validation_data=validation_data,
                        explanations_data=explanations_data,
                        timing_metrics=timing_metrics,
                        summary_statistics=summary_statistics,
                        now=current_time,
                    )
                    session.commit()
                except StaleWorkerFencingError as e:
                    # Fencing token superseded or lease expired! Stale writes rejected.
                    raise StaleWorkerError(
                        f"Worker '{self.worker_id}' stale on run '{run_id}' with token '{fencing_token}': {e}"
                    ) from e

            return {
                "run_id": run_id,
                "status": "COMPLETED",
                "allocated_count": len(results_data),
                "summary_statistics": summary_statistics,
                "timing_metrics": timing_metrics,
            }
        finally:
            if watchdog is not None:
                watchdog.stop()

    def _handle_deterministic_failure(
        self,
        run_id: str,
        fencing_token: int,
        error_reason: str,
    ) -> None:
        """
        Fenced transition of an unprocessable run to FAILED and dead-letter queue.
        Guarantees that a stale worker cannot mark a run failed if another worker took ownership.
        """
        _log.error(
            "Worker handling deterministic failure",
            run_id=run_id,
            worker_id=self.worker_id,
            fencing_token=fencing_token,
            failure_category="DETERMINISTIC_FAILURE",
            error_reason=error_reason[:200],  # Truncate to avoid large log entries
        )
        with self.session_factory() as session:
            now = utc_now()
            stmt = (
                update(AllocationRun)
                .where(
                    AllocationRun.run_id == run_id,
                    AllocationRun.fencing_token == fencing_token,
                    AllocationRun.status == "RUNNING",
                )
                .values(
                    status="FAILED",
                    error_message=f"Deterministic failure: {error_reason}",
                    completed_at=now,
                )
            )
            res = session.execute(stmt)
            if res.rowcount == 1:
                session.add(
                    DeadLetterEvent(
                        event_id=None,
                        run_id=run_id,
                        failure_reason=error_reason,
                        retry_attempts=0,
                        payload={"run_id": run_id, "error": error_reason},
                        failed_at=now,
                    )
                )
                session.add(
                    OutboxEvent(
                        event_id=generate_uuid(),
                        run_id=run_id,
                        event_type="ALLOCATION_FAILED",
                        payload={"run_id": run_id, "error": error_reason},
                        status="PENDING",
                        created_at=now,
                    )
                )
                session.commit()
            else:
                session.rollback()
                _log.warning(
                    "Stale worker could not mark run FAILED — fencing rejected",
                    run_id=run_id,
                    worker_id=self.worker_id,
                    fencing_token=fencing_token,
                    failure_category="STALE_FENCING_REJECTION",
                )

    def process_case_c_vacancies(
        self,
        run_id: Optional[str] = None,
        *,
        now: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """
        Processes PENDING Case C vacancies for completed runs with Case C enabled.
        Leaves runs with replacement_mode='DISABLED' untouched.
        """
        from src.database.models import OfferVacancy
        from src.database.replacement_repository import CaseCReplacementRepository

        summaries: List[Dict[str, Any]] = []
        with self.session_factory() as session:
            if run_id is not None:
                target_run_ids = [run_id]
            else:
                target_run_ids = list(
                    session.execute(
                        select(OfferVacancy.run_id)
                        .where(OfferVacancy.status == "PENDING")
                        .distinct()
                    )
                    .scalars()
                    .all()
                )

            rep_repo = CaseCReplacementRepository(session)
            for rid in target_run_ids:
                try:
                    res = rep_repo.process_pending_vacancies(
                        rid,
                        actor_role="SYSTEM_WORKER",
                        actor_user_id=self.worker_id,
                        raise_if_disabled=False,
                        now=now,
                    )
                except ImportError as exc:
                    session.rollback()
                    import_details: Dict[str, Any] = {
                        "run_id": rid,
                        "worker_id": self.worker_id,
                        "failure_category": "WORKER_IMPORT_ERROR",
                        "error_type": type(exc).__name__,
                        "error_message": str(exc),
                    }
                    if exc.name:
                        import_details["missing_module_or_symbol"] = exc.name
                    if exc.path:
                        import_details["module_path"] = exc.path
                    _log.exception("Fatal ImportError in Case C vacancy processing", **import_details)
                    raise
                except Exception as exc:
                    session.rollback()
                    _log.exception(
                        "Case C vacancy batch processing failed for run",
                        run_id=rid,
                        worker_id=self.worker_id,
                        failure_category="CASE_C_REPLACEMENT_ERROR",
                        error_type=type(exc).__name__,
                        error_message=str(exc),
                    )
                    if run_id is not None:
                        raise
                    continue
                if res.processed_vacancies > 0:
                    summaries.append(
                        {
                            "run_id": res.run_id,
                            "processed_vacancies": res.processed_vacancies,
                            "filled_count": res.filled_count,
                            "exhausted_count": res.exhausted_count,
                            "issued_offer_ids": res.issued_offer_ids,
                        }
                    )
        return summaries


class RecoverySweeper:
    """
    Periodic sweeper that finds RUNNING allocation runs whose leases have expired
    and transitions them back to QUEUED so they can be reclaimed by another worker.

    This handles the scenario where a worker crashes, loses connectivity, or
    is killed without cleanly releasing its lease.

    Usage:
        sweeper = RecoverySweeper(session_factory=session_factory)
        swept_count = sweeper.sweep_expired_leases()
    """

    def __init__(self, session_factory: sessionmaker) -> None:
        self.session_factory = session_factory

    def sweep_expired_leases(self, now: Optional[datetime] = None) -> int:
        """
        Sweeps expired RUNNING leases and transitions them to QUEUED.

        Args:
            now: Override current time (for testing). Defaults to UTC now.

        Returns:
            Number of runs re-queued by this sweep.
        """
        current_time = now or datetime.now(timezone.utc)

        with self.session_factory() as session:
            bind = session.get_bind()
            is_pg = (bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql")

            if is_pg:
                # Use clock_timestamp() for wall-clock precision on PostgreSQL
                stmt = (
                    update(AllocationRun)
                    .where(
                        AllocationRun.status == "RUNNING",
                        AllocationRun.leased_until < func.clock_timestamp(),
                    )
                    .values(
                        status="QUEUED",
                        worker_id=None,
                        leased_until=None,
                    )
                    .execution_options(synchronize_session=False)
                )
            else:
                stmt = (
                    update(AllocationRun)
                    .where(
                        AllocationRun.status == "RUNNING",
                        AllocationRun.leased_until < current_time,
                    )
                    .values(
                        status="QUEUED",
                        worker_id=None,
                        leased_until=None,
                    )
                    .execution_options(synchronize_session=False)
                )

            result = session.execute(stmt)
            swept = result.rowcount
            session.commit()

        if swept > 0:
            _log.warning(
                "RecoverySweeper re-queued expired-lease runs",
                swept_count=swept,
                sweep_time=current_time.isoformat(),
                failure_category="LEASE_EXPIRY_RECOVERY",
            )

        return swept
