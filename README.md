# PMIS — AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)
> **SIH Problem Statement**: SIH25033  
> **Repository Status**: Phase 4 Canonical Dataset Verified (12/12 Quality Gates Passed); Tier-1/Tier-2 Engine & Full-Stack Platform in Development.  
> **Master Seed**: `20261013`

---

## 1. Project Overview & Mission

The **Prime Minister's Internship Scheme (PMIS)** aims to provide internship opportunities to 1 crore (10 million) youth through India's top 500 companies over five years. The allocation challenge involves matching a large, diverse applicant pool against limited corporate openings across multiple sectors and districts while satisfying strict statutory rules and affirmative action goals.

This system is **not an internship recommendation system or a simple candidate shortlister**. It is an **explainable, quota-aware, two-sided, many-to-one stable allocation platform**.

The system balances:
1. **Candidate Preferences**: Ranked preferences submitted by candidates (up to 5 choices).
2. **Company Preferences**: Candidate rankings based on compatibility scoring and requirements.
3. **Capacity Constraints**: Physical opening limits ($C_j$) per internship.
4. **Statutory Eligibility**: Hard criteria (age 21–24, annual family income $\le$ ₹8L, no permanent government employee in family, exclusion of premier institutes IIT/IIM/IISER/NIT/NLU and postgraduates).
5. **Configurable Affirmative Action Quotas**: Vertical reservation (SC, ST, OBC, EWS, General) and horizontal reservation (PwD, Women), modeled as policy-driven constraints across national or plant scopes.
6. **Vacancy Conversion (Case B)**: Controlled de-reservation/conversion of unfilled category seats to prevent deadweight loss.
7. **Replacement & Displacement (Case C)**: Deterministic tie-breaking and fair displacement under Deferred Acceptance.
8. **End-to-End Auditability & Explainability**: SHAP explanations for pairwise compatibility coupled with transparent allocation decision logs.

---

## 2. Core Architecture

The architecture decouples the problem into three cleanly separated tiers:

```
[ Candidates (5,740) ]           [ Internships (4,347) ]
          │                                 │
          └─────────────────┬───────────────┘
                            ▼
     ┌──────────────────────────────────────────────┐
     │  Tier 1: Feature Preprocessing & ML Scoring  │
     │  - Skill Overlap, Education Delta, Geo Dist  │
     │  - GBDT / XGBoost Compatibility Estimator    │
     │  - Protected attributes strictly excluded    │
     └──────────────────────┬───────────────────────┘
                            ▼
     ┌──────────────────────────────────────────────┐
     │  Tier 2: Preference & Constraint Engine     │
     │  - Candidate Preference Order (Top-5 ranks)  │
     │  - Company Preferences (Scores + Tie-breaks) │
     │  - Hard Statutory & Corporate Veto Filters   │
     └──────────────────────┬───────────────────────┘
                            ▼
     ┌──────────────────────────────────────────────┐
     │  Tier 3: Quota-Aware Deferred Acceptance     │
     │  - Multi-seat Student-Proposing DA           │
     │  - Compartmentalized Reservation Quotas      │
     │  - Case B: Vacancy Conversion Logic          │
     │  - Case C: Deterministic Displacement        │
     └──────────────────────┬───────────────────────┘
                            ▼
     ┌──────────────────────────────────────────────┐
     │  Explainability, Audit & Platform Layer      │
     │  - SHAP Feature Attribution for ML Scores    │
     │  - Transparent Allocation Decision Logging   │
     │  - FastAPI REST Backend + PostgreSQL Storage │
     │  - React / Tailwind Administrative Dashboard │
     └──────────────────────────────────────────────┘
```

---

## 3. Verified Dataset Status (Phase 4 Production)

The dataset foundation was built, cryptographically fingerprinted, and audited across 12 automated quality gates with zero failures.

### Canonical Census (`data/processed/canonical/`)

| Table Name | Row Count | Primary Key | Description & Provenance |
|:---|---:|:---|:---|
| [`candidates.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/candidates.parquet) | **5,740** | `candidate_id` | 640 legacy profiles + 5,100 synthetic PMIS profiles (5,000 active + 100 edge cases). |
| [`internships.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/internships.parquet) | **4,347** | `internship_id` | 2,471 legacy LinkedIn jobs + 376 acquired open listings (MIT) + 1,500 synthetic CSR listings. Total openings = 10,463. |
| [`candidate_internship_pairs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/candidate_internship_pairs.parquet) | **34,865** | `pair_id` | 9,865 legacy reconciled pairs + 25,000 stratified synthetic pairs. |
| [`compatibility_labels.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/compatibility_labels.parquet) | **34,865** | `label_id` | 25,000 synthetic PMIS + 9,865 LLM heuristic. **0 human ground truth (`is_ground_truth=False`)**. |
| [`allocation_preferences.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/allocation_preferences.parquet) | **20,725** | `preference_id` | Top-1 to Top-5 ranked internship choices across 4,966 candidates. |
| [`company_exclusions_vetoes.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/company_exclusions_vetoes.parquet) | **5** | `veto_id` | 4 hard statutory/corporate vetoes + 1 soft language preference rule. |
| [`allocation_scenarios.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/processed/canonical/allocation_scenarios.parquet) | **5** | `scenario_id` | Standardized scenarios (National Pilot, Aspirational Stress, Quota Saturation, Plant Scope, Ineligibility Test). |

### Candidate-Disjoint Splits (`data/processed/canonical/splits/`)

| Split | Pairs | Candidates | Candidate Overlap |
|:---|---:|---:|:---:|
| **Train** | 24,545 (70.4%) | 3,933 | $\emptyset$ (Zero leakage) |
| **Validation** | 4,988 (14.3%) | 787 | $\emptyset$ (Zero leakage) |
| **Test** | 5,332 (15.3%) | 838 | $\emptyset$ (Zero leakage) |

### Preserved Quarantined Records
- **16,828 Phase 3 orphan labels** are fully preserved in [`data/interim/quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet). Zero records were silently deleted.

