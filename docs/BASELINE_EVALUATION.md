# Baseline Model Training & Initial Evaluation Report
> **Project**: SIH25033 — AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **Document**: `docs/BASELINE_EVALUATION.md`  
> **Execution Date**: 2026-11-20  
> **Hardware**: HP Victus Laptop — NVIDIA GeForce RTX 3050 6GB Laptop GPU | Intel Core i5-13420H | 16 GB RAM | Windows 11  
> **Environment**: Python 3.12.6, PyTorch 2.6.0+cu124, XGBoost 3.4.1 (CUDA-accelerated)  
> **Status**: **Baseline Established — Stopped for Review**

---

## 1. Data Inspection Findings & Integrity Checks

Prior to training, the canonical dataset in `data/processed/canonical/` was inspected across all seven tables and split files without modifying or regenerating any data.

### 1.1 Dataset Census & Relational Closure
* **Candidates**: 5,740 records (31 columns). Primary key `candidate_id` is 100% unique.
* **Internships**: 4,347 records (29 columns). Primary key `internship_id` is 100% unique. Total opening capacity across all listings: 10,463 seats.
* **Candidate-Internship Pairs**: 34,865 records (16 columns). Primary key `pair_id` is 100% unique.
* **Compatibility Labels**: 34,865 records (17 columns). Exactly 1:1 match with pair records ($\text{set}(\text{Labels.pair\_id}) == \text{set}(\text{Pairs.pair\_id})$). Zero orphan records.
* **Foreign Key Closure**: All `candidate_id` and `internship_id` foreign keys in pairs and labels resolve with zero dangling pointers.

### 1.2 Split Partitioning & Leakage Invariants
* **Train Split**: 24,545 pairs (3,933 distinct candidates; 70.4%).
* **Validation Split**: 4,988 pairs (787 distinct candidates; 14.3%).
* **Test Split**: 5,332 pairs (838 distinct candidates; 15.3%).
* **Candidate Set Intersections**:
  $$\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Val}) = \emptyset$$
  $$\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Test}) = \emptyset$$
  $$\text{Candidates}(\text{Val}) \cap \text{Candidates}(\text{Test}) = \emptyset$$
  *Confirmed: Strict zero candidate-level leakage.*
* **Internship Overlap Across Splits**:
  - Unique internships in Train: 3,164 | Val: 2,164 | Test: 2,158.
  - Overlap: Train-Val = 2,087; Train-Test = 2,088; Val-Test = 1,690.
  - *Observation*: Unlike candidates, internships naturally recur across splits because multiple applicants across India apply to the same central corporate listings.

### 1.3 Label Provenance & Supervisory Signal Caveat
* **Synthetic PMIS Labels**: 25,000 records (71.70%). Mean: **48.99**, Std: **19.62**, Median: **48.75**.
* **LLM Heuristic Labels**: 9,865 records (28.30%). Mean: **69.91**, Std: **7.71**, Median: **68.00**.
* **Human-Verified Ground Truth**: **0 records (0.00%)**.
* **Invariant Check**: Exactly 34,865 records (100.0%) have `is_ground_truth = False`.
* *Crucial Observation*: The two supervisory sources exhibit distinct distributions: `llm_heuristic` scores are clustered more tightly at higher values ($\mu=69.9, \sigma=7.7$), whereas `synthetic_pmis` spans the full spectrum ($\mu=49.0, \sigma=19.6$).

---

## 2. ML Problem Formulation

* **Target Variable**: `composite_score` from `compatibility_labels.parquet`.
* **Nature**: Continuous floating-point value $\in [10.75, 99.25]$ with overall $\mu = 54.91, \sigma = 19.53$.
* **Formulation**: **Continuous Regression with Candidate-Wise Ranking Evaluation**.
* **Justification**:
  1. The target is a fine-grained composite suitability score reflecting skill overlap, education floor satisfaction, and geographic commute viability.
  2. Binarizing continuous scores (e.g. at 50) would discard crucial distance from threshold (e.g., treating a 51% borderline match identically to a 98% ideal placement).
  3. The predicted continuous scores $\hat{S}_{ij}$ are directly consumed downstream by the Deferred Acceptance priority scoring function:
     $$\text{PriorityScore}(c_i, o_j) = w_{\text{comp}} \cdot \hat{S}_{ij} + w_{\text{pref}} \cdot (6 - \text{Rank}_{i, j}) + w_{\text{dist}} \cdot \mathbf{1}_{\text{aspirational}}(c_i)$$
  4. Ranking performance is evaluated explicitly per candidate using NDCG@K, Precision@K, and Recall@K.

