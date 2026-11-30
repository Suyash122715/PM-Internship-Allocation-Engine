# PMIS M6 — Repository Architecture Audit & System Integration Blueprint

> **Document ID**: `docs/M6_INTEGRATION_AUDIT.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M6 — System Integration (Stage 0: Repository Audit & Architecture)  
> **Selected Production Model**: `EXP-09` — CatBoost Regressor ($w_{\text{LLM}}=0.25$, Kish $N_{\text{eff}}=20,791.40$)  
> **Reference Architecture**: Existing PMIS Allocation Engine (Milestone M3.2)  
> **Date**: November 2026  
> **Status**: STAGE 0 COMPLETED — PENDING FORMAL REVIEW & AUTHORIZATION BEFORE STAGE 1  

---

## 1. Executive Summary & Audit Scope

Milestone **M6** establishes the complete architectural integration connecting two independently developed, verified, and audited subsystems:
1. **The Machine Learning Compatibility Scoring Subsystem (Milestones M5.0–M5.4)**: Centered on the winning `EXP-09` CatBoost Regressor, which predicts pairwise candidate–internship compatibility scores $S(c, j) \in [0, 100]$ across $12$ approved merit and logistical features with proven out-of-sample fidelity ($0.9933$ candidate NDCG@5, $0.9972$ internship NDCG@5, $3.8733$ test RMSE, and zero contract violations).
2. **The Allocation & Matching Engine Subsystem (Milestone M3.2)**: A mathematically rigorous implementation of Many-to-One Candidate-Proposing Deferred Acceptance (Gale–Shapley) featuring Indra Sawhney Open-Merit-First vertical reservations, Case B de-reservation rematching, Case C replacement handling, strict capacity constraints, deterministic CRC32 tie-breaking, invariant validators, and natural-language outcome explanations.

### 1.1 Strict Stage 0 Governance Boundary
Under the Stage 0 authorization:
- **Zero source code modifications** have been made.
- **Zero model retraining, fine-tuning, or hyperparameter adjustments** have occurred.
- **The consumed test partition (`test_pairs.parquet`) remains strictly quarantined** and untouched.
- **The existing 44 unit tests and 12 Phase 4 Quality Gates remain fully passing (100% pass rate)**.
- This document provides the comprehensive repository audit, existing interface analysis, dependency mapping, gap identification, risk register, and phased implementation roadmap required prior to initiating Stage 1.

---

## 2. Complete Existing Repository Architecture & Module Map

An exhaustive audit of the workspace was conducted, reviewing all directory trees, data schemas, domain entities, test suites, and documentation.

```
pmis/
├── configs/
│   └── generation_config.yaml                  # Synthetic generation config
├── data/
│   ├── interim/                                # Interim Parquet datasets
│   └── processed/canonical/                    # Phase 4 Canonical Datasets
│       ├── candidates.parquet                  # 5,740 registered candidates
│       ├── internships.parquet                 # 4,347 active internship listings
│       ├── candidate_internship_pairs.parquet  # 34,865 evaluated pairs
│       ├── compatibility_labels.parquet        # 34,865 proxy labels
│       ├── allocation_preferences.parquet      # 20,725 candidate preference records
│       ├── company_exclusions_vetoes.parquet   # 5 company hard veto rules
│       ├── allocation_scenarios.parquet        # 5 policy scenarios
│       ├── manifests/                          # Canonical SHA-256 manifests
│       └── splits/                             # Disjoint splits (train, val, test)
├── docs/                                       # M3.2, M4, M5, and M5.4 audit reports
├── experiments/
│   ├── explainability/M5_3/                    # M5.3 SHAP values, interactions, plots
│   └── final_models/
│       ├── EXP-03-CATBOOST-REG/                # Reference model (w_LLM = 1.00)
│       ├── EXP-09-LLM-WEIGHT-025/              # Selected Model (w_LLM = 0.25)
│       └── M5_4_FINAL_EVALUATION/              # M5.4 test metrics, CIs, and plots
├── models/
│   └── baseline/                               # M4 historical XGBoost baseline
├── scripts/                                    # Pipeline execution scripts
├── src/
│   ├── allocation/                             # M3.2 Matching Subsystem
│   │   ├── __init__.py
│   │   ├── schemas.py                          # Typed domain dataclasses
│   │   ├── eligibility.py                      # Statutory & veto qualification engine
│   │   ├── preference_builder.py               # Candidate preference list builder
│   │   ├── internship_priority.py              # Employer priority & compatibility protocol
│   │   ├── deferred_acceptance.py              # Standard many-to-one Gale-Shapley DA
│   │   ├── quota_policy.py                     # Quota choice function & Quota-Extended DA
│   │   ├── replacement.py                      # Case B de-reservation & Case C replacement
│   │   ├── validators.py                       # Invariants & blocking-pair stability checks
│   │   ├── explanations.py                     # Natural-language outcome explanations
│   │   └── benchmarks/                         # Matching benchmarks (FCFS, Greedy, etc.)
│   ├── evaluation/                             # Ranking & regression evaluation
│   │   ├── ranking_metrics.py                  # NDCG@K, Precision@K, Recall@K, CRC32 tie-breaker
│   │   └── evaluator.py                        # Model evaluation harness
│   ├── models/                                 # [CURRENTLY EMPTY] Planned for inference services
│   └── preprocessing/
│       └── preprocessor.py                     # PMISPreprocessor feature pipeline
└── tests/
    └── unit/                                   # 44 passing unit tests
        ├── test_allocation.py                  # 20 algorithmic test cases
        ├── test_allocation_audit.py            # 11 M3.2 correctness audit tests
        └── test_matching_benchmarks.py         # 13 benchmark comparison tests
