# PMIS M6 Stage 2.1: Allocation Integration Integrity Audit

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS) — SIH25033  
**Milestone:** M6 — Production System Integration  
**Stage:** Stage 2.1 — Allocation Integration Integrity Audit  
**Audit Scope:** Zero-code-modification forensic audit of M6 Stage 2 integration:
1. Blocking-pair validation behavior across edge cases and post-Case-B quota configurations.
2. Inference score cache lifecycle, state retention, and stale-score leakage risks.
3. Mathematical and policy claims review.
4. Performance benchmark methodology analysis.  
**Execution Timestamp:** 2026-11-24T16:15:00+05:30  
**Status:** **AUDIT COMPLETE — ZERO CODE MODIFICATIONS — STOP CONDITION ENFORCED**

---

## 1. Files and Exact Code Locations Inspected

| File Path | Inspected Line Ranges | Component / Routine Audited |
|:---|:---:|:---|
| `src/allocation/validators.py` | Lines 53–120 | `AllocationValidator.validate_invariants()`: Uniqueness, Capacity, Statutory Eligibility, and Individual Rationality checks. |
| `src/allocation/validators.py` | Lines 150–232 | `AllocationValidator.check_blocking_pairs_standard()`: Many-to-One Gale-Shapley stability check; lines 202–211 (Case A spare capacity) and lines 213–231 (Case B full capacity check and line 214 guard). |
| `src/allocation/validators.py` | Lines 235–296 | `AllocationValidator.check_blocking_pairs_quota()`: Stability verification under vertical reservation choice functions (`QuotaChoiceFunction`). |
| `src/allocation/validators.py` | Lines 298–332 | `AllocationValidator.validate_full_matching()`: Top-level audit dispatcher. |
| `src/models/inference_service.py` | Lines 160–172 | `CompatibilityScoringService.__init__()`: Initialization of `self._score_cache: Dict[Tuple[str, str], float]`. |
| `src/models/inference_service.py` | Lines 470–493 | `CompatibilityScoringService.score_batch()`: Vectorized inference and unconditional population of `self._score_cache`. |
| `src/models/inference_service.py` | Lines 521–541 | `CompatibilityScoringService.get_compatibility_score()`: Cache query logic, pair-key formation, and `clear_cache()`. |
| `src/allocation/service.py` | Lines 130–195 | `AllocationService.score_and_filter_stated_choices()`: Option A feature generation, batch scoring, and eligibility filtering. |
| `src/allocation/service.py` | Lines 197–290 | `AllocationService.run_allocation_pipeline()`: End-to-end orchestration, validation call, explanation generation, and timing profiling. |
| `src/allocation/replacement.py` | Lines 51–195 | `DeReservationManager.execute_dereservation()`: Creation of `active_internships` with converted quotas and Round-2 rematching. |
| `src/allocation/quota_policy.py` | Lines 40–100 | `QuotaChoiceFunction.select_cohort()`: Open-Merit-First choice function implementation. |
| `scratch/benchmark_stage2_pipeline.py` | Lines 1–170 | High-resolution benchmark script evaluating canonical cohort ($N=20,725$). |

---

## 2. Blocking-Pair Case-by-Case Findings

### 2.1 The Critical Question: Behavior of `if not held_priorities.get(int_id): continue`
The Stage 2 integration added a two-line guard to `src/allocation/validators.py:214`:
```python
213: # Case B: Internship is full, but c has higher priority than lowest held candidate
214: if not held_priorities.get(int_id):
215:     continue
216: lowest_held = held_priorities[int_id][0]
```
**Forensic Question:** Does `if not held_priorities.get(int_id): continue` incorrectly skip positive-capacity internships with no held candidates?

**Forensic Finding:** **NO. It does NOT skip positive-capacity internships with no held candidates.**  
**Reasoning & Execution Proof:**
1. In `check_blocking_pairs_standard()`, the loop evaluates candidate preferred internships against two distinct cases:
   - **Case A (Spare Capacity, Lines 203–211):**
     ```python
     if len(current_held) < cap:
         blocking_pairs.append(BlockingPair(..., reason=f"... unfilled capacity ({len(current_held)}/{cap})"))
         break
     ```
   - **Case B (Full Capacity, Lines 213–231):**
     Executed strictly in the `else` branch (i.e., when `len(current_held) >= cap`).
