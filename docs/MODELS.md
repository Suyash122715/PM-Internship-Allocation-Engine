# Machine Learning & Compatibility Scoring Specification
> **Document**: `MODELS.md`  
> **Status**: Controlled Optimization Complete (Phase 3 Complete)  
> **Target Task**: Pairwise Candidate-Internship Compatibility Prediction  
> **Dataset Version**: Phase 4 Canonical (`data/processed/canonical/`)  
> **Baseline Artifacts Location**: `models/baseline/` (Preserved)  
> **Optimized Artifacts Location**: `experiments/optimization/`  
> **Plots Location**: `experiments/optimization/plots/`

---

## 1. Problem Formulation

The compatibility scoring engine evaluates how well a candidate's qualifications, skills, and logistics align with the requirements of an internship opening.

### Mathematical Definition
Given candidate profile $c_i \in \mathcal{C}$ and internship listing $o_j \in \mathcal{O}$, the model estimates a scalar compatibility score:
$$\hat{S}_{ij} = f_\theta(\mathbf{x}_{ij}) \in [0, 100]$$
where $\mathbf{x}_{ij} = \phi(c_i, o_j)$ is an engineered feature vector representing interaction between candidate $i$ and opening $j$, and $\theta$ represents model parameters.

### Target Variable
* **Field**: `composite_score` in `compatibility_labels.parquet`.
* **Characteristics**: Continuous float $\in [10.75, 99.25]$ with $\mu = 54.91, \sigma = 19.53$.
* **Formulation**: Continuous Regression evaluated with both pointwise regression metrics (RMSE, MAE, $R^2$) and candidate-wise ranking metrics (NDCG@K, Precision@K, Recall@K with deterministic CRC32 hash tie-breaking).

---

## 2. Weak Supervision Caveat & Label Provenance

> [!WARNING]
> **CRITICAL RESEARCH LIMITATION: ZERO HUMAN GROUND TRUTH**  
> All 34,865 records in `compatibility_labels.parquet` have `is_ground_truth = False`.
> - **25,000 records (71.7%)**: `synthetic_pmis` (generated via deterministic multi-attribute scoring rubric).
> - **9,865 records (28.3%)**: `llm_heuristic` (generated via LLM prompt heuristics in legacy Phase 2/3).
> - **0 records (0.0%)**: `human_verified` ground truth.

**Operational Implication**: High validation performance ($R^2 = 0.9967$ on synthetic) reflects near-exact recovery of the synthetic generation rubric. On legacy LLM heuristic labels, performance is bounded ($R^2 = 0.2375$, RMSE = 6.61) because 7 of 12 tabular features were constant zero/defaults in LLM pairs.

---

## 3. Candidate-Disjoint Partitioning (Zero Leakage)

| Split File | Pair Count | Candidate Count | Share (%) | Leakage Check |
|:---|---:|---:|---:|:---:|
| `splits/train_pairs.parquet` | 24,545 | 3,933 | 70.4% | $\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Val}) = \emptyset$ |
| `splits/val_pairs.parquet` | 4,988 | 787 | 14.3% | $\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Test}) = \emptyset$ |
| `splits/test_pairs.parquet` | 5,332 | 838 | 15.3% | $\text{Candidates}(\text{Val}) \cap \text{Candidates}(\text{Test}) = \emptyset$ |

* The test set (`test_pairs.parquet`) is strictly quarantined and protected; it was NOT used for hyperparameter tuning or model selection in Phase 3.

---

## 4. Feature Preprocessing Pipeline (`src/preprocessing/preprocessor.py`)

### 4.1 Approved Features (12 Canonical Features)
1. `skill_overlap_ratio` (float32): Jaccard overlap between candidate primary skills and required skills.
2. `education_tier_delta` (float32): Candidate education tier minus minimum required tier.
3. `is_education_eligible` (float32): 1.0 if candidate satisfies minimum tier floor, 0.0 otherwise.
4. `location_distance_km` (float32): Commute / geodesic distance in km.
5. `is_same_district` (float32): 1.0 if candidate home district matches internship district.
6. `is_same_state` (float32): 1.0 if candidate home state matches internship state.
7. `is_role_family_match` (float32): 1.0 if candidate role family preference aligns with internship.
8. `willing_to_relocate` (float32): 1.0 if candidate willing to relocate.
9. `experience_months` (float32): Candidate practical experience (months).
10. `gpa_or_percentage` (float32): Academic score percentage (median-imputed from training set: 65.0).
11. `is_remote` (float32): 1.0 if remote internship.
12. `total_openings` (float32): Seat capacity of internship.