```

### 2.1 Audit of the 17 Requested Inventory Items

| Item # | Target Entity / Concept | Current Repository Status | File / Path Location | Audit Finding & Action Required |
|---|---|---|---|---|
| **1** | **EXP-09 Model Artifact** | Present & Intact | `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm` | CatBoost C++ model weights ($136,360$ bytes). Hash verified. Must be loaded read-only. |
| **2** | **EXP-09 Preprocessor** | Present & Intact | `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib` | Fitted `PMISPreprocessor` ($436$ bytes). Holds median imputation values (`gpa: 65.0`). |
| **3** | **Approved Feature Ordering** | Documented & Fixed | `src/preprocessing/preprocessor.py` | Exactly 12 features in invariant order. Must be preserved identically in inference service. |
| **4** | **Model Inference Service** | **MISSING** | `src/models/` is currently empty | Model execution exists only in evaluation scripts. Dedicated production service required. |
| **5** | **Existing Allocation Engine** | Present & Verified | `src/allocation/` | Candidate-proposing DA, Quota-DA, Benchmarks. Fully functional with mock provider. |
| **6** | **Eligibility Implementation** | Present & Verified | `src/allocation/eligibility.py` | `EligibilityEngine` enforces Rules 1-6 (Age, Income, Govt Fam, Premier Bar, Degrees, Tier). |
| **7** | **Candidate Preference Builder** | Present & Verified | `src/allocation/preference_builder.py` | `PreferenceBuilder` validates & prunes stated preferences against pair eligibility. |
| **8** | **Internship Priority Builder** | Present & Verified | `src/allocation/internship_priority.py` | `InternshipPriorityEngine` uses $w_{\text{pref}}=0$, CRC32 ties. Relies on `MockCompatibilityProvider`. |
| **9** | **Deferred Acceptance Implementation** | Present & Verified | `src/allocation/deferred_acceptance.py` & `quota_policy.py` | Verified Many-to-One Gale-Shapley with audit logging. |
| **10** | **Quota Policy Implementation** | Present & Verified | `src/allocation/quota_policy.py` | `QuotaChoiceFunction` implements Open-Merit-First vertical reservations (GEN $\to$ Reserved). |
| **11** | **Replacement & De-reservation** | Present & Verified | `src/allocation/replacement.py` | `DeReservationManager` (Case B Round-2 rematch) & `ReplacementManager` (Case C Modes A/B). |
| **12** | **Validators** | Present & Verified | `src/allocation/validators.py` | `AllocationValidator` verifies Uniqueness, Capacity, Eligibility, Rationality, Stability. |
| **13** | **API Routes & Schemas** | **PARTIAL** | Schemas exist in `schemas.py`; **Zero HTTP routes** | Schemas are purely Python dataclasses. No FastAPI/Flask application or routers exist yet. |
| **14** | **Database Entities / Repositories** | File-Based Only | `data/processed/canonical/*.parquet` | No SQL/ORM layer. Data is stored as Parquet tables. Dataclasses represent domain entities. |
| **15** | **Unit & Integration Tests** | Present (44 tests) | `tests/unit/` | All 44 unit tests pass, but all matching tests rely on `MockCompatibilityProvider`. |
| **16** | **M3.2 & M5 Documentation** | Extensive & Complete | `docs/` | Comprehensive mathematical, algorithmic, explainability, and test evaluation reports exist. |
| **17** | **Frontend Structure** | **NONE** | N/A | No web frontend exists in repo. (Explicitly barred from implementation in M6). |

---

## 3. Evaluation of Existing Contracts & Interfaces

### 3.1 Compatibility Score Provider Protocol
In `src/allocation/internship_priority.py`, the existing matching engine defines an abstract protocol:
```python
class CompatibilityScoreProvider(Protocol):
    def get_compatibility_score(self, candidate: CandidateProfile, internship: InternshipListing) -> float:
        """Returns a scalar compatibility score in [0.0, 100.0]."""
        ...
```
Currently, the only implementation is `MockCompatibilityProvider`, which computes an ad-hoc heuristic score. 

### 3.2 The Preprocessor Contract
`PMISPreprocessor.transform(pairs_df, candidates_df, internships_df, labels_df)` in `src/preprocessing/preprocessor.py` was built for tabular dataset evaluation. It expects `pairs_df` to already contain pairwise joined features:
`skill_overlap_ratio`, `education_tier_delta`, `is_education_eligible`, `location_distance_km`, `is_same_district`, `is_same_state`, `is_role_family_match`.
It merges `candidates_df` for `experience_months`, `gpa_or_percentage`, `willing_to_relocate`, and `internships_df` for `is_remote`, `total_openings`.

### 3.3 Domain Entity Schema Analysis (`src/allocation/schemas.py`)
Comparing the dataclasses in `src/allocation/schemas.py` with canonical Parquet schemas revealed a schema discrepancy:
- `CandidateProfile` contains: `candidate_id`, `age`, `annual_family_income_inr`, `govt_job_family_member`, `highest_education_level`, `institution_type`, `degree_name`, `social_category`, `is_aspirational_district`, `willing_to_relocate`, `home_state`, `home_district`, `gender`, `pwd_status`, `pwd_type`, `primary_skills`, `experience_months`, `gpa_or_percentage`.
  * *Missing*: `role_family_preference`, `languages_known`.
- `InternshipListing` contains: `internship_id`, `organization_name`, `min_education_tier`, `total_openings`, `work_location_district`, `work_location_state`, `is_remote`, `required_skills`, `social_category_quotas`, `women_reservation_pct`, `pwd_reservation_pct`, `monthly_stipend_inr`.
  * *Missing*: `role_family`, `preferred_skills`, `required_languages`.

To allow dynamic feature generation from live objects without breaking existing tests, `CandidateProfile` and `InternshipListing` must be non-destructively extended with optional fields possessing sensible defaults.

---

## 4. Identification of Missing Components & Technical Gaps

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                                 CRITICAL GAPS IDENTIFIED                               │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 1. Production Model Service: No service exists in src/models/ to load EXP-09, enforce │
│    schema validation, execute CatBoost C++ inference, and clamp output to [0, 100].    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. Feature Generation Engine: Preprocessor transform() expects precomputed pair tables.│
│    A standalone feature generator is needed to calculate the 12 features directly from │
│    CandidateProfile and InternshipListing instances.                                   │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. Batch Scoring Optimization: DA priority pre-computation currently queries scores   │
│    pair-by-pair. Without batch vectorization, scoring thousands of pairs sequentially   │
│    would create an unnecessary latency bottleneck.                                     │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 4. ML Explanation Bridge: ExplanationGenerator creates audit logs and eligibility     │
│    rejection reasons, but lacks model-level feature attribution (TreeSHAP summary).    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 5. Application / API Boundary: No service controller or API contract orchestrates the  │
│    end-to-end flow from raw data ingestion to verified allocation output.              │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 5. End-to-End Integrated Architecture & Data Flow

The integrated PMIS allocation architecture connects both systems through clean, decoupled boundaries:

```mermaid
flowchart TD
    subgraph S1["1. INGESTION & ELIGIBILITY"]
        A["Candidate Profiles"] --> E["EligibilityEngine"]
        B["Internship Listings"] --> E
        C["Company Vetoes"] --> E
        E -->|Statutory & Veto Checks| E_OUT["Pair Eligibility Matrix"]
    end

    subgraph S2["2. FEATURE GENERATION & ML SCORING"]
        E_OUT -->|Eligible Candidate-Internship Pairs| FG["PairFeatureGenerator"]
        FG -->|12 Ordered Approved Features| INF["CatBoostInferenceService (EXP-09)"]
        INF -->|Model Prediction S_model| CLIP["Production Clipping: clip(0.0, 100.0)"]
        CLIP -->|Scalar Compatibility S(c, j)| S_MAT["Compatibility Score Matrix"]
    end

    subgraph S3["3. PREFERENCE & PRIORITY FORMULATION"]
        S_MAT --> PB["PreferenceBuilder"]
        A --> PB
        PB -->|Pruned Stated Choices| PREF["Candidate Preference Lists P(c)"]
        
        S_MAT --> PE["InternshipPriorityEngine"]
        B --> PE
        PE -->|S(c, j) + CRC32 Tie-Breaker (w_pref=0)| PRIO["Internship Priority Queues P(j)"]
    end

    subgraph S4["4. QUOTA-CONSTRAINED MATCHING"]
        PREF --> DA["QuotaDeferredAcceptanceEngine"]
        PRIO --> DA
        DA -->|Open-Merit-First Vertical Reservation| MATCH["Tentative Match Result"]
        MATCH --> CASE_B["DeReservationManager (Case B Round-2 Rematch)"]
        CASE_B --> FINAL_MATCH["Final Stable Allocation"]
    end

    subgraph S5["5. VERIFICATION & AUDITABLE EXPLANATIONS"]
        FINAL_MATCH --> VAL["AllocationValidator"]
        VAL -->|Invariants & Blocking Pairs| CERT["Certified Allocation Report"]
        FINAL_MATCH --> EXP["ExplanationGenerator"]
        EXP -->|Candidate & Admin Explanations| AUDIT["Auditable Decision Narratives"]
    end
```

### 5.1 Strict Separation of Concepts
The architecture strictly enforces separation across four fundamental concepts:
1. **Statutory & Pair Eligibility**: Evaluated deterministically by `EligibilityEngine` before ML scoring. Ineligible pairs are never recommended or allocated. High ML scores can never override statutory ineligibility.
2. **Compatibility Fit**: Evaluated by `CatBoostInferenceService` on eligible pairs as a mathematical proxy of merit and logistical alignment $S(c, j) \in [0, 100]$.
3. **Candidate Preference**: Stated explicitly by the candidate ($1$ to $5$ choices). The ML score does not replace the candidate's voice.
4. **Quota Allocation & Matching**: Handled downstream by `QuotaChoiceFunction` under the Indra Sawhney Open-Merit-First doctrine. ML models do not enforce affirmative action quotas.

---

## 6. Technical Risks & Mitigation Strategies

```
┌─────────────────────────────────┬──────────┬───────────┬────────────────────────────────────────────────────────┐
│ Identified Technical Risk       │ Severity │ Likelihood│ Mitigation Strategy                                    │
├─────────────────────────────────┼──────────┼───────────┼────────────────────────────────────────────────────────┤
│ R1: Feature Calculation Drift   │ HIGH     │ MEDIUM    │ Author rigorous parity unit tests verifying that       │
│     between PairFeatureGenerator│          │           │ PairFeatureGenerator matches canonical preprocessor   │
│     and canonical training data.│          │           │ outputs to within 1e-5 tolerance on reference fixtures.│
├─────────────────────────────────┼──────────┼───────────┼────────────────────────────────────────────────────────┤
│ R2: Latency Bottleneck during   │ MEDIUM   │ LOW       │ Implement score_batch() using CatBoost's multi-        │
│     Pairwise DA Precomputation. │          │           │ threaded C++ array evaluation (< 5 μs per pair).       │
├─────────────────────────────────┼──────────┼───────────┼────────────────────────────────────────────────────────┤
│ R3: Demographic Feature Leakage │ CRITICAL │ LOW       │ Enforce an assertion check at the feature generation   │
│     into ML Inference Service.  │          │           │ boundary rejecting any barred demographic attributes.  │
├─────────────────────────────────┼──────────┼───────────┼────────────────────────────────────────────────────────┤
│ R4: Reintroduction of Priority  │ CRITICAL │ LOW       │ Keep w_pref = 0 and aspirational bonus = 0 in employer │
│     Preference Feedback Loop.   │          │           │ priority; employer priority depends strictly on S(c,j).│
├─────────────────────────────────┼──────────┼───────────┼────────────────────────────────────────────────────────┤
│ R5: Existing Test Regressions.  │ HIGH     │ LOW       │ Extend schemas with optional default fields so existing│
│                                 │          │           │ 44 unit tests remain 100% untouched and passing.       │
└─────────────────────────────────┴──────────┴───────────┴────────────────────────────────────────────────────────┘
```

---

## 7. Phased Implementation Roadmap (Stages 0 to 9)

To ensure controlled, independently auditable execution, Milestone M6 is divided into 10 sequential stages:

```
Stage 0: Repository Audit & System Integration Blueprint [COMPLETED - THIS STAGE]
   │
   ▼  [STOP GATE: Awaiting User Approval]
Stage 1: Model Inference Service (`src/models/inference_service.py`)
   │  - Loads EXP-09 model.cbm and preprocessor.joblib read-only.
   │  - Implements CompatibilityScoringService (single & batch scoring).
   │  - Enforces schema validation, 12-feature ordering, and clipping to [0, 100].
   │  - Verification: Dedicated inference unit tests & latency benchmark.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 2: Feature Generation & Parity Validation (`src/preprocessing/feature_generator.py`)
   │  - Implements PairFeatureGenerator to compute 12 features directly from domain objects.
   │  - Non-destructively extends CandidateProfile & InternshipListing schemas.
   │  - Parity verification: 100% agreement against canonical pair dataset.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 3: Eligibility & Compatibility Separation Integration
   │  - Integrates EligibilityEngine as a strict prerequisite filter prior to ML scoring.
   │  - Ensures ineligible pairs are excluded from preference lists and priority queues.
   │  - Verification: Test cases where candidates with high compatibility but failed eligibility are rejected.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 4: Preference Construction Integration
   │  - Connects CompatibilityScoringService into PreferenceBuilder and InternshipPriorityEngine.
   │  - Implements CatBoostCompatibilityProvider fulfilling CompatibilityScoreProvider protocol.
   │  - Preserves candidate preference ordering and employer priority independence (w_pref = 0).
   │
   ▼  [STOP GATE: Review & Approval]
Stage 5: Deferred Acceptance Engine Integration
   │  - Connects batch compatibility precomputation to DeferredAcceptanceEngine.
   │  - Verifies Many-to-One Gale-Shapley matching with real ML scores.
   │  - Verification: Uniqueness, capacity enforcement, and finite termination.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 6: Quota Policy & Case B/C Integration
   │  - Validates Indra Sawhney Open-Merit-First choice function with ML-generated priorities.
   │  - Verifies Case B de-reservation (Round-2 rematching) and Case C replacements under real scores.
   │  - Verification: Substitutability, LAD, and blocking-pair elimination.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 7: Multi-Level Explanations & Auditability Integration
   │  - Extends ExplanationGenerator to provide:
   │    a) Compatibility score attribution (top positive/negative feature drivers).
   │    b) Preference placement rationale.
   │    c) Allocation/rejection narrative with audit log tracing.
   │    d) Administrative macro report.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 8: API Contracts & Application Service Layer (`src/services/allocation_service.py`)
   │  - Designs clean, typed service interfaces and DTOs for end-to-end execution.
   │  - Implements pipeline orchestrator without spinning up HTTP servers or UI.
   │
   ▼  [STOP GATE: Review & Approval]
Stage 9: End-to-End Integration Testing & Performance Scale Evaluation
   │  - Implements comprehensive 20-case integration test suite with synthetic fixtures.
   │  - Benchmarks pipeline scalability across 100, 500, 1,000, 2,000, and 5,000 candidate cohorts.
   │  - Publishes final documentation: M6_INTEGRATION_ARCHITECTURE.md, M6_TESTING_REPORT.md, M6_PERFORMANCE_REPORT.md.
```

---

## 8. Expected File Change Matrix

| File Path | Nature of Change | Stage | Description of Modification |
|---|---|---|---|
| `docs/M6_INTEGRATION_AUDIT.md` | **NEW** | Stage 0 | Comprehensive repository audit and blueprint (this document). |
| `src/models/__init__.py` | **NEW** | Stage 1 | Exposes inference service classes. |
| `src/models/inference_service.py` | **NEW** | Stage 1 | Production `CompatibilityScoringService` loading `EXP-09`. |
| `src/allocation/schemas.py` | **EXTEND** | Stage 2 | Non-destructive addition of optional fields (`role_family_preference`, `role_family`, etc.) with defaults. |
| `src/preprocessing/feature_generator.py` | **NEW** | Stage 2 | `PairFeatureGenerator` computing the 12 approved features from domain objects. |
| `src/allocation/internship_priority.py` | **EXTEND** | Stage 4 | Implement `CatBoostCompatibilityProvider` adopting `CompatibilityScoreProvider`. |
| `src/allocation/explanations.py` | **EXTEND** | Stage 7 | Incorporate feature-level compatibility drivers into candidate narratives. |
| `src/services/__init__.py` | **NEW** | Stage 8 | Services module initialization. |
| `src/services/allocation_service.py` | **NEW** | Stage 8 | High-level pipeline orchestrator coordinating Ingestion $\to$ DA $\to$ Validation. |
| `tests/unit/test_m6_inference_service.py` | **NEW** | Stage 1 | Unit tests for model loading, schema checking, clipping contract. |
| `tests/unit/test_m6_feature_generator.py` | **NEW** | Stage 2 | Parity verification unit tests for feature generation. |
| `tests/integration/test_m6_pipeline.py` | **NEW** | Stage 9 | Full end-to-end integration test suite (20 test cases). |
| `tests/integration/test_m6_performance.py` | **NEW** | Stage 9 | Scalability and latency benchmark across increasing cohort sizes. |
| `docs/M6_*.md` (7 additional docs) | **NEW** | Stages 1-9 | Specific contracts, integration, testing, and performance reports. |

### 8.1 Strictly Protected Assets (Zero Modification)
The following files are cryptographically protected and will NEVER be modified:
- `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm`
- `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib`
- `experiments/final_models/EXP-03-CATBOOST-REG/model.cbm`
- `experiments/final_models/EXP-03-CATBOOST-REG/preprocessor.joblib`
- `data/processed/canonical/splits/test_pairs.parquet`
- `data/processed/canonical/splits/val_pairs.parquet`
- `data/processed/canonical/splits/train_pairs.parquet`
- All historical M5.2, M5.3, and M5.4 experiment records and reports.

---

## 9. Baseline Cryptographic Digests of Protected Artifacts

```
══════════════════════════════════════════════════════════════════════════════════════════════════════
                            STAGE 0 CRYPTOGRAPHIC VERIFICATION BASELINE
══════════════════════════════════════════════════════════════════════════════════════════════════════
  Protected Asset Identifier                  Exact SHA-256 Digest                                     Size (Bytes)
──────────────────────────────────────────────────────────────────────────────────────────────────────
  EXP-09 Model (model.cbm)                    f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe...    136,360
  EXP-09 Preprocessor (preprocessor.joblib)   00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d98...        436
  EXP-03 Model (model.cbm)                    c8576401aef9ce61145524cae9349c9984232632bb56d6848...    153,632
  EXP-03 Preprocessor (preprocessor.joblib)   00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d98...        436
  Canonical Test Pairs (test_pairs.parquet)   04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4...    194,121
  Canonical Val Pairs (val_pairs.parquet)     d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5...    184,502
  Canonical Train Pairs (train_pairs.parquet) 40b1faa7228525b31fa3ca142221eacd9dc6599ba896a815...    771,614
══════════════════════════════════════════════════════════════════════════════════════════════════════
```

---

## 10. Stage 0 Completion & Review Stop Condition

Milestone **M6 Stage 0 (Repository Audit & System Integration Blueprint) is officially complete**.

> [!CAUTION]
> **M6 STAGE 0 STOP CONDITION ENFORCED**:  
> In accordance with the governance protocol specified in Section 17 of the user prompt, **all modifications are halted at this checkpoint**.  
> - No production code in `src/` has been created or modified.  
> - No model weights or canonical datasets have been altered.  
> - All 44 unit tests and 12 quality gates remain in a verified passing state.  
> 
> **I await your formal review and explicit approval of this audit and implementation plan before proceeding to Stage 1 (Model Inference Service).**

---
*Certified by the PMIS Integration & Allocation Engineering Team — November 2026.*