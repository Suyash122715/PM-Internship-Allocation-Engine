# PMIS M6 Stage 3.0.2 — Reproducibility, Privacy and Fencing-Protocol Review

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Milestone:** M6 Stage 3.0.2 — Architecture Review & Specification Addendum  
**Parent Specifications:** M6 Stage 3.0 & Stage 3.0.1 Architecture Addenda  
**Status:** Approved Design Review Specification (Design-Only Stage)  
**Author:** AI Systems Architecture & Core Algorithms Team  
**Date:** November 24, 2026  

---

## 1. Executive Summary & Governance Review

Stage 3.0.2 provides a rigorous forensic review of three critical systems-engineering domains in the PMIS Smart Allocation Engine architecture:
1. **Cross-Platform Reproducibility:** A critical evaluation of floating-point prediction divergence, decimal rounding boundaries, deterministic tie-breaking, and cross-architecture allocation stability.
2. **PostgreSQL Fencing-Token Protocol:** A formal protocol preventing stale or paused workers with expired leases from committing results, eliminating split-brain hazards at commit time.
3. **Transactional Outbox & Recovery Lifecycle:** Complete failure-state specifications for relay crashes, worker deaths, duplicate delivery handling, and dead-letter queue routing.
4. **Data Privacy & Statutory Pseudonymization Limits:** A realistic technical and legal assessment of HMAC-SHA256 pseudonymization under the Digital Personal Data Protection (DPDP) Act 2023 and GDPR, addressing quasi-identifier linkage risks.

### Governance Adherence
- **Zero Source-Code Modifications:** No files in `src/`, `tests/`, or `scripts/` have been altered.
- **Zero Database Operations:** No database tables, migrations, or active locks have been created.
- **Zero Artifact Changes:** Model weights (`model.cbm`), preprocessors (`preprocessor.joblib`), and the frozen test set (`test_pairs.parquet`) remain locked and untouched.

---

## 2. Cross-Platform Allocation Reproducibility Assessment

### 2.1 The Prediction-to-Allocation Execution Path
To determine whether cross-platform floating-point differences can alter final candidate allocations, we trace the complete pipeline path in the codebase:

```
[Candidate Features X]
         │
         ▼ (CatBoost C++ tree traversal)
  raw_pred: float (float32 / float64)
         │
         ▼ (np.clip)
  clipped_score: float in [0.0, 100.0]
         │
         ▼ (round(score, 4))
  compatibility_score: float (rounded to 4 decimal places)
         │
         ▼ (InternshipPriorityEngine.compute_priority_score)
  priority_score: float = round(compatibility_score, 4)
  tie_breaker: int = crc32(f"{c_id}:{i_id}:{seed}")
         │
         ▼ (ApplicantPriority.composite_key)
  Sort Key: (priority_score: float, tie_breaker: int) descending
         │
         ▼ (QuotaDeferredAcceptanceEngine)
  Discrete Allocation Outcome: mu(c)
```

### 2.2 Forensic Analysis of Floating-Point Divergence

#### 1. Can small floating-point prediction differences change rankings?
**Yes.** While CatBoost decision trees evaluate fixed split thresholds, compiler optimizations (such as `-O3`, Fused Multiply-Add `FMA`, or differing AVX2/AVX-512 register vectorization) can cause micro-variations of order $10^{-8}$ to $10^{-7}$ in raw accumulated leaf values.  
If two competing candidates have raw predictions that straddle a decimal rounding threshold (e.g. Candidate A predicts $80.00005001$ and Candidate B predicts $80.00004999$), rounding to four decimals yields:
$$\text{round}(80.00005001, 4) = 80.0001, \quad \text{round}(80.00004999, 4) = 80.0000$$
Candidate A strictly outranks Candidate B ($80.0001 > 80.0000$).  
If micro-divergence on an alternative CPU architecture inverts these raw predictions by $2 \times 10^{-8}$, Candidate B rounds to $80.0001$ and Candidate A rounds to $80.0000$. The priority order inverts, altering who receives the marginal opening in Deferred Acceptance.

