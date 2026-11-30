# PMIS M6 — Stage 3.1.2: Background Worker and Outbox Execution Report

**Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Stage**: M6 Stage 3.1.2 — Background Execution Infrastructure  
**Status**: COMPLETE  
**Date**: November 25, 2026  
**Environment**: Python 3.12.6, Windows x64, SQLite (In-Memory & File-Backed), PostgreSQL-dialect isolated  

---

## 1. Executive Summary

In accordance with authorization for **PMIS M6 Stage 3.1.2**, the background execution infrastructure and transactional outbox relay have been successfully implemented and verified. This infrastructure decouples heavy computational matching workloads from client-facing operations while strictly upholding all cryptographic, transactional, and mathematical invariants established in Stages 3.0 through 3.1.1.

### Key Deliverables Implemented
1. **`AllocationWorker` (`src/workers/allocation_worker.py`)**:
   - Acquires pending runs via atomic lease claiming (`claim_run`).
   - Validates cryptographic SHA-256 integrity of the input snapshot before processing.
   - Deserializes snapshot payloads into immutable domain dataclasses (`CandidateProfile`, `InternshipListing`, `CandidatePreference`, `AllocationScenario`).
   - Executes `AllocationService.run_allocation_pipeline()` entirely in memory within an isolated `CompatibilityScoringService.run_scope()`.
   - Persists all matching results, compatibility scores, validation reports, explanations, and metrics in a **single atomic transaction** governed by the fencing token protocol.
   - Automatically aborts and rolls back all intermediate writes if the fencing token update matches zero rows (e.g. lease expired or token superseded).

2. **`SnapshotImmutabilityGuard` (`src/workers/snapshot_validator.py`)**:
   - Recomputes canonical JSON SHA-256 digest on load and verifies against `AllocationSnapshot.input_sha256`.
   - Installs SQLAlchemy ORM `before_update` listeners on `AllocationSnapshot` and SQL engine `before_execute` statement interceptors blocking any direct `UPDATE` queries targeting `allocation_snapshots`.

3. **`LeaseWatchdog` & `RecoverySweeper` (`src/workers/lease_manager.py`)**:
   - `LeaseWatchdog`: Cooperative background thread that periodically refreshes `leased_until` timestamps for active workers.
   - `RecoverySweeper`: Scans for abandoned/crashed runs whose leases have expired. Runs with `retry_count < max_retries` are reset to `QUEUED` with incremented retry count; runs exhausting retries transition to `FAILED` and emit dead-letter records.

4. **`OutboxRelay` (`src/workers/outbox_relay.py`)**:
   - Implements transactional outbox processing for at-least-once event delivery.
   - Claims pending events in batches with short lease windows, dispatches to registered event handlers, and handles retries and dead-letter routing to `dead_letter_events` upon retry exhaustion.

5. **Worker Integration Test Suite (`tests/integration/test_m6_stage3_1_2_workers.py`)**:
   - 9 comprehensive integration tests verifying end-to-end execution, snapshot immutability enforcement, tampering rejection, fencing token invalidation rollback, lease expiry rollback, watchdog renewal, sweeper reclamation, outbox dispatch, and dead-letter queue routing.

---

## 2. Protected Asset & Governance Verification

Prior to and following all code modifications, all seven protected project assets were cryptographically verified using SHA-256 against their approved baselines. All seven hashes match bitwise identically with command exit code 0.

| Protected Artifact | File Path | Approved Baseline SHA-256 | Actual Verified SHA-256 | Status |
| :--- | :--- | :--- | :--- | :--- |
| **EXP-09 Model** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | **MATCH** |
| **EXP-09 Preprocessor** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | **MATCH** |
| **Test Pairs Split** | `data/processed/canonical/splits/test_pairs.parquet` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | **MATCH** |
| **Train Pairs Split** | `data/processed/canonical/splits/train_pairs.parquet` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | **MATCH** |
| **Val Pairs Split** | `data/processed/canonical/splits/val_pairs.parquet` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | **MATCH** |
| **Canonical Candidates** | `data/processed/canonical/candidates.parquet` | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | `d4b3222b587d43ba40cb468f81a6473d1f765004f57fa1dc67550f4d2f4ee09a` | **MATCH** |
| **Canonical Internships** | `data/processed/canonical/internships.parquet` | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | `9942928987dc7081cd0c790dd9735f999605df2763d05d59b44551e318a3c23d` | **MATCH** |

**Zero Governance Violations**:
- No retrained models or modified preprocessing artifacts.
- Zero reads, writes, or modifications to `test_pairs.parquet`.
- Existing Deferred Acceptance algorithm, choice functions, and reservation policies preserved with 100% mathematical fidelity.

