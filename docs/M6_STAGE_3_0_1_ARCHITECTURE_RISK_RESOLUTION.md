# PMIS M6 Stage 3.0.1 — Architecture Risk Resolution & Specification Addendum

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Milestone:** M6 Stage 3.0.1 — Architecture Risk Resolution  
**Parent Specification:** M6 Stage 3.0 API & Persistence Architecture Design (`docs/M6_STAGE_3_0_API_PERSISTENCE_ARCHITECTURE.md`)  
**Status:** Approved Design Refinement Addendum (Design-Only Stage)  
**Author:** AI Systems Architecture & Core Algorithms Team  
**Date:** November 24, 2026  

---

## 1. Executive Summary & Resolved Architecture Decisions

Stage 3.0 provided the structural baseline for API contracts, relational persistence, and execution lifecycle. This addendum directly addresses the technical risks, concurrency hazards, failure windows, and operational complexities identified during review of the initial design.

### Key Resolved Architecture Decisions

| Area | Initial Stage 3.0 Proposal | Refined Stage 3.0.1 Decision | Architectural Justification |
|:---|:---|:---|:---|
| **Distributed Locking** | Simple Redis TTL key (`SET NX EX`) | **PostgreSQL Advisory Locks + Monotonically Increasing Fencing Tokens** | Eliminates split-brain hazards and stale-worker overwrite risks (Martin Kleppmann critique) during long GC pauses or CPU bottlenecks. |
| **Task Dispatch** | Direct Celery dispatch post-commit | **Transactional Outbox Pattern** (`outbox_events` table) | Eliminates the failure window where an API crashes after DB commit but before task queuing, preventing orphaned runs. |
| **Technology Stack** | FastAPI + PostgreSQL + Celery + Redis | **Phased Adoption: FastAPI + PostgreSQL 16 (Phase 1)** | Eliminates 2 major infrastructure dependencies (Redis & Celery). PostgreSQL 16 natively handles ACID storage, outbox queuing (`SKIP LOCKED`), and advisory locks. Celery/Redis deferred to Phase 2. |
| **Reproducibility Tiers** | General "bitwise reproducibility" | **3-Tier Precision Contract** (Discrete $\mu(c)$, Numerical Scores, Bitwise Replay) | Establishes scientifically honest bounds: discrete matching is guaranteed across platforms; bitwise replay requires locked containerized environments. |
| **Explanation Execution** | Eager batch generation during matching | **Hybrid: On-Demand Lazy API Generation with Optional Batch** | Solves the CPU-bound explanation bottleneck during matching runs ($< 15$ ms matching vs 2–4 s explanations). |
| **Validation Terminology** | "Mathematical proof reports" | **Algorithmic Invariant & Stability Verification** | Distinguishes runtime empirical property audits from formal interactive theorem proofs (e.g. Coq/Lean). |
| **Privacy vs Auditability** | Raw snapshots in JSONB | **Cryptographic Pseudonymization at Rest** | Reconciles DPDP Act 2023 / GDPR right to erasure with government audit requirements for immutable allocation history. |

---

## 2. Distributed Locking & Stale-Worker Protection

### 2.1 Limitations of Simple TTL Locks
A naive TTL lock in Redis (e.g. `SET lock:scheme_run <token> NX EX 30`) fails under standard distributed systems failure modes:
1. **The Pause/Stall Hazard:** Worker 1 acquires the lock with a 30-second TTL. Worker 1 suffers an unexpected 35-second stall (operating system page fault, swap thrashing, garbage collection, or heavy CatBoost C++ parallel thread contention).
2. **Premature Expiration:** At second 30, Redis expires the lock key.
3. **Double Execution:** Worker 2 acquires the released lock key and begins processing.
4. **Stale Overwrite:** At second 36, Worker 1 wakes up, completes its calculation, and writes its allocation results to the database, overwriting Worker 2's results and violating mutual exclusion.

```
Worker 1: [---Acquires Lock (TTL=30s)---] ... [STALL: GC / CPU] ... [Wakes Up] -> [STALE WRITE!]
Worker 2:                                     [Acquires Lock]  -> [Valid Computation] -> [Overwritten!]
Time:     0s----------------------------------30s-----------------36s------------------------->
```