---

## 3. Features Selected & Preprocessing Decisions

### 3.1 Approved Feature Matrix (12 Features)
The feature preprocessor (`src/preprocessing/preprocessor.py`) constructs a tabular interaction matrix strictly limited to merit, logistics, and opening requirements:

| Feature Name | Type | Description |
|:---|:---:|:---|
| `skill_overlap_ratio` | Float32 | Jaccard overlap between candidate primary skills and required skills |
| `education_tier_delta` | Float32 | Integer difference: Candidate Education Tier minus Required Tier Floor |
| `is_education_eligible` | Float32 (0/1) | Boolean indicator: Candidate Tier $\ge$ Minimum Tier Floor |
| `location_distance_km` | Float32 | Commute / geodesic distance in km |
| `is_same_district` | Float32 (0/1) | Boolean indicator: candidate home district matches internship district |
| `is_same_state` | Float32 (0/1) | Boolean indicator: candidate home state matches internship state |
| `is_role_family_match` | Float32 (0/1) | Boolean indicator: candidate role family preference aligns with internship |
| `willing_to_relocate` | Float32 (0/1) | Boolean indicator: candidate relocation willingness |
| `experience_months` | Float32 | Candidate practical experience (months) |
| `gpa_or_percentage` | Float32 | Academic score percentage (median-imputed) |
| `is_remote` | Float32 (0/1) | Boolean indicator: remote internship |
| `total_openings` | Float32 | Physical opening capacity of the internship |

### 3.2 Target Leakage & Demographic Exclusion Safeguards
* **Excluded Sub-scores**: `skills_score`, `domain_score`, `location_score`, `seniority_score`, `rationale_text`, `matches_list`, and `gaps_list` from `compatibility_labels.parquet` are strictly excluded as they directly comprise the target label.
* **Excluded Synthetic Artifacts**: `pair_type` (`positive`, `hard_negative`, etc.) is excluded as it is a synthetic generator artifact not available at real-world inference time.
* **Strict Demographic Blindness (ADR-05)**: `social_category`, `gender`, `pwd_status`, `pwd_type`, `annual_family_income_inr`, `govt_job_family_member`, `rural_background`, and `is_aspirational_district` are strictly barred. Affirmative action is handled exclusively in Tier-3 matching, never in ML scoring.
* **Zero-Variance Feature Omission**: `language_compatibility` (100% True in pairs), `duration_months` (fixed 12), and `monthly_stipend_inr` (fixed ₹5,000) have zero variance and are omitted.
* **Leakage-Free Imputation**: `gpa_or_percentage` (25 nulls in candidate table) is imputed using the median strictly fitted on the training split (`65.0`).

---

## 4. Hardware Acceleration & Training Configuration

* **GPU Device**: NVIDIA GeForce RTX 3050 6GB Laptop GPU (`device="cuda"`, `tree_method="hist"`).
* **Training Time**: **0.89 seconds** on 24,545 training pairs.
* **Host System RAM**: 370.2 MB before training $\rightarrow$ 545.1 MB peak (zero memory leak).
* **VRAM Consumption**: 132 MiB used out of 6,144 MiB available (well within 6 GB ceiling).
* **Hyperparameters (Default Baseline — No Tuning)**:
  - `n_estimators`: 100
  - `max_depth`: 6
  - `learning_rate`: 0.3
  - `subsample`: 1.0
  - `colsample_bytree`: 1.0
  - `random_state`: 42

---

## 5. Experimental Results: Dummy vs. Default XGBoost Baseline

### 5.1 Pointwise Regression Performance

