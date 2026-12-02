# PMIS Development Roadmap & Milestone Tracker
> **Document**: `ROADMAP.md`  
> **Status**: Active Project Tracker  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033

---

## 1. Milestone Overview & Status Summary

| Milestone | Description | Status | Dependencies | Target Artifacts |
|:---|:---|:---:|:---|:---|
| **M0: Dataset & Audit** | Canonical 7-table dataset compilation, provenance tracking, and 12 quality gates audit | **COMPLETED** | None | `data/processed/canonical/`, `manifests/` |
| **M1: Core Documentation** | Architecture, ML formulation, Quota DA algorithm spec, and development roadmap | **COMPLETED** | M0 | `README.md`, `MODELS.md`, `ALLOCATION_ENGINE.md`, `ARCHITECTURE.md`, `ROADMAP.md` |
| **M2: Preprocessing & Baseline ML** | Feature preprocessor, zero-leakage transforms, GPU XGBoost baseline, independent audit | **COMPLETED** | M0, M1 | `src/preprocessing/`, `models/baseline/`, `docs/BASELINE_EVALUATION.md`, `docs/BASELINE_AUDIT.md` |
| **M2.5: Controlled Model Optimization** | 16-trial GPU hyperparameter tuning, feature ablation, continuous distance transform | **COMPLETED** | M2 | `experiments/optimization/`, `docs/OPTIMIZATION_REPORT.md`, `docs/EXPERIMENTS.md` |
| **M3: Allocation Engine Core** | Many-to-One Deferred Acceptance, Quota Choice Functions, Case B (de-reservation), Case C (replacement), tie-breaking, validators | **COMPLETED** | M1, M2.5 | `src/allocation/`, `tests/unit/test_allocation.py`, `docs/ALLOCATION_*.md` |
| **M3.1: Allocation Correctness Audit** | Two-sided preference audit, substitutability proofs, Case B/C stability analysis, policy provenance | **COMPLETED** | M3 | `tests/unit/test_allocation_audit.py`, `docs/ALLOCATION_ENGINE_AUDIT.md`, `docs/ALLOCATION_THEORETICAL_VALIDATION.md` |
| **M3.2: Allocation Engine Corrective Implementation** | Strategy-proof preference decoupling ($w_{\text{pref}}=0$), aspirational bonus removal, Round-2 de-reservation rematching, Case C Mode A/B | **COMPLETED** | M3.1 | `src/allocation/`, `tests/unit/test_allocation_audit.py`, `docs/ALLOCATION_*.md` |
| **M4: Matching Benchmarks** | Blocking pair verification, FCFS baseline, Greedy baseline, and stability suite | **COMPLETED** | M3.2 | `src/allocation/benchmarks/`, `tests/unit/test_matching_benchmarks.py`, `docs/MATCHING_BENCHMARK_*.md` |
| **M4.1: Benchmark Audit & Metric Corrections** | Candidate vs seat rate reconciliation, preference denominator audit, complexity qualification | **COMPLETED** | M4 | `src/allocation/benchmarks/metrics.py`, `tests/unit/test_matching_benchmarks.py`, `docs/MATCHING_BENCHMARK_*.md` |
| **M5.0: Pretraining Audit** | Strict audit of datasets, 0.0% ground truth, label formula proof, LLM feature collapse, zero demographic leakage | **COMPLETED** | M4.1 | `docs/FINAL_MODEL_PRETRAINING_AUDIT.md` |
| **M5.1: Final Model Design & Specification** | Refinements (M5.1.1-M5.1.4), validation independence & stability language (M5.1.5) | **COMPLETED** | M5.0 | `docs/FINAL_MODEL_DESIGN_REVIEW.md`, `docs/FINAL_MODEL_*.md` |
| **M5.2: Model Training & Experimentation** | Execute controlled 11-experiment matrix (XGB, LGBM, CatBoost, LambdaMART, Huber loss, weights) | **COMPLETED** | M5.1 | `experiments/final_models/`, `models/checkpoints/` |
| **M5.3: Model Selection & Explainability** | Multi-criteria selection (EXP-09 selected), TreeSHAP global beeswarm & local attribution narratives | **COMPLETED** | M5.2 | `docs/M5_2_FINAL_EXPERIMENT_REVIEW.md`, `docs/M5_3_EXPLAINABILITY_REPORT.md` |
| **M5.4: Final Model Evaluation** | Single-pass evaluation of frozen selected model on quarantined test set (Test RMSE: 0.1764, Test $R^2$: 0.3957) | **COMPLETED** | M5.3 | `docs/M5_4_FINAL_TEST_EVALUATION_REPORT.md` |
| **M6: Backend API & Service Layer** | FastAPI service, PostgreSQL models, Alembic migrations, background worker, transactional outbox, production hardening | **COMPLETED** | M3, M4, M5 | `src/api/`, `src/database/`, `src/workers/`, `docs/M6_STAGE_3_1_4_INTEGRATION_HARDENING_REPORT.md` |
| **M7: Frontend Dashboard** | React 19 + TypeScript administrative console (`frontend/`), auth, run submission, results, validation & explanations | **COMPLETED** | M6 | `frontend/`, `docs/M7_FRONTEND_DASHBOARD_REPORT.md` |
| **M8: Full Integration & Docker** | Cryptographic HS256 JWT auth, Docker Compose (`api`, `worker`, `postgres`, `frontend`), full-stack integration & release validation | **COMPLETED** | M6, M7 | `docker-compose.yml`, `Dockerfile.backend`, `frontend/Dockerfile`, `docs/M8_FULLSTACK_INTEGRATION_DEPLOYMENT_REPORT.md` |