### 2.2 Fencing Token Protocol
To guarantee absolute safety under any failure or delay condition, PMIS implements **fencing tokens**:

1. **Monotonically Increasing Generation Counter:**
   Every lock acquisition or lease renewal increments a global, strictly monotonic integer $F$ ($F_{k+1} > F_k$) backed by a PostgreSQL sequence (`allocation_fencing_seq`).
2. **Transactional Write Enforcement:**
   When a worker writes final allocation results, it includes its acquired fencing token:
   ```sql
   UPDATE allocation_runs
   SET status = 'COMPLETED',
       completed_at = NOW(),
       ...
   WHERE run_id = :run_id
     AND fencing_token = :worker_fencing_token;
   ```
   If Worker 1 stalled and Worker 2 was granted lease with fencing token $F_2 > F_1$, Worker 1's write matches zero rows and rolls back immediately. Worker 1 is mathematically prevented from corrupting the database.

---

### 2.3 Locking Protocol Specification

#### Lock Acquisition
Workers acquire an execution lease directly in PostgreSQL via a dedicated lease table:
```sql
UPDATE allocation_run_leases
SET owner_token = :worker_uuid,
    fencing_token = nextval('allocation_fencing_seq'),
    leased_until = NOW() + INTERVAL '30 seconds',
    heartbeat_at = NOW()
WHERE target_resource = :resource_key
  AND (leased_until < NOW() OR owner_token IS NULL)
RETURNING fencing_token, leased_until;
```
- **Safe Compare-and-Release:** Releasing the lock requires matching both `target_resource` and `owner_token`.
- **Heartbeat & Lease Renewal:** The worker spawns a lightweight background watchdog thread that executes an update (`leased_until = NOW() + INTERVAL '30 seconds'`) every 10 seconds while the computation is active.
- **Worker Crash Recovery:** If a worker terminates abnormally (SIGKILL, out-of-memory), the watchdog ceases; the lease naturally expires after 30 seconds. No manual operator intervention is needed.
- **Lock Granularity:**
  - **Per-Scheme / Per-Cohort Partitioning:** Locking is scoped to `target_resource = 'scheme:' || scheme_id || ':cohort:' || cohort_id`.
  - **Independent Concurrency:** Completely disjoint cohorts (e.g., Technical Internships in Karnataka vs Non-Technical Internships in Gujarat) execute concurrently without lock contention.
  - **Intra-Cohort Exclusivity:** Runs targeting overlapping candidates or internship capacities are strictly mutually exclusive.

---

## 3. Reliable Task Dispatch: The Transactional Outbox Pattern

### 3.1 The Dual-Write Failure Window
In naive asynchronous architectures, the application attempts two writes to different systems:
1. `db.commit()` (PostgreSQL commits the new allocation run).
2. `task.delay()` (Task is published to broker).

If the API process crashes, loses power, or suffers a network timeout to the message broker between steps 1 and 2, the run is permanently stuck in `PENDING` in PostgreSQL, but no worker will ever process it.

```
Client -> [POST /runs] -> FastAPI
                             |
                  (Step 1: DB Commit)
                             v
                        PostgreSQL (Run created: PENDING)
                             |
                    [CRASH / NETWORK DROP]  <-- THE FAILURE WINDOW
                             |
                  (Step 2: Broker Publish - NEVER HAPPENS)
                             v
                          Broker (Orphaned Run!)
```

---

### 3.2 Transactional Outbox Implementation
PMIS resolves this failure window by executing both writes within a **single atomic PostgreSQL transaction**:

```sql
BEGIN;

-- 1. Create Allocation Run record
INSERT INTO allocation_runs (run_id, status, scheme_id, ...)
VALUES (:run_id, 'PENDING', :scheme_id, ...);

-- 2. Create Input Snapshot
INSERT INTO allocation_run_snapshots (run_id, input_manifest_hash, ...)
VALUES (:run_id, :snapshot_hash, ...);

-- 3. Create Outbox Dispatch Event in the SAME transaction
INSERT INTO outbox_events (event_id, event_type, aggregate_id, payload, status)
VALUES (
    gen_random_uuid(),
    'ALLOCATION_RUN_REQUESTED',
    :run_id,
    jsonb_build_object('run_id', :run_id, 'scheme_id', :scheme_id),
    'PENDING'
);

COMMIT;
```

