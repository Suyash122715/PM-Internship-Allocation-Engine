"""
Standalone Worker Startup, Import Isolation & Exception Logging Tests
====================================================================
Guards against circular imports between `src.workers` / `src.database` and `src.api`,
verifies `python -m src.workers.main` starts and polls cleanly without loading `src.api`,
and confirms fatal `ImportError` exceptions log full details/tracebacks and are never suppressed.
"""

from __future__ import annotations

import io
import os
import subprocess
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.database.errors import APIError as DbAPIError
from src.database.models import (
    AllocationRun,
    AllocationSnapshot,
    Base,
    DeadLetterEvent,
    OutboxEvent,
)
from src.database.repository import AllocationRepository
from src.logging_config import configure_logging
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker
from src.workers.lease_manager import RecoverySweeper as LeaseManagerRecoverySweeper
from src.workers.snapshot_validator import compute_payload_sha256


class TestStandaloneWorkerImportsAndStartup:
    def test_fresh_process_imports_workers_and_repositories_without_api(self):
        script = (
            "import sys; "
            "import src.workers.main; "
            "import src.workers.allocation_worker; "
            "import src.workers.snapshot_validator; "
            "import src.database.replacement_repository; "
            "import src.database.offer_repository; "
            "assert 'src.api' not in sys.modules, f'Unexpected src.api load: {list(sys.modules)}'; "
            "assert 'fastapi' not in sys.modules, 'Unexpected fastapi load'; "
            "print('OK')"
        )
        res = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            check=True,
        )
        assert "OK" in res.stdout

    def test_database_and_api_errors_share_exact_class(self):
        from src.api.errors import APIError as ApiAPIError

        assert DbAPIError is ApiAPIError

    def test_worker_main_process_starts_and_polls_without_import_error(self):
        tmp = tempfile.NamedTemporaryFile(suffix="_worker_startup.db", delete=False)
        db_path = tmp.name
        tmp.close()
        db_url = f"sqlite:///{db_path.replace(os.sep, '/')}"

        eng = create_engine(db_url, future=True)
        Base.metadata.create_all(eng)
        eng.dispose()

        env = os.environ.copy()
        env["DATABASE_URL"] = db_url
        env["PYTHONUNBUFFERED"] = "1"
        env["PMIS_WORKER_POLL_SECONDS"] = "0.2"
        env["PMIS_WORKER_LEASE_SECONDS"] = "30"
        env["LOG_FORMAT"] = "console"

        proc = subprocess.Popen(
            [sys.executable, "-m", "src.workers.main"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        lines: list[str] = []
        try:
            deadline = time.monotonic() + 15.0
            assert proc.stdout is not None
            while time.monotonic() < deadline:
                line = proc.stdout.readline()
                if line:
                    lines.append(line)
                    if "PMIS Allocation Worker started" in line:
                        time.sleep(0.6)
                        break
                elif proc.poll() is not None:
                    break
            assert proc.poll() is None, (
                f"Worker process exited unexpectedly during polling: {''.join(lines)}"
            )
        finally:
            proc.terminate()
            try:
                rem_out, _ = proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                rem_out, _ = proc.communicate()
            if rem_out:
                lines.append(rem_out)
            if os.path.exists(db_path):
                try:
                    os.remove(db_path)
                except OSError:
                    pass

        combined = "".join(lines)
        assert "PMIS Allocation Worker started" in combined
        assert "ImportError" not in combined
        assert "WORKER_LOOP_ERROR" not in combined

    def test_worker_main_logs_traceback_and_does_not_suppress_import_error(self, monkeypatch):
        from src.workers import main as worker_main

        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        class _FakeDbCfg:
            def create_engine(self):
                return engine

        class _BrokenWorker:
            worker_id = "worker-test-importerr"

            def __init__(self, session_factory):
                self.session_factory = session_factory

            def process_case_c_vacancies(self):
                raise ImportError("cannot import name 'MissingSymbol' from 'dummy.mod'", name="MissingSymbol")

            def claim_next_run(self, lease_seconds=60):
                return None

        monkeypatch.setattr(worker_main, "DatabaseConfig", _FakeDbCfg)
        monkeypatch.setattr(worker_main, "get_session_factory", lambda _eng: sf)
        monkeypatch.setattr(worker_main, "AllocationWorker", _BrokenWorker)

        buf = io.StringIO()
        old_stdout = sys.stdout
        try:
            sys.stdout = buf
            configure_logging(json_output=False)
            with pytest.raises(ImportError, match="MissingSymbol"):
                worker_main.main()
        finally:
            sys.stdout = old_stdout
            configure_logging()
            engine.dispose()

        logged = buf.getvalue()
        assert "Fatal ImportError in worker loop" in logged
        assert "MissingSymbol" in logged
        assert "Traceback (most recent call last):" in logged

    def test_worker_executes_allocation_job_end_to_end(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

        payload = {
            "candidates": [
                {
                    "candidate_id": "WKR-C1",
                    "age": 22,
                    "annual_family_income_inr": 250000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                    "primary_skills": ["Python"],
                    "role_family_preference": "backend",
                    "gpa_or_percentage": None,
                }
            ],
            "internships": [
                {
                    "internship_id": "WKR-I1",
                    "organization_name": "Worker Test Org",
                    "min_education_tier": "Graduate_Technical",
                    "total_openings": 1,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 1},
                    "role_family": "backend",
                }
            ],
            "preferences": [
                {"candidate_id": "WKR-C1", "internship_id": "WKR-I1", "preference_rank": 1}
            ],
            "scenario": {
                "scenario_id": "SCEN-WKR-TEST",
                "dereservation_mode": "rematch",
                "enable_case_b_dereservation": True,
            },
        }
        sha = compute_payload_sha256(payload)

        with sf() as db:
            run = AllocationRun(
                run_id="run-worker-smoke-01",
                status="PENDING",
                fencing_token=100,
            )
            snap = AllocationSnapshot(
                run_id=run.run_id,
                input_sha256=sha,
                candidate_count=1,
                internship_count=1,
                scenario_id="SCEN-WKR-TEST",
                snapshot_payload=payload,
            )
            db.add(run)
            db.add(snap)
            db.add(
                OutboxEvent(
                    run_id=run.run_id,
                    event_type="ALLOCATION_REQUESTED",
                    payload={"run_id": run.run_id},
                    status="PENDING",
                )
            )
            db.commit()

        scoring = CompatibilityScoringService(verify_hashes=True)
        worker = AllocationWorker(
            session_factory=sf,
            worker_id="worker-e2e-test",
            scoring_service=scoring,
            allocation_service=AllocationService(scoring_service=scoring),
        )
        worker.process_case_c_vacancies()
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None and claimed[0] == "run-worker-smoke-01"
        res = worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)
        assert res["status"] == "COMPLETED"
        assert res["allocated_count"] == 1

        with sf() as db:
            row = db.execute(select(AllocationRun).where(AllocationRun.run_id == "run-worker-smoke-01")).scalar_one()
            assert row.status == "COMPLETED"
        engine.dispose()


def _make_memory_sf():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    return engine, sf


class TestWorkerLeaseExpiryRecoveryAndDLQ:
    def test_main_wires_lease_manager_recovery_sweeper(self, monkeypatch):
        from src.workers import main as worker_main

        assert worker_main.RecoverySweeper is LeaseManagerRecoverySweeper

        engine, sf = _make_memory_sf()
        calls: list[str] = []

        class _FakeDbCfg:
            def create_engine(self):
                return engine

        class _SpySweeper:
            def __init__(self, session_factory, max_retries=3):
                self.session_factory = session_factory
                self.max_retries = max_retries

            def sweep_expired_runs(self):
                calls.append(f"sweep:{self.max_retries}")
                return []

        class _StopWorker:
            worker_id = "worker-spy"

            def __init__(self, session_factory):
                self.session_factory = session_factory

            def process_case_c_vacancies(self):
                calls.append("case_c")

            def claim_next_run(self, lease_seconds=60):
                calls.append("claim")
                raise KeyboardInterrupt()

        monkeypatch.setattr(worker_main, "DatabaseConfig", _FakeDbCfg)
        monkeypatch.setattr(worker_main, "get_session_factory", lambda _eng: sf)
        monkeypatch.setattr(worker_main, "RecoverySweeper", _SpySweeper)
        monkeypatch.setattr(worker_main, "AllocationWorker", _StopWorker)
        monkeypatch.setenv("PMIS_WORKER_MAX_RETRIES", "3")

        with pytest.raises(KeyboardInterrupt):
            worker_main.main()

        assert calls == ["sweep:3", "case_c", "claim"]
        engine.dispose()

    def test_expired_lease_below_retry_limit_requeues_and_emits_outbox(self):
        engine, sf = _make_memory_sf()
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
        sweeper = LeaseManagerRecoverySweeper(session_factory=sf, max_retries=3)

        with sf() as db:
            repo = AllocationRepository(db)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            assert repo.claim_run(run.run_id, "dead-w1", 101, 30, now=t0) is True
            db.commit()
            run_id = run.run_id

        swept = sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=31))
        assert swept == [run_id]

        with sf() as db:
            row = db.execute(select(AllocationRun).where(AllocationRun.run_id == run_id)).scalar_one()
            assert row.status == "QUEUED"
            assert row.retry_count == 1
            assert row.worker_id is None
            assert row.leased_until is None
            events = list(
                db.execute(
                    select(OutboxEvent).where(
                        OutboxEvent.run_id == run_id,
                        OutboxEvent.event_type == "ALLOCATION_RETRY_REQUESTED",
                    )
                )
                .scalars()
                .all()
            )
            assert len(events) == 1
            assert events[0].payload["retry_count"] == 1
            assert db.execute(select(DeadLetterEvent)).scalars().all() == []
        engine.dispose()

    def test_expired_lease_at_retry_limit_marks_failed_and_creates_dlq(self):
        engine, sf = _make_memory_sf()
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
        sweeper = LeaseManagerRecoverySweeper(session_factory=sf, max_retries=3)

        with sf() as db:
            repo = AllocationRepository(db)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            run.retry_count = 3
            db.commit()
            assert repo.claim_run(run.run_id, "dead-w4", 104, 30, now=t0) is True
            db.commit()
            run_id = run.run_id

        swept = sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=31))
        assert swept == [run_id]

        with sf() as db:
            row = db.execute(select(AllocationRun).where(AllocationRun.run_id == run_id)).scalar_one()
            assert row.status == "FAILED"
            assert row.worker_id is None
            assert row.leased_until is None
            assert "3 consecutive times" in (row.error_message or "")

            dlq_rows = list(
                db.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run_id)).scalars().all()
            )
            assert len(dlq_rows) == 1
            assert dlq_rows[0].retry_attempts == 3

            failed_events = list(
                db.execute(
                    select(OutboxEvent).where(
                        OutboxEvent.run_id == run_id,
                        OutboxEvent.event_type == "ALLOCATION_FAILED",
                    )
                )
                .scalars()
                .all()
            )
            assert len(failed_events) == 1
        engine.dispose()

    def test_repeated_recovery_sweeps_are_idempotent(self):
        engine, sf = _make_memory_sf()
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
        sweeper = LeaseManagerRecoverySweeper(session_factory=sf, max_retries=1)

        with sf() as db:
            repo = AllocationRepository(db)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            assert repo.claim_run(run.run_id, "dead-w1", 101, 30, now=t0) is True
            db.commit()
            run_id = run.run_id

        # First sweep re-queues (retry 1); second sweep on QUEUED is a no-op
        assert sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=35)) == [run_id]
        assert sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=40)) == []

        # Claim again and expire -> hits max_retries=1 -> FAILED + DLQ; repeat sweep is a no-op
        with sf() as db:
            repo = AllocationRepository(db)
            assert repo.claim_run(run_id, "dead-w2", 102, 30, now=t0 + timedelta(seconds=45)) is True
            db.commit()

        assert sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=80)) == [run_id]
        assert sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=85)) == []

        with sf() as db:
            retry_events = list(
                db.execute(
                    select(OutboxEvent).where(
                        OutboxEvent.run_id == run_id,
                        OutboxEvent.event_type == "ALLOCATION_RETRY_REQUESTED",
                    )
                )
                .scalars()
                .all()
            )
            dlq_rows = list(
                db.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run_id)).scalars().all()
            )
            assert len(retry_events) == 1
            assert len(dlq_rows) == 1
        engine.dispose()

    def test_concurrent_recovery_attempts_are_single_winner(self, tmp_path):
        db_file = tmp_path / "concurrent_recovery.db"
        engine = create_engine(
            f"sqlite:///{db_file.as_posix()}",
            connect_args={"check_same_thread": False, "timeout": 30},
            future=True,
        )
        Base.metadata.create_all(engine)
        sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)

        with sf() as db:
            repo = AllocationRepository(db)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            assert repo.claim_run(run.run_id, "dead-w1", 101, 30, now=t0) is True
            db.commit()
            run_id = run.run_id

        barrier = threading.Barrier(4)
        results: list[list[str]] = []
        errors: list[Exception] = []
        lock = threading.Lock()

        def _sweep():
            sweeper = LeaseManagerRecoverySweeper(session_factory=sf, max_retries=3)
            try:
                barrier.wait(timeout=5)
                swept = sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=35))
                with lock:
                    results.append(swept)
            except Exception as exc:
                with lock:
                    errors.append(exc)

        threads = [threading.Thread(target=_sweep) for _ in range(4)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=15)

        assert errors == []
        winners = [r for r in results if r]
        assert winners == [[run_id]]

        with sf() as db:
            row = db.execute(select(AllocationRun).where(AllocationRun.run_id == run_id)).scalar_one()
            assert row.status == "QUEUED"
            assert row.retry_count == 1
            retry_events = list(
                db.execute(
                    select(OutboxEvent).where(
                        OutboxEvent.run_id == run_id,
                        OutboxEvent.event_type == "ALLOCATION_RETRY_REQUESTED",
                    )
                )
                .scalars()
                .all()
            )
            assert len(retry_events) == 1
        engine.dispose()

    def test_worker_claims_and_completes_recovered_run_after_sweep(self):
        engine, sf = _make_memory_sf()
        t0 = datetime(2026, 12, 21, 12, 0, 0, tzinfo=timezone.utc)
        payload = {
            "candidates": [
                {
                    "candidate_id": "REC-C1",
                    "age": 22,
                    "annual_family_income_inr": 250000.0,
                    "govt_job_family_member": False,
                    "highest_education_level": "Graduate_Technical",
                    "social_category": "GEN",
                    "primary_skills": ["Python"],
                    "role_family_preference": "backend",
                    "gpa_or_percentage": None,
                }
            ],
            "internships": [
                {
                    "internship_id": "REC-I1",
                    "organization_name": "Recovery Test Org",
                    "min_education_tier": "Graduate_Technical",
                    "total_openings": 1,
                    "required_skills": ["Python"],
                    "social_category_quotas": {"GEN": 1},
                    "role_family": "backend",
                }
            ],
            "preferences": [
                {"candidate_id": "REC-C1", "internship_id": "REC-I1", "preference_rank": 1}
            ],
            "scenario": {
                "scenario_id": "SCEN-REC-TEST",
                "dereservation_mode": "rematch",
                "enable_case_b_dereservation": True,
            },
        }
        sha = compute_payload_sha256(payload)

        with sf() as db:
            run = AllocationRun(
                run_id="run-recovered-01",
                status="RUNNING",
                worker_id="crashed-worker",
                fencing_token=101,
                leased_until=t0 + timedelta(seconds=30),
                retry_count=0,
            )
            snap = AllocationSnapshot(
                run_id=run.run_id,
                input_sha256=sha,
                candidate_count=1,
                internship_count=1,
                scenario_id="SCEN-REC-TEST",
                snapshot_payload=payload,
            )
            db.add(run)
            db.add(snap)
            db.commit()

        sweeper = LeaseManagerRecoverySweeper(session_factory=sf, max_retries=3)
        assert sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=35)) == ["run-recovered-01"]

        scoring = CompatibilityScoringService(verify_hashes=True)
        worker = AllocationWorker(
            session_factory=sf,
            worker_id="healthy-worker",
            scoring_service=scoring,
            allocation_service=AllocationService(scoring_service=scoring),
        )
        claimed = worker.claim_next_run(lease_seconds=30)
        assert claimed is not None
        assert claimed[0] == "run-recovered-01"
        assert claimed[1] > 101

        res = worker.execute_run(run_id=claimed[0], fencing_token=claimed[1], enable_watchdog=False)
        assert res["status"] == "COMPLETED"
        assert res["allocated_count"] == 1

        with sf() as db:
            row = db.execute(select(AllocationRun).where(AllocationRun.run_id == "run-recovered-01")).scalar_one()
            assert row.status == "COMPLETED"
            assert row.retry_count == 1
        engine.dispose()