---

## 3. Worker Execution & Persistence Architecture

### 3.1 Execution Workflow & State Machine
```
[QUEUED] 
   │
   │ worker.claim_next_run() -> atomic lease + fencing_token
   ▼
[RUNNING] 
   │
   ├── 1. verify_snapshot_integrity(input_sha256)
   ├── 2. deserialize_snapshot(payload)
   ├── 3. with scoring_service.run_scope():
   │         pipeline_result = run_allocation_pipeline(...)
   └── 4. commit_allocation_results(fencing_token)
             ├── Check: status == 'RUNNING' AND fencing_token == token AND leased_until > now
             ├── If rowcount == 0: ROLLBACK & raise StaleWorkerError
             └── If rowcount == 1: INSERT results, scores, validations, explanations, outbox -> COMMIT
   ▼
[COMPLETED] (or [FAILED] upon unrecoverable crash/violation)
```

### 3.2 In-Memory Execution Isolation
The worker does not execute database queries during matching. Input candidate profiles, internship listings, preferences, and scenario configurations are loaded once from the immutable `AllocationSnapshot` and passed as pure in-memory Python objects to `AllocationService.run_allocation_pipeline()`.
The entire pipeline executes inside `self.scoring_service.run_scope()`, guaranteeing that inference scores cached during the run are stored in a task-local `ContextVar` dictionary and automatically wiped at exit, preventing cross-run score contamination.

### 3.3 Atomic Fencing Protocol & Zero-Row Rollback
All write operations for a completed run (`allocation_runs` completion update, `allocation_results`, `compatibility_scores`, `validation_reports`, `candidate_explanations`, and `outbox_events`) are bound inside a single atomic database transaction.
Before writing derived records, the repository issues an atomic SQL update:
```sql
UPDATE allocation_runs
SET status = 'COMPLETED', completed_at = :now, timing_metrics = :timing, summary_statistics = :stats
WHERE run_id = :run_id
  AND fencing_token = :fencing_token
  AND status = 'RUNNING'
  AND leased_until > :now;
```
If another worker superseded the lease or if execution exceeded the lease deadline, the query matches zero rows (`result.rowcount != 1`). The repository immediately issues `self.session.rollback()` and raises `StaleWorkerFencingError`. Zero orphan records can ever be committed by a stale worker.

### 3.4 Snapshot Immutability Guard
To ensure absolute auditability and mathematical reproducibility, snapshots must never be modified post-creation. This is enforced at two distinct architectural levels:
1. **Cryptographic Validation**: `verify_snapshot_integrity()` recomputes `hashlib.sha256` over the canonical JSON serialization (`sort_keys=True, separators=(",", ":")`) of the snapshot payload and asserts equality with `snapshot.input_sha256`.
2. **Database Event Listeners**:
   - ORM Level: `@event.listens_for(AllocationSnapshot, "before_update")` intercepts any attempt to modify snapshot attributes via SQLAlchemy sessions and raises `SnapshotImmutabilityError`.
   - SQL Engine Level: `@event.listens_for(engine, "before_execute")` intercepts any raw `UPDATE` queries targeting the `allocation_snapshots` table and raises `SnapshotImmutabilityError`.

---

## 4. Lease Management, Heartbeats & Crash Recovery

### 4.1 Cooperative Heartbeat (`LeaseWatchdog`)
The `LeaseWatchdog` runs as a lightweight daemon thread during allocation execution. It periodically (default every 10 seconds) executes `AllocationRepository.renew_lease()`, updating `leased_until = now + lease_seconds` as long as the worker still owns the current `fencing_token`. If an execution takes longer than expected, the lease is continuously extended without risking stale worker interference.

### 4.2 Automated Crash Recovery (`RecoverySweeper`)
If a worker crashes or becomes partitioned:
1. `RecoverySweeper.sweep_expired_runs()` identifies runs in `RUNNING` status where `leased_until < now`.
2. If `run.retry_count < max_retries` (default 3), the sweeper reclaims the run:
   - Sets `status = "QUEUED"`
   - Clears `worker_id` and `leased_until`
   - Increments `retry_count`
   - Emits an `ALLOCATION_RETRY_QUEUED` outbox event.
3. If `run.retry_count >= max_retries`, the sweeper marks the run `FAILED` and writes an entry to `dead_letter_events`.

---

## 5. Transactional Outbox Relay & Dispatch

