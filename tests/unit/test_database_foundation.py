"""
PMIS M6 Stage 3.1.1: Database Foundation Unit Tests
===================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Tests SQLAlchemy 2.0 ORM models, foreign-key cascade semantics,
immutable snapshots, atomic fencing token validation, and zero-row rollback.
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
from src.database.repository import (
    AllocationRepository,
    OutboxRepository,
    StaleWorkerFencingError,
    RunNotFoundError,
)


@pytest.fixture
def db_session():
    """Provides an isolated, in-memory SQLite database session with enforced foreign keys."""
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

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = Session()

    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)


class TestModelDefinitionsAndConstraints:
    """Verifies table structures, field defaults, and relationship cascades."""

    def test_run_creation_and_defaults(self, db_session):
        run_id = generate_uuid()
        run = AllocationRun(run_id=run_id)
        db_session.add(run)
        db_session.commit()

        queried = db_session.get(AllocationRun, run_id)
        assert queried is not None
        assert queried.run_id == run_id
        assert queried.status == "PENDING"
        assert queried.retry_count == 0
        assert queried.fencing_token is None
        assert queried.leased_until is None
        assert queried.created_at is not None

    def test_snapshot_relationship_and_cascade(self, db_session):
        run_id = generate_uuid()
        run = AllocationRun(run_id=run_id)
        db_session.add(run)

        snapshot = AllocationSnapshot(
            snapshot_id=generate_uuid(),
            run_id=run_id,
            input_sha256="abc123456789",
            candidate_count=50,
            internship_count=10,
            scenario_id="SCENARIO-A",
            snapshot_payload={"test": "data"},
        )
        db_session.add(snapshot)
        db_session.commit()

        # Test relationship access
        assert run.snapshot is not None
        assert run.snapshot.candidate_count == 50
        assert run.snapshot.scenario_id == "SCENARIO-A"

        # Test cascade delete: deleting run deletes snapshot
        db_session.delete(run)
        db_session.commit()

        assert db_session.get(AllocationSnapshot, snapshot.snapshot_id) is None

    def test_results_and_scores_cascade_deletion(self, db_session):
        run = AllocationRun(run_id=generate_uuid())
        db_session.add(run)
        db_session.commit()

        result = AllocationResult(
            run_id=run.run_id,
            candidate_id="CAND-001",
            internship_id="INT-001",
            allocated_category="GEN",
            is_reassigned=False,
        )
        score = CompatibilityScoreRecord(
            run_id=run.run_id,
            candidate_id="CAND-001",
            internship_id="INT-001",
            compatibility_score=85.1234,
            raw_score=85.123412,
            is_eligible=True,
            eligibility_reasons=["Eligible"],
        )
        validation = ValidationReportRecord(
            run_id=run.run_id,
            is_valid=True,
            is_quota_compliant=True,
            is_stable=True,
            has_blocking_pairs=False,
            blocking_pair_count=0,
            quota_violations_count=0,
        )
        explanation = CandidateExplanationRecord(
            run_id=run.run_id,
            candidate_id="CAND-001",
            narrative="Matched to top choice.",
        )

        db_session.add_all([result, score, validation, explanation])
        db_session.commit()

        assert len(run.results) == 1
        assert len(run.scores) == 1
        assert run.validation_report is not None
        assert len(run.explanations) == 1

        # Delete run and verify all children are cascade-deleted
        db_session.delete(run)
        db_session.commit()

        assert len(db_session.execute(select(AllocationResult)).scalars().all()) == 0
        assert len(db_session.execute(select(CompatibilityScoreRecord)).scalars().all()) == 0
        assert len(db_session.execute(select(ValidationReportRecord)).scalars().all()) == 0
        assert len(db_session.execute(select(CandidateExplanationRecord)).scalars().all()) == 0


class TestAllocationRepositoryOperations:
    """Verifies atomic run creation, snapshot integrity, and leasing mechanics."""

    def test_create_run_with_snapshot_atomic(self, db_session):
        repo = AllocationRepository(db_session)
        payload = {"candidates": [{"id": "C1"}], "internships": [{"id": "I1"}]}

        run = repo.create_run_with_snapshot(
            candidate_count=1,
            internship_count=1,
            scenario_id="SCENARIO-TEST",
            snapshot_payload=payload,
        )
        db_session.commit()

        # Check run
        queried_run = repo.get_run(run.run_id)
        assert queried_run is not None
        assert queried_run.status == "PENDING"

        # Check snapshot SHA-256
        assert queried_run.snapshot is not None
        expected_hash = repo.compute_payload_sha256(payload)
        assert queried_run.snapshot.input_sha256 == expected_hash

        # Check initial outbox event
        outbox = db_session.execute(select(OutboxEvent).where(OutboxEvent.run_id == run.run_id)).scalar_one()
        assert outbox.event_type == "ALLOCATION_REQUESTED"
        assert outbox.status == "PENDING"

    def test_claim_run_lifecycle(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        # Worker 1 claims run
        claimed = repo.claim_run(run.run_id, worker_id="W1", fencing_token=101, lease_seconds=30, now=t0)
        db_session.commit()
        assert claimed is True

        queried = repo.get_run(run.run_id)
        assert queried.status == "RUNNING"
        assert queried.worker_id == "W1"
        assert queried.fencing_token == 101
        assert queried.leased_until == t0 + timedelta(seconds=30)

        # Worker 2 attempts to claim while lease is active at t0 + 10s -> FAILS
        claimed_w2 = repo.claim_run(run.run_id, worker_id="W2", fencing_token=102, lease_seconds=30, now=t0 + timedelta(seconds=10))
        db_session.commit()
        assert claimed_w2 is False

        # Lease expires at t0 + 35s; Worker 2 claims -> SUCCEEDS
        claimed_w2_expired = repo.claim_run(run.run_id, worker_id="W2", fencing_token=102, lease_seconds=30, now=t0 + timedelta(seconds=35))
        db_session.commit()
        assert claimed_w2_expired is True

        queried_w2 = repo.get_run(run.run_id)
        assert queried_w2.worker_id == "W2"
        assert queried_w2.fencing_token == 102

    def test_renew_lease_with_fencing_token(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        repo.claim_run(run.run_id, "W1", 101, 30, now=t0)
        db_session.commit()

        # Valid worker renews lease at t0 + 10s -> SUCCEEDS
        renewed = repo.renew_lease(run.run_id, "W1", 101, 30, now=t0 + timedelta(seconds=10))
        db_session.commit()
        assert renewed is True

        queried = repo.get_run(run.run_id)
        assert queried.leased_until == t0 + timedelta(seconds=40)

        # Stale worker (wrong token 99) attempts renew -> FAILS
        renewed_stale = repo.renew_lease(run.run_id, "W1", 99, 30, now=t0 + timedelta(seconds=15))
        db_session.commit()
        assert renewed_stale is False


class TestCommitFencingAndZeroRowRollback:
    """Verifies that stale workers with expired leases or superseded tokens are rolled back."""

    def test_valid_worker_commit_succeeds(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        repo.claim_run(run.run_id, "W1", 101, 30, now=t0)
        db_session.commit()

        results_data = [{"candidate_id": "C1", "internship_id": "I1", "allocated_category": "GEN"}]
        scores_data = [{"candidate_id": "C1", "internship_id": "I1", "compatibility_score": 90.0, "raw_score": 90.0, "is_eligible": True}]
        validation_data = {"is_valid": True, "is_quota_compliant": True, "is_stable": True, "has_blocking_pairs": False}
        explanations_data = [{"candidate_id": "C1", "narrative": "Allocated to primary preference."}]
        timing_metrics = {"total_seconds": 1.25}
        summary_stats = {"total_allocated": 1}

        # Commit at t0 + 15s (well before lease expiry at t0 + 30s)
        repo.commit_allocation_results(
            run_id=run.run_id,
            fencing_token=101,
            results_data=results_data,
            scores_data=scores_data,
            validation_data=validation_data,
            explanations_data=explanations_data,
            timing_metrics=timing_metrics,
            summary_statistics=summary_stats,
            now=t0 + timedelta(seconds=15),
        )
        db_session.commit()

        queried = repo.get_run(run.run_id)
        assert queried.status == "COMPLETED"
        assert queried.completed_at is not None
        assert queried.timing_metrics == {"total_seconds": 1.25}
        assert len(queried.results) == 1
        assert len(queried.scores) == 1
        assert queried.validation_report is not None
        assert len(queried.explanations) == 1

        # Check outbox completion notification event
        outbox = db_session.execute(
            select(OutboxEvent).where(OutboxEvent.run_id == run.run_id, OutboxEvent.event_type == "ALLOCATION_COMPLETED")
        ).scalar_one()
        assert outbox.status == "PENDING"

    def test_stale_worker_lease_expired_rolls_back_and_raises(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        repo.claim_run(run.run_id, "W1", 101, 30, now=t0)
        db_session.commit()

        # Worker 1 pauses, wakes up at t0 + 45s (after lease expired at t0 + 30s)
        t_wake = t0 + timedelta(seconds=45)

        results_data = [{"candidate_id": "C1", "internship_id": "I1", "allocated_category": "GEN"}]
        scores_data = [{"candidate_id": "C1", "internship_id": "I1", "compatibility_score": 90.0, "raw_score": 90.0, "is_eligible": True}]
        validation_data = {"is_valid": True, "is_quota_compliant": True, "is_stable": True, "has_blocking_pairs": False}
        explanations_data = [{"candidate_id": "C1", "narrative": "Allocated."}]

        # Must raise StaleWorkerFencingError
        with pytest.raises(StaleWorkerFencingError, match="invalid or lease has expired"):
            repo.commit_allocation_results(
                run_id=run.run_id,
                fencing_token=101,
                results_data=results_data,
                scores_data=scores_data,
                validation_data=validation_data,
                explanations_data=explanations_data,
                timing_metrics={},
                summary_statistics={},
                now=t_wake,
            )

        # Verify database is completely uncorrupted (zero dirty rows)
        queried = repo.get_run(run.run_id)
        assert queried.status == "RUNNING"  # NOT COMPLETED!
        assert len(queried.results) == 0
        assert len(queried.scores) == 0
        assert queried.validation_report is None
        assert len(queried.explanations) == 0

    def test_superseded_fencing_token_rolls_back_and_raises(self, db_session):
        repo = AllocationRepository(db_session)
        run = repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        # Worker 1 claims with token 101
        repo.claim_run(run.run_id, "W1", 101, 30, now=t0)
        db_session.commit()

        # Lease expires at t0 + 35s; Worker 2 claims with token 102
        repo.claim_run(run.run_id, "W2", 102, 30, now=t0 + timedelta(seconds=35))
        db_session.commit()

        # Zombie Worker 1 wakes up and tries to commit with superseded token 101 at t0 + 40s
        with pytest.raises(StaleWorkerFencingError, match="invalid or lease has expired"):
            repo.commit_allocation_results(
                run_id=run.run_id,
                fencing_token=101,  # Superseded!
                results_data=[{"candidate_id": "C1", "internship_id": "I1", "allocated_category": "GEN"}],
                scores_data=[],
                validation_data={"is_valid": True, "is_quota_compliant": True, "is_stable": True, "has_blocking_pairs": False},
                explanations_data=[],
                timing_metrics={},
                summary_statistics={},
                now=t0 + timedelta(seconds=40),
            )

        # Check that Worker 2 remains the active lease holder
        queried = repo.get_run(run.run_id)
        assert queried.fencing_token == 102
        assert queried.worker_id == "W2"
        assert len(queried.results) == 0


class TestOutboxRepositoryOperations:
    """Verifies transactional outbox event claiming, dispatching, and DLQ routing."""

    def test_claim_and_dispatch_events(self, db_session):
        alloc_repo = AllocationRepository(db_session)
        outbox_repo = OutboxRepository(db_session)

        run = alloc_repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        t0 = utc_now()
        events = outbox_repo.claim_pending_events(batch_size=5, lease_seconds=30, now=t0)
        db_session.commit()

        assert len(events) == 1
        ev = events[0]
        assert ev.status == "CLAIMED"
        assert ev.retry_count == 1
        assert ev.leased_until == t0 + timedelta(seconds=30)

        # Mark dispatched
        dispatched = outbox_repo.mark_dispatched(ev.event_id, now=t0 + timedelta(seconds=5))
        db_session.commit()
        assert dispatched is True

        queried = db_session.get(OutboxEvent, ev.event_id)
        assert queried.status == "DISPATCHED"
        assert queried.dispatched_at is not None

    def test_dead_letter_queue_routing(self, db_session):
        alloc_repo = AllocationRepository(db_session)
        outbox_repo = OutboxRepository(db_session)

        run = alloc_repo.create_run_with_snapshot(1, 1, "S1", {"k": "v"})
        db_session.commit()

        events = outbox_repo.claim_pending_events(batch_size=1, lease_seconds=30)
        db_session.commit()
        ev = events[0]

        # Route to DLQ
        outbox_repo.route_to_dead_letter(ev.event_id, failure_reason="Worker network unreachable")
        db_session.commit()

        queried = db_session.get(OutboxEvent, ev.event_id)
        assert queried.status == "FAILED"

        dlq_records = db_session.execute(select(DeadLetterEvent).where(DeadLetterEvent.run_id == run.run_id)).scalars().all()
        assert len(dlq_records) == 1
        dlq = dlq_records[0]
        assert dlq.failure_reason == "Worker network unreachable"
        assert dlq.retry_attempts == 1


class TestDatabaseIntegrityEdgeCases:
    """Tests constraint enforcement under violation attempts."""

    def test_foreign_key_violation_rejected(self, db_session):
        """Verifies that inserting a result referencing a non-existent run_id raises an IntegrityError."""
        from sqlalchemy.exc import IntegrityError

        orphan_result = AllocationResult(
            run_id="NON-EXISTENT-RUN-ID",
            candidate_id="C1",
            internship_id="I1",
            allocated_category="GEN",
        )
        db_session.add(orphan_result)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_duplicate_snapshot_unique_constraint(self, db_session):
        """Verifies that inserting two snapshots for the same run_id raises an IntegrityError."""
        from sqlalchemy.exc import IntegrityError

        run = AllocationRun(run_id=generate_uuid())
        db_session.add(run)
        db_session.commit()

        s1 = AllocationSnapshot(
            snapshot_id=generate_uuid(),
            run_id=run.run_id,
            input_sha256="hash1",
            candidate_count=10,
            internship_count=5,
            scenario_id="S1",
            snapshot_payload={},
        )
        s2 = AllocationSnapshot(
            snapshot_id=generate_uuid(),
            run_id=run.run_id,
            input_sha256="hash2",
            candidate_count=10,
            internship_count=5,
            scenario_id="S1",
            snapshot_payload={},
        )
        db_session.add(s1)
        db_session.commit()

        db_session.add(s2)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()

    def test_duplicate_validation_report_unique_constraint(self, db_session):
        """Verifies that inserting two validation reports for the same run_id raises an IntegrityError."""
        from sqlalchemy.exc import IntegrityError

        run = AllocationRun(run_id=generate_uuid())
        db_session.add(run)
        db_session.commit()

        v1 = ValidationReportRecord(
            run_id=run.run_id,
            is_valid=True,
            is_quota_compliant=True,
            is_stable=True,
            has_blocking_pairs=False,
        )
        v2 = ValidationReportRecord(
            run_id=run.run_id,
            is_valid=True,
            is_quota_compliant=True,
            is_stable=True,
            has_blocking_pairs=False,
        )
        db_session.add(v1)
        db_session.commit()

        db_session.add(v2)
        with pytest.raises(IntegrityError):
            db_session.commit()
        db_session.rollback()