2. If an internship has positive capacity ($cap > 0$) and zero held candidates ($len(current\_held) = 0$):
   $len(current\_held) < cap \iff 0 < cap$, which evaluates strictly to **`True`**.
3. Therefore, the control flow unconditionally enters **Case A** at line 203, records the `BlockingPair` under the reason `"unfilled capacity (0/cap)"`, and executes `break`.
4. Line 214 is never reached when $cap > 0$ and $len(current\_held) = 0$.
5. Line 214 is strictly reached when $len(current\_held) \ge cap$. For a zero-capacity internship ($cap = 0, len(current\_held) = 0$), $0 < 0$ is `False`, so it proceeds to Case B. Because `held_priorities[int_id]` is empty, line 214 executes `continue`, safely preventing the `IndexError: list index out of range` on line 216.
6. Empirical verification in `scratch/test_audit_case2` confirmed: an unallocated candidate preferring an empty internship with $cap=2$ was immediately detected as a blocking pair:
   `BP: c1 j1 Candidate prefers j1 and j1 has unfilled capacity (0/2)`.

---

### 2.2 Case-by-Case Analysis of All 8 Required Scenarios

| Case # | Scenario Description | Expected Mathematical Verdict | Validator Implementation Verdict | Parity Status | Evidence & Code Location |
|:---:|:---|:---|:---|:---:|:---|
| **1** | **$cap = 0$, $held = 0$** | No blocking pair. (No capacity exists for any candidate). | Case A is `False` ($0 < 0$). Line 214 checks `held_priorities.get(int_id)` (empty), executes `continue`. 0 blocking pairs recorded. | **CORRECT** | `validators.py:203, 214` |
| **2** | **$cap > 0$, $held = 0$** | Blocking pair must exist. (Candidate prefers vacant opening, eligible + above cutoff). | Case A is `True` ($0 < cap$). Enters line 203, appends `BlockingPair` ("unfilled capacity 0/cap"), and breaks. | **CORRECT** | `validators.py:203-211` |
| **3** | **$cap > held$, $held \ge 1$** | Blocking pair must exist. (Internship has unfilled seats). | Case A is `True` ($held < cap$). Enters line 203, appends `BlockingPair` ("unfilled capacity held/cap"), and breaks. | **CORRECT** | `validators.py:203-211` |
| **4** | **$cap = held$, $held \ge 1$** (Full) | Blocking pair exists $\iff$ $(S_c, tie_c) > (S_{lowest}, tie_{lowest})$. | Case A is `False` ($held < cap$ is False). Reaches Case B. `held_priorities[int_id]` has elements. Compares candidate priority against `lowest_held`. If higher, appends `BlockingPair` and breaks. | **CORRECT** | `validators.py:214-231` |
| **5** | **Candidate prefers internship with vacancy** | Blocking pair must exist. | Evaluated under Case A. Correctly flags unfilled capacity and breaks. | **CORRECT** | `validators.py:203-211` |
| **6** | **Candidate prefers full internship with weaker held candidate** | Blocking pair must exist. | Evaluated under Case B. Priority score and tie-breaker comparison at lines 215–220 triggers and records displacement blocking pair. | **CORRECT** | `validators.py:217-230` |
| **7** | **Candidate ineligible for internship** | No blocking pair. (Statutory eligibility is a prerequisite for blocking). | Evaluated at line 195: `if not self.eligibility_engine.check_pair_eligibility(cand, listing).is_eligible: continue`. Candidate is skipped before Case A or Case B. | **CORRECT** | `validators.py:194-196` |
| **8** | **Candidate already assigned to internship** | No blocking pair. (Candidate cannot block with their own match). | Lines 180–182: `preferred_ints = prefs[:curr_idx]`. Excludes `assigned_int` and all lower choices from `preferred_ints`. Loop never inspects assigned match. | **CORRECT** | `validators.py:178-185` |

