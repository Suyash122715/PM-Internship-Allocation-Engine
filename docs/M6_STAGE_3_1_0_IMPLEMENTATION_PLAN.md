# PMIS M6 Stage 3.1.0 — Backend Implementation Plan

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Milestone:** M6 Stage 3.1.0 — Architecture Implementation Plan  
**Parent Specifications:** [M6 Stage 3.0](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/M6_STAGE_3_0_API_PERSISTENCE_ARCHITECTURE.md), [M6 Stage 3.0.1](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/M6_STAGE_3_0_1_ARCHITECTURE_RISK_RESOLUTION.md), [M6 Stage 3.0.2](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/M6_STAGE_3_0_2_REPRODUCIBILITY_PRIVACY_FENCING_REVIEW.md), and [M6 Stage 3.0.3](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/M6_STAGE_3_0_3_FINAL_PROTOCOL_CLARIFICATION.md)  
**Status:** Approved Implementation Plan  
**Author:** AI Systems Architecture & Core Algorithms Team  
**Date:** November 25, 2026  

---

## 1. Executive Summary & Repository Audit

### 1.1 Repository Structure & Reusable Components Audit
A comprehensive inspection of the existing codebase confirms the presence of production-ready inference and allocation engine components in `src/`:

```
c:\Users\suyas\OneDrive\Desktop\pmis\src
├── allocation/
│   ├── deferred_acceptance.py      # Core Gale-Shapley Candidate-Proposing DA Engine
│   ├── eligibility.py              # Statutory Eligibility Verification Engine
│   ├── explanations.py             # Decision Explanation Narrative Generator
│   ├── internship_priority.py      # Objective Employer Priority Scoring & CRC32 Tie-Breaker
│   ├── preference_builder.py       # Candidate Preference List Constructor
│   ├── quota_policy.py             # Open-Merit-First Category Quotas & Choice Function
│   ├── replacement.py              # Case B Vacancy Conversion & De-Reservation Manager
│   ├── schemas.py                  # Domain Dataclasses (CandidateProfile, MatchResult, etc.)
│   ├── service.py                  # IntegratedAllocationService (Option A Orchestration)
│   ├── validators.py               # AllocationValidator (Quotas, Stability, Blocking Pairs)
│   └── benchmarks/                 # Baseline Matching Benchmarks (FCFS, Greedy, etc.)
├── models/
│   └── inference_service.py        # CompatibilityScoringService (EXP-09 CatBoost Wrapper)
├── preprocessing/
│   └── preprocessor.py             # Canonical Feature Preprocessor Wrapper
└── evaluation/
    ├── evaluator.py                # Model Metric Evaluator
    └── ranking_metrics.py          # NDCG, Top-k Precision, and Cutoff Evaluators
```

### 1.2 Identified Architectural Gap
While the core computational pipeline (`CompatibilityScoringService` + `IntegratedAllocationService`) is fully operational and verified by 97 tests, the system lacks:
1. **Persistence Foundation:** No relational database schema, ORM entity models, or connection management.
2. **Snapshot Storage:** No mechanism to freeze input candidates, listings, and scenarios into immutable versioned run snapshots.
3. **Execution State Machine:** No database tracking of run status (`PENDING`, `QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`) with monotonic fencing tokens and lease heartbeats.
4. **Result Storage:** No relational tables storing final matchings $\mu(c)$, 4-decimal compatibility scores, validation reports, explanations, or timing metrics.
5. **Transactional Outbox:** No database-backed event table enabling reliable asynchronous dispatch and recovery.

---

## 2. Resolution of Deferred Architectural Choices

The five unresolved decisions documented in Stage 3.0.3 are formally resolved for Stage 3.1 as follows:

### 2.1 Choice 1: Message Broker / Task Dispatch
- **Decision:** **PostgreSQL Transactional Outbox with `FOR UPDATE SKIP LOCKED` (Lean Phase 1 Architecture).**
- **Rationale:**
  1. *ACID Atomicity:* Inserting the run record and its dispatch event occurs in a single transaction. It is mathematically impossible for a run to be created without an outbox event.
  2. *Operational Simplicity:* Eliminates external broker dependencies (Redis, RabbitMQ, Celery). Uses existing PostgreSQL instances with zero operational overhead.
  3. *Concurrency & Safety:* Native `FOR UPDATE SKIP LOCKED` enables multiple workers to claim tasks concurrently without race conditions.
  4. *Reliability:* Built-in lease timeouts and sweeper recovery handle crashed workers cleanly.

