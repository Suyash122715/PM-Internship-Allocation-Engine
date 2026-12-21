"""
PMIS Background Allocation Worker Entrypoint
============================================
Runs the AllocationWorker + RecoverySweeper loop as an independent process.

Usage:
    python -m src.workers.main
"""

from __future__ import annotations

import os
import signal
import sys
import time

from src.logging_config import configure_logging, get_logger
from src.database.config import DatabaseConfig, get_session_factory
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import RecoverySweeper
from src.workers.exceptions import StaleWorkerError

_log = get_logger("pmis.workers.main")


def main() -> int:
    configure_logging()
    poll_interval = float(os.getenv("PMIS_WORKER_POLL_SECONDS", "2.0"))
    lease_seconds = int(os.getenv("PMIS_WORKER_LEASE_SECONDS", "60"))

    max_retries = int(os.getenv("PMIS_WORKER_MAX_RETRIES", "3"))

    cfg = DatabaseConfig()
    engine = cfg.create_engine()
    session_factory = get_session_factory(engine)

    worker = AllocationWorker(session_factory=session_factory)
    sweeper = RecoverySweeper(session_factory=session_factory, max_retries=max_retries)

    running = True

    def _stop(_signum, _frame):
        nonlocal running
        _log.info("Shutdown signal received; stopping worker loop", worker_id=worker.worker_id)
        running = False

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    _log.info(
        "PMIS Allocation Worker started",
        worker_id=worker.worker_id,
        poll_interval=poll_interval,
        lease_seconds=lease_seconds,
    )

    try:
        while running:
            try:
                sweeper.sweep_expired_runs()
                worker.process_case_c_vacancies()
                claimed = worker.claim_next_run(lease_seconds=lease_seconds)
                if claimed:
                    run_id, token = claimed
                    worker.execute_run(
                        run_id=run_id,
                        fencing_token=token,
                        lease_duration_seconds=lease_seconds,
                    )
                else:
                    time.sleep(poll_interval)
            except StaleWorkerError as exc:
                _log.warning(
                    "Worker fenced out during run execution",
                    worker_id=worker.worker_id,
                    failure_category="STALE_FENCING_REJECTION",
                    detail=str(exc),
                )
            except ImportError as exc:
                import_details: dict[str, object] = {
                    "worker_id": worker.worker_id,
                    "failure_category": "WORKER_IMPORT_ERROR",
                    "error_type": type(exc).__name__,
                    "error_message": str(exc),
                }
                if exc.name:
                    import_details["missing_module_or_symbol"] = exc.name
                if exc.path:
                    import_details["module_path"] = exc.path
                _log.exception("Fatal ImportError in worker loop", **import_details)
                raise
            except Exception as exc:
                _log.exception(
                    "Unhandled error in worker loop",
                    worker_id=worker.worker_id,
                    failure_category="WORKER_LOOP_ERROR",
                    error_type=type(exc).__name__,
                    error_message=str(exc),
                )
                time.sleep(poll_interval)
    finally:
        engine.dispose()

    return 0


if __name__ == "__main__":
    sys.exit(main())