The `OutboxRelay` guarantees at-least-once asynchronous event delivery:
- Events are inserted into `outbox_events` within the same transaction that changes state (e.g. `ALLOCATION_REQUESTED`, `ALLOCATION_COMPLETED`, `ALLOCATION_FAILED`).
- `OutboxRelay.process_events_once()` claims pending events in batches.
- For SQLite, atomic claiming uses `UPDATE ... WHERE status = 'PENDING'`. For PostgreSQL, queries utilize dialect-optimized `FOR UPDATE SKIP LOCKED`.
- Handlers registered for specific event types (or custom dispatchers) process each event payload.
- Successful dispatches update `status = "DISPATCHED"` and record `dispatched_at`.
- Failed dispatches are re-queued with incremented `retry_count`. When `retry_count > max_retries`, the event transitions to `FAILED` and is logged in `dead_letter_events`.

---

## 6. PostgreSQL Environment Status & Dialect Isolation

### Environment Status
- **PostgreSQL Server**: Not reachable on `localhost:5432`; `psql` binary is not installed on host.
- **Dialect Separation**: All integration and unit tests run against in-memory and temporary file-backed SQLite engines with foreign keys enforced (`PRAGMA foreign_keys=ON`).
- **PostgreSQL Code Paths**: High-concurrency constructs (`FOR UPDATE SKIP LOCKED`, `clock_timestamp()`, `SELECT FOR UPDATE`) are conditionally segregated using `dialect.name == "postgresql"`. They remain fully documented and syntactically structured for PostgreSQL production environments, but are not claimed as tested under a live PostgreSQL engine.

---

## 7. Verification & Full Test Suite Results

### 7.1 Worker Integration Test Suite (`tests/integration/test_m6_stage3_1_2_workers.py`)
All 9 new integration tests pass:
1. `test_successful_worker_execution_from_valid_snapshot`: PASSED
2. `test_snapshot_integrity_hash_mismatch_rejected`: PASSED
3. `test_snapshot_immutability_guard_blocks_updates`: PASSED
4. `test_stale_fencing_token_rejection_and_rollback`: PASSED
5. `test_lease_expiry_at_commit_time_rejected`: PASSED
6. `test_watchdog_renews_lease_successfully`: PASSED
7. `test_recovery_sweeper_reclaims_and_fails_after_retries`: PASSED
8. `test_outbox_relay_dispatches_events`: PASSED
9. `test_outbox_relay_routes_to_dead_letter_on_repeated_failure`: PASSED

### 7.2 Full Repository Regression Suite
All 120 tests across the PMIS repository passed with exit code 0:
```
============================ 120 passed in 11.26s =============================
```
- `tests/integration/test_m6_allocation_integration.py`: 15 passed
- `tests/integration/test_m6_stage2_2_corrections.py`: 12 passed
- `tests/integration/test_m6_stage3_1_2_workers.py`: 9 passed
- `tests/unit/test_database_foundation.py`: 14 passed
- `tests/unit/test_m6_inference_service.py`: 19 passed
- `tests/unit/test_matching_benchmarks.py`: 13 passed
- Allocation engine unit tests (`quota_policy`, `replacement`, `student_optimal_da`): 38 passed

---

## 8. Files Created & Modified in Stage 3.1.2

| File Path | Nature | Purpose |
| :--- | :--- | :--- |
| `src/workers/__init__.py` | New | Worker package initialization and public exports |
| `src/workers/exceptions.py` | New | Strongly-typed worker exception hierarchy |
| `src/workers/snapshot_validator.py` | New | Cryptographic SHA-256 validation & immutability event listeners |
| `src/workers/allocation_worker.py` | New | AllocationWorker daemon, snapshot deserialization, in-memory pipeline runner, atomic committer |
| `src/workers/lease_manager.py` | New | LeaseWatchdog heartbeat thread & RecoverySweeper crash detector |
| `src/workers/outbox_relay.py` | New | Transactional outbox batch processor, handler dispatcher, retry & DLQ manager |
| `tests/integration/test_m6_stage3_1_2_workers.py` | New | 9 integration tests covering worker lifecycle, fencing, leases, outbox, and immutability |
| `docs/M6_STAGE_3_1_2_WORKER_EXECUTION_REPORT.md` | New | Stage 3.1.2 completion report |

---

## 9. Conclusion & Strict Stop Enforcement

**PMIS M6 Stage 3.1.2 is COMPLETE.**

All worker, watchdog, sweeper, outbox relay, and snapshot immutability requirements have been implemented, tested, and validated. No regression occurred across any prior milestones.

**Strict Governance Stop Condition**:
- In accordance with the governance rules, execution is halted here.
- No HTTP routes, FastAPI applications, authentication handlers, WebSocket/SSE endpoints, or frontend UI components have been created.
- Awaiting user review and formal authorization before proceeding to **Stage 3.1.3: REST API Endpoints & Route Handlers**.
