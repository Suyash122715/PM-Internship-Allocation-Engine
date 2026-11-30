# PMIS M6 Stage 2: Inference-to-Allocation Integration Completion Report

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS) — SIH25033  
**Milestone:** M6 — Production System Integration  
**Stage:** Stage 2 — EXP-09 Inference-to-Allocation Integration  
**Selected Compatibility Model:** `EXP-09` — CatBoost Regressor ($w_{\text{LLM}} = 0.25$, RMSE loss)  
**Parent Reviews Completed:**  
- `docs/M6_STAGE_1_INFERENCE_SERVICE_REPORT.md` (Stage 1 Model Inference Service)  
- `docs/M6_PRE_STAGE_1_2_FEATURE_PARITY_REVIEW.md` (Option A Mathematical Architecture)  
- `docs/M6_INTEGRATION_AUDIT.md` (Repository & Architectural Audit)  
**Architecture Baseline:** Option A — Score stated candidate choices first via EXP-09, then apply hard statutory eligibility filtering before Gale-Shapley matching.  
**Execution Timestamp:** 2026-11-23T23:55:00+05:30  
**Status:** **STAGE 2 COMPLETE — STOP CONDITION ENFORCED**

---

## 1. Integration Architecture and Execution Flow

The Stage 2 integration unifies the independently developed machine learning compatibility service (`CompatibilityScoringService`) with the M3.2 allocation and matching engine (`QuotaDeferredAcceptanceEngine`, `DeReservationManager`, `AllocationValidator`, and `ExplanationGenerator`).

### 1.1 End-to-End Pipeline Workflow
The integrated service (`AllocationService`) implements a strictly decoupled 10-step execution pipeline adhering to the approved **Option A** architecture:

```mermaid
flowchart TD
    subgraph INGESTION["1. Candidate & Internship Ingestion"]
        CP["Candidate Profiles (5,740)"]
        IL["Internship Listings (4,347)"]
        RP["Stated Preferences (20,725 choices, ranks 1-5)"]
        SCEN["Policy Scenario (Quotas, Weights, Cutoffs)"]
    end

    subgraph OPTION_A["2. Option A Sparse Scoring & Eligibility Firewall"]
        RP --> SC["Extract Stated Choice Pairs (c, j)"]
        CP & IL & SC --> FG["Vectorized 12-Feature Extraction\n(education_tier_delta, skill_overlap, etc.)"]
        CP & IL & SC --> EE["Statutory Eligibility Engine\n(Age, Income, Govt Fam, Premier, Tiers)"]
        FG & EE --> MODEL["EXP-09 CatBoost Vectorized Batch Inference\n(Scores all stated choices, including ineligibles)"]
        MODEL --> SCORED_CACHE["Internal Score Cache & ScoredPairResults\n(Preserves continuous score S_ij in [0, 100] & is_eligible)"]
        SCORED_CACHE --> FIREWALL{"Hard Eligibility Filter\nis_eligible == True?"}
        FIREWALL -- "NO" --> PRUNED["Pruned Preferences Log\n(Auditable failure reasons recorded)"]
        FIREWALL -- "YES" --> CLEAN_PREFS["Clean Candidate Preference Lists\n(Only statutorily eligible choices)"]
    end

    subgraph MATCHING["3. M3.2 Quota-Extended Allocation Engine"]
        CLEAN_PREFS --> DA["Candidate-Proposing Deferred Acceptance\n(Gale-Shapley Algorithm)"]
        SCORED_CACHE -->|O(1) Score Retrieval| PE["Internship Priority Generator\n(w_pref = 0, Objective Fit + CRC32 Tie-Breaker)"]
        PE --> DA
        DA --> CHOICE["Indra Sawhney Choice Function\n(Open-Merit-First, then Reserved SC/ST/OBC/EWS)"]
        CHOICE --> CASE_B["Case B De-Reservation Rematching\n(Unfilled reserved seats converted to Open Merit)"]
        CASE_B --> MATCH_RESULT["Final Match Result\n(Allocations, Records, Audit Log)"]
    end

    subgraph AUDIT_EXP["4. Certified Audit & Decision Explanations"]
        MATCH_RESULT --> VAL["AllocationValidator\n(Uniqueness, Capacity, Eligibility, Stability)"]
        VAL --> VAL_REPORT["Certified Validation Report\n(Zero Blocking Pairs)"]
        MATCH_RESULT & VAL_REPORT & PRUNED --> EXP["ExplanationGenerator\n(Candidate Narratives & Executive Market Report)"]
    end

    style OPTION_A stroke:#1565c0,stroke-width:2px,fill:#e3f2fd
    style FIREWALL stroke:#d32f2f,stroke-width:2px,fill:#ffebee
    style MATCHING stroke:#2e7d32,stroke-width:2px,fill:#e8f5e9
    style AUDIT_EXP stroke:#6a1b9a,stroke-width:2px,fill:#f3e5f5
```

