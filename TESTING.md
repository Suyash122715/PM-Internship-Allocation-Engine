# Testing Strategy & Quality Assurance Suite
> **Document**: `TESTING.md`  
> **Status**: Testing Architecture & Test Execution Protocol  
> **Project**: SIH25033 — AI-Based Smart Allocation Engine for PMIS

---

## 1. Existing Automated Quality Gates (Data Invariants)

The repository currently maintains an automated 12-gate quality verification suite in [`scripts/verify_quality_gates.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/scripts/verify_quality_gates.py):

| Gate ID | Quality Check Description | Target Scope | Current Status |
|:---|:---|:---|:---:|
| **QG-01** | Primary-Key Uniqueness | All 7 canonical tables (0 duplicates) | **PASS** |
| **QG-02** | Foreign-Key Integrity & Zero Unresolved Orphans | Relational closure across all entity edges | **PASS** |
| **QG-03** | Deterministic Deduplication | 29 legacy job duplicates suppressed | **PASS** |
| **QG-04** | Provenance Completeness | 100% labels tagged with authorized classes | **PASS** |
| **QG-05** | Correct Ground-Truth Flags | Zero false ground truth claims (`is_ground_truth=False`) | **PASS** |
| **QG-06** | Verified-Rule vs Assumed-Rule Separation | Demographic fields stripped from scoring | **PASS** |
| **QG-07** | Candidate-Level Disjoint Partitioning | 0 candidate overlap across train/val/test splits | **PASS** |
| **QG-08** | Capacity, Eligibility & Preference Feasibility | Age 21–24, income $\le$ ₹8L, cap $\ge 1$, ranks $1 \dots 5$ | **PASS** |
| **QG-09** | Reproducibility Across Fixed Seed Runs | Master seed `20261013` & SHA-256 manifest logged | **PASS** |
| **QG-10** | Preservation of Raw Inputs & Quarantine | 8 raw files match SHA-256; 16,828 orphans intact | **PASS** |
| **QG-11** | Schema Validation & Mandatory Null Handling | 0 nulls in mandatory entity fields | **PASS** |
| **QG-12** | Complete Accounting of Records | Candidates=5,740; Internships=4,347; Pairs=34,865 | **PASS** |

### Execution
```bash
python scripts/verify_quality_gates.py
```

---

## 2. Planned Algorithmic Test Suites (`tests/unit/`)

### 2.1 Statutory Eligibility & Veto Tests (`test_eligibility.py`)
- `test_age_ineligible_rejected()`: Verifies candidates outside [21, 24] are disqualified.
- `test_income_ceiling_rejected()`: Verifies candidates with family income > ₹8,00,000 are rejected.
- `test_premier_institute_veto()`: Verifies IIT/IIM/NIT/NLU graduates are rejected.
- `test_govt_family_veto()`: Verifies candidates with government employees in family are rejected.
- `test_education_floor_veto()`: Verifies candidate education tier strictly below requirement is rejected.

### 2.2 Capacity & Quota Invariant Tests (`test_capacity_and_quotas.py`)
- `test_internship_capacity_strictly_respected()`: Asserts $\sum_i X_{ij} \le C_j$ for all $j$.
- `test_single_allocation_per_candidate()`: Asserts $\sum_j X_{ij} \le 1$ for all $i$.
- `test_no_duplicate_allocations()`: Asserts candidate is never allocated twice.
- `test_category_quota_bounds()`: Verifies reserved seats filled by eligible category applicants.

### 2.3 Case B: Vacancy Conversion Tests (`test_case_b_conversion.py`)
- `test_unfilled_reserved_seats_converted()`: Simulates zero SC applicants; verifies SC seat converts to GEN if policy enabled.
- `test_de_reservation_audit_log_created()`: Asserts conversion reason, timestamp, and opening ID are recorded.
- `test_conversion_disabled_by_policy()`: Verifies seat remains unfilled if `enforce_social_reservations` prohibits conversion.

### 2.4 Case C: Replacement & Displacement Tests (`test_case_c_replacement.py`)
- `test_higher_priority_candidate_displaces_lower()`: Verifies incoming higher-scoring applicant takes GEN seat.
- `test_displaced_candidate_bumped_to_category_seat()`: Verifies displaced candidate moves to available category seat if eligible.
- `test_deterministic_tie_breaking()`: Verifies identical-scoring candidates are ordered reproducibly by hash $\tau_i$.

### 2.5 Stability & Blocking Pair Verification (`test_stability.py`)
- `test_zero_blocking_pairs_under_choice_function()`: Exhaustive search over all $(c_i, o_j)$ pairs to assert no blocking pairs exist.
- `test_unmatched_candidates_not_envying_allocated_seats()`: Validates stability with respect to unallocated candidates.

---

## 3. Benchmarking Suite (`tests/benchmarks/`)

- Compares the proposed Quota-DA engine against:
  1. First-Come-First-Served (FCFS)
  2. Global Greedy Compatibility
  3. Vanilla Deferred Acceptance (no quotas)
- Evaluates:
  - Allocation Rate (%)
  - Average Candidate Preference Rank
  - Quota Fill Rate (%)
  - Number of Blocking Pairs
  - Runtime (ms)

---

## 4. API & Integration Tests (`tests/integration/`)

- Pytest fixtures initializing an in-memory SQLite / test PostgreSQL database.
- Verifies endpoints:
  - `POST /api/allocation/run`: Asserts correct allocation response.
  - `GET /api/candidates`: Schema and pagination checks.
  - `GET /api/explainability/{cand_id}/{int_id}`: Asserts SHAP values and decision narrative format.
