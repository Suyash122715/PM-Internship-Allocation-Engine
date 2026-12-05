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
import time

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.service import AllocationService
from src.database.errors import APIError as DbAPIError
from src.database.models import AllocationRun, AllocationSnapshot, Base, OutboxEvent
from src.logging_config import configure_logging
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker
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