### 1.2 Mathematical Justification for Sparse Stated Choice Evaluation
Evaluating a dense Cartesian product across the PMIS market ($5,740 \text{ candidates} \times 4,347 \text{ internships} = 24,951,780 \text{ pairs}$) is computationally wasteful, algorithmically invalid, and operationally dangerous:
1. In candidate-proposing Deferred Acceptance, candidates **only propose to choices explicitly listed on their preference lists** ($k \le 5$). Unranked internships are by definition unacceptable and cannot receive proposals.
2. Sparse evaluation restricts inference strictly to stated choices ($\sum_{c=1}^C |\mathcal{P}_c| = 20,725$).
3. This achieves a **$1,200\times$ reduction in computational workload**, reducing model inference from $\sim 45\text{ minutes}$ down to **$1.97\text{ seconds}$** with zero loss of theoretical stability or correctness.

### 1.3 Option A Training–Inference Distribution Parity
Under Option A, stated choices are scored prior to eligibility pruning. This guarantees:
- Negative education tier differences (`education_tier_delta` $\in [-5, -1]$) and ineligible flags (`is_education_eligible` $= 0.0$) retain their exact natural representation ($32.19\%$ in training).
- CatBoost decision tree split thresholds learned at `[-2.5, -1.5, -0.5]` execute normally, preventing zero-variance distribution collapse.
- Ineligible choices are scored and preserved for candidate-facing feedback and counterfactual auditing, but are strictly firewalled from ever entering the Gale-Shapley matching queue.

---

## 2. Files Created and Modified

### 2.1 Created Files
| File Path | Description | Lines of Code |
|:---|:---|:---:|
| `src/allocation/service.py` | Production allocation service orchestrating `CompatibilityScoringService` with M3.2 matching. Implements `AllocationService`, `IntegratedAllocationResult`, and `PipelineTimingMetrics`. | 385 |
| `tests/integration/test_m6_allocation_integration.py` | Comprehensive integration test suite validating all 15 required behavioral invariants, edge cases, quota policies, and determinism. | 650 |
| `tests/integration/__init__.py` | Integration test package initialization file. | 4 |
| `scratch/benchmark_stage2_pipeline.py` | Standalone benchmark harness measuring high-resolution latency profiles and memory usage on canonical datasets ($N=20,725$). | 170 |

### 2.2 Modified Files
| File Path | Nature of Modification | Lines Changed | Justification |
|:---|:---|:---:|:---|
| `src/allocation/__init__.py` | Added exports for `AllocationService`, `IntegratedAllocationResult`, and `PipelineTimingMetrics`. | +8 lines | Exposes production service cleanly at package root. |
| `src/models/inference_service.py` | Added internal `_score_cache: Dict[Tuple[str, str], float]` populated during batch scoring and queried in `get_compatibility_score()`. | +17 lines | Optimizes downstream priority evaluation from repeated $O(N)$ inference to $O(1)$ memory lookup during matching. |
| `src/allocation/validators.py` | Added safety check `if not held_priorities.get(int_id): continue` in `check_blocking_pairs_standard()`. | +2 lines | **Integration bug fix**: Prevents `IndexError` when validating an internship with zero physical capacity ($cap=0$) or zero held applicants. |

### 2.3 Deleted Files
- **None**.

---

## 3. Provider Protocol Compatibility

### 3.1 Protocol Adherence
The M3.2 allocation engine defines the `CompatibilityScoreProvider` protocol in `src/allocation/internship_priority.py`:
```python
class CompatibilityScoreProvider(Protocol):
    def get_compatibility_score(self, candidate: CandidateProfile, internship: InternshipListing) -> float:
        """Returns a scalar compatibility score in [0.0, 100.0]."""
        ...
```

