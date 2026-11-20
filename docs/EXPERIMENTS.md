# Machine Learning Experiment Tracking Log
> **Project**: SIH25033 — AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **Document**: `docs/EXPERIMENTS.md`  
> **Master Random Seed**: `20261013` (Training seed: `42`)  
> **Target Variable**: `composite_score` from `compatibility_labels.parquet`

---

## Experiment Registry

| Experiment ID | Date | Model Type | Accelerator | Split / Size | Val RMSE | Val MAE | Val $R^2$ | Val NDCG@5 | Status | Notes |
|:---|:---:|:---|:---:|:---|:---:|:---:|:---:|:---:|:---:|:---|
| `EXP-00-DUMMY` | 2026-11-20 | DummyRegressor (Mean) | CPU | Train: 24,545 / Val: 4,988 | 19.4311 | 16.3385 | -0.0016 | 0.8770* | Completed | Constant mean predictor benchmark ($\bar{y}=54.65$). *0.8770 with unbiased CRC32 tie-break (0.9436 with stable-sort artifact). |
| `EXP-01-XGB-BASELINE` | 2026-11-20 | XGBoost Regressor (hist) | NVIDIA RTX 3050 (CUDA) | Train: 24,545 / Val: 4,988 | **3.7488** | **2.1342** | **0.9627** | **0.9934** | Completed | Default parameters (lr=0.3, depth=6). Frozen test evaluated once (Test RMSE: 4.0190, $R^2$: 0.9560). |
| `EXP-OPT-01` | 2026-11-20 | XGBoost Regressor (Tuned) | NVIDIA RTX 3050 (CUDA) | Train: 24,545 / Val: 4,988 | **3.6910** | **2.0916** | **0.9639** | **0.9932** | Completed | 16-trial grid search with early stopping (best iter 122). depth=5, lr=0.07, $\lambda=4.0, \alpha=0.3, \gamma=0.15$. Full 12 features. |
| `EXP-OPT-02` | 2026-11-20 | XGBoost Regressor (No Dist) | NVIDIA RTX 3050 (CUDA) | Train: 24,545 / Val: 4,988 | **3.6940** | **2.0982** | **0.9638** | **0.9933** | Completed | Feature ablation removing `location_distance_km` (11 features). District/state substitution preserves ranking parity. |
| `EXP-OPT-03` | 2026-11-20 | XGBoost Regressor (LogDist) | NVIDIA RTX 3050 (CUDA) | Train: 24,545 / Val: 4,988 | **3.6938** | **2.0984** | **0.9638** | **0.9933** | Completed | Continuous transformation: $\ln(1+d)$ + relocation friction interaction ($d \times (1 - \text{reloc})$) (13 features). |
| `EXP-04-XGB-RANKING` | *Pending* | XGBoost Ranker (pairwise) | CUDA | Train: 24,545 / Val: 4,988 | — | — | — | — | Planned | Evaluating listwise/pairwise ranking loss objectives. |

---

## Detailed Experiment Logs

### Experiment `EXP-00-DUMMY`
* **Date**: 2026-11-20
* **Model**: `sklearn.dummy.DummyRegressor(strategy="mean")`
* **Input Features**: None (predicts constant mean)
* **Training Set Target Mean**: 54.6547
* **Metrics**:
  - Train: RMSE = 19.6286, MAE = 16.4010, $R^2$ = 0.0000
  - Validation: RMSE = 19.4311, MAE = 16.3385, $R^2$ = -0.0016
  - Val NDCG@5 = 0.8770 (unbiased tie-breaking with CRC32 pair hash; 0.9436 with legacy pandas stable-sort)
  - Val Precision@5 = 0.5479 (unbiased tie-breaking; 0.5878 with stable-sort)
  - Val Recall@5 = 0.8361 (unbiased tie-breaking; 0.8998 with stable-sort)
* **Conclusion**: With deterministic unbiased tie-breaking, the true reference baseline floor is established at NDCG@5 = 0.8770.

---

### Experiment `EXP-01-XGB-BASELINE`
* **Date**: 2026-11-20
* **Model**: `xgboost.XGBRegressor`
* **Hyperparameters**:
  ```json
  {
    "tree_method": "hist",
    "device": "cuda",
    "n_estimators": 100,
    "max_depth": 6,
    "learning_rate": 0.3,
    "subsample": 1.0,
    "colsample_bytree": 1.0,
    "random_state": 42
  }
  ```
* **Hardware & Runtime**:
  - Compute Device: `cuda:0` (NVIDIA GeForce RTX 3050 6GB Laptop GPU)
  - Wall-clock Training Duration: **0.89 seconds**
* **Metrics Summary**:
  - Train: RMSE = **3.4822**, MAE = **1.8850**, $R^2$ = **0.9685**
  - Validation: RMSE = **3.7488**, MAE = **2.1342**, $R^2$ = **0.9627**
  - Val NDCG@5 = **0.9934**, Precision@5 = **0.6055**, Recall@5 = **0.9256**
  - Frozen Test Split: RMSE = **4.0190**, MAE = **2.2552**, $R^2$ = **0.9560**, NDCG@5 = **0.9936**
* **Provenance Subgroup Breakdown**:
  - `synthetic_pmis` (N=3,538): RMSE = **1.1539**, MAE = **0.7709**, $R^2$ = **0.9966**
  - `llm_heuristic` (N=1,450): RMSE = **6.7154**, MAE = **5.4609**, $R^2$ = **0.2131**
* **Artifacts Stored**: `models/baseline/`

---

### Experiment `EXP-OPT-01` (Tuned Baseline on 12 Features)
* **Date**: 2026-11-20
* **Model**: `xgboost.XGBRegressor` (Hist Gradient Boosting on CUDA)
* **Execution Path**: `scripts/run_optimization_experiments.py`
* **Optimal Hyperparameters (HP-TRIAL-14)**:
  ```json
  {
    "tree_method": "hist",
    "device": "cuda",
    "random_state": 42,
    "early_stopping_rounds": 15,
    "max_depth": 5,
    "learning_rate": 0.07,
    "n_estimators": 300,
    "min_child_weight": 3,
    "subsample": 0.85,
    "colsample_bytree": 0.85,
    "reg_alpha": 0.3,
    "reg_lambda": 4.0,
    "gamma": 0.15
  }
  ```
* **Hardware & Runtime**:
  - NVIDIA GeForce RTX 3050 Laptop GPU (CUDA 12.4)
  - Wall-clock Convergence: **0.95 seconds** (stopped at iteration 122/300)
* **Validation Performance**:
  - RMSE: **3.6910** (improved from 3.7488 baseline, $\Delta = -0.0578$)
  - MAE: **2.0916** (improved from 2.1342 baseline, $\Delta = -0.0426$)
  - $R^2$: **0.9639** (improved from 0.9627 baseline)
  - NDCG@5: **0.9932** (on $N \ge 5$: 0.9891)
  - Precision@5: **0.6055** (on $N \ge 5$: 0.6536)
  - Recall@5: **0.9256** (on $N \ge 5$: 0.8823)
* **Subgroup Metrics**:
  - `synthetic_pmis` (N=3,538): RMSE = **1.1397**, MAE = **0.7450**, $R^2$ = **0.9967**
  - `llm_heuristic` (N=1,450): RMSE = **6.6103**, MAE = **5.3771**, $R^2$ = **0.2375**
* **Artifacts Stored**: `experiments/optimization/OPT-01-BEST-TUNED/` (`model.json`, `metrics.json`)

---

### Experiment `EXP-OPT-02` (Feature Ablation: No Location Distance)
* **Date**: 2026-11-20
* **Objective**: Evaluate whether model ranking depends on synthetic 0/450 km distance bimodal artifact.
* **Ablated Feature**: `location_distance_km` removed completely (11 features remaining).
* **Validation Performance**:
  - RMSE: **3.6940** (only +0.0030 vs OPT-01)
  - MAE: **2.0982**
  - $R^2$: **0.9638**
  - NDCG@5: **0.9933**
  - Precision@5: **0.6055**
  - Recall@5: **0.9256**
* **Feature Importance Shift**:
  - `is_same_district` importance jumped from 12.05% to 24.83%.
  - `is_same_state` importance increased from 0.85% to 4.03%.
  - `skill_overlap_ratio` increased from 12.62% to 15.96%.
* **Conclusion**: Model ranking is robust against distance omission. The tree substitutes district and state alignment with zero loss of ranking discrimination.
* **Artifacts Stored**: `experiments/optimization/OPT-02-NO-DISTANCE/` (`model.json`, `metrics.json`)

---

### Experiment `EXP-OPT-03` (Transformed Distance & Relocation Interaction)
* **Date**: 2026-11-20
* **Objective**: Formulate smooth continuous distance and relocation friction interaction.
* **Engineered Features (13 total)**:
  - $\text{log\_location\_distance} = \ln(1 + \text{location\_distance\_km})$
  - $\text{commute\_relocation\_friction} = \text{location\_distance\_km} \times (1 - \text{willing\_to\_relocate})$
  - Raw `location_distance_km` dropped.
* **Validation Performance**:
  - RMSE: **3.6938**
  - MAE: **2.0984**
  - $R^2$: **0.9638**
  - NDCG@5: **0.9933**
  - Precision@5: **0.6055**
  - Recall@5: **0.9256**
* **Feature Importances**:
  - `log_location_distance`: 8.88%
  - `commute_relocation_friction`: 3.26%
  - `is_same_district`: 29.09%
  - `is_education_eligible`: 39.98%
  - `skill_overlap_ratio`: 10.86%
* **Conclusion**: Eliminates hard step penalties while realistically conditioning distance friction on candidate willingness to relocate.
* **Artifacts Stored**: `experiments/optimization/OPT-03-TRANSFORMED-DISTANCE/` (`model.json`, `metrics.json`)
