"""
PMIS M6 Stage 3.1.2: Background Worker and Outbox Integration Tests
===================================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Tests end-to-end allocation worker execution, immutable snapshot validation,
monotonic fencing token enforcement, watchdog lease renewal, recovery sweeper,
and transactional outbox dispatch with dead-letter routing.
"""

import pytest
from datetime import datetime, timezone, timedelta
from typing import Dict, Any

from sqlalchemy import create_engine, select, event
from sqlalchemy.orm import sessionmaker

from src.database.config import Base
from src.database.models import (
    AllocationRun,
    AllocationSnapshot,
    AllocationResult,
    CompatibilityScoreRecord,
    ValidationReportRecord,
    CandidateExplanationRecord,
    OutboxEvent,
    DeadLetterEvent,
    generate_uuid,
    utc_now,
)
from src.database.repository import AllocationRepository, OutboxRepository
from src.models.inference_service import CompatibilityScoringService
from src.allocation.service import AllocationService
from src.allocation.schemas import EducationTier, SocialCategory
from src.workers.allocation_worker import AllocationWorker
from src.workers.snapshot_validator import (
    compute_payload_sha256,
    verify_snapshot_integrity,
    attach_snapshot_immutability_guard,
)
from src.workers.lease_manager import LeaseWatchdog, RecoverySweeper
from src.workers.outbox_relay import OutboxRelay
from src.workers.exceptions import (
    SnapshotIntegrityError,
    SnapshotImmutabilityError,
    StaleWorkerError,
)