---

### 2.3 The Quota-Aware Validator Defect: Post-Case-B Quota Discrepancy
**Forensic Finding:** **A DEFECT EXISTS IN THE QUOTA-AWARE VALIDATOR (`check_blocking_pairs_quota`).**

#### Root Cause Analysis:
1. In `src/allocation/service.py:240-275`:
   - When `scenario.enforce_social_reservations = True`, `DeReservationManager.execute_dereservation()` converts unfilled reserved category seats into Open Merit (`GEN`) capacity.
   - Inside `DeReservationManager`, a reconstructed dictionary `active_internships` is created with updated `social_category_quotas` (e.g. converting 1 unfilled SC seat to an additional GEN seat). Round-2 Deferred Acceptance is executed on `active_internships`.
   - However, `DeReservationManager.execute_dereservation()` returns `Tuple[MatchResult, List[DeReservationEvent]]`. It does **not** return `active_internships`.
   - In `AllocationService.run_allocation_pipeline()`, the subsequent call to validate matching is:
     ```python
     val_report = self.validator.validate_full_matching(
         result=match_result,
         candidate_preferences=pref_build_result.candidate_preferences,
         candidates=candidates,
         internships=internships,  # <-- CRITICAL: ORIGINAL UNCONVERTED LISTINGS PASSED!
         scenario=scenario,
         is_quota_mode=is_quota_mode,
     )
     ```
2. In `src/allocation/validators.py:262-286`:
   ```python
   listing = internships[int_id]  # Contains original unconverted quotas!
   ...
   choice = QuotaChoiceFunction.select_cohort(test_pool, candidates, listing)
   if cand_id in choice.selected_candidates:
       blocking_pairs.append(...)
   ```
3. Because `listing` contains the **pre-conversion** quota structure (e.g. $GEN=1, SC=1$ instead of $GEN=2, SC=0$), `QuotaChoiceFunction.select_cohort(test_pool, candidates, listing)` enforces the old, smaller Open Merit capacity.
4. **Empirical Defect Demonstration:**
   - In our forensic test (`task-3192`), an internship had $cap=2$ with initial quotas $\{GEN: 1, SC: 1\}$. No SC applicants applied. The SC seat was de-reserved, allowing a second GEN applicant to match.
   - Candidate $c_{\text{mid}}$ (an unallocated candidate with priority between the two admitted GEN candidates) was evaluated.
   - Under the effective post-Case-B converted quota ($GEN: 2$), $(c_{\text{mid}}, j)$ is a **valid blocking pair** because the choice function over $\{c_{\text{top}}, c_{\text{mid}}, c_{\text{low}}\}$ with $GEN=2$ selects $\{c_{\text{top}}, c_{\text{mid}}\}$.
   - **Observed Behavior:**
     * `check_blocking_pairs_quota(..., internships=original_internships)`: **0 Blocking Pairs detected (DEFECT — MISSED BLOCKING PAIR)**.
     * `check_blocking_pairs_quota(..., internships=converted_internships)`: **1 Blocking Pair detected (CORRECT)**.

**Severity:** **HIGH (Theoretical Correctness of Quota Stability Auditing).**  
The matching engine itself executes Round 2 correctly on `active_internships`. However, the validator audits the final matching against the *pre-conversion* quotas, meaning the certified validation report does not accurately certify stability under the post-Case-B converted market.

---

## 3. Score-Cache Lifecycle and Stale-Score Risk Analysis

### 3.1 Architecture of the Score Cache
The score cache was introduced in `src/models/inference_service.py` to accelerate priority lookups during Deferred Acceptance:
- **Cache Storage:** `self._score_cache: Dict[Tuple[str, str], float]` on `CompatibilityScoringService` instance.
- **Cache Key:** `pair_key = (str(c_id), str(i_id))` — a 2-tuple of candidate ID and internship ID strings.
- **Population:** Populated unconditionally in `score_batch()` at line 480 and on on-demand queries in `get_compatibility_score()` at line 536.
- **Eviction / Invalidation:** `clear_cache()` exists at line 539, but is **never called** by `AllocationService`.