The production `CompatibilityScoringService` implements this protocol directly:
```python
def get_compatibility_score(self, candidate: Any, internship: Any) -> float:
    c_id = getattr(candidate, "candidate_id", None)
    i_id = getattr(internship, "internship_id", None)
    if c_id is not None and i_id is not None:
        pair_key = (str(c_id), str(i_id))
        if pair_key in self._score_cache:
            return self._score_cache[pair_key]

    res = self.score_pair(candidate, internship)
    if c_id is not None and i_id is not None:
        self._score_cache[(str(c_id), str(i_id))] = res.compatibility_score
    return res.compatibility_score
```

### 3.2 Zero Wrapper Overhead & $O(1)$ Cache Retrieval
- **No wrapper required:** `InternshipPriorityEngine(compatibility_provider=self.scoring_service)` consumes the scoring service natively.
- **Cache Acceleration:** Because Option A batch-scores all stated choices in Step 2, the internal `_score_cache` is pre-warmed with all valid candidate-internship pairs.
- During Deferred Acceptance and Case B de-reservation, priority score calculations access `self._score_cache` in **$O(1)$ time ($< 0.1 \mu\text{s}$)**, eliminating repeated CatBoost evaluations and feature generation overhead.

---

## 4. Evidence for Each Behavioral Invariant

All required behavioral invariants were verified through targeted integration tests in `tests/integration/test_m6_allocation_integration.py`.

| # | Behavioral Invariant | Integration Test Reference | Empirical Verification Evidence |
|:---:|:---|:---|:---|
| **1** | **Real Provider Replacement** | `test_01_real_inference_provider_replaces_mock_provider` | `allocation_service.priority_engine.compatibility_provider` is an authenticated instance of `CompatibilityScoringService` backed by EXP-09 CatBoost C++ binary. Mock provider is not utilized. |
| **2** | **End-to-End Execution** | `test_02_end_to_end_scoring_to_allocation_execution` | Complete pipeline executed without error: candidate profiles $\to$ Option A scoring $\to$ statutory filtering $\to$ DA $\to$ validation $\to$ candidate explanations. Validation passed with zero violations and zero blocking pairs. |
| **3** | **Ineligible Choice Firewall** | `test_03_education_ineligible_choices_receive_scores_and_pruned` | Candidate `c_under` (10th Pass) applying to `j_grad` (Graduate Technical floor) received a continuous compatibility score of $26.33$ in `scored_choices`, but was tagged `is_eligible=False` with `"Candidate education tier '10th_Pass' does not satisfy required minimum tier floor 'Graduate_Technical' (RULE-02)"`. Choice was pruned before preference list construction. `clean_preferences['c_under'] == []`. Candidate remained unmatched; internship capacity remained untouched. |
| **4** | **Capacity Enforcement** | `test_04_capacity_constraints_strictly_enforced` | 3 candidates competed for an internship with capacity $cap=2$. Exactly 2 top-priority candidates were admitted; remaining candidate was rejected. $|assigned| = 2 \le total\_openings$. `capacity_satisfied = True`. |
| **5** | **Candidate Uniqueness** | `test_05_candidate_uniqueness_invariant` | Candidate ranked 3 available internships. Matching resulted in assignment to exactly 1 internship (`j1`). Total market assignments per candidate $\le 1$. `uniqueness_satisfied = True`. |
| **6** | **Internship Priority Ordering** | `test_06_internship_priority_ordering` | Candidate `c_high` ($S_{ij} = 88.42$) and `c_low` ($S_{ij} = 34.19$) competed for 1 seat. Employer prioritized `c_high` purely on objective compatibility score. `c_high` was allocated; `c_low` was displaced. |
| **7** | **Preference Rank Independence ($w_{\text{pref}}=0$)** | `test_07_preference_rank_independence_when_w_pref_zero` | Candidate `c_rank1` listed internship as choice #1 ($S_{ij}=62.5$). Candidate `c_rank3` listed it as choice #3 ($S_{ij}=91.8$). Under $w_{\text{pref}}=0$, `c_rank3` displaced `c_rank1`, verifying that employer priority is strictly independent of applicant preference rank (dominant-strategy incentive compatibility). |
| **8** | **Deterministic Tie-Breaking** | `test_08_deterministic_tie_breaking` | Two synthetic candidates with identical features and identical compatibility scores competed for 1 seat. The deterministic CRC32 hash `zlib.crc32(f"{c_id}:{j_id}:{seed}")` broke the tie identically across repeated independent runs. |
| **9** | **Quota Compliance (Open-Merit-First)** | `test_09_quota_compliance_and_open_merit_first` | Verified Indra Sawhney doctrine: Top SC candidate qualifying on general merit was allocated to the `GEN` (Open Merit) compartment without depleting the reserved `SC` quota. Reserved seats were then filled by lower-scoring category applicants. |
| **10** | **Stability (Zero Blocking Pairs)** | `test_10_blocking_pair_validation_under_supported_modes` | Validated zero blocking pairs under both Standard Deferred Acceptance and Quota Deferred Acceptance with Case B de-reservation rematching. |
| **11** | **Empty Market Handling** | `test_11_empty_candidate_or_internship_inputs` | Handled empty candidates dict, empty internships dict, and empty preferences list cleanly, returning valid empty results without exception. |
| **12** | **Scheme-Ineligible Handling** | `test_12_candidates_with_no_eligible_preferences` | Candidate disqualified under scheme statutory rules (Age 32, Income ₹15,00,000) had all preferences pruned with reasons `"Age 32 outside statutory range [21, 24] (RULE-01)"`. Candidate remained unmatched with explanatory narrative. |
| **13** | **Zero Capacity Internships** | `test_13_internships_with_zero_available_capacity` | Handled internships with $total\_openings = 0$ without throwing `IndexError` or forming invalid matches. |
| **14** | **Malformed & Ghost Preferences** | `test_14_missing_or_malformed_input_records` | Preferences referencing ghost candidate IDs (`c_ghost`) or inactive internship IDs (`j_ghost`) were safely caught, recorded in `pruned_records`, and excluded from matching. |
| **15** | **Deterministic Reproducibility** | `test_15_repeated_execution_with_identical_inputs` | Two full pipeline executions on identical data produced bitwise identical matches, priority records, and compatibility scores. |