---

## 2. Phase-by-Phase Detailed Tasks & Acceptance Criteria

### Phase 1: Feature Engineering & Preprocessing (`src/preprocessing/`)
- [x] Task 1.1: Load canonical Parquet files into modular data loaders.
- [x] Task 1.2: Implement interaction feature transformers (skill overlap, education delta, geodesic distance proxy, role match).
- [x] Task 1.3: Enforce strict demographic exclusion (strip `social_category`, `gender`, `pwd_status`, `income`).
- [x] Task 1.4: Guarantee train/val/test disjointness using existing split files (`train_pairs.parquet`, `val_pairs.parquet`, `test_pairs.parquet`).
- [x] Task 1.5: Unit tests verifying zero leakage and identical behavior in batch/inference modes (`experiments/baseline_audit/test_inference_parity.py`).
- **Status**: **100% Complete & Audited**.

### Phase 1.5: Controlled Model Optimization (`experiments/optimization/`)
- [x] Task 1.6: 16-trial systematic hyperparameter exploration across tree depth, learning rate, and L1/L2 regularization on CUDA GPU with early stopping.
- [x] Task 1.7: Unbiased ranking metric evaluation with deterministic pseudo-random hash tie-breaker (CRC32 seed 42).
- [x] Task 1.8: Experiment 2 feature robustness and location distance ablation (`OPT-02-NO-DISTANCE`) and continuous log-transform (`OPT-03-TRANSFORMED-DISTANCE`).
- [x] Task 1.9: Subgroup error evaluation across provenance (synthetic vs LLM heuristic) and geographical strata.
- [x] Task 1.10: Author comprehensive documentation in `docs/OPTIMIZATION_REPORT.md` and update `docs/EXPERIMENTS.md`, `MODELS.md`.
- **Status**: **100% Complete & Audited**.

### Phase 2: Quota-Extended Gale-Shapley Allocation Engine (`src/allocation/`)
- [x] Task 2.1: Implement candidate preference extractor with statutory eligibility pruning (`src/allocation/preference_builder.py`).
- [x] Task 2.2: Implement composite internship priority scoring ($w_{\text{comp}}, w_{\text{pref}}, w_{\text{dist}}$) (`src/allocation/internship_priority.py`).
- [x] Task 2.3: Implement deterministic cryptographic tie-breaking ($\tau_i = \text{CRC32}(c \parallel j \parallel \text{seed})$).
- [x] Task 2.4: Implement Candidate-Proposing Deferred Acceptance with multi-seat capacity ($C_j$) (`src/allocation/deferred_acceptance.py`).
- [x] Task 2.5: Implement Open-Merit-First Vertical Quota compartments (`GEN`, `OBC_NCL`, `SC`, `ST`, `EWS`) (`src/allocation/quota_policy.py`).
- [x] Task 2.6: Implement **Case B: Vacancy Conversion / De-reservation** with policy safeguards and audit logging (`src/allocation/replacement.py`).
- [x] Task 2.7: Implement **Case C: Replacement & Displacement** with localized refill and waitlist tracking (`src/allocation/replacement.py`).
- [x] Task 2.8: Build automated test suite for eligibility, capacity caps, duplicate prevention, and edge cases (`tests/unit/test_allocation.py`, 20 tests passed).
- **Status**: **100% Complete & Audited**.