### 4.2 Excluded Features (Fairness & Leakage Invariants)
- **Protected Demographic Attributes**: `social_category`, `gender`, `pwd_status`, `pwd_type`, `annual_family_income_inr`, `govt_job_family_member`, `rural_background`, `is_aspirational_district`.
- **Target Subscores / Leakage**: `skills_score`, `domain_score`, `location_score`, `seniority_score`, `rationale_text`, `matches_list`, `gaps_list`, `pair_type`.
- **Identifiers**: `candidate_id`, `internship_id`, `pair_id`, `legacy_profile_id`, `legacy_job_id`.

---

## 5. Model Architecture & Optimization Evolution

### 5.1 Model Comparison on Validation Split ($N = 4,988$)

| Model Configuration | Status | Val RMSE | Val MAE | Val $R^2$ | Val NDCG@5 | Val Prec@5 | Synthetic RMSE | LLM RMSE |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dummy (Stable Sort)** | Baseline | 19.4311 | 16.3385 | -0.0016 | 0.9436 | 0.5878 | 19.6200 | 18.9600 |
| **Dummy (Unbiased CRC32)** | Audit Floor | 19.4311 | 16.3385 | -0.0016 | 0.8770 | 0.5479 | 19.6200 | 18.9600 |
| **Default XGBoost** | Baseline | 3.7488 | 2.1342 | 0.9627 | 0.9934 | 0.6055 | 1.1539 | 6.7154 |
| **OPT-01-BEST-TUNED** ★ | **Selected** | **3.6910** | **2.0916** | **0.9639** | **0.9932** | **0.6055** | **1.1397** | **6.6103** |
| **OPT-02-NO-DISTANCE** | Ablation | 3.6940 | 2.0982 | 0.9638 | 0.9933 | 0.6055 | 1.1456 | 6.6135 |
| **OPT-03-TRANSFORMED** | Architecture | 3.6938 | 2.0984 | 0.9638 | 0.9933 | 0.6055 | 1.1490 | 6.6118 |

★ *Selected model for schema-compliant integration (`OPT-01-BEST-TUNED`).*

### 5.2 Selected Model Parameters (`OPT-01-BEST-TUNED`)
```json
{
  "tree_method": "hist",
  "device": "cuda",
  "random_state": 42,
  "early_stopping_rounds": 15,
  "max_depth": 5,
  "learning_rate": 0.07,
  "n_estimators": 300,
  "best_iteration": 122,
  "min_child_weight": 3,
  "subsample": 0.85,
  "colsample_bytree": 0.85,
  "reg_alpha": 0.3,
  "reg_lambda": 4.0,
  "gamma": 0.15
}
```

### 5.3 Key Architectural Takeaways
1. **Hyperparameter Tuning Impact**: Early stopping at 122 iterations combined with increased shrinkage ($\eta=0.07$) and higher L2 regularization ($\lambda=4.0$) prevented tree leaf memorization and reduced validation RMSE by $0.0578$ points.
2. **Location Artifact Invariance**: Ablating distance (`OPT-02`) produced identical ranking (NDCG@5 = 0.9933) because the tree substituted `is_same_district` (importance jumped from 12.0% to 24.8%). The model does not depend on synthetic 450km step penalties.
3. **Logarithmic Distance & Friction (`OPT-03`)**: Replaces raw distance with continuous log distance ($\ln(1 + d)$) and relocation friction ($d \times (1 - \text{willing\_to\_relocate})$), eliminating step discontinuities.

---

## 6. Serialized Model Artifacts

- **Baseline Artifacts (Preserved)**: `models/baseline/` (`xgboost_model.json`, `preprocessing_pipeline.joblib`, `feature_metadata.json`, `training_config.json`, `evaluation_metrics.json`, `model_metadata.json`).
- **Phase 3 Tuned Winner**: `experiments/optimization/OPT-01-BEST-TUNED/` (`model.json`, `metrics.json`).
- **Phase 3 Ablation**: `experiments/optimization/OPT-02-NO-DISTANCE/` (`model.json`, `metrics.json`).
- **Phase 3 Continuous**: `experiments/optimization/OPT-03-TRANSFORMED-DISTANCE/` (`model.json`, `metrics.json`).
- **Optimization Search Registry**: `experiments/optimization/hyperparameter_search_results.json`.
- **Diagnostic Plots**: `experiments/optimization/plots/` (`opt01_feature_importance.png`, `model_comparison_metrics.png`, `subgroup_rmse_comparison.png`).