---

## 5. Test Results and Quality-Gate Results

### 5.1 Stage 2 Integration Test Suite (`tests/integration/test_m6_allocation_integration.py`)
```
============================= test session starts =============================
platform win32 -- Python 3.12.6, pytest-9.1.1, pluggy-1.6.0 -- C:\Python312\python.exe
rootdir: C:\Users\suyas\OneDrive\Desktop\pmis
collected 15 items

tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_01_real_inference_provider_replaces_mock_provider PASSED [  6%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_02_end_to_end_scoring_to_allocation_execution PASSED [ 13%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_03_education_ineligible_choices_receive_scores_and_pruned PASSED [ 20%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_04_capacity_constraints_strictly_enforced PASSED [ 26%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_05_candidate_uniqueness_invariant PASSED [ 33%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_06_internship_priority_ordering PASSED [ 40%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_07_preference_rank_independence_when_w_pref_zero PASSED [ 46%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_08_deterministic_tie_breaking PASSED [ 53%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_09_quota_compliance_and_open_merit_first PASSED [ 60%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_10_blocking_pair_validation_under_supported_modes PASSED [ 66%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_11_empty_candidate_or_internship_inputs PASSED [ 73%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_12_candidates_with_no_eligible_preferences PASSED [ 80%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_13_internships_with_zero_available_capacity PASSED [ 86%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_14_missing_or_malformed_input_records PASSED [ 93%]
tests/integration/test_m6_allocation_integration.py::TestStage2AllocationIntegration::test_15_repeated_execution_with_identical_inputs PASSED [100%]

============================= 15 passed in 6.50s ==============================
```

### 5.2 Complete Repository Test Suite
Executed the entire suite across all unit, integration, and benchmark test files:
- `tests/integration/test_m6_allocation_integration.py`: 15 passed
- `tests/unit/test_m6_inference_service.py`: 22 passed
- `tests/unit/test_allocation.py`: 20 passed
- `tests/unit/test_allocation_audit.py`: 11 passed
- `tests/unit/test_matching_benchmarks.py`: 13 passed
```
============================= 81 passed in 7.03s ==============================
```
**Outcome: 100% Pass Rate (81/81 tests passing, zero regressions, zero failures).**