### 3.3 Outbox Relay & Idempotent Worker Processing

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Scheme Administrator
    participant API as FastAPI Gateway
    participant DB as PostgreSQL (Runs + Outbox)
    participant Relay as Outbox Relay Daemon
    participant Worker as Execution Worker Process

    Admin->>API: POST /api/v1/allocations/runs (Idempotency-Key)
    API->>DB: ATOMIC TX: Insert Run(PENDING) + Outbox(PENDING)
    DB-->>API: TX Committed
    API-->>Admin: 202 Accepted (run_id, status=QUEUED)

    loop Every 500ms
        Relay->>DB: SELECT FOR UPDATE SKIP LOCKED FROM outbox_events WHERE status='PENDING'
        DB-->>Relay: Outbox Event Row
        Relay->>Worker: Dispatch Execution Job (run_id)
        Relay->>DB: UPDATE outbox_events SET status='DISPATCHED'
    end

    Worker->>DB: ATOMIC CLAIM: UPDATE allocation_runs SET status='RUNNING' WHERE status='PENDING'
    Note over Worker: Compute Scores (EXP-09) & Run Quota DA
    Worker->>DB: ATOMIC PUBLICATION: Insert Results + UPDATE status='COMPLETED'
```

1. **At-Least-Once Delivery:** The relay daemon polls `outbox_events` using `SELECT ... FOR UPDATE SKIP LOCKED`. If the relay crashes after dispatching, the event remains pending and will be re-polled by another worker.
2. **Idempotent Worker Claim:** When a worker receives a `run_id`, it executes an atomic transition:
   ```sql
   UPDATE allocation_runs
   SET status = 'RUNNING',
       started_at = NOW(),
       worker_id = :worker_id
   WHERE run_id = :run_id
     AND status IN ('PENDING', 'QUEUED')
   RETURNING run_id;
   ```
   If a duplicate delivery occurs, the query returns 0 rows; the duplicate job terminates immediately without re-running matching.
3. **Pending Run Sweeper:** A background sweeper checks for runs stuck in `PENDING` for $> 60$ seconds (e.g. if relay was down) and re-enqueues them automatically.

---

## 4. Allocation Run State Machine

The lifecycle of an allocation run is modeled as a strictly verified finite state machine:

```
               ┌────────────────┐
               │    (Start)     │
               └───────┬────────┘
                       │ POST /runs (Atomic Outbox TX)
                       v
                 [  PENDING  ]
                       │ Outbox Relay dispatches
                       v
                 [  QUEUED   ] ────────────── (Admin Cancel) ─────────────┐
                       │ Worker claims via atomic UPDATE                  │
                       v                                                  │
                 [  RUNNING  ]                                            │
                       │ Worker updates progress: SCORING                 │
                       v                                                  │
                 [  SCORING  ] ────────────── (Fatal Error) ──────────────┤
                       │ Worker updates progress: MATCHING                │
                       v                                                  │
                 [ MATCHING  ] ────────────── (Fatal Error) ──────────────┤
                       │ Worker updates progress: VALIDATING              │
                       v                                                  │
                [ VALIDATING ] ────────────── (Fatal Error) ──────────────┤
                       │ Worker updates progress: EXPLAINING              │
                       v                                                  │
                [ EXPLAINING ] ────────────── (Fatal Error) ──────────────┤
                       │                                                  │
                       v (Atomic Transaction Commit)                      │
                [ COMPLETED  ]                                            v
                 (Immutable)                                         [ FAILED ] / [ ABORTED ]