| Model | Split | RMSE | MAE | MSE | $R^2$ | Mean Residual | Std Residual | Max Error |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dummy (Mean)** | Train | 19.6286 | 16.4010 | 385.28 | 0.0000 | 0.0000 | 19.6286 | 43.89 |
| **Dummy (Mean)** | Validation | 19.4311 | 16.3385 | 377.57 | -0.0016 | -0.7720 | 19.4158 | 44.60 |
| **XGBoost Baseline** | Train | **3.4822** | **1.8850** | **12.13** | **0.9685** | +0.0048 | 3.4822 | 26.68 |
| **XGBoost Baseline** | **Validation** | **3.7488** | **2.1342** | **14.05** | **0.9627** | -0.0631 | 3.7483 | 24.96 |
| **XGBoost Baseline** | **Test (Frozen)** | **4.0190** | **2.2552** | **16.15** | **0.9560** | -0.1983 | 4.0141 | 24.58 |

### 5.2 Candidate-Wise Ranking Performance
Evaluated across candidates with $\ge 2$ pairs by ordering each candidate's options by predicted score $\hat{S}_{ij}$:

| Model | Split | Candidates Evaluated | NDCG@5 | NDCG@10 | Precision@5 | Precision@10 | Recall@5 | Recall@10 |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Dummy (Mean)** | Validation | 754 | 0.9436 | 0.9567 | 0.6055 | 0.5474 | 0.6766 | 0.8118 |
| **XGBoost Baseline** | **Validation** | 754 | **0.9934** | **0.9952** | **0.6055** | **0.5474** | **0.9256** | **0.9628** |
| **XGBoost Baseline** | **Test (Frozen)** | 794 | **0.9936** | **0.9953** | **0.6161** | **0.5547** | **0.9266** | **0.9610** |

*Note: Precision@K reflects the proportion of top-$K$ options with true score $\ge 50.0$. Recall@K measures what fraction of a candidate's available $\ge 50.0$ options are successfully captured in top-$K$. XGBoost boosts candidate Recall@5 from 67.7% to **92.6%**.*

---

## 6. Training vs. Validation Comparison & Generalization

1. **Low Overfitting**:
   - Train RMSE is 3.4822 vs. Validation RMSE 3.7488 ($\Delta \text{RMSE} = 0.2666$).
   - Train $R^2$ is 0.9685 vs. Validation $R^2$ 0.9627.
   - The minimal gap demonstrates that despite default tree depth (6) and learning rate (0.3), the tabular feature space generalizes cleanly across unseen candidates.
2. **Test Set Verification**:
   - The frozen model was evaluated exactly once on `test_pairs.parquet` (5,332 pairs, 838 unseen candidates).
   - Test RMSE: **4.0190**, Test $R^2$: **0.9560**, Test NDCG@5: **0.9936**.
   - Performance confirms consistent out-of-sample stability with zero data leakage.

---

## 7. Deep Error Analysis & Subgroup Discrepancies

### 7.1 Provenance Discrepancy (Major Weakness Identified)

| Provenance Class | Val Pairs Count | Validation RMSE | Validation MAE | Validation $R^2$ |
|:---|---:|:---:|:---:|:---:|
| `synthetic_pmis` | 3,538 (70.9%) | **1.1539** | **0.7709** | **0.9966** |
| `llm_heuristic` | 1,450 (29.1%) | **6.7154** | **5.4609** | **0.2131** |

**Root Cause Analysis**:
* The baseline XGBoost model achieves near-perfect fidelity on `synthetic_pmis` ($R^2 = 0.9966$), proving it captures the deterministic multi-attribute rubric seamlessly.
* However, on `llm_heuristic` pairs (originating from legacy Phase 2/3 LLM prompts), $R^2$ drops to **0.2131** and RMSE surges to **6.7154**.
* *Why?* Legacy LLM labels incorporated qualitative reasoning from raw text job descriptions and profile narratives that are not fully captured by simple tabular summary features. The LLM labels also have lower variance centered around ~68–72, leading to higher relative residual error.

### 7.2 Performance by Pair Stratum

| Pair Type | Val Count | Mean True Score | Mean Pred Score | MAE | RMSE |
|:---|---:|:---:|:---:|:---:|:---:|
| `positive` | 1,675 | 70.81 | 70.43 | 1.8385 | 3.5273 |
| `hard_negative` | 1,811 | 48.06 | 48.00 | 2.1481 | 3.8239 |
| `borderline` | 557 | 56.65 | 56.70 | 2.5020 | 4.0931 |
| `easy_negative` | 534 | 22.10 | 22.09 | 0.9634 | 1.4886 |
| `negative` | 411 | 63.88 | 63.85 | 4.2230 | 5.3789 |