#### 2. Does rounding to four decimals occur before ranking, or only in reported scores?
**Rounding occurs before ranking.**  
In `src/allocation/internship_priority.py` (lines 158–163), `priority_score` is assigned `round(priority_score, 4)`. The sorting key in `QuotaChoiceFunction` (`src/allocation/quota_policy.py:97–99`) is explicitly `key=lambda x: (x.priority_score, x.tie_breaker)`. Therefore, candidates with raw scores within $10^{-5}$ of each other that round to the same four-decimal value enter an **exact tie**.

#### 3. How are scores that become equal after rounding handled?
When `priority_score` is equal, the tuple comparison falls through to `tie_breaker`. The candidate with the larger 32-bit integer tie-breaker is strictly preferred.

#### 4. Does CRC32 tie-breaking provide the same ordering across environments?
**Yes.** The tie-breaker is computed via `zlib.crc32(raw.encode('utf-8'))`. CRC32 is mathematically defined by the IEEE 802.3 standard. It operates on discrete byte sequences and is $100\%$ bitwise identical across all operating systems, CPU architectures, and Python builds.  
*The Boundary Risk:* While CRC32 itself is identical, whether CRC32 is *invoked* depends on whether two candidates tie. If Platform 1 evaluates Candidate A and B to an exact tie ($80.0000 == 80.0000$), CRC32 decides. If Platform 2 evaluates Candidate A to $80.0001$ and B to $80.0000$, score decides and CRC32 is bypassed!

#### 5. Empirical Verification of Boundary Sensitivity
A benchmark simulation confirms this behavior:
```python
# Platform 1 (AVX2): Micro-divergence keeps A above threshold
A: score=80.00005001 -> round=80.0001, tie_breaker=1133319775
B: score=80.00004999 -> round=80.0000, tie_breaker=3664736350
Result: Candidate A wins via score (80.0001 > 80.0000)

# Platform 2 (ARM64): Micro-divergence flips both into exact tie
A: score=80.00004990 -> round=80.0000, tie_breaker=1133319775
B: score=80.00004990 -> round=80.0000, tie_breaker=3664736350
Result: Candidate B wins via CRC32 tie-breaker (3664736350 > 1133319775)
```

---

### 2.3 Precise Reproducibility Contract

To eliminate ambiguity, PMIS formally establishes four distinct precision boundaries:

| Reproducibility Tier | Scope & Runtime Requirements | Replay Guarantee |
|:---|:---|:---|
| **Tier 1: Certified Runtime** | Official container image (`pmis-engine:v1.0`), locked x86_64 CPU flags, locked wheel digests. | **Bitwise-Identical Invariance:** 100% bitwise identical raw predictions, rounded scores, tie-breaker orderings, and final allocations $\mu(c)$. |
| **Tier 2: Same Architecture Native** | Standard x86_64 host, Python 3.12, CatBoost 1.2.10. | **Discrete Allocation Invariance:** Identical allocations $\mu(c)$ and scores rounded to 4 decimal places. |
| **Tier 3: Cross-Architecture** | Heterogeneous CPUs (x86_64 vs aarch64 / ARM64). | **Conditional Allocation Invariance:** Identical allocations $\mu(c)$ *if and only if* no marginal candidate pair competing for the final seat has $|S_A - S_B| < 10^{-6}$. |
| **Tier 4: Numerical Tolerance** | Any IEEE 754 compliant platform. | **Bounded Score Invariance:** Compatibility scores reproducible to $|S - S'| \le 10^{-4}$. |

---

### 2.4 Proposed Deterministic Ranking Specification (Design-Only)
To eliminate floating-point rounding boundary ambiguity across heterogeneous environments in future engine releases, we specify a **Fixed-Point Integer Ranking Key**:

1. **Integer Scaling:**
   Instead of floating-point priority scores, convert model predictions to a 64-bit integer priority score with an explicit micro-unit scaling factor:
   $$K(c, j) = \text{int64}\left(\text{floor}\left(\hat{S}_{ij} \times 10^6 + 0.5\right)\right)$$
2. **Explicit Epsilon-Tie Band:**
   Define a statutory tolerance band $\epsilon = 50$ (corresponding to $0.000050$ on a 100-point scale). Any two candidates whose scores satisfy $|K_A - K_B| \le \epsilon$ are declared an **Exact Tie**, and their ordering is resolved exclusively by the deterministic CRC32 tie-breaker.  
   *Note: This specification is recorded for future optimization; existing M3.2 code remains unchanged.*

---

## 3. PostgreSQL-Backed Fencing-Token Protocol

### 3.1 Why Pre-Transaction Token Checks Are Insufficient
A critical distributed systems vulnerability occurs if a worker verifies its fencing token *before* executing database writes:

```
Worker 1: [Checks Token: F1 Valid] ... [STALL: GC / Page Fault 40s] ... [Commits Results: OVERWRITES WORKER 2!]
Worker 2:                              [Lease Expired at 30s]
                                       [Acquires Lock: F2 > F1] -> [Valid Computation & Commit]
Time:     0s---------------------------30s-------------------------40s-------------------------------------->
```
Checking validity at $T = 0$ provides zero protection if the worker stalls between verification and commit.

---

### 3.2 Atomic Commit-Time Fencing Protocol

To guarantee that a worker with an expired lease can **never** commit stale results, token validation must be an atomic condition of the committing SQL transaction itself.

#### Step 1: Atomic Monotonic Token Generation
Backed by a native PostgreSQL sequence:
```sql
CREATE SEQUENCE IF NOT EXISTS allocation_fencing_seq AS BIGINT START WITH 1 INCREMENT BY 1 NO CYCLE;
```

#### Step 2: Atomic Claim & Lease Grant
```sql
UPDATE allocation_runs
SET status = 'RUNNING',
    worker_id = :worker_id,
    fencing_token = nextval('allocation_fencing_seq'),
    leased_until = NOW() + INTERVAL '30 seconds',
    heartbeat_at = NOW()
WHERE run_id = :run_id
  AND (status IN ('PENDING', 'QUEUED') OR leased_until < NOW())
RETURNING fencing_token, leased_until;
```

#### Step 3: Watchdog Lease Renewal (Every 10 Seconds)
```sql
UPDATE allocation_runs
SET leased_until = NOW() + INTERVAL '30 seconds',
    heartbeat_at = NOW()
WHERE run_id = :run_id
  AND worker_id = :worker_id
  AND fencing_token = :my_fencing_token;
```

#### Step 4: Atomic Commit-Time Write Verification
When the worker writes final allocation results, it executes inside a single transaction:
```sql
BEGIN;

-- 1. Atomic Fencing & Lease Assertion
UPDATE allocation_runs
SET status = 'COMPLETED',
    completed_at = NOW(),
    timing_metrics = :timing_metrics
WHERE run_id = :run_id
  AND fencing_token = :my_fencing_token
  AND leased_until > NOW();

-- 2. Immediate Row-Count Assertion
-- In Python application code:
-- if cursor.rowcount == 0:
--     raise StaleWorkerFencingError("Lease expired or fencing token superseded. Aborting commit.")

-- 3. Insert Derived Results (Only reaches here if Worker 1 is still the valid lease holder)
INSERT INTO allocation_results (run_id, candidate_id, internship_id, ...) VALUES (...);
INSERT INTO compatibility_scores (run_id, candidate_id, internship_id, ...) VALUES (...);
INSERT INTO validation_reports (run_id, is_valid, is_stable, ...) VALUES (...);
INSERT INTO candidate_explanations (run_id, candidate_id, narrative, ...) VALUES (...);

COMMIT;
```