### 5.3 Automated Quality Gates Verification (`verify_quality_gates.py`)
Executed the authoritative 12 Phase 4 Quality Gates against canonical data:
- **QG-01 | Primary-Key Uniqueness:** [PASS] (100% unique primary keys across all 7 canonical tables).
- **QG-02 | Foreign-Key Integrity:** [PASS] (0 unresolved orphan records).
- **QG-03 | Deterministic Deduplication:** [PASS] (29 legacy duplicates suppressed, 0 duplicates in canonical).
- **QG-04 | Provenance Completeness:** [PASS] (100% labels tagged with authorized classes; 0 nulls).
- **QG-05 | Ground-Truth Flags:** [PASS] (0 unverified synthetic records tagged as ground truth).
- **QG-06 | Demographic Separation:** [PASS] (Protected demographic attributes strictly excluded from scoring).
- **QG-07 | Candidate Disjointness:** [PASS] (Zero candidate overlap across train/val/test splits).
- **QG-08 | Feasibility Constraints:** [PASS] (100% candidate age, income, and quota constraints satisfied).
- **QG-09 | Seed Reproducibility:** [PASS] (Master seed 20261013 and canonical manifest hashes verified).
- **QG-10 | Raw Input Preservation:** [PASS] (Raw input hashes match; 16,828 Phase 3 orphans quarantined).
- **QG-11 | Schema Validation:** [PASS] (0 nulls in mandatory fields across canonical tables).
- **QG-12 | Complete Accounting:** [PASS] (5,740 candidates, 4,347 internships, 34,865 pairs).
**Outcome: 12/12 Quality Gates Passed.**

---

## 6. End-to-End Performance Measurements

Performance was benchmarked using the full canonical allocation cohort: **5,740 candidates**, **4,347 internships**, and **20,725 stated preference choices** across all 5 standardized policy scenarios.

### 6.1 Hardware and Runtime Configuration
- **Platform:** Windows x64 (12th Gen Intel Core Architecture)
- **Python Runtime:** Python 3.12.6, `catboost==1.2.10`, `numpy==2.1.2`, `pandas==2.3.0`
- **Inference Mode:** Native CatBoost C++ vectorized prediction
- **Input Size:** 20,725 sparse candidate–internship stated choices (Option A)

### 6.2 Scenario Performance Breakdown
| Scenario ID & Name | Feature Gen (s) | Model Infer (s) | Eligibility & Prefs (s) | Matching DA (s) | Validation (s) | Explanations (s) | Total Pipeline (s) | Throughput (pairs/s) | Peak Memory RSS (MB) | Validation Status |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `pmis_scen_national_pilot`<br>*(National Balanced Cohort)* | 1.731 | 1.976 | 0.016 | 0.411 | 0.594 | 7.874 | **12.606** | 1,644.1 | 323.59 | **PASSED (0 Violations)** |
| `pmis_scen_aspirational_stress`<br>*(Aspirational District Focus)* | 1.517 | 1.994 | 0.016 | 0.483 | 0.502 | 6.751 | **11.267** | 1,839.4 | 353.67 | **PASSED (0 Violations)** |
| `pmis_scen_quota_saturation`<br>*(Affirmative Quota Saturation)* | 1.518 | 2.017 | 0.013 | 0.508 | 0.505 | 7.664 | **12.229** | 1,694.7 | 350.06 | **PASSED (0 Violations)** |
| `pmis_scen_location_plant_scope`<br>*(Local Plant Allocation)* | 1.507 | 2.216 | 0.013 | 0.491 | 0.484 | 7.739 | **12.455** | 1,664.0 | 355.72 | **PASSED (0 Violations)** |
| `pmis_scen_edge_case_ineligibility`<br>*(Veto & Ineligibility Filter)* | 1.620 | 2.139 | 0.014 | 0.440 | 0.493 | 7.510 | **12.221** | 1,695.8 | 355.83 | **PASSED (0 Violations)** |

### 6.3 Performance Observations
1. **Model & Matching Efficiency:** 
   Core ML scoring of 20,725 pairs takes $\approx 2.0\text{ seconds}$ ($\approx 96 \mu\text{s}/\text{pair}$). The complete Gale-Shapley matching engine (including Quota Choice Functions and Case B de-reservation rematching) runs in $\approx 0.45\text{ seconds}$.