```

### Legal State Transitions Matrix

| Initial State | Target State | Trigger / Condition | Enforced By |
|:---|:---|:---|:---|
| *(None)* | `PENDING` | `POST /api/v1/allocations/runs` committed with outbox event. | API Handler |
| `PENDING` | `QUEUED` | Outbox relay successfully passes job to execution queue. | Outbox Relay |
| `QUEUED` | `RUNNING` | Worker claims task and acquires initial lease + fencing token. | Worker (`UPDATE WHERE`) |
| `RUNNING` | `SCORING` | Worker initiates Option A vectorized batch scoring. | Worker Heartbeat |
| `SCORING` | `MATCHING` | Scoring completed; Quota Deferred Acceptance initiated. | Worker Heartbeat |
| `MATCHING` | `VALIDATING` | Matching completed; Invariant & Stability audit initiated. | Worker Heartbeat |
| `VALIDATING` | `EXPLAINING` | Validation passed; Explanation narratives initiated. | Worker Heartbeat |
| `EXPLAINING` | `COMPLETED` | Results atomically committed to database. | Worker Final Commit |
| *Any non-terminal* | `FAILED` | Unhandled exception or maximum lease retries exceeded. | Worker Error Handler |
| `PENDING`, `QUEUED` | `ABORTED` | Explicit administrative cancellation prior to matching. | Admin API |

---

## 5. Provenance & Reproducibility Tiers

Claims of "bitwise reproducibility" in machine learning systems frequently break across heterogeneous hardware due to floating-point optimizations, SIMD register vectorization, and compiler differences. PMIS establishes **three distinct reproducibility tiers**:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                       REPRODUCIBILITY TIERS                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│ Tier 1: Discrete Allocation Invariance (μ(c) Identity)                       │
│ - Guaranteed across ALL supported operating systems and CPU architectures.  │
│ - Deferred Acceptance operates on ordinal rankings. Relative orderings are  │
│   preserved despite micro-epsilon floating-point rounding differences.       │
├─────────────────────────────────────────────────────────────────────────────┤
│ Tier 2: Calibrated Compatibility Score Invariance (S_ij to 4 Decimals)      │
│ - Guaranteed across all standard x86_64 / aarch64 Python 3.12 environments. │
│ - CatBoost tree leaf evaluations rounded to 4 decimals (round(score, 4)).    │
├─────────────────────────────────────────────────────────────────────────────┤
│ Tier 3: Bitwise-Identical Output Invariance (Binary Float Identity)          │
│ - Guaranteed EXCLUSIVELY inside the certified Docker container image.        │
│ - Requires identical glibc, CatBoost C++ binary build, and fixed CPU flags. │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Complete Auditor Replay Manifest Requirements
To reconstruct any historical allocation run, the database records an immutable provenance manifest:
1. **Model Digest:** SHA-256 of `model.cbm` (`f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9`).
2. **Preprocessor Digest:** SHA-256 of `preprocessor.joblib` (`00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c`).
3. **Feature Contract Digest:** SHA-256 of the canonical JSON string specifying the exact 12 approved features and order.
4. **Input Snapshot Digest:** SHA-256 digest over the canonical, deterministically sorted JSON of all input candidates, listings, and preferences.
5. **Effective Post-Case-B Quotas:** Complete record of original and converted quotas.
6. **Execution Metadata:**
   - Python version (e.g. `3.12.6`).
   - CatBoost version (`1.2.10`).
   - Platform architecture (`x86_64`).
   - Master tie-breaking seed (`42`).
   - Allocation algorithm version (`M3.2_QUOTA_DA`).
   - Container image digest (`sha256:pmis-engine@...`).

---

## 6. Refined API Contracts & Security Boundaries

### 6.1 Algorithmic Validation vs Formal Mathematical Proofs
- **Correction:** The endpoint `GET /api/v1/allocations/runs/{run_id}/validation` is officially designated an **Algorithmic Invariant and Stability Audit Report**, *not* a formal interactive theorem proof.
- **Audited Properties:** It verifies four empirical mathematical properties:
  1. Candidate Uniqueness ($\sum_j \mu_{ij} \le 1$).
  2. Internship Capacity Enforcement ($|\mu(j)| \le C_j$).
  3. Statutory Eligibility Compliance ($c \in \mu(j) \implies \text{eligible}(c, j)$).
  4. Quota Stability / Absence of Blocking Pairs ($|\text{BlockingPairs}| == 0$).

### 6.2 Explanation Generation Strategy: Hybrid On-Demand
In Stage 2, natural-language explanation generation was identified as a CPU-bound bottleneck ($> 80\%$ of runtime for large cohorts).
- **Refined Contract:**
  1. **Batch Pipeline Matching:** Can execute with `generate_explanations=False`, completing allocation matching in **$< 15$ ms**.
  2. **On-Demand Candidate Generation:** When an applicant calls `GET /candidates/{id}/explanation`, the explanation narrative is generated dynamically from the persisted run snapshot and match result in **$< 2$ ms**.
  3. **Batch Pre-Generation (Optional):** Admins may specify `generate_explanations=True` if full export archives are required.

### 6.3 Access Control & Privacy Boundaries

```mermaid
graph TD
    subgraph "APPLICANT Role"
        A1[View Own Profile: /candidates/me]
        A2[Submit Preferences: /preferences]
        A3[View Own Result & Explanation: /runs/.../candidates/me/explanation]
    end

    subgraph "EMPLOYER Role"
        E1[Manage Own Listings: /internships]
        E2[View Assigned Cohort: /runs/.../results?my_internships]
        E3[Cannot View: Competitor Listings, Unallocated Applicants, Applicant Income]
    end

    subgraph "SCHEME_ADMIN Role"
        S1[Trigger Runs: /allocations/runs]
        S2[Configure Scenarios: /scenarios]
        S3[Full System Results & Diagnostics]
    end

    subgraph "SYSTEM_AUDITOR Role"
        AU1[Read-Only Access to Snapshots & Provenance]
        AU2[View Validation Reports & Audit Logs]
        AU3[Cannot Mutate Data or Trigger Runs]
    end