### 2.2 Choice 2: Explanation Processing Pipeline
- **Decision:** **Inline Synchronous Generation within Allocation Worker.**
- **Rationale:**
  1. *Low Latency Overhead:* Benchmark profiling in Stage 2.1 demonstrated that `ExplanationGenerator` processes 1,000 candidates in ~1.2 seconds using vectorized in-memory templating.
  2. *Transactional Integrity:* Writing allocations and candidate explanations in the same atomic commit ensures that any completed run provides immediate, complete auditability for all applicants without requiring eventual-consistency background jobs.

### 2.3 Choice 3: Client Status Protocol
- **Decision:** **HTTP Polling with Idempotent Status Endpoint (`GET /api/v1/runs/{run_id}`).**
- **Rationale:**
  1. *Stateless Infrastructure:* Compatible with standard HTTP/2 reverse proxies, load balancers, and AWS/GCP serverless gateways without requiring sticky sessions.
  2. *Client Simplicity:* Frontends poll every 2 seconds with exponential backoff.
  3. *Decoupled State:* Eliminates websocket connection tracking and state synchronization across multiple backend API replicas.

### 2.4 Choice 4: Database Migration Framework
- **Decision:** **Alembic (SQLAlchemy-native migrations).**
- **Rationale:**
  1. *Installed & Verified:* `alembic 1.18.5` and `SQLAlchemy 2.0.51` are already installed and tested in the environment.
  2. *Python Ecosystem Integration:* Seamlessly integrates with pytest fixtures, declarative base models, and SQLite/PostgreSQL schema generation.
  3. *Auditability:* Every schema evolution is strictly versioned in source-controlled revision files.

### 2.5 Choice 5: Telemetry and Monitoring Infrastructure
- **Decision:** **Structured JSON Logging with `PipelineTimingMetrics` + Database Metrics.**
- **Rationale:**
  1. *Standard Library Portability:* Emits structured JSON log lines containing correlation IDs (`run_id`, `worker_id`, `fencing_token`).
  2. *High-Resolution Profiling:* Persists high-resolution timing breakdowns (feature extraction, CatBoost scoring, preference building, DA matching, validation, explanations) directly to `allocation_runs.timing_metrics`.
  3. *Zero Infrastructure Lock-in:* Consumable by any cloud logging collector (CloudWatch, Datadog, ELK).

---

## 3. Strict Architecture & Transaction Constraints

In adherence to Stage 3.0.3 specifications, Stage 3.1 enforces:

1. **Option A Scoring Contract:** Score all stated choices first using EXP-09; then apply the hard statutory eligibility filter before constructing preference lists.
2. **Frozen Input Snapshots:** Raw input data is serialized into JSON with a SHA-256 integrity hash and persisted to `allocation_snapshots`. Canonical files remain untouched.
3. **In-Memory Worker Isolation:** No intermediate calculations are written to database tables. Database state remains clean until the final atomic commit.
4. **Single-Transaction Atomic Commit:**
   ```sql
   BEGIN;
   -- 1. Fencing and wall-clock assertion
   UPDATE allocation_runs
   SET status = 'COMPLETED', completed_at = clock_timestamp(), timing_metrics = :metrics
   WHERE run_id = :run_id AND fencing_token = :token AND leased_until > clock_timestamp();
   -- Application Guard: if cursor.rowcount != 1 -> ROLLBACK and abort
   -- 2. Insert all results, scores, validations, explanations, and outbox event
   COMMIT;
   ```
5. **PostgreSQL `clock_timestamp()` Wall-Clock Semantics:** Wall-clock evaluation must be used instead of `NOW()` to avoid transaction-start timestamp freezing.
6. **Statutory Pseudonymization:** HMAC-SHA256 candidate masking is treated strictly as technical pseudonymization. The term "anonymization" is formally prohibited.

---

## 4. Implementation Phasing Strategy

