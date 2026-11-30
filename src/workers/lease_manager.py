"""
PMIS M6 Lease Watchdog & Recovery Sweeper
========================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements background lease heartbeat renewal, timeout detection,
and automated recovery sweeper for abandoned or crashed allocation runs.
"""

from __future__ import annotations
import threading
import time
from datetime import datetime, timezone, timedelta
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.orm import sessionmaker

from src.database.models import AllocationRun, OutboxEvent, DeadLetterEvent, generate_uuid, utc_now
from src.database.repository import AllocationRepository
from src.workers.exceptions import LeaseRenewalError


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
        Re-queues them if retry_count < max_retries; otherwise marks them FAILED.
        Returns the list of swept run_ids.
        """
        current_time = now or utc_now()
        swept_ids: List[str] = []

        with self.session_factory() as session:
            # Query expired runs
            stmt = (
                select(AllocationRun)
                .where(
                    AllocationRun.status == "RUNNING",
                    AllocationRun.leased_until < current_time - timedelta(seconds=self.grace_seconds),
                )
                .order_by(AllocationRun.created_at.asc())
            )
            expired_runs = list(session.execute(stmt).scalars().all())

            for run in expired_runs:
                swept_ids.append(run.run_id)
                if run.retry_count < self.max_retries:
                    # Re-queue for another worker
                    run.status = "QUEUED"
                    run.retry_count += 1
                    run.worker_id = None
                    run.leased_until = None
                    run.error_message = f"Reclaimed by sweeper at {current_time.isoformat()} (retry {run.retry_count})"

                    # Insert retry outbox event
                    session.add(
                        OutboxEvent(
                            event_id=generate_uuid(),
                            run_id=run.run_id,
                            event_type="ALLOCATION_RETRY_REQUESTED",
                            payload={"run_id": run.run_id, "retry_count": run.retry_count},
                            status="PENDING",
                            created_at=current_time,
                        )
                    )
                else:
                    # Retries exhausted: mark FAILED and log to DeadLetterEvent
                    run.status = "FAILED"
                    run.error_message = (
                        f"Execution aborted: run lease expired {run.retry_count} consecutive times without heartbeat."
                    )
                    session.add(
                        DeadLetterEvent(
                            event_id=None,
                            run_id=run.run_id,
                            failure_reason=run.error_message,
                            retry_attempts=run.retry_count,
                            payload={"run_id": run.run_id},
                            failed_at=current_time,
                        )
                    )
                    session.add(
                        OutboxEvent(
                            event_id=generate_uuid(),
                            run_id=run.run_id,
                            event_type="ALLOCATION_FAILED",
                            payload={"run_id": run.run_id, "error": run.error_message},
                            status="PENDING",
                            created_at=current_time,
                        )
                    )

            session.commit()

        return swept_ids
