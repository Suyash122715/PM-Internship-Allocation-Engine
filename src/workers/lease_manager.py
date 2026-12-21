"""
PMIS M6 Lease Watchdog & Recovery Sweeper
========================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements background lease heartbeat renewal, timeout detection,
and automated recovery sweeper for abandoned or crashed allocation runs.
"""

from __future__ import annotations
import threading
from datetime import datetime, timedelta
from typing import Any, List, Optional, cast

from sqlalchemy import func, select, text, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import sessionmaker

from src.logging_config import get_logger
from src.database.models import AllocationRun, OutboxEvent, DeadLetterEvent, generate_uuid, utc_now
from src.database.repository import AllocationRepository
from src.workers.exceptions import LeaseRenewalError

_log = get_logger("pmis.workers.lease_manager")


class LeaseWatchdog:
    """
    Heartbeat watchdog that periodically extends an active worker's lease
    using its unique fencing token while computation executes in memory.
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        run_id: str,
        worker_id: str,
        fencing_token: int,
        heartbeat_interval_seconds: float = 10.0,
        lease_duration_seconds: int = 30,
    ):
        self.session_factory = session_factory
        self.run_id = run_id
        self.worker_id = worker_id
        self.fencing_token = fencing_token
        self.interval = heartbeat_interval_seconds
        self.lease_seconds = lease_duration_seconds

        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.last_error: Optional[Exception] = None

    def renew_once(self, now: Optional[datetime] = None) -> bool:
        """Executes a single atomic lease renewal transaction."""
        current_time = now or utc_now()
        with self.session_factory() as session:
            repo = AllocationRepository(session)
            renewed = repo.renew_lease(
                run_id=self.run_id,
                worker_id=self.worker_id,
                fencing_token=self.fencing_token,
                lease_seconds=self.lease_seconds,
                now=current_time,
            )
            if renewed:
                session.commit()
                return True
            session.rollback()
            return False

    def _heartbeat_loop(self) -> None:
        """Background thread loop renewing the lease until stopped."""
        while not self._stop_event.wait(timeout=self.interval):
            try:
                success = self.renew_once()
                if not success:
                    self.last_error = LeaseRenewalError(
                        f"Watchdog failed to renew lease for run '{self.run_id}' with token '{self.fencing_token}'."
                    )
                    break
            except Exception as e:
                self.last_error = e
                break

    def start(self) -> None:
        """Starts the background lease renewal thread."""
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._heartbeat_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stops the background lease renewal thread."""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)


class RecoverySweeper:
    """
    Background recovery sweeper that identifies expired allocation runs
    and reclaims them for retry or routes them to dead-letter storage.
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        max_retries: int = 3,
        lease_grace_seconds: int = 0,
    ):
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.grace_seconds = lease_grace_seconds

    def sweep_expired_runs(self, now: Optional[datetime] = None) -> List[str]:
        """
        Scans for runs in RUNNING state whose lease has expired.
        Re-queues them if retry_count < max_retries; otherwise marks them FAILED
        and records a DeadLetterEvent.
        Uses FOR UPDATE SKIP LOCKED on PostgreSQL and guarded conditional updates
        so concurrent sweeps remain idempotent and never double-retry a run.
        Returns the list of swept run_ids.
        """
        current_time = now or utc_now()
        swept_ids: List[str] = []

        with self.session_factory() as session:
            bind = session.get_bind()
            is_pg = (
                bind is not None
                and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql"
            )

            if is_pg and now is None:
                if self.grace_seconds > 0:
                    expiry_cutoff: Any = func.clock_timestamp() - text(
                        f"INTERVAL '{int(self.grace_seconds)} SECONDS'"
                    )
                else:
                    expiry_cutoff = func.clock_timestamp()
            else:
                expiry_cutoff = current_time - timedelta(seconds=self.grace_seconds)

            stmt = (
                select(AllocationRun)
                .where(
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until < expiry_cutoff,
                )
                .order_by(AllocationRun.created_at.asc())
            )
            if is_pg:
                stmt = stmt.with_for_update(skip_locked=True)

            expired_runs = list(session.execute(stmt).scalars().all())

            for run in expired_runs:
                expected_retry = run.retry_count
                expected_token = run.fencing_token
                guard = [
                    AllocationRun.run_id == run.run_id,
                    AllocationRun.status == "RUNNING",
                    AllocationRun.retry_count == expected_retry,
                    AllocationRun.fencing_token == expected_token,
                ]

                if expected_retry < self.max_retries:
                    next_retry = expected_retry + 1
                    retry_msg = (
                        f"Reclaimed by sweeper at {current_time.isoformat()} (retry {next_retry})"
                    )
                    upd = (
                        update(AllocationRun)
                        .where(*guard)
                        .values(
                            status="QUEUED",
                            retry_count=next_retry,
                            worker_id=None,
                            leased_until=None,
                            error_message=retry_msg,
                        )
                        .execution_options(synchronize_session=False)
                    )
                    res = cast(CursorResult[Any], session.execute(upd))
                    if res.rowcount != 1:
                        continue

                    swept_ids.append(run.run_id)
                    session.add(
                        OutboxEvent(
                            event_id=generate_uuid(),
                            run_id=run.run_id,
                            event_type="ALLOCATION_RETRY_REQUESTED",
                            payload={"run_id": run.run_id, "retry_count": next_retry},
                            status="PENDING",
                            created_at=current_time,
                        )
                    )
                    _log.warning(
                        "RecoverySweeper re-queued expired-lease run",
                        run_id=run.run_id,
                        retry_count=next_retry,
                        max_retries=self.max_retries,
                        failure_category="LEASE_EXPIRY_RECOVERY",
                    )
                else:
                    dlq_msg = (
                        f"Execution aborted: run lease expired {expected_retry} consecutive times without heartbeat."
                    )
                    upd = (
                        update(AllocationRun)
                        .where(*guard)
                        .values(
                            status="FAILED",
                            worker_id=None,
                            leased_until=None,
                            error_message=dlq_msg,
                        )
                        .execution_options(synchronize_session=False)
                    )
                    res = cast(CursorResult[Any], session.execute(upd))
                    if res.rowcount != 1:
                        continue

                    swept_ids.append(run.run_id)
                    session.add(
                        DeadLetterEvent(
                            event_id=None,
                            run_id=run.run_id,
                            failure_reason=dlq_msg,
                            retry_attempts=expected_retry,
                            payload={"run_id": run.run_id},
                            failed_at=current_time,
                        )
                    )
                    session.add(
                        OutboxEvent(
                            event_id=generate_uuid(),
                            run_id=run.run_id,
                            event_type="ALLOCATION_FAILED",
                            payload={"run_id": run.run_id, "error": dlq_msg},
                            status="PENDING",
                            created_at=current_time,
                        )
                    )
                    _log.error(
                        "RecoverySweeper moved run to dead-letter queue after exhausting retries",
                        run_id=run.run_id,
                        retry_attempts=expected_retry,
                        max_retries=self.max_retries,
                        failure_category="LEASE_EXPIRY_DLQ",
                    )

            session.commit()
            if swept_ids:
                session.expire_all()

        return swept_ids