### 3.2 Evaluation of Stale-Score Risks (Traces 1 to 5)

| Trace # | Test Scenario | Behavior Observed in Forensic Trace | Stale Score Risk? |
|:---:|:---|:---|:---:|
| **1** | **Same pair, identical features, same allocation run** | Cache hits and returns precomputed score in $O(1)$ time ($< 0.1 \mu\text{s}$). Results are bitwise identical to full re-scoring. | **SAFE** |
| **2** | **Same pair, changed candidate features, later allocation run** | Candidate profile updated (skills increased from Python to Python+ML+SQL, GPA from 60 to 95). Re-querying `get_compatibility_score()` returned **58.7004** (stale v1 score) instead of true score **75.6729**. | **CRITICAL DEFECT** |
| **3** | **Same pair, changed internship features, later allocation run** | Internship listing changed to `is_remote=True`. Re-querying `get_compatibility_score()` returned **58.7004** (stale v1 score) instead of true score **76.1735**. | **CRITICAL DEFECT** |
| **4** | **Same pair IDs, different input records** | If candidate ID `c1` or internship ID `j1` is reused in subsequent test runs or multi-tenant requests with different candidate profiles, the cache blindly serves the prior run's scores. | **CRITICAL DEFECT** |
| **5** | **Concurrent or overlapping allocation requests** | `self._score_cache` is a standard un-synchronized Python `dict` on an instance. Concurrent writes or reads across parallel threads will suffer race conditions, key collisions, and cross-request data corruption. | **HIGH RISK** |

### 3.3 Root Cause of Cache Flaws
1. **Unscoped Cache Key:** The cache key `(c_id, i_id)` contains zero feature fingerprints, zero timestamps, and zero run IDs. It assumes that a pair `(c, j)` has immutable features across the entire lifetime of the Python process.
2. **Missing Lifecycle Management:** `AllocationService` never manages or invalidates the cache. It does not call `self.scoring_service.clear_cache()` at the start or completion of `run_allocation_pipeline()`.
3. **Implicit Singleton Assumption:** While safe for a single batch script execution that terminates, in any persistent service (e.g. a web server or worker daemon), the cache will silently retain stale scores indefinitely.

---

## 4. Mathematical and Policy Claim Review

We audited all core claims asserted in the Stage 2 completion report against implementation source code and formal matching theory.

| Claim Topic | Stage 2 Report Assertion | Classification | Forensic Technical Findings |
|:---|:---|:---:|:---|
| **Strategyproofness** | *"Candidate preference rank does not alter priority score ($w_{\text{pref}} = 0$), protecting strategy-proofness in Deferred Acceptance."* | **Supported under stated assumptions** | **Supported** for candidates in standard single-round candidate-proposing Gale-Shapley (Roth 1982, Dubins & Freedman 1981): truth-telling is a weakly dominant strategy because $P(j) \perp P(c)$. However, this does **not** hold for internships (which can game capacity/priorities). Furthermore, in a 2-round market with Case B de-reservation, candidate strategyproofness across rounds is not universally guaranteed without strict restrictions on candidate knowledge of unfilled category quotas. |
| **Stability and Zero Blocking Pairs** | *"Guarantees zero blocking pairs under active converted quotas; validation passed with zero blocking pairs."* | **Supported only under stated assumptions** | In Standard DA ($is\_quota\_mode = False$), zero blocking pairs is strictly proven and validated. In Quota DA with Case B, as proven in Audit A, the validator evaluates blocking pairs against the *pre-conversion* quotas, which can fail to detect justified envy against post-Case-B converted Open Merit seats. |
| **Deterministic Tie-Breaking** | *"Deterministic 32-bit CRC hash for manipulation-proof tie-breaking."* | **Partially Overstated** | **Deterministic:** Supported. `zlib.crc32(f"{c}:{j}:{seed}")` produces identical bitwise results across runs.<br>**Manipulation-proof / Cryptographic:** **Overstated.** CRC32 is a non-cryptographic cyclic redundancy checksum with collision vulnerability around 65,536 pairs ($2^{16}$). Furthermore, because the hash includes $j$, this implements **Multiple Tie-Breaking (MTB)** rather than **Single Tie-Breaking (STB)**, which matching theory shows can be Pareto-inefficient. |
| **Open-Merit-First & Indra Sawhney Doctrine** | *"Open merit seats filled first strictly by priority score across all candidates... Candidates from reserved categories qualifying on open merit do not deplete reserved quotas."* | **Supported for vertical reservations** | The choice function in `QuotaChoiceFunction.select_cohort()` strictly adheres to the vertical reservation doctrine of *Indra Sawhney v. Union of India* (AIR 1993 SC 477). Top candidates qualify for Open Merit regardless of social category. Reserved quotas (`SC`, `ST`, `OBC_NCL`, `EWS`) are filled exclusively from remaining category applicants. However, **horizontal reservations** (women 33%, PwD 4%) present in schemas are not operationalized. |
| **Preservation of M3.2 Behavior** | *"Preserved all M3.2 allocation algorithms, quota choice functions, and replacement semantics."* | **Supported by implementation and tests** | Verified. Gale-Shapley core DA logic, quota policies, and de-reservation managers were untouched. The only modification to pre-existing code was the 2-line guard in `validators.py:214` to prevent `IndexError` on zero capacity. All 44 pre-existing M3.2 unit tests pass identically. |