### Phase 2.5: Independent Allocation Engine Correctness Audit (`tests/unit/test_allocation_audit.py`)
- [x] Task 2.9: Audit two-sided preference coupling and strategy-proofness breakdown (`w_pref` distortion).
- [x] Task 2.10: Formally test Substitutability and Law of Aggregate Demand on Open-Merit-First choice function via exhaustive enumeration (0 violations).
- [x] Task 2.11: Audit stability validator scope (pre-conversion vs post-conversion quota synchronization).
- [x] Task 2.12: Mathematically prove and test Case B localized refill instability counterexample (justified envy).
- [x] Task 2.13: Document Case C localized refill vs full rematching operational trade-offs.
- [x] Task 2.14: Complete 15-item statutory policy provenance audit classifying verified vs synthetic rules.
- [x] Task 2.15: Author `docs/ALLOCATION_ENGINE_AUDIT.md`, `docs/ALLOCATION_THEORETICAL_VALIDATION.md`, `docs/ALLOCATION_POLICY_PROVENANCE.md`.
- **Status**: **100% Complete & Audited (30 total tests passed)**.

### Phase 2.6: Allocation Engine Corrective Implementation (`src/allocation/`)
- [x] Task 2.16: Decouple candidate preference rank from internship priority formula ($w_{\text{pref}} = 0$), restoring $P(j) \perp P(c)$ and strategy-proofness.
- [x] Task 2.17: Remove unapproved additive aspirational district bonus from core priority score.
- [x] Task 2.18: Implement Case B converted quota reconstruction and Round-2 Rematching (`mode="rematch"`) guaranteeing 0 blocking pairs under active converted quotas.
- [x] Task 2.19: Implement Case C explicit Mode A (`LOCAL_REFILL`) and Mode B (`FULL_REMATCH`).
- [x] Task 2.20: Update unit and audit test suite (31 tests passed cleanly, 100% passing).
- [x] Task 2.21: Re-evaluate standardized canonical scenarios in `experiments/allocation/allocation_benchmark_results.json` (0 violations, 0 blocking pairs across all 5 cohorts).
- [x] Task 2.22: Update all technical architecture, policy, testing, and theory documents (`docs/ALLOCATION_*.md`).
- **Status**: **100% Complete & Audited (31 total tests passed)**.

### Phase 3: Matching Benchmarks & Stability Verification (`src/allocation/benchmarks/`)
- [x] Task 3.1: Build Quota-Aware Blocking Pair Verifier and comparative stability benchmark.
- [x] Task 3.2: Implement First-Come-First-Served (FCFS) baseline comparator.
- [x] Task 3.3: Implement Global Greedy Compatibility baseline comparator.
- [x] Task 3.4: Implement Vanilla Deferred Acceptance (no quotas) baseline comparator.
- [x] Task 3.5: Execute benchmark comparison across all 5 standardized scenarios in `allocation_scenarios.parquet` plus isolated synthetic scalability sweep.
- [x] Task 3.6: Author comprehensive benchmark suite documents: `docs/MATCHING_BENCHMARK_DESIGN.md`, `docs/MATCHING_BENCHMARK_RESULTS.md`, `docs/MATCHING_BENCHMARK_ANALYSIS.md`, `docs/MATCHING_BENCHMARK_DECISIONS.md`.
- **Status**: **100% Complete & Audited (42 total unit tests passed, 0 blocking pairs for PMIS Engine)**.