@pytest.fixture
def db_environment():
    """Provides an isolated in-memory database with immutability guards attached."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON;")
        cursor.close()

    attach_snapshot_immutability_guard(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    try:
        yield engine, Session
    finally:
        Base.metadata.drop_all(engine)


def make_valid_snapshot_payload() -> Dict[str, Any]:
    """Builds a realistic synthetic snapshot payload for worker testing."""
    return {
        "candidates": [
            {
                "candidate_id": "CAND-001",
                "age": 22,
                "annual_family_income_inr": 250000.0,
                "govt_job_family_member": False,
                "highest_education_level": EducationTier.GRADUATE_TECHNICAL.value,
                "institution_type": "Normal",
                "degree_name": "B.Tech Computer Science",
                "social_category": SocialCategory.GEN.value,
                "is_aspirational_district": False,
                "willing_to_relocate": True,
                "home_district": "Bengaluru",
                "home_state": "Karnataka",
                "primary_skills": ["Python", "SQL", "Machine Learning"],
                "experience_months": 12,
                "gpa_or_percentage": 85.0,
            },
            {
                "candidate_id": "CAND-002",
                "age": 23,
                "annual_family_income_inr": 180000.0,
                "govt_job_family_member": False,
                "highest_education_level": EducationTier.GRADUATE_TECHNICAL.value,
                "institution_type": "Normal",
                "degree_name": "B.Tech Information Technology",
                "social_category": SocialCategory.OBC_NCL.value,
                "is_aspirational_district": True,
                "willing_to_relocate": True,
                "home_district": "Mysuru",
                "home_state": "Karnataka",
                "primary_skills": ["Python", "Java"],
                "experience_months": 6,
                "gpa_or_percentage": 78.0,
            },
        ],
        "internships": [
            {
                "internship_id": "INT-001",
                "organization_name": "National Analytics Corp",
                "min_education_tier": EducationTier.GRADUATE_TECHNICAL.value,
                "total_openings": 1,
                "work_location_district": "Bengaluru",
                "work_location_state": "Karnataka",
                "is_remote": False,
                "required_skills": ["Python", "Machine Learning"],
                "social_category_quotas": {"GEN": 1},
                "monthly_stipend_inr": 6000.0,
            },
            {
                "internship_id": "INT-002",
                "organization_name": "State Cloud Systems",
                "min_education_tier": EducationTier.GRADUATE_TECHNICAL.value,
                "total_openings": 1,
                "work_location_district": "Mysuru",
                "work_location_state": "Karnataka",
                "is_remote": True,
                "required_skills": ["Python", "Java"],
                "social_category_quotas": {"OBC_NCL": 1},
                "monthly_stipend_inr": 5000.0,
            },
        ],
        "preferences": [
            {"candidate_id": "CAND-001", "internship_id": "INT-001", "preference_rank": 1},
            {"candidate_id": "CAND-001", "internship_id": "INT-002", "preference_rank": 2},
            {"candidate_id": "CAND-002", "internship_id": "INT-002", "preference_rank": 1},
            {"candidate_id": "CAND-002", "internship_id": "INT-001", "preference_rank": 2},
        ],
        "scenario": {
            "scenario_id": "SCENARIO-STAGE-3-1-2",
            "scenario_name": "Worker Execution Test Scenario",
            "enforce_social_reservations": True,
            "min_compatibility_cutoff": 0.0,
            "max_allocations_per_candidate": 1,
        },
    }


class TestAllocationWorkerLifecycle:
    """Verifies end-to-end allocation execution, in-memory isolation, and atomic persistence."""

    def test_successful_worker_execution_from_valid_snapshot(self, db_environment):
        engine, Session = db_environment
        worker = AllocationWorker(session_factory=Session, worker_id="test-worker-alpha")

        # 1. Create run with snapshot
        payload = make_valid_snapshot_payload()
        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(
                candidate_count=2,
                internship_count=2,
                scenario_id="SCENARIO-STAGE-3-1-2",
                snapshot_payload=payload,
            )
            session.commit()
            run_id = run.run_id

        # 2. Worker claims run
        claim_result = worker.claim_next_run(lease_seconds=30)
        assert claim_result is not None
        claimed_run_id, token = claim_result
        assert claimed_run_id == run_id

        # 3. Worker executes run
        summary = worker.execute_run(run_id=claimed_run_id, fencing_token=token)
        assert summary["status"] == "COMPLETED"
        assert summary["allocated_count"] == 2

        # 4. Verify database state
        with Session() as session:
            repo = AllocationRepository(session)
            completed_run = repo.get_run(run_id)
            assert completed_run.status == "COMPLETED"
            assert completed_run.completed_at is not None
            assert len(completed_run.results) == 2
            assert len(completed_run.scores) == 4  # 2 candidates * 2 stated choices = 4 scores
            assert completed_run.validation_report is not None
            assert completed_run.validation_report.is_valid is True
            assert completed_run.validation_report.has_blocking_pairs is False
            assert len(completed_run.explanations) == 2

            # Check completion outbox event
            outbox = session.execute(
                select(OutboxEvent).where(OutboxEvent.run_id == run_id, OutboxEvent.event_type == "ALLOCATION_COMPLETED")
            ).scalar_one()
            assert outbox.status == "PENDING"

    def test_snapshot_integrity_hash_mismatch_rejected(self, db_environment):
        engine, Session = db_environment
        worker = AllocationWorker(session_factory=Session)

        payload = make_valid_snapshot_payload()
        with Session() as session:
            # Insert a run with an intentionally mismatched input_sha256 to test payload tampering detection
            run = AllocationRun(
                run_id=generate_uuid(),
                status="QUEUED",
            )
            session.add(run)
            session.flush()
            snap = AllocationSnapshot(
                snapshot_id=generate_uuid(),
                run_id=run.run_id,
                input_sha256="0000000000000000000000000000000000000000000000000000000000000000",
                candidate_count=2,
                internship_count=2,
                scenario_id="SCENARIO-1",
                snapshot_payload=payload,
            )
            session.add(snap)
            session.commit()
            run_id = run.run_id

        # Claim run
        claim_result = worker.claim_next_run(lease_seconds=30)
        assert claim_result is not None
        claimed_run_id, token = claim_result

        # Worker execution must detect hash mismatch and raise SnapshotIntegrityError
        with pytest.raises(SnapshotIntegrityError, match="Snapshot integrity violation"):
            worker.execute_run(run_id=claimed_run_id, fencing_token=token)

        # Verify run transitioned immediately to FAILED without writing results
        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.get_run(run_id)
            assert run.status == "FAILED"  # Deterministic failure handled immediately
            assert "Deterministic failure" in run.error_message
            assert len(run.results) == 0

            # Verify DLQ record was created atomically
            dlq = session.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run_id)).scalar_one()
            assert "Snapshot integrity violation" in dlq.failure_reason

    def test_snapshot_immutability_guard_blocks_updates(self, db_environment):
        engine, Session = db_environment
        payload = make_valid_snapshot_payload()

        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(2, 2, "SCENARIO-1", payload)
            session.commit()
            run_id = run.run_id

        # Attempt ORM-level update on snapshot -> Must raise SnapshotImmutabilityError
        with Session() as session:
            snap = session.execute(
                select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)
            ).scalar_one()
            snap.candidate_count = 999
            with pytest.raises(SnapshotImmutabilityError, match="AllocationSnapshot records are immutable"):
                session.commit()


class TestFencingAndLeaseTimeoutRejection:
    """Verifies that stale workers cannot commit results under concurrency or lease expiry."""

    def test_stale_fencing_token_rejection_and_rollback(self, db_environment):
        engine, Session = db_environment
        worker1 = AllocationWorker(session_factory=Session, worker_id="worker-1")
        worker2 = AllocationWorker(session_factory=Session, worker_id="worker-2")

        payload = make_valid_snapshot_payload()
        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(2, 2, "SCENARIO-1", payload)
            session.commit()
            run_id = run.run_id

        # Worker 1 claims run with token 101
        claimed1 = worker1.claim_next_run(lease_seconds=30)
        assert claimed1 is not None
        _, token1 = claimed1

        # Simulate Worker 1 stalling and lease expiring; Worker 2 claims with token 102
        t_expire = utc_now() + timedelta(seconds=35)
        with Session() as session:
            repo = AllocationRepository(session)
            claimed2 = repo.claim_run(run_id, "worker-2", fencing_token=102, lease_seconds=30, now=t_expire)
            session.commit()
            assert claimed2 is True

        # Zombie Worker 1 wakes up and attempts to commit using token 101
        with pytest.raises(StaleWorkerError, match="stale on run"):
            worker1.execute_run(run_id=run_id, fencing_token=token1, now=t_expire + timedelta(seconds=5))

        # Check that Worker 1 wrote ZERO results to database
        with Session() as session:
            repo = AllocationRepository(session)
            queried_run = repo.get_run(run_id)
            assert queried_run.fencing_token == 102
            assert queried_run.worker_id == "worker-2"
            assert queried_run.status == "RUNNING"
            assert len(queried_run.results) == 0

    def test_lease_expiry_at_commit_time_rejected(self, db_environment):
        engine, Session = db_environment
        worker = AllocationWorker(session_factory=Session, worker_id="worker-slow")

        payload = make_valid_snapshot_payload()
        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(2, 2, "SCENARIO-1", payload)
            session.commit()
            run_id = run.run_id

        t0 = utc_now()
        with Session() as session:
            repo = AllocationRepository(session)
            repo.claim_run(run_id, "worker-slow", fencing_token=101, lease_seconds=30, now=t0)
            session.commit()

        # Worker attempts commit at t0 + 45s (after 30s lease has expired)
        t_late = t0 + timedelta(seconds=45)
        with pytest.raises(StaleWorkerError, match="stale on run"):
            worker.execute_run(run_id=run_id, fencing_token=101, now=t_late)

        with Session() as session:
            repo = AllocationRepository(session)
            queried = repo.get_run(run_id)
            assert queried.status == "RUNNING"
            assert len(queried.results) == 0


class TestWatchdogAndRecoverySweeper:
    """Verifies watchdog lease heartbeats and sweeper recovery for abandoned runs."""

    def test_watchdog_renews_lease_successfully(self, db_environment):
        engine, Session = db_environment
        t0 = utc_now()

        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            repo.claim_run(run.run_id, "w1", 101, 30, now=t0)
            session.commit()
            run_id = run.run_id

        watchdog = LeaseWatchdog(
            session_factory=Session,
            run_id=run_id,
            worker_id="w1",
            fencing_token=101,
            lease_duration_seconds=30,
        )

        # Renew at t0 + 10s
        t_renew = t0 + timedelta(seconds=10)
        renewed = watchdog.renew_once(now=t_renew)
        assert renewed is True

        with Session() as session:
            repo = AllocationRepository(session)
            queried = repo.get_run(run_id)
            assert queried.leased_until == t_renew + timedelta(seconds=30)

        # Wrong fencing token renewal fails
        stale_watchdog = LeaseWatchdog(Session, run_id, "w1", 999, 30)
        assert stale_watchdog.renew_once(now=t_renew) is False

    def test_recovery_sweeper_reclaims_and_fails_after_retries(self, db_environment):
        engine, Session = db_environment
        t0 = utc_now()
        sweeper = RecoverySweeper(session_factory=Session, max_retries=3)

        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            repo.claim_run(run.run_id, "crashed-worker", 101, 30, now=t0)
            session.commit()
            run_id = run.run_id

        # 1. Sweep at t0 + 35s (expired) -> Re-queues (retry 1)
        swept = sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=35))
        assert run_id in swept

        with Session() as session:
            repo = AllocationRepository(session)
            r = repo.get_run(run_id)
            assert r.status == "QUEUED"
            assert r.retry_count == 1
            assert r.worker_id is None

            # Re-claim and expire retry 1
            repo.claim_run(run_id, "crashed-worker-2", 102, 30, now=t0 + timedelta(seconds=40))
            session.commit()

        # 2. Sweep after retry 1 -> retry 2
        sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=75))
        with Session() as session:
            repo = AllocationRepository(session)
            r = repo.get_run(run_id)
            assert r.status == "QUEUED"
            assert r.retry_count == 2
            repo.claim_run(run_id, "crashed-worker-3", 103, 30, now=t0 + timedelta(seconds=80))
            session.commit()

        # 3. Sweep after retry 2 -> retry 3
        sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=115))
        with Session() as session:
            repo = AllocationRepository(session)
            r = repo.get_run(run_id)
            assert r.status == "QUEUED"
            assert r.retry_count == 3
            repo.claim_run(run_id, "crashed-worker-4", 104, 30, now=t0 + timedelta(seconds=120))
            session.commit()

        # 4. Sweep after retry 3 -> Retries EXHAUSTED -> Marks FAILED & DLQ
        sweeper.sweep_expired_runs(now=t0 + timedelta(seconds=155))
        with Session() as session:
            repo = AllocationRepository(session)
            r = repo.get_run(run_id)
            assert r.status == "FAILED"
            assert "consecutive times" in r.error_message

            dlq = session.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run_id)).scalar_one()
            assert dlq.retry_attempts == 3


class TestOutboxRelayLifecycle:
    """Verifies transactional outbox processing, at-least-once delivery, and dead-letter routing."""

    def test_outbox_relay_dispatches_events(self, db_environment):
        engine, Session = db_environment
        relay = OutboxRelay(session_factory=Session, max_retries=3, batch_size=5)

        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            session.commit()
            run_id = run.run_id

        dispatched_events = []
        relay.register_handler("ALLOCATION_REQUESTED", lambda payload: dispatched_events.append(payload) or True)

        # Process outbox
        stats = relay.process_events_once()
        assert stats["claimed"] == 1
        assert stats["dispatched"] == 1
        assert len(dispatched_events) == 1
        assert dispatched_events[0]["run_id"] == run_id

        # Verify event in DB is DISPATCHED
        with Session() as session:
            ev = session.execute(select(OutboxEvent).where(OutboxEvent.run_id == run_id)).scalar_one()
            assert ev.status == "DISPATCHED"
            assert ev.dispatched_at is not None

    def test_outbox_relay_routes_to_dead_letter_on_repeated_failure(self, db_environment):
        engine, Session = db_environment
        relay = OutboxRelay(session_factory=Session, max_retries=2, batch_size=5, lease_seconds=10)
        t0 = utc_now()

        with Session() as session:
            repo = AllocationRepository(session)
            run = repo.create_run_with_snapshot(1, 1, "S1", {"test": "data"})
            session.commit()
            run_id = run.run_id

        # Handler that always fails
        relay.register_handler("ALLOCATION_REQUESTED", lambda payload: False)

        # Attempt 1: Fails -> re-queued
        stats1 = relay.process_events_once(now=t0)
        assert stats1["retried"] == 1

        # Attempt 2: Lease expired at t0 + 15s; claims and fails -> re-queued
        stats2 = relay.process_events_once(now=t0 + timedelta(seconds=15))
        assert stats2["retried"] == 1

        # Attempt 3: Retries exhausted -> routes to DLQ
        stats3 = relay.process_events_once(now=t0 + timedelta(seconds=30))
        assert stats3["failed"] == 1

        with Session() as session:
            ev = session.execute(select(OutboxEvent).where(OutboxEvent.run_id == run_id)).scalar_one()
            assert ev.status == "FAILED"

            dlq = session.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run_id)).scalar_one()
            assert dlq.retry_attempts == 3