---

## 4. Technology Stack

* **Machine Learning & Modeling**: Python 3.12, XGBoost, Scikit-learn, NumPy, Pandas, PyArrow, SHAP.
* **Matching & Combinatorial Optimization**: Custom Python Quota-Extended Gale-Shapley (Deferred Acceptance) Engine.
* **Backend API & Service Layer**: FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2.0, Alembic, PostgreSQL.
* **Frontend Administration**: React 18 / TypeScript, Tailwind CSS, Recharts, Lucide Icons.
* **Testing & Verification**: Pytest, automated quality gate assertion suite.

---

## 5. Development Roadmap & Milestones

1. **[DONE] Milestone 0: Canonical Dataset Engineering & Quality Gates Audit**: All 7 tables compiled, validated, and audited.
2. **[IN PROGRESS] Milestone 1: Technical Documentation & Architecture Specification**: README, MODELS, ARCHITECTURE, ALLOCATION_ENGINE, ROADMAP, DECISIONS, LIMITATIONS.
3. **[PENDING] Milestone 2: Preprocessing & Baseline ML Compatibility Pipeline**: Feature engineering without demographic leakage; XGBoost trainer; SHAP explainer.
4. **[PENDING] Milestone 3: Quota-Extended Gale-Shapley Allocation Engine**: Implementation of Multi-Seat DA, Case B (vacancy conversion), Case C (replacement/tie-breaking), blocking pair verifier, and FCFS baseline comparison.
5. **[PENDING] Milestone 4: Backend REST API (FastAPI + PostgreSQL)**: Endpoints for candidates, internships, scenarios, execution, explainability, and analytics.
6. **[PENDING] Milestone 5: Frontend Dashboard (React + TypeScript)**: Responsive admin UI with live execution, analytics, and SHAP visualizations.
7. **[PENDING] Milestone 6: End-to-End Integration, Benchmarking & Deployment**: Docker Compose containerization, test suite, and final evaluation report.

---

## 6. Setup & Verification

### Prerequisites
- Python 3.12+ (with PyTorch `2.6.0+cu124` and XGBoost `3.4.1`)
- NVIDIA GPU with CUDA driver (verified on RTX 3050 6GB)
- Node.js 18+ (for frontend)
- PostgreSQL 15+

### Validating the Existing Quality Gates
```bash
# Run the live 12-gate automated validation suite
python scripts/verify_quality_gates.py
```

### Reproducing Baseline ML Model Training & Evaluation
```bash
# Trains Dummy Regressor and default CUDA-accelerated XGBoost Regressor on train_pairs.parquet
# Evaluates on val_pairs.parquet and test_pairs.parquet; saves artifacts and plots
python scripts/train_baseline.py
```

### Baseline ML Benchmark Summary

| Model | Accelerator | Val RMSE | Val MAE | Val $R^2$ | Val NDCG@5 | Test RMSE | Test $R^2$ | Training Duration |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dummy Regressor** | CPU | 19.4311 | 16.3385 | -0.0016 | 0.9436 | — | — | < 0.05 s |
| **XGBoost Baseline** | **NVIDIA RTX 3050 (CUDA)** | **3.7488** | **2.1342** | **0.9627** | **0.9934** | **4.0190** | **0.9560** | **0.89 s** |

*Note: All artifacts are serialized in `models/baseline/`, and diagnostic plots are saved in `experiments/baseline/plots/`.*

---

## 7. Research Ethics & Data Limitations

1. **Weak Supervision Caveat**: 100% of the 34,865 compatibility labels are weak supervisory signals (`synthetic_pmis` rubric and `llm_heuristic` prompts). They do not represent human employer hiring decisions or ground truth.
2. **Demographic Exclusion**: Social category (`social_category`), gender (`gender`), religion, and disability status (`pwd_status`) are strictly excluded from compatibility scoring features. Affirmative action operates exclusively within the policy-constrained matching layer.
3. **No Unverified Legal Quotas**: Affirmative action percentages are treated as configurable policy objectives rather than universal constitutional mandates on private corporations.