---

## 5. Performance Methodology Assessment

We audited the performance benchmark methodology recorded in `scratch/stage2_benchmark_results.json` and `scratch/benchmark_stage2_pipeline.py`.

### 5.1 Explanation Generation Scope & Latency Impact
- **Forensic Question:** Is explanation generation performed for every candidate or only allocated candidates?
- **Finding:** **Explanation generation is performed for EVERY candidate (5,740 candidates), NOT just allocated candidates.**
- **Code Reference:** `src/allocation/service.py:284`:
  ```python
  candidate_explanations = {
      c_id: explainer.explain_candidate(c_id, match_result, pref_build_result, raw_prefs_dict)
      for c_id in candidates
  }
  ```
- **Latency Impact:** 
  In the canonical benchmark, explanation generation required **$6.75 - 7.87\text{ seconds}$**, which accounts for **$62.5\%$** of the total reported pipeline latency ($11.2 - 12.6\text{ seconds}$).
  The actual matching and ML scoring engine requires only **$4.73\text{ seconds}$**.
- **Explanation time is included in the reported total pipeline latency:** Confirmed. The reported $12.60\text{ s}$ is the arithmetic sum of feature generation ($1.73\text{ s}$), inference ($1.98\text{ s}$), preferences ($0.02\text{ s}$), DA matching ($0.41\text{ s}$), validation ($0.59\text{ s}$), and explanation generation ($7.87\text{ s}$).

### 5.2 Score Cache Impact on Profiling
- **Inference Time vs. Allocation Time:**
  In Step 2 (`score_and_filter_stated_choices`), the batch of 20,725 pairs is scored in one vectorized C++ call. The score cache does not affect this initial inference time ($\approx 1.98\text{ s}$).
  However, in Step 3 (`QuotaDeferredAcceptanceEngine`), when candidates propose across 8 rounds, `get_compatibility_score()` queries `_score_cache`. The cache reduces priority evaluation from an estimated $\approx 2.5\text{ s}$ of repeated single-row model calls down to $\approx 0.001\text{ s}$, keeping total DA matching under **$0.51\text{ s}$**.

### 5.3 Warm-up and Reproducibility
- **Reproducibility:** Confirmed. The canonical dataset ($5,740$ candidates, $4,347$ internships, $20,725$ preferences) executes deterministically without accessing quarantined test partitions.
- **Warm-Up Effects:** Scenarios 2–5 benefited from Python module import caching and memory allocation warming, running slightly faster ($11.26\text{ s}$) than the initial scenario ($12.60\text{ s}$).

---

## 6. Severity Classification for Each Discovered Issue

| Issue ID | Identified Defect / Flaw | Affected Code Locations | Severity Level |
|:---:|:---|:---|:---:|
| **ISSUE-01** | **Un-scoped, Feature-Unaware Score Cache**<br>Cache key `(c_id, i_id)` ignores feature changes and persists across runs. | `src/models/inference_service.py:480, 530` | **CRITICAL** (State Corruption Risk in Persistent Services) |
| **ISSUE-02** | **Quota Validator Ignores Post-Case-B Active Quotas**<br>`validate_full_matching` receives original listings instead of post-conversion listings, masking blocking pairs. | `src/allocation/service.py:270`<br>`src/allocation/validators.py:262` | **HIGH** (Audit Soundness Defect) |
| **ISSUE-03** | **Synchronous Narrative Generation Bottleneck**<br>Synchronously generating 5,740 text narratives consumes 62.5% of total pipeline latency. | `src/allocation/service.py:284` | **MEDIUM** (Operational Throughput Constraint) |
| **ISSUE-04** | **Overstated Cryptographic Claims on CRC32**<br>CRC32 described as "cryptographic" and "manipulation-proof" when it is a non-cryptographic checksum using Multiple Tie-Breaking. | `src/allocation/internship_priority.py:116`<br>`docs/M6_STAGE_2_ALLOCATION_INTEGRATION_REPORT.md` | **LOW** (Documentation & Theoretical Precision) |

---

## 7. Recommended Corrective Actions (Non-Mutating)

The following corrective actions are recommended for implementation in a future authorized stage:

1. **Fix Issue-01 (Run-Scoped / Feature-Hashed Score Cache):**
   - **Immediate Fix:** In `AllocationService.run_allocation_pipeline()`, explicitly invoke `self.scoring_service.clear_cache()` at the beginning of each pipeline execution.
   - **Architectural Fix:** Scope the cache to the specific execution run, or include a 64-bit feature fingerprint in the cache key: `pair_key = (str(c_id), str(i_id), hash(tuple(feat_dict.values())))`.
2. **Fix Issue-02 (Post-Case-B Listing Reconciliation):**
   - In `DeReservationManager.execute_dereservation()`, return `active_internships` alongside `match_result`:  
     `return rematch_res, events, active_internships`.
   - In `AllocationService.run_allocation_pipeline()`, pass `active_internships` (or the converted listings) to `validate_full_matching()`.
3. **Fix Issue-03 (Decoupled / Asynchronous Narrative Explanations):**
   - Make individual candidate narrative generation lazy/on-demand (`explain_candidate(c_id)` invoked only upon candidate inquiry), while retaining only the lightweight macro market report in the batch pipeline. This drops pipeline latency from $12.6\text{ s}$ to **$4.7\text{ s}$** ($2.7\times$ speedup).
4. **Fix Issue-04 (Terminology Alignment):**
   - Update documentation to describe the tie-breaker as a *deterministic pseudo-random hash with Multiple Tie-Breaking (MTB)*, avoiding claims of cryptographic security.

---

## 8. Statement of Zero Code Modifications

In strict compliance with the governance instructions of Milestone M6 Stage 2.1:
- **ZERO source files were modified, created, or deleted** outside of this audit report (`docs/M6_STAGE_2_1_INTEGRITY_AUDIT.md`) and temporary non-mutating execution scripts.
- **ZERO tests, datasets, or models were altered.**
- **The frozen test partition (`test_pairs.parquet`) remained completely untouched and quarantined.**
- All reported findings were verified through non-mutating inspections and targeted synthetic traces.

---

## 9. Conclusion & Stop Condition

The M6 Stage 2.1 Integrity Audit is **COMPLETE**. Two substantial technical defects (the un-scoped score cache and the post-Case-B quota validation mismatch) have been identified, forensically isolated, and documented with empirical proof.

**STOP CONDITION ENFORCED:**  
Execution is halted. No bug fixes, code changes, or Stage 3 implementations will be performed without explicit written authorization from the user.