* The model sharply separates easy negatives ($\bar{S} \approx 22.1$) from positives ($\bar{S} \approx 70.8$).
* The highest residual variance occurs in the `borderline` and legacy `negative` strata.

### 7.3 Feature Importance Breakdown (Gain)

```
location_distance_km     : 0.4399  [========================================]
skill_overlap_ratio      : 0.2400  [======================]
education_tier_delta     : 0.2313  [=====================]
willing_to_relocate      : 0.0459  [====]
is_role_family_match     : 0.0362  [===]
experience_months        : 0.0058  [=]
is_remote                : 0.0008  []
gpa_or_percentage        : 0.0001  []
total_openings           : 0.0001  []
is_education_eligible    : 0.0000  []
is_same_district         : 0.0000  []
is_same_state            : 0.0000  []
```

* **Dominant Predictors**: `location_distance_km` (44.0%), `skill_overlap_ratio` (24.0%), and `education_tier_delta` (23.1%) account for **91.1%** of tree split gain.
* `is_same_district` and `is_same_state` show zero marginal gain because the continuous geodesic distance `location_distance_km` strictly dominates binary proximity flags.

---

## 8. Artifacts & Generated Visualizations

All model artifacts and diagnostic plots are saved in the repository:

### Model Artifacts (`models/baseline/`)
1. [`xgboost_model.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/xgboost_model.json): Serialized XGBoost tree ensemble.
2. [`preprocessing_pipeline.joblib`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/preprocessing_pipeline.joblib): Fitted `PMISPreprocessor` object.
3. [`feature_metadata.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/feature_metadata.json): Approved feature list, types, and imputation values.
4. [`training_config.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/training_config.json): Hardware, seed, and hyperparameters.
5. [`evaluation_metrics.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/evaluation_metrics.json): Complete machine-readable metrics.
6. [`model_metadata.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/models/baseline/model_metadata.json): Model governance and provenance metadata.

### Diagnostic Visualizations (`experiments/baseline/plots/`)
1. [`actual_vs_predicted.png`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/baseline/plots/actual_vs_predicted.png): Validation scatter plot showing strong diagonal concentration along $y = \hat{y}$.
2. [`residual_plot.png`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/baseline/plots/residual_plot.png): Residuals vs fitted values demonstrating zero severe heteroscedasticity.
3. [`error_distribution.png`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/baseline/plots/error_distribution.png): Normal error distribution tightly centered at zero.
4. [`feature_importance.png`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/baseline/plots/feature_importance.png): Relative gain contribution barplot.
5. [`label_distribution_by_provenance.png`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/baseline/plots/label_distribution_by_provenance.png): Kernel density comparison between `synthetic_pmis` and `llm_heuristic` distributions.

---

## 9. Observed Weaknesses

1. **Disparity on LLM Heuristic Labels**: High error on legacy LLM pairs ($R^2 = 0.213$) indicates that tabular metrics alone miss text nuance present in those pairs.
2. **High Learning Rate & Depth**: Default `learning_rate=0.3` and `max_depth=6` were unregularized; hyperparameter tuning with L1/L2 shrinkage (`reg_alpha`, `reg_lambda`) will produce smoother calibrations.
3. **Redundant Binary Proximity Features**: `is_same_district` and `is_same_state` contribute zero gain when `location_distance_km` is present.
4. **Weak Supervision Invariance**: High overall $R^2$ (0.963) reflects learning the synthetic generation formula. It must **not** be mistaken for true human recruiter hiring accuracy.

---

## 10. Recommended Next Phase Experiments (Awaiting Approval)

1. **Regularization & Shrinkage Tuning**: Reduce learning rate ($0.05 - 0.1$), tune tree depth ($3 - 5$), and test `reg_lambda`.
2. **Interaction Feature Refinements**: Create compound terms such as `relocation_x_distance` (relocation willingness interacting with high distance).
3. **TreeSHAP Explainability**: Run TreeSHAP attribution generation for local candidate-internship pair explanations.
4. **Ranking Objective Formulation**: Test pairwise ranking objective (`rank:pairwise` or `rank:ndcg`) to directly optimize candidate preference ordering.