```

---

## 7. Persistence Integrity & Data Privacy Compliance

### 7.1 Immutability Enforcement
Once an allocation run transitions to `COMPLETED`:
- **Database Triggers:** A PostgreSQL trigger blocks `UPDATE` or `DELETE` on all associated child records:
  ```sql
  CREATE OR REPLACE FUNCTION enforce_run_immutability()
  RETURNS TRIGGER AS $$
  BEGIN
      IF (SELECT status FROM allocation_runs WHERE run_id = OLD.run_id) = 'COMPLETED' THEN
          RAISE EXCEPTION 'Allocation run % is COMPLETED and immutable.', OLD.run_id;
      END IF;
      RETURN OLD;
  END;
  $$ LANGUAGE plpgsql;

  CREATE TRIGGER trg_protect_allocation_results
  BEFORE UPDATE OR DELETE ON allocation_results
  FOR EACH ROW EXECUTE FUNCTION enforce_run_immutability();
  ```

### 7.2 Right to Erasure (DPDP Act 2023 / GDPR) vs Historical Auditability
When a candidate requests statutory profile deletion:
1. **Live Operational Tier:** Profile in `candidates` and `candidate_preferences` is hard-deleted.
2. **Historical Allocation Snapshot Tier:** Government auditing rules require proving why candidates were selected or rejected for public funds.
3. **Cryptographic Pseudonymization Solution:**
   - Candidate Personally Identifiable Information (name, email, phone, Aadhaar hash, exact income) inside `allocation_run_snapshots` is replaced with an HMAC token:
     $$\text{PseudoID} = \text{HMAC-SHA256}(\text{candidate\_id}, \text{secret\_audit\_salt})$$
   - Educational tier floor, skill match score, social category, and compatibility score are retained.
   - The matching outcome remains $100\%$ mathematically verifiable without retaining unmasked personal identifiers.

---

## 8. Technology Recommendation Reassessment

### 8.1 Critical Evaluation of the Proposed Stack

| Technology | Role in Initial Proposal | Necessity Assessment | Recommended Action |
|:---|:---|:---|:---|
| **FastAPI** | REST API Gateway | **Essential:** Fast, async-ready, native OpenAPI / Pydantic v2 validation. | Retain for all stages. |
| **PostgreSQL 16** | Relational Database | **Essential:** Rock-solid ACID transactions, JSONB snapshots, row-level locking. | Retain as central persistence backbone. |
| **Redis 7** | Broker & Distributed Lock | **Avoidable in Initial Deployment:** Introduces network split hazards, memory management overhead, and Redlock edge cases. | **Eliminate from Phase 1.** PostgreSQL advisory locks and outbox queues handle coordination natively. |
| **Celery** | Distributed Task Worker | **Avoidable in Initial Deployment:** Heavy multiprocessing quirks, serialization overhead, and complex monitoring. | **Eliminate from Phase 1.** Use lightweight standalone Python worker daemon polling PostgreSQL outbox. |

### 8.2 Recommended Phased Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                    PHASE 1: LEAN PRODUCTION STACK                           │
│                 (Zero Redis, Zero Celery Dependencies)                      │
├─────────────────────────────────────────────────────────────────────────────┤
│  1. Web API Layer: FastAPI running under Uvicorn.                           │
│  2. Coordination & Storage: PostgreSQL 16                                   │
│     - ACID Data Tables & Immutable Snapshots.                               │
│     - Transactional Outbox (outbox_events).                                 │
│     - Queue Mechanism: SELECT ... FOR UPDATE SKIP LOCKED.                   │
│     - Distributed Locking: pg_try_advisory_lock + Fencing Tokens.           │
│  3. Worker Layer: Native Python Background Worker Service                   │
│     - Polls PostgreSQL outbox_events table.                                 │
│     - Runs isolated synchronous pipeline inside run_scope().                │
│     - Single atomic commit for final results.                               │
└─────────────────────────────────────────────────────────────────────────────┘
                                      │
                                      ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                 PHASE 2: DISTRIBUTED SCALE-OUT EXTENSION                    │
│            (Adopt ONLY When Multi-Tenant Workload Demands It)                │
├─────────────────────────────────────────────────────────────────────────────┤
│  - Introduce Redis 7 when API read traffic requires distributed caching.    │
│  - Introduce Celery / ARQ when horizontal multi-node workers are required.  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 9. Existing Implementation Follow-Ups

The following engineering refinements identified during Stage 2.2 and Stage 2.3 audits are preserved as mandatory implementation tasks for Stage 3.1:

1. **Explicit Identity vs Truthiness Fallback:**  
   In `src/allocation/validators.py` and `service.py`, replace:
   ```python
   # Existing truthiness check (conflates {} with None):
   effective_internships = result.active_internships if result.active_internships else internships
   ```
   with explicit identity verification:
   ```python
   # Refined check:
   effective_internships = result.active_internships if result.active_internships is not None else internships
   ```
2. **Stateless `DeReservationManager`:**  
   Remove `self.last_active_internships` instance attribute from `DeReservationManager`. Return `effective_internships` directly in the returned tuple and `MatchResult.active_internships`.
3. **Preserve Run-Scoped ContextVar Cache:**  
   Retain `with scoring_service.run_scope():` in worker execution. Workers must remain synchronous to prevent `asyncio.create_task` context shallow-copying.
4. **Preserve 12-Feature Contract & Statutory Firewall:**  
   Maintain strict Option A scoring order and complete exclusion of demographic attributes from feature vectors.
5. **Horizontal Reservation Milestone Gate:**  
   Horizontal reservations (women, PwD) remain unoperationalized until a formal policy and algorithm design milestone is separately authorized.

---

## 10. Remaining Risks & Unresolved Decisions

1. **Storage Growth of Snapshots:**  
   Compressing 10,000 candidate profiles and 25,000 preferences as JSONB takes $\approx 5$ MB per run. If hundreds of simulation runs are conducted, database size could grow rapidly.  
   *Mitigation:* In Stage 3.2, support storing cold snapshots as Parquet blobs on local disk / S3 referenced by SHA-256 hash.
2. **Long-Running Run Cancellation:**  
   If an administrator calls `POST /runs/{id}/abort` while matching is midway, an in-memory worker cannot be safely interrupted mid-round without risking corrupt state.  
   *Mitigation:* Worker checks `status == 'ABORTED'` between DA proposal rounds and cleanly exits if cancelled.

---

## 11. Strict Stop Condition Enforced

**Stage 3.0.1 is a design refinement addendum.**  
- Zero source code in `src/` has been modified.
- Zero database tables, migrations, or HTTP endpoints have been implemented.
- Zero dependencies have been installed.
- Execution is immediately halted. Awaiting formal user authorization for Stage 3.1.