### Phase 3.1: Benchmark Audit & Metric Corrections (`src/allocation/benchmarks/`)
- [x] Task 3.7: Correct candidate allocation rate ($N_{\text{alloc}} / N_{\text{cands}}$) vs seat utilisation ($C_{\text{filled}} / C_{\text{seats}}$) metric decoupling.
- [x] Task 3.8: Separate matched-only preference metrics from unconditional all-candidate metrics with penalty rank $K+1=6$.
- [x] Task 3.9: Correct mechanism descriptions (deterministic candidate-order FCFS, non-cryptographic CRC32 checksum, N/A for quota-blind baselines).
- [x] Task 3.10: Formally qualify scalability complexity as $\mathcal{O}(N \cdot K \cdot C_{\max} \log C_{\max})$ rather than empirical linear proof.
- [x] Task 3.11: Reconcile pooled (candidate-weighted) and macro (scenario-weighted) aggregate tables.
- [x] Task 3.12: Add metric regression tests in `tests/unit/test_matching_benchmarks.py` (44 unit tests passing).
- **Status**: **100% Complete & Audited (44 total unit tests passed)**.

### Phase 4: Final Compatibility Model Development, Selection & Explainability (Milestone M5)
- [x] Task 4.0: Pretraining Audit (M5.0) — audited 34,865 records, 0.0% ground truth, proved 4-part formula identity, exposed LLM feature collapse, confirmed zero demographic leakage (`docs/FINAL_MODEL_PRETRAINING_AUDIT.md`).
- [x] Task 4.1: Final Model Design & Specification (M5.1 / M5.1.1 / M5.1.2 / M5.1.3 / M5.1.4 / M5.1.5) — architecture, 11-experiment matrix, skill coverage, EXP-10/11 partition algorithms, validation independence, precise stability language, LambdaMART checklist, and design reviews (`docs/FINAL_MODEL_*.md`).
- [x] Task 4.2: Model Training & Controlled Experimentation (M5.2) — execute 11-experiment matrix across XGBoost, LightGBM, CatBoost, LambdaMART, Huber loss, and provenance weights (`experiments/final_models/`).
- [x] Task 4.3: Model Selection & TreeSHAP Explainability (M5.3) — apply multi-criteria selection gates, composite utility $J(\mathcal{M})$, global beeswarm, and local waterfall attributions (EXP-09 selected).
- [x] Task 4.4: Final Test Evaluation (M5.4) — single-pass evaluation of frozen selected model on quarantined `test_pairs.parquet` (RMSE: 0.1764, $R^2$: 0.3957).
- **Status**: **100% Complete & Audited**.

### Phase 5: Backend REST API & Engine Integration (Milestone M6)
- [x] Task 5.1: Setup SQLAlchemy 2.0 models for allocation runs, snapshots, results, outbox events, and audit logs (`src/database/`).
- [x] Task 5.2: Create Alembic migration history with forward/backward migrations, PostgreSQL fencing sequence, and database snapshot immutability triggers (`alembic/`).
- [x] Task 5.3: Implement background allocation worker with transactional outbox, lease management, PostgreSQL `FOR UPDATE SKIP LOCKED`, monotonic fencing, and watchdog renewal (`src/workers/`).
- [x] Task 5.4: Implement FastAPI service with 7 endpoints under `/api/v1`, Pydantic v2 schemas, OpenAPI docs, and RBAC authentication (`src/api/`).
- [x] Task 5.5: Production hardening: production secret validation ($\ge 32$ chars), employer tenant isolation, applicant privacy, and crash-recovery integration tests (`tests/integration/test_m6_stage3_1_4_e2e_hardening.py`).
- **Status**: **100% Complete & Audited (191 tests passed)**.

### Phase 6: Frontend Administrative Dashboard (`frontend/`)
- [ ] Task 6.1: Initialize React 18 + TypeScript + Tailwind CSS application.
- [ ] Task 6.2: Build Executive Dashboard showing candidate census, opening counts, and allocation metrics.
- [ ] Task 6.3: Build Allocation Runner page allowing scenario selection and policy parameter configuration.
- [ ] Task 6.4: Build Quota & Diversity Analytics page with Recharts visualizations.
- [ ] Task 6.5: Build Explainability View rendering SHAP feature contributions and allocation narrative.
- **Acceptance Criteria**: Fully functional responsive UI integrated with backend APIs.

### Phase 7: Containerization & Deployment (`deployment/`)
- [ ] Task 7.1: Author Dockerfile for FastAPI backend and React frontend.
- [ ] Task 7.2: Author `docker-compose.yml` integrating PostgreSQL, Backend, and Frontend.
- [ ] Task 7.3: End-to-end integration test running complete allocation flow inside Docker.
- **Acceptance Criteria**: Single-command startup (`docker compose up`) brings up the complete operational platform.