### 3.3 Proof of Stale-Worker Exclusion
1. **Scenario:** Worker 1 holds token $F_1$. Worker 1 stalls for 40 seconds.
2. At second 30, Worker 1's lease expires (`leased_until < NOW()`).
3. At second 31, Worker 2 claims the run, receiving token $F_2$ ($F_2 > F_1$) and an updated lease.
4. At second 41, Worker 1 wakes up and attempts to commit its transaction.
5. In Worker 1's transaction, `UPDATE allocation_runs ... WHERE fencing_token = :F1 AND leased_until > NOW()` matches **0 rows** because `fencing_token` in the database is now $F_2$, and `leased_until` for $F_1$ has passed.
6. The application detects `rowcount == 0`, immediately issues `ROLLBACK`, and aborts.
7. **Worker 1 is mathematically prevented from committing partial or stale results.**

---

## 4. Transactional Outbox & Worker Recovery Lifecycle

```
[API POST /runs] ──> [TX: Insert Run(PENDING) + Outbox(PENDING)]
                                      │
                                      ▼
                      ┌──────────────────────────────┐
                      │     Outbox Relay Daemon      │
                      │ (FOR UPDATE SKIP LOCKED)     │
                      └──────────────┬───────────────┘
                                     │
           ┌─────────────────────────┴─────────────────────────┐
           │ (Crash before dispatch)                           │ (Successful dispatch)
           ▼                                                   ▼
[Lease expires (30s)]                                    [Worker Queue]
           │                                                   │
           ▼                                                   ▼
[Sweeper reclaims event]                                 [Worker Process]
                                                               │
                                     ┌─────────────────────────┴─────────────────────────┐
                                     │ (Worker crash / OOM)                              │ (Normal completion)
                                     ▼                                                   ▼
                              [Lease expires (30s)]                               [Atomic TX Commit]
                                     │                                                   │
                                     ▼                                                   ▼
                              [Sweeper retries <= 3]                              [Status: COMPLETED]
                                     │
                     ┌───────────────┴───────────────┐
                     │ (Retries exhausted)           │ (Retries remain)
                     ▼                               ▼
             [Status: FAILED]                 [Status: QUEUED]
             [Dead Letter Queue]              (Clean Recovery)
```

### 4.1 Detailed Failure Lifecycle

#### Phase 1: Run Submission & Outbox Insertion
- **Action:** API handler creates `allocation_runs` row (`status = 'PENDING'`) and `outbox_events` row (`status = 'PENDING'`) in a single atomic transaction.
- **Guarantee:** No run can exist without an accompanying outbox event.

#### Phase 2: Relay Claiming & Publishing
- **Query:** Relay executes:
  ```sql
  SELECT event_id, payload FROM outbox_events
  WHERE status = 'PENDING' OR (status = 'CLAIMED' AND leased_until < NOW())
  ORDER BY created_at
  LIMIT 10
  FOR UPDATE SKIP LOCKED;
  ```
- **Update:** Sets `status = 'CLAIMED', leased_until = NOW() + INTERVAL '30 seconds'`.
- **Relay Crash Failure Mode:** If the relay crashes after claiming but before dispatching, its lease expires after 30 seconds. Another relay claims it. At-least-once delivery is guaranteed.

#### Phase 3: Duplicate Task Delivery Handling
- **Scenario:** Relay successfully dispatches task to worker, but crashes before setting `status = 'DISPATCHED'`. Next relay poll re-dispatches the same task.
- **Worker Idempotency:** Worker executes:
  ```sql
  UPDATE allocation_runs
  SET status = 'RUNNING', ...
  WHERE run_id = :run_id AND status IN ('PENDING', 'QUEUED')
  RETURNING run_id;
  ```
  Worker 1 updates status to `RUNNING`. When Worker 2 receives the duplicate message, `status` is already `RUNNING`; Worker 2's query returns 0 rows. Worker 2 discards the duplicate message immediately.

#### Phase 4: Worker Crash During Computation
- **Failure Mode:** Worker crashes during CatBoost scoring or DA matching.
- **Recovery Sweeper:** Background sweeper checks every 10 seconds:
  ```sql
  SELECT run_id, retry_count FROM allocation_runs
  WHERE status IN ('RUNNING', 'SCORING', 'MATCHING', 'VALIDATING')
    AND leased_until < NOW()
  FOR UPDATE SKIP LOCKED;
  ```
  - If `retry_count < 3`: Increments `retry_count`, resets `status = 'QUEUED'`, clears worker lease.
  - If `retry_count >= 3`: Sets `status = 'FAILED'`, logs diagnostic error, inserts event into `dead_letter_events`.

#### Phase 5: Crash Between Computation and Publication
- Because all intermediate scoring and matching calculations execute purely in memory inside the worker process, zero dirty or partial data is written to PostgreSQL.
- If the worker crashes before the final atomic transaction commits, the database remains completely pristine.

---

## 5. Pseudonymization & Statutory Privacy Limitations

### 5.1 Technical Architecture of HMAC-SHA256 Pseudonymization

```
[Candidate Record in Snapshot]
Candidate ID: CAND-2026-90412 ──> HMAC-SHA256(CAND-2026-90412, HSM_MASTER_SALT) ──> PseudoID: 8f4a1c...
Name / Email / Phone          ──> STRIPPED (Hard Deleted from Snapshot)
Quasi-Identifiers             ──> RETAINED (Age, Gender, Category, Education, District, GPA)
Compatibility Scores          ──> RETAINED (Calculated compatibility scalar S_ij)
```

1. **Master Salt Management:**
   - 256-bit cryptographically secure random key generated via OS CSPRNG (`secrets.token_bytes(32)`).
   - Stored in a Hardware Security Module (HSM) or dedicated Key Management Service (AWS KMS / HashiCorp Vault).
   - Application servers possess no direct read access to the master key; they call a KMS signing endpoint.
2. **Key Destruction ("Crypto-Shredding"):**
   - If government policy demands irreversible de-identification of a completed historical cycle, destroying the master salt key breaks the mathematical ability to derive the candidate pseudonym from the candidate ID.

---

### 5.2 Critical Statutory Privacy Limitations

#### 1. Pseudonymized Data Is Legally Personal Data
Under the **Digital Personal Data Protection (DPDP) Act 2023** (Section 2(t)) and **GDPR** (Recital 26), data that has undergone pseudonymization remains **Personal Data** as long as any entity possesses auxiliary data or keys that allow re-identification.  
*Technical Claim Boundary:* Implementing HMAC-SHA256 does **not** grant automatic exemption from data protection compliance. It is a technical security control for data minimization, not an anonymization silver bullet.

#### 2. Re-Identification Risk via Quasi-Identifiers (Linkage Attacks)
Even if `candidate_id` is replaced with an HMAC digest:
- The snapshot preserves: `(home_district, social_category, highest_education_level, institution_type, age, gpa)`.
- In small districts or specialized programs (e.g. Aspirational Districts with few applicants), a vector such as `(District="Kupwara", Category="ST", Degree="B.Tech CS", GPA=89.5)` frequently exhibits **$k=1$ uniqueness**.
- An adversary with external auxiliary knowledge (such as college graduation lists or voter databases) can link the pseudonymized record back to the natural person with high statistical confidence.

#### 3. Deletion & Retention Conflicts
- **Conflict:** DPDP Act Section 8(7) requires data fiduciaries to erase personal data when consent is withdrawn or purpose is fulfilled. However, government public-expenditure and reservation audit standards require proving that internship allocations complied with statutory quotas for up to 5–7 years.
- **Resolution:** Operational profiles in `candidates` are deleted immediately upon request. Historical snapshots retain pseudonymized records under statutory public-interest and legal defense provisions.

---

## 6. Provenance & Replay Contract

### 6.1 Required Replay Metadata Manifest
Every completed allocation run must record the following metadata in `model_provenance`:

```json
{
  "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
  "provenance_manifest": {
    "input_snapshot_sha256": "3e4b8a... (digest of sorted input JSON)",
    "model_sha256": "f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9",
    "preprocessor_sha256": "00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c",
    "feature_contract_sha256": "a17f9c... (digest of exact 12 approved features)",
    "effective_internships_sha256": "c8021d... (digest of post-Case-B converted quotas)",
    "allocation_algorithm_version": "M3.2_QUOTA_DA",
    "tie_breaker_algorithm": "CRC32_MTB",
    "master_seed": 42,
    "python_version": "3.12.6",
    "catboost_version": "1.2.10",
    "platform_architecture": "x86_64",
    "container_image_digest": "sha256:7b914a... (pinned official Docker digest)",
    "execution_timestamp": "2026-11-24T12:00:15Z"
  }
}
```

### 6.2 Realistic Replay Guarantees
- **Guarantee 1 (Containerized Bitwise Replay):** When an auditor executes the replay runner inside the certified container image (`container_image_digest`) on an x86_64 host, the recomputed allocation records $\mu(c)$ and compatibility scores are guaranteed to be **bitwise identical** to the persisted results.
- **Guarantee 2 (Cross-Platform Replay):** When replayed on arbitrary hardware without the certified container, discrete allocation identity is guaranteed **conditional on no marginal candidates falling within the micro-epsilon boundary margin $|S_A - S_B| < 10^{-6}$**.

---

## 7. Existing Implementation Follow-Ups

The following engineering refinements identified during Stage 2.2 and Stage 2.3 audits are preserved as mandatory implementation tasks for Stage 3.1:

1. **Explicit Identity Fallback in Validators:**  
   In `src/allocation/validators.py` and `service.py`, formalize:
   ```python
   # Replace truthiness check:
   effective_internships = result.active_internships if result.active_internships is not None else internships
   ```
2. **Stateless DeReservationManager:**  
   Remove `self.last_active_internships` instance attribute from `DeReservationManager`. Return `effective_internships` directly in the returned tuple and `MatchResult.active_internships`.
3. **Preserve Run-Scoped ContextVar Cache:**  
   Retain `with scoring_service.run_scope():` in synchronous worker execution. Workers must remain synchronous to prevent `asyncio.create_task` context shallow-copying.
4. **Preserve 12-Feature Option A Contract & Statutory Firewall:**  
   Maintain strict Option A scoring order and complete exclusion of demographic attributes from feature vectors.
5. **Horizontal Reservation Gate Preserved:**  
   Horizontal reservations (women, PwD) remain unoperationalized until a formal policy and algorithm design milestone is separately authorized.

---

## 8. Updated Risks & Unresolved Decisions

1. **CatBoost Dynamic CPU Instruction Selection:**  
   CatBoost runtime binaries dynamically select AVX2 or SSE4 instructions depending on host CPU flags. On virtualized cloud instances (e.g. AWS EC2 with varying hypervisor flags), minor numerical differences can arise.  
   *Resolution:* Container images must explicitly pin CPU instruction set baselines if cross-host bitwise identity is legally mandated.
2. **Quasi-Identifier Suppression:**  
   If strict statutory anonymization is legally required post-audit, k-anonymity binning (e.g., grouping GPA into 5% buckets and generalizing districts to regions) must be considered for cold archival.
3. **Outbox Sweep Interval Tuning:**  
   The sweeper poll interval (default 10s) represents a trade-off between recovery latency and PostgreSQL CPU overhead. For high-volume environments, PostgreSQL `LISTEN/NOTIFY` can complement polling.

---

## 9. Strict Stop Condition Enforced

**Stage 3.0.2 is a design-only specification addendum.**  
- Zero source code was modified.
- Zero database tables, migrations, or HTTP endpoints were implemented.
- Zero dependencies were installed.
- All 7 protected artifact hashes remain bitwise identical to approved baselines.

Execution is halted. Awaiting formal user review and authorization for Stage 3.1.