```
┌────────────────────────────────────────────────────────────────────────┐
│                   STAGE 3.1 BACKEND IMPLEMENTATION                     │
├───────────────────────────────────┬────────────────────────────────────┤
│ Stage 3.1.0: Implementation Plan  │ Design specification (THIS STEP).  │
├───────────────────────────────────┼────────────────────────────────────┤
│ Stage 3.1.1: Database Foundation  │ SQLAlchemy Models, Alembic Config, │
│              (AUTHORIZED NOW)     │ Repository Layer, Unit Tests.      │
├───────────────────────────────────┼────────────────────────────────────┤
│ Stage 3.1.2: Worker & Outbox      │ Worker Daemon, Lease Watchdog,     │
│              (Future Increment)   │ Sweeper, Outbox Relay Daemon.      │
├───────────────────────────────────┼────────────────────────────────────┤
│ Stage 3.1.3: API Endpoints        │ FastAPI Routes, Pydantic Schemas,  │
│              (Future Increment)   │ Run Orchestration, E2E Tests.      │
└───────────────────────────────────┴────────────────────────────────────┘
```

---

## 5. Stage 3.1.1 Detailed Scope & Deliverables

Stage 3.1.1 implements the **Database Foundation** without introducing API routes or background worker processes:

### 5.1 Components to Implement

1. **`src/database/config.py`:**
   - Database connection settings (`DatabaseSettings`).
   - Engine factory supporting PostgreSQL (`postgresql+psycopg://` / `postgresql+asyncpg://`) and SQLite (`sqlite:///:memory:` / file) with foreign-key enforcement.
   - Scoped session maker using SQLAlchemy 2.0.
2. **`src/database/models.py`:**
   - Declarative base and SQLAlchemy ORM models:
     - `AllocationRun`: Primary execution entity (`run_id`, `status`, `fencing_token`, `worker_id`, `leased_until`, `heartbeat_at`, `timing_metrics`).
     - `AllocationSnapshot`: Immutable input snapshot (`snapshot_id`, `run_id`, `candidate_data`, `internship_data`, `scenario_data`, `input_sha256`).
     - `AllocationResult`: Matching outcome (`result_id`, `run_id`, `candidate_id`, `internship_id`, `allocated_category`, `is_reassigned`).
     - `CompatibilityScoreRecord`: Stated choice score (`score_id`, `run_id`, `candidate_id`, `internship_id`, `compatibility_score`, `raw_score`, `is_eligible`).
     - `ValidationReportRecord`: Mathematical validation metrics (`report_id`, `run_id`, `is_valid`, `is_stable`, `blocking_pair_count`).
     - `CandidateExplanationRecord`: Decision narrative (`explanation_id`, `run_id`, `candidate_id`, `narrative`, `reasons`).
     - `OutboxEvent`: Transactional outbox event (`event_id`, `run_id`, `event_type`, `payload`, `status`, `leased_until`, `retry_count`).
     - `DeadLetterEvent`: Terminal failure log (`event_id`, `run_id`, `failure_reason`, `retry_attempts`).
3. **`src/database/repository.py`:**
   - `AllocationRepository`: Encapsulates atomic run creation, conditional fencing update, atomic multi-table result commit, and query methods.
   - `OutboxRepository`: Encapsulates claiming pending outbox events via `FOR UPDATE SKIP LOCKED` and marking dispatched.
4. **`alembic/` Migration Environment:**
   - `alembic.ini`: Configuration file pointing to `src/database/models.py`.
   - `alembic/env.py`: Environment configuration importing models for autogenerate.
   - `alembic/versions/001_initial_schema.py`: Initial schema creation script.
5. **`tests/unit/test_database_foundation.py`:**
   - Model instantiation and validation unit tests.
   - Database foreign key and uniqueness constraint tests.
   - Atomic conditional update with zero-row rollback verification.
   - Snapshot SHA-256 verification tests.

---

## 6. Verification & Acceptance Criteria for Stage 3.1.1

1. **Baseline Pre-Check:**
   - Git status recorded.
   - All 7 protected SHA-256 hashes verified intact.
   - All 97 existing tests pass.
2. **Implementation Quality:**
   - Clean, modular Python code in `src/database/`.
   - SQLAlchemy 2.0 syntax (`Mapped`, `mapped_column`, type annotations).
   - Compatibility with both PostgreSQL and SQLite (with JSON emulation).
3. **Testing Standards:**
   - New unit tests in `tests/unit/test_database_foundation.py` pass 100%.
   - Full regression suite (97 existing tests + new unit tests) passes 100%.
   - Zero test failures, zero warnings promoted to errors.
4. **Protected Artifact Post-Check:**
   - All 7 protected hashes re-verified bitwise identical.
5. **Strict Stop Condition:**
   - No API routes implemented.
   - No worker processes started.
   - Halt and await formal authorization.