2. **Explanation Generation:**
   Generating 5,740 personalized natural language narratives accounts for $\approx 60\%$ of total pipeline latency ($\approx 7.5\text{ seconds}$). This is acceptable for official batch runs, but can be decoupled into an asynchronous or on-demand query endpoint for interactive UI responses.
3. **Memory Footprint:**
   Total resident set size (RSS) peaked at **$355.8\text{ MB}$**, with a transient run memory delta of $< 40\text{ MB}$, well within standard microservice operating constraints.

---

## 7. Protected Artifact Integrity Checks

All protected model binaries, preprocessing parameters, and data partitions were cryptographically audited before and after Stage 2 implementation.

| Protected Asset Path | Expected Size (Bytes) | Approved Baseline SHA-256 Digest | Post-Stage-2 SHA-256 Digest | Verification Status |
|:---|:---:|:---|:---|:---:|
| `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm` | 136,360 | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | **UNMODIFIED [MATCH]** |
| `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib` | 436 | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | **UNMODIFIED [MATCH]** |
| `experiments/final_models/EXP-03-CATBOOST-REG/model.cbm` | 153,632 | `c8576401aef9ce61145524cae9349c9984232632bb56d6848ae230bbd493345b` | `c8576401aef9ce61145524cae9349c9984232632bb56d6848ae230bbd493345b` | **UNMODIFIED [MATCH]** |
| `experiments/final_models/EXP-03-CATBOOST-REG/preprocessor.joblib` | 436 | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | **UNMODIFIED [MATCH]** |
| `data/processed/canonical/splits/test_pairs.parquet` | 194,121 | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94` | **QUARANTINED & UNTOUCHED** |
| `data/processed/canonical/splits/val_pairs.parquet` | 184,502 | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | **UNMODIFIED [MATCH]** |
| `data/processed/canonical/splits/train_pairs.parquet` | 771,614 | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988` | **UNMODIFIED [MATCH]** |

---

## 8. Preservation of Existing M3.2 Behavior

- **Zero Algorithmic Redesign:** The core candidate-proposing Gale-Shapley algorithm (`DeferredAcceptanceEngine`), affirmative action choice functions (`QuotaChoiceFunction`), and Round-2 de-reservation rematching (`DeReservationManager`) remain completely intact without modification.
- **Identical Invariant Checks:** All 44 pre-existing M3.2 unit tests passed with 100% bitwise identical outcomes.
- **Narrow Bug Fix:** The only modification made to existing allocation files was a 2-line guard in `AllocationValidator.check_blocking_pairs_standard()` (`if not held_priorities.get(int_id): continue`) which prevents a transient `IndexError` when validating an edge case internship with $0$ total capacity.

---

## 9. Known Limitations and Unresolved Issues

1. **Stage Boundary Enforcement:**
   In compliance with governance rules, Stage 2 delivers the core in-memory application pipeline and integration test suite only. No HTTP routes (FastAPI/Flask), database persistence layers (PostgreSQL/SQLAlchemy), or frontend components have been implemented.
2. **Text Explanation Scaling:**
   At national scale ($>100,000$ applicants), generating individual narrative strings for every candidate during batch execution will take $\sim 2\text{ minutes}$. An asynchronous or just-in-time narrative generator is recommended for future stages.
3. **Multiprocessing Potential:**
   Feature extraction currently runs on a single CPU thread. For massive workloads ($>500,000$ preferences), chunking feature generation across multiple processes will yield linear throughput improvements.

---

## 10. Conclusion & Stop Condition

**PMIS M6 Stage 2 is COMPLETE and FULLY VERIFIED.**
- Real CatBoost compatibility inference (`EXP-09`) is seamlessly connected to the M3.2 allocation engine.
- Option A feature and eligibility separation is verified.
- 100% of unit and integration tests pass (81/81).
- 100% of automated quality gates pass (12/12).
- Zero protected files were modified; frozen test data remained quarantined.

**STOP CONDITION ENFORCED:**  
In strict compliance with governance constraints, execution is halted. Stage 3 (System Delivery, Packaging, or Production Service Architecture) will not begin without separate explicit authorization.
