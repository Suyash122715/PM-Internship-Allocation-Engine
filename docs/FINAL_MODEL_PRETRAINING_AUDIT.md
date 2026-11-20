# PMIS — Milestone M5.0: Pretraining Audit
## Independent Technical Audit of Datasets, Labels, Features, and Model Baselines

> **Document ID**: `docs/FINAL_MODEL_PRETRAINING_AUDIT.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.0 (Pretraining Audit — Part 1)  
> **Date**: November 2026  
> **Status**: COMPLETED — AWAITING USER REVIEW & APPROVAL BEFORE M5.1  

---

## 1. Executive Summary & Audit Objectives

Milestone M5 marks the transition from the allocation engine (M3.2/M4) to the final development, selection, and explainability of the machine learning compatibility scoring engine.

Before training or tuning new models, this independent pretraining audit was conducted to rigorously verify:
1. **Canonical Dataset Completeness & Isolation**: Physical verification of all records, missing values, default fills, and split boundaries.
2. **Label Provenance & Quality**: Dissecting the origin of compatibility labels, testing formula reconstruction, and contrasting synthetic vs LLM-heuristic records.
3. **12-Feature Engineering Pipeline**: Per-feature distributional analysis, correlation with target, leakage risks, and real-world inference availability.
4. **Demographic Neutrality & Statutory Separation**: Proving strict zero-leakage of protected attributes (`social_category`, `gender`, `pwd_status`, `income`) and analyzing proxy correlations.
5. **Existing Model Performance**: Deconstructing the historical baseline ($R^2 \approx 0.963$) and tuned model (`OPT-01-BEST-TUNED`) to determine whether high performance represents true generalisation or the trivial re-learning of synthetic formulas.

### Key Audit Findings

| Audit Dimension | Finding | Technical Implication |
|:---|:---|:---|
| **Human Ground Truth** | **0.0% Human Ground Truth** (0 / 34,865 pairs). 100% `unreviewed`. | Performance against existing labels cannot be claimed as real-world employer hiring accuracy. |
| **Label Composition** | **71.71% `synthetic_pmis`** (25,000 pairs), **28.29% `llm_heuristic`** (9,865 pairs). | The dataset is a hybrid of rule-based formulas and LLM prompt outputs. |
| **Synthetic Label Nature** | **100.0% exact match** with the deterministic 4-part linear rubric: $0.40 \cdot \text{skill} + 0.25 \cdot \text{education} + 0.20 \cdot \text{location} + 0.15 \cdot \text{domain}$. | Tree-based models easily achieve $R^2 = 0.9966$ on synthetic records by memorizing linear/step approximations of the generator. |
| **LLM Record Degeneration** | **7 out of 12 features are CONSTANT** in all 9,865 LLM records (`location_distance_km=0.0`, `is_same_district=1`, `is_same_state=1`, `education_tier_delta=0`, `is_education_eligible=1`, `gpa_or_percentage=75.0`, `total_openings=2.0`). | LLM records collapse spatial and educational features, causing XGBoost validation $R^2$ to drop to **0.2131** (RMSE 6.72). |
| **High $R^2$ Deconstruction** | The overall validation $R^2 = 0.9627$ is a **statistical illusion**: 72% of the validation set is synthetic ($R^2 = 0.9966$), which completely masks the near-total inability to explain the LLM heuristic ($R^2 = 0.2131$). | Baseline and tuned models are essentially synthetic rubric emulators. |
| **Location Bimodality** | `location_distance_km` has **28.73% zero-km pairs** (all LLM pairs) vs synthetic mean of 421 km. In baseline XGBoost, distance contributed **43.99% of total gain importance**. | The model heavily exploited distance to separate data provenances rather than real-world commute friction. |
| **Demographic Blindness** | **100% excluded** from model features (`APPROVED_FEATURE_COLUMNS`). | Compatibility prediction is strictly merit-based. Affirmative action is handled exclusively by the M3.2 Deferred Acceptance engine. |
| **Split Isolation** | **0 candidate overlap** across Train, Validation, and Test splits. | Candidate-level grouping is strictly preserved. |

> [!IMPORTANT]
> **Hard Stop Condition Enforced**: In accordance with project instructions, **no models have been trained or tuned**, no split files or canonical datasets have been modified, and no synthetic records or labels have been altered during this audit.

---

## 2. Canonical Dataset & Split Verification

### 2.1 Physical Record Counts and Schemas

All canonical Parquet files located in `data/processed/canonical/` were inspected and verified:

| Canonical Table | Total Records | Unique Entity IDs | Columns | Status | Notes |
|:---|:---:|:---:|:---:|:---:|:---|
| `candidates.parquet` | 5,740 | 5,740 `candidate_id` | 31 | Verified | 182 candidates have 0 paired interactions in the dataset. |
| `internships.parquet` | 4,347 | 4,347 `internship_id` | 29 | Verified | Covers diverse public/private sector listings across India. |
| `candidate_internship_pairs.parquet` | 34,865 | 34,865 `pair_id` | 16 | Verified | 5,558 unique candidates, 3,298 unique internships. **0 duplicate pairs**. |
| `compatibility_labels.parquet` | 34,865 | 34,865 `label_id` | 17 | Verified | 1-to-1 match with `candidate_internship_pairs.parquet`. |
| `allocation_preferences.parquet` | 20,725 | 20,725 `preference_id` | 7 | Verified | Canonical choices used for M3/M4 allocation scenarios. |
| `allocation_scenarios.parquet` | 5 | 5 `scenario_id` | 12 | Verified | Standardized benchmark scenario configurations. |
| `company_exclusions_vetoes.parquet` | 5 | 5 `veto_id` | 7 | Verified | Sectoral and employer policy constraints. |

### 2.2 Split Isolation & Disjoint Partitioning

The dataset splits in `data/processed/canonical/splits/` were evaluated for candidate-level and internship-level overlap:

| Split Partition | Pair Count | Proportion | Unique Candidates | Unique Internships | Candidate Overlap with Other Splits |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Train** (`train_pairs.parquet`) | 24,545 | 70.40% | 3,933 | 3,164 | **0** (strictly disjoint) |
| **Validation** (`val_pairs.parquet`) | 4,988 | 14.31% | 787 | 2,164 | **0** (strictly disjoint) |
| **Test** (`test_pairs.parquet`) | 5,332 | 15.29% | 838 | 2,158 | **0** (strictly disjoint) |
| **Total Split Rows** | **34,865** | **100.0%** | **5,558** | **3,298** | **Zero Candidate Leakage** |

#### Split Partition Observations:
1. **Candidate-Disjointness**: 
   $$\text{Train} \cap \text{Val} = \emptyset, \quad \text{Train} \cap \text{Test} = \emptyset, \quad \text{Val} \cap \text{Test} = \emptyset$$
   All 5,558 paired candidates belong to exactly one split partition. There is zero candidate-level identity leakage.
2. **Internship Overlap**:
   - 1,677 internships appear across **all three splits**.
   - Train-Val internship overlap: 2,087 internships.
   - Train-Test internship overlap: 2,088 internships.
   - Val-Test internship overlap: 1,690 internships.
   - *Audit Conclusion*: This structure reflects a **"new candidates applying to known internships"** setting. The model is evaluated on unseen candidate profiles, but the internship descriptions and requirements have largely been seen in training. Generalisation to completely novel employers/roles remains untested.

### 2.3 Data Completeness, Missing Values, and Constant Fields

#### Non-Zero Missing Fields:
- `candidates.parquet`:
  - `legacy_profile_id`: 5,100 nulls (88.85%) — deprecated historical tracking field.
  - `pwd_type`: 5,501 nulls (95.84%) — validly null for non-PwD candidates.
  - `gpa_or_percentage`: 25 nulls (0.436%) — imputed using the training cohort median (65.0%).
- `internships.parquet`:
  - `legacy_job_id`: 1,500 nulls (34.51%) — deprecated legacy identifier.
- `candidate_internship_pairs.parquet`:
  - `legacy_pair_id`: 25,000 nulls (71.71%) — null for all Phase 4 synthetic records.
- `compatibility_labels.parquet`:
  - `rationale_text`: 9,865 nulls (28.30%) — missing for 100% of the `llm_heuristic` pairs.

#### Near-Constant and Statutory Constant Fields:
Several fields exhibit zero or near-zero variance across canonical tables due to scheme regulations or synthetic defaults:
- `monthly_stipend_inr`: **100% constant at 5,000.0 INR** (statutory PMIS allowance).
- `one_time_grant_inr`: **100% constant at 6,000.0 INR** (statutory PMIS incidentals grant).
- `duration_months`: **100% constant at 12 months** (standard PMIS tenure).
- `women_reservation_pct`: **100% constant at 33.0%**.
- `pwd_reservation_pct`: **100% constant at 4.0%**.
- `language_compatibility`: **100% constant at True**.
- `sampling_weight`: **100% constant at 1.0**.
- `review_status`: **100% constant at 'unreviewed'**.
- `is_ground_truth`: **100% constant at False**.

---

## 3. Label-Quality & Provenance Investigation

### 3.1 Provenance Distribution Across Splits

The compatibility labels table (`compatibility_labels.parquet`) contains 34,865 records partitioned between two distinct generation pipelines:

| Provenance Class | Raw Label Source | Total Count | Proportion | Train Count (%) | Val Count (%) | Test Count (%) |
|:---|:---|:---:|:---:|:---:|:---:|:---:|
| `synthetic_pmis` | `calibrated_pmis_rubric_v1` | 25,000 | 71.71% | 17,711 (72.16%) | 3,538 (70.93%) | 3,751 (70.35%) |
| `llm_heuristic` | `gemini-2.5-flash-lite+static` | 9,865 | 28.29% | 6,834 (27.84%) | 1,450 (29.07%) | 1,581 (29.65%) |
| **Human Ground Truth** | *None* | **0** | **0.00%** | **0 (0.00%)** | **0 (0.00%)** | **0 (0.00%)** |

Both provenance classes are distributed evenly across splits (~71% synthetic, ~29% LLM), guaranteeing consistent provenance mixing between training and evaluation.

### 3.2 Mathematical Formula Reconstruction

Historically, synthetic records were generated using a weighted linear combination of 4 sub-scores:
$$\text{Formula Score} = 0.40 \cdot \text{skills\_score} + 0.25 \cdot \text{seniority\_score} + 0.20 \cdot \text{location\_score} + 0.15 \cdot \text{domain\_score}$$

The audit evaluated the absolute difference between `composite_score` and this formula across all 34,865 records:

```python
diff = |composite_score - (0.40 * skills_score + 0.25 * seniority_score + 0.20 * location_score + 0.15 * domain_score)|
```

| Subset | Count | Mean Absolute Diff | Max Absolute Diff | Exact Match Rate ($\Delta < 10^{-4}$) |
|:---|:---:|:---:|:---:|:---:|
| **All Records** | 34,865 | 0.7346 | 6.2500 | 71.71% |
| **`synthetic_pmis`** | **25,000** | **0.0000** | **0.0000** | **100.00%** |
| **`llm_heuristic`** | **9,865** | **2.5962** | **6.2500** | **0.02%** |

#### Critical Findings:
1. **Mathematical Identity for Synthetic Pairs**: For all 25,000 synthetic records, `composite_score` is **100% mathematically identical** to the 4-part weighted rubric. There is zero noise, zero variance, and zero human annotation.
2. **LLM Divergence**: For the 9,865 LLM records, Gemini 2.5 Flash Lite generated sub-scores and composite scores that deviated slightly from the rigid formula (mean divergence 2.60 points, max 6.25 points). Only 2 out of 9,865 pairs had an exact formula match.

### 3.3 Target Score Distribution by Provenance and Pair Type

The target `composite_score` exhibits stark distributional differences across provenances:

| Metric | Overall Target | `synthetic_pmis` | `llm_heuristic` |
|:---|:---:|:---:|:---:|
| **Count** | 34,865 | 25,000 | 9,865 |
| **Mean** | 54.91 | 48.99 | **69.91** |
| **Std Dev** | 19.53 | 19.62 | **7.71** |
| **Min** | 10.75 | 10.75 | **56.00** |
| **25th Percentile** | 40.25 | 35.75 | 64.00 |
| **Median** | 60.25 | 48.75 | 68.00 |
| **75th Percentile** | 69.00 | 63.75 | 75.00 |
| **Max** | 99.25 | 99.25 | 98.00 |
| **Skewness** | -0.499 | -0.088 | +0.715 |
| **Kurtosis** | -0.546 | -0.723 | -0.270 |

```
Synthetic Target Distribution (Mean = 48.99, Std = 19.62, Min = 10.75, Max = 99.25):
[10.75] ======================================= [99.25]  (Full dynamic range)

LLM Heuristic Target Distribution (Mean = 69.91, Std = 7.71, Min = 56.00, Max = 98.00):
                                       [56.00] ======= [98.00]  (Truncated lower tail)
```

#### Distribution Analysis:
1. **Truncation of Negative Samples in LLM Data**: The minimum `composite_score` in the LLM heuristic dataset is **56.00**. There are **zero poor/incompatible pairs (< 56.0)** in the LLM records. The prompt used during LLM generation systematically biased scores upward (mean = 69.91 vs 48.99 for synthetic).
2. **Pair Type Stratification**:
   - `easy_negative` (3,750 pairs, all synthetic): Mean = 27.04 (range 10.75 – 44.75).
   - `borderline` (3,750 pairs, all synthetic): Mean = 31.24 (range 10.75 – 91.25).
   - `hard_negative` (12,701 pairs, synthetic): Mean = 61.12 (range 21.25 – 99.25).
   - `positive` (11,699 pairs, synthetic): Mean = 61.68 (range 21.25 – 99.25).
   - `negative` (2,965 pairs, all LLM): Mean = 66.75 (range 56.00 – 98.00). Notice that `negative` LLM pairs have higher average scores (66.75) than `positive` synthetic pairs (61.68)!

### 3.4 Linear Regression Benchmark on Target Reconstruction

To test whether the 12 input features trivially reconstruct the target, standard Ordinary Least Squares (OLS) Linear Regression models were fitted on training data and evaluated on validation data separately by provenance:

| Provenance Subset | Validation $R^2$ | Validation RMSE | Key Fitted Linear Coefficients |
|:---|:---:|:---:|:---|
| **`synthetic_pmis`** | **0.9178** | **5.6639** | `is_role_family_match` (+22.66), `is_education_eligible` (+21.47), `skill_overlap_ratio` (+17.43), `willing_to_relocate` (+9.17), `location_distance_km` (-0.015/km), Intercept (+16.58). |
| **`llm_heuristic`** | **0.2019** | **6.7629** | *Features degenerate; only 5 features possess non-zero variance.* |

#### The Explanatory Paradox:
- A simple linear combination of 5 features reconstructs **91.78% of the synthetic label variance** without any tree splits, non-linearities, or interactions.
- On LLM records, linear regression achieves only $R^2 = 0.2019$.
- This mathematically proves that XGBoost’s high performance ($R^2 \approx 0.963$) is overwhelmingly driven by **fitting the closed-form synthetic formula**.

---

## 4. 12-Feature Engineering Pipeline Deep Dive

### 4.1 Feature Schema and Verification

The 12 features specified in `APPROVED_FEATURE_COLUMNS` (`src/preprocessing/preprocessor.py`) were individually audited:

```mermaid
flowchart LR
    A["Candidate Profile<br>(31 cols)"] --> C["PMISPreprocessor.transform()"]
    B["Internship Listing<br>(29 cols)"] --> C
    D["Pair Interaction<br>(16 cols)"] --> C
    C -->|Strict Demographic Filter| E["Approved 12 Features Matrix X"]
    C -->|Strip IDs & Track Meta| F["Metadata (pair_id, candidate_id)"]
    C -->|Separate Target| G["y (composite_score)"]
```

| # | Feature Name | Dtype | Train Mean ± Std | Synthetic Mean | LLM Mean | Target Corr ($r$) | Real-World Availability |
|:---:|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| 1 | `skill_overlap_ratio` | `float32` | $0.360 \pm 0.343$ | 0.423 | 0.197 | **+0.4992** | Candidate CV skills $\cap$ required skills. Available at application time. |
| 2 | `education_tier_delta` | `float32` | $-0.145 \pm 1.859$ | -0.201 | **0.000** | **+0.3380** | Difference between candidate tier and internship floor. Available. |
| 3 | `is_education_eligible` | `float32` | $0.678 \pm 0.467$ | 0.554 | **1.000** | **+0.5771** | Binary floor check: candidate tier $\ge$ min tier. Available. |
| 4 | `location_distance_km` | `float32` | $303.85 \pm 208.73$ | 421.09 | **0.000** | **-0.4846** | Geodesic distance (Haversine) between home and work. Available. |
| 5 | `is_same_district` | `float32` | $0.287 \pm 0.452$ | 0.012 | **1.000** | **+0.4850** | Binary match between candidate district and workplace. Available. |
| 6 | `is_same_state` | `float32` | $0.329 \pm 0.470$ | 0.071 | **1.000** | **+0.4796** | Binary match between candidate state and workplace. Available. |
| 7 | `is_role_family_match` | `float32` | $0.630 \pm 0.483$ | 0.718 | 0.402 | **+0.3772** | Candidate role preference $\cap$ internship sector family. Available. |
| 8 | `willing_to_relocate` | `float32` | $0.425 \pm 0.494$ | 0.354 | 0.610 | **+0.2575** | Self-reported candidate relocation mobility flag. Available. |
| 9 | `experience_months` | `float32` | $24.93 \pm 41.66$ | 5.52 | **75.25** | **+0.3707** | Total candidate experience in months. Available. |
| 10 | `gpa_or_percentage` | `float32` | $72.38 \pm 8.43$ | 71.36 | **75.00** | **+0.0870** | Academic score (median imputed if null). Available. |
| 11 | `is_remote` | `float32` | $0.048 \pm 0.214$ | 0.037 | 0.077 | **+0.0385** | Remote work modality flag. Available. |
| 12 | `total_openings` | `float32` | $2.831 \pm 1.380$ | 3.152 | **2.000** | **-0.1720** | Total openings for the internship listing. Available. |

### 4.2 Detailed Per-Feature Audit

#### Feature 1: `skill_overlap_ratio`
- **Meaning**: Jaccard similarity index between candidate's extracted technical skills and internship's required/preferred skills:
  $$\text{Overlap} = \frac{|\text{Candidate Skills} \cap \text{Internship Skills}|}{|\text{Internship Skills}|}$$
- **Distribution**: Bounded $[0.0, 1.0]$. Median = 0.333, Mean = 0.360. In synthetic pairs, mean is 0.423; in LLM pairs, mean is 0.197.
- **Correlation**: Strongest positive correlation with synthetic score ($r = +0.8116$ within synthetic cohort; $r = +0.2159$ within LLM).
- **Leakage Risk**: None. Computed strictly from raw skill sets declared at registration.
- **Inference Availability**: 100% available at real-world submission.

#### Feature 2: `education_tier_delta`
- **Meaning**: Integer difference between candidate's educational attainment tier and the minimum educational floor specified by the internship (e.g. Master = 5, Graduate = 4, Diploma = 3, 12th = 2, 10th = 1).
- **Distribution**: Integer span $[-5, +5]$. Mean = $-0.145$.
- **Critical Finding**: In the LLM heuristic cohort (9,865 records), `education_tier_delta` is **identically 0.0 for every single record**.
- **Leakage Risk**: None.
- **Inference Availability**: 100% available from candidate and listing education tiers.

#### Feature 3: `is_education_eligible`
- **Meaning**: Binary statutory eligibility floor ($\mathbb{I}[\text{candidate\_tier} \ge \text{min\_tier}]$).
- **Distribution**: 67.8% eligible in training set.
- **Critical Finding**: **100.0% eligible** in the LLM heuristic cohort. In tuned XGBoost (`OPT-01`), this feature accounts for **51.12% of total feature importance**.
- **Leakage Risk**: None.

#### Feature 4: `location_distance_km`
- **Meaning**: Geodesic distance in kilometers calculated via the Haversine formula between candidate home coordinates and internship job site coordinates.
- **Distribution & Bimodality**:
  - Training mean: 303.85 km, Std: 208.73 km. Max: 450.0 km.
  - Exactly **7,051 pairs (28.73%) have `location_distance_km` = 0.0 km**.
  - **100% of LLM heuristic records have `location_distance_km` = 0.0 km**.
  - For synthetic records, distance averages 421.09 km (median 450.0 km).
  - *Distortion Analysis*: Because all LLM pairs were synthesized without geodesic calculation, distance acts as a surrogate indicator for label provenance. In baseline XGBoost, distance contributed **43.99% of total gain importance**.

#### Feature 5 & 6: `is_same_district` and `is_same_state`
- **Meaning**: Administrative geographic match indicators.
- **Critical Finding**: In LLM heuristic records, **both features are 100% True (1.0)** across all 9,865 pairs. In synthetic records, local district matches represent only 1.2% and same state matches represent 7.1%.

#### Feature 7: `is_role_family_match`
- **Meaning**: Binary flag indicating whether the internship's functional domain matches the candidate's self-declared primary role family preference.
- **Distribution**: 63.0% match rate across training pairs (71.8% in synthetic, 40.2% in LLM).
- **Correlation**: $r = +0.6952$ in synthetic data; $r = +0.4501$ in LLM data. Represents genuine career interest alignment.

#### Feature 8: `willing_to_relocate`
- **Meaning**: Self-declared boolean indicating whether the candidate is willing to relocate outside their home district/state.
- **Distribution**: 42.5% willing to relocate (35.4% in synthetic, 61.0% in LLM).
- **Correlation**: $r = +0.2229$ in synthetic; slightly negative ($r = -0.0923$) in LLM.

#### Feature 9: `experience_months`
- **Meaning**: Candidate prior work experience in months.
- **Distribution**:
  - Synthetic mean: **5.52 months** (median 0.0 months). Fits PMIS target profile (youth/recent graduates).
  - LLM heuristic mean: **75.45 months (~6.3 years)**, maximum 240 months (20 years)!
  - *Audit Finding*: The LLM dataset incorporates resumes with extensive prior experience, which contradicts the statutory profile of PMIS (designed for unemployed youth aged 21–24).

#### Feature 10: `gpa_or_percentage`
- **Meaning**: Normalized academic performance metric on a 0–100 scale.
- **Distribution**:
  - Synthetic cohort: Normal distribution around mean = 71.36%, range 55.01% – 87.99%.
  - LLM heuristic cohort: **100% constant at 75.0%**.
  - *Audit Finding*: GPA was not varied during LLM pair generation.

#### Feature 11: `is_remote`
- **Meaning**: Flag for virtual/telecommuting internships.
- **Distribution**: 4.8% remote in training data (3.7% in synthetic, 7.7% in LLM). Near-zero correlation with target ($r = +0.0385$).

#### Feature 12: `total_openings`
- **Meaning**: Seat capacity of the internship listing.
- **Distribution**: Mean = 2.83, range 1 – 10. In LLM pairs, **100% constant at 2 openings**.

---

## 5. Demographic Neutrality & Statutory Separation Audit

### 5.1 Verification of Complete Demographic Blindness

To uphold Constitutional equality standards and prevent algorithmic discrimination, the compatibility model must remain completely blind to protected personal characteristics.

The preprocessor source code (`src/preprocessing/preprocessor.py`) was audited:
1. `BARRED_COLUMNS` explicitly identifies 8 protected demographic attributes:
   `social_category`, `gender`, `pwd_status`, `pwd_type`, `annual_family_income_inr`, `govt_job_family_member`, `rural_background`, `is_aspirational_district`.
2. Physical inspection of `APPROVED_FEATURE_COLUMNS` and the transformed training matrix `X_train` confirms:
   $$\text{APPROVED\_FEATURE\_COLUMNS} \cap \text{BARRED\_COLUMNS} = \emptyset$$
   **Zero demographic features are passed to the compatibility model.**

### 5.2 Proxy Correlation Analysis

Although demographic attributes are strictly excluded from the feature matrix, the audit investigated whether the target `composite_score` or candidate interaction features correlate with demographic attributes:

| Demographic Attribute | Type | Target Correlation / Group Disparity | Underlying Cause & Risk Assessment |
|:---|:---:|:---|:---|
| **`social_category`** | Categorical | Group Means: `GEN` = **59.06**, `EWS` = 48.88, `OBC_NCL` = 48.87, `SC` = 48.98, `ST` = 48.53 | **Disparity Observed**: `GEN` candidates average ~10 points higher. Audit reveals this is driven by dataset composition: LLM heuristic records (which have higher average scores of 69.9) contain a disproportionate share of `GEN` candidate profiles. |
| **`rural_background`** | Binary | Pearson $r = \mathbf{-0.2773}$ ($p < 10^{-200}$) | **Proxy Correlation**: Rural candidates have greater average location distances to industrial centers and slightly lower educational tier deltas, leading to lower rubric scores. |
| **`is_aspirational_district`** | Binary | Pearson $r = \mathbf{-0.1757}$ ($p < 10^{-160}$) | Similar to rural background, aspirational district candidates have higher geodesic distances to major urban corporate internships. |
| **`gender`** | Categorical | Group Means: `Female` = 55.45, `Male` = 54.21, `Transgender` = 48.22 | Marginal variation between male and female candidates. |
| **`pwd_status`** | Binary | Pearson $r = -0.0691$ ($p \approx 2 \times 10^{-27}$) | Small negative correlation with mobility/experience features. |
| **`annual_family_income_inr`**| Numeric | Pearson $r = +0.0149$ ($p = 0.019$) | Virtually zero correlation with compatibility score. |
| **`govt_job_family_member`** | Binary | **Constant 0.0** (99.56% False) | Statutory eligibility filter, virtually constant. |

### 5.3 Statutory Separation Architecture

The proxy correlations observed above provide decisive architectural justification for the PMIS system design:

```mermaid
flowchart TD
    subgraph S1["Level 1: Statutory Eligibility Engine"]
        A["Candidate Application"] --> B{"Statutory Rules Check<br>• Age 21-24<br>• Income < 8L<br>• No Govt Job"}
        B -->|Eligible| C["Eligible Cohort"]
        B -->|Ineligible| D["Pruned / Disqualified"]
    end

    subgraph S2["Level 2: Pure Compatibility Model (M5)"]
        C --> E["12 Neutral Merit & Logistic Features<br>(Demographic Blind)"]
        E --> F["ML Compatibility Score (0 - 100)"]
    end

    subgraph S3["Level 3: Gale-Shapley Allocation Engine (M3.2)"]
        F --> G["Choice Function with Vertical Quotas<br>• Open Competition (GEN)<br>• Vertical Compartments (SC/ST/OBC/EWS)<br>• Horizontal Quotas (Women, PwD)"]
        G --> H["Stable, Fair Final Allocation"]
    end
```

> [!IMPORTANT]
> **Policy Provenance Affirmation**:
> Affirmative action, social category reservations, and aspirational district priorities must **never** be injected into the machine learning compatibility model. If affirmative action bonuses were added to compatibility scores, it would distort the objective measurement of workplace fit. Instead, social justice mandates are enforced rigorously at the allocation stage via the M3.2 Quota Deferred Acceptance Choice Function, which guarantees statutory representation regardless of baseline compatibility score disparities.

---

## 6. Existing Model Performance Audit

### 6.1 Baseline XGBoost vs OPT-01-BEST-TUNED Replication

The saved model checkpoints and evaluation artifacts in `models/baseline/` and `experiments/optimization/OPT-01-BEST-TUNED/` were re-evaluated against the validation set (`val_pairs.parquet`, 4,988 records):

| Model Checkpoint | Feature Set | Overall Val RMSE | Overall Val MAE | Overall Val $R^2$ | Val NDCG@5 | Val Precision@5 | Synthetic Val RMSE | LLM Val RMSE |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Baseline XGBoost** (`default`) | 12 features | 3.7488 | 2.1342 | 0.9627 | 0.9934 | 0.6055 | 1.1539 | 6.7154 |
| **OPT-01-BEST-TUNED** (`tuned`) | 12 features | **3.6910** | **2.0916** | **0.9639** | **0.9932** | **0.6055** | **1.1397** | **6.6103** |
| **OPT-02-NO-DISTANCE** (`ablated`) | 11 features | 3.6940 | 2.0982 | 0.9638 | 0.9933 | 0.6055 | 1.1456 | 6.6135 |
| **OPT-03-TRANSFORMED** (`log-dist`) | 13 features | 3.6938 | 2.0984 | 0.9638 | 0.9933 | 0.6055 | 1.1490 | 6.6118 |
| **Linear Regression** (`benchmark`) | 12 features | 5.9812 | 4.4120 | 0.9048 | N/A | N/A | 5.6639 | 6.7629 |

### 6.2 Deconstructing the Validation Metrics

The reported validation metrics ($R^2 \approx 0.964$, $\text{RMSE} \approx 3.69$) appear exceptionally high on the surface. However, segmenting performance by data provenance reveals the true dynamic:

```
Validation Cohort Composition (4,988 pairs):
├── 3,538 Synthetic Pairs (70.93%):  RMSE = 1.14,  R² = 0.9967  <-- Trivially memorized formula
└── 1,450 LLM Pairs (29.07%):        RMSE = 6.61,  R² = 0.2375  <-- Model explains only 23.7% of variance
```

#### Why the Overall $R^2$ is 0.9639:
The overall $R^2$ calculation pools squared errors across the entire cohort. Because synthetic pairs comprise 71% of the validation set and XGBoost achieves an astonishing $R^2 = 0.9967$ on them, the pooled residual sum of squares is dominated by the near-zero synthetic residuals:
$$\text{SS}_{\text{res, synth}} = 3538 \times (1.1397)^2 \approx 4,596$$
$$\text{SS}_{\text{res, llm}} = 1450 \times (6.6103)^2 \approx 63,360$$
$$\text{SS}_{\text{res, total}} = 67,956 \implies \text{MSE} = \frac{67,956}{4988} = 13.62 \implies \text{RMSE} = 3.691$$
$$\text{Total Variance} = 377.56 \implies R^2 = 1 - \frac{13.62}{377.56} = \mathbf{0.9639}$$

**Audit Conclusion**:
The model is not demonstrating generalizable human-like assessment. It is operating as a **two-headed predictor**:
1. It perfectly reproduces the piece-wise linear synthetic generation rubric for synthetic pairs ($R^2 = 0.9967$).
2. It struggles to predict the LLM heuristic ($R^2 = 0.2375$) because the LLM’s holistic text evaluations cannot be resolved by the 5 non-constant features available in those records.

### 6.3 Feature Importance Evolution

Comparing feature gain importance between the un-tuned baseline and the tuned model (`OPT-01`):

| Feature Name | Baseline Gain (%) | OPT-01 Gain (%) | Change | Audit Interpretation |
|:---|:---:|:---:|:---:|:---|
| `is_education_eligible` | 0.00% | **51.12%** | +51.12% | In shallow trees, the binary education floor serves as the most powerful single split to partition incompatible from compatible pairs. |
| `skill_overlap_ratio` | 24.00% | **12.62%** | -11.38% | Primary technical capability feature. Consistent importance across both models. |
| `location_distance_km` | **43.99%** | **12.54%** | -31.45% | In the baseline, distance was over-leveraged due to deep trees splitting on the bimodal 0km vs 450km boundary. Regularization and tree depth constraint in OPT-01 reduced this over-reliance. |
| `is_same_district` | 0.00% | **12.05%** | +12.05% | Captured localized proximity bonus. |
| `education_tier_delta` | 23.13% | **7.20%** | -15.93% | Continuous educational tier alignment. |
| `willing_to_relocate` | 4.59% | 1.58% | -3.01% | Relocation flexibility. |
| `is_role_family_match` | 3.62% | 1.54% | -2.08% | Domain compatibility. |
| `is_same_state` | 0.00% | 0.85% | +0.85% | Regional match. |
| `experience_months` | 0.58% | 0.44% | -0.14% | Candidate tenure. |
| `is_remote` | 0.08% | 0.03% | -0.05% | Virtual role indicator. |
| `gpa_or_percentage` | 0.01% | 0.02% | +0.01% | Marginal academic contribution. |
| `total_openings` | 0.01% | 0.01% | 0.00% | Listing capacity. |

---

## 7. Risks, Limitations & Threats to Validity

1. **Complete Absence of Human Ground Truth (Critical Threat)**:
   - 100% of labels are synthetic or LLM-generated.
   - Evaluated metrics measure fidelity to synthetic heuristics, **not real-world hiring outcomes or employer satisfaction**.
   - *Mitigation*: The project documentation must explicitly state that future pilot deployment requires logging human hiring decisions for recalibration.
2. **LLM Cohort Degeneration (Structural Defect)**:
   - In the LLM heuristic dataset, 7 features are mathematically constant ($0.0$ distance, same district, same state, tier delta 0, eligible True, GPA 75%, openings 2).
   - This severely handicaps model learning on the LLM cohort ($R^2 \approx 0.2375$).
3. **Truncated Lower Tail in LLM Scores**:
   - The LLM cohort has zero negative pairs below 56.0 points.
   - Training without lower-tail negatives on the LLM subset limits the model's ability to identify poor matches under qualitative criteria.
4. **Artificially Bimodal Distance Distribution**:
   - The spike at 0.0 km (28.73% of training pairs) creates a risk of spurious decision boundaries where 0.0 km is associated with higher average scores.
5. **Candidate-Disjoint vs Shared-Internship Evaluation**:
   - The test set evaluates unseen candidates on previously seen internships. Performance on entirely novel employers or emerging job roles cannot be inferred from current validation splits.

---

## 8. Recommended Model Development & Training Strategy for Part 2

Based on the audit findings, the following strategy is recommended for M5.1 (Model Design) and M5.2 (Training):

### 8.1 Candidate Model Selection
Rather than training dozens of arbitrary models, Part 2 should benchmark 4 rigorously justified architectures:
1. **Tuned XGBoost Regressor (`OPT-01-BEST-TUNED`)**: Retained as the established gradient-boosted benchmark.
2. **LightGBM Regressor**: Evaluates leaf-wise tree growth (`num_leaves`), histogram binning, and fast training dynamics with high ranking fidelity.
3. **CatBoost Regressor**: Symmetric (oblivious) decision trees designed to combat gradient bias and reduce overfitting on tabular data with correlated features.
4. **Learning-to-Rank (LambdaMART)**: Formulate candidate ranking as a direct listwise/pairwise objective (optimizing NDCG directly rather than squared point errors).

### 8.2 Formulation and Objective Recommendations
- **Regression Loss**: In addition to standard squared error ($\text{RMSE}$), benchmark **Huber Loss** or **Smooth L1 Loss**. Huber loss is less sensitive to outliers and the noisy, unverified predictions of the LLM heuristic cohort.
- **Direct Ranking Objectives**: Pairwise ranking loss (LambdaMART) should be trained grouped by `candidate_id` and by `internship_id` to evaluate whether ranking-specific optimization improves NDCG@5 over regression point predictions.

### 8.3 Provenance-Aware Training Experiments
Because the synthetic dataset has exact labels while the LLM dataset has noisy, degenerate features, controlled experiments should evaluate:
- **Uniform Sample Weights**: Standard baseline ($w_i = 1.0$).
- **Provenance Sample Weighting**: Down-weighting LLM heuristic pairs (e.g., $w_{\text{synth}} = 1.0, w_{\text{llm}} = 0.5$) or inverse-variance weighting to reflect label uncertainty.
- **Provenance Stratified Evaluation**: Mandatory segmented reporting: Overall, Synthetic, and LLM Heuristic metrics.

### 8.4 Model Selection Multi-Criteria
The final model must not be chosen solely based on the lowest validation RMSE. Selection should balance:
1. **Candidate-Wise Ranking Quality**: NDCG@5 $\ge 0.990$, Precision@5 $\ge 0.60$.
2. **Provenance Robustness**: Consistent error distribution without severe degradation on LLM records.
3. **Inference Latency**: Predict batch time $\le 50\text{ms}$ for real-time preference building.
4. **Explainability**: Compatibility with TreeSHAP for rapid, exact Shapley attribution.
5. **Simplicity and Parity**: Zero dependency drift between preprocessing and inference.

---

## 9. Formal Sign-Off & Next Steps

### Protection of Project Assets Confirmation:
- [x] Canonical Parquet datasets in `data/processed/canonical/` remain untouched.
- [x] Train, validation, and test split boundaries remain untouched.
- [x] Existing baseline model artifacts (`models/baseline/`) remain intact.
- [x] Existing optimization experiment artifacts (`experiments/optimization/`) remain intact.
- [x] M3.2 allocation engine and M4 benchmark mechanisms remain untouched.
- [x] All 44 unit tests in `tests/unit/` remain passing.

> [!CAUTION]
> **M5.0 Milestone Complete — Hard Stop**:
> This audit marks the formal completion of Milestone M5.0. No models have been trained or tuned. Proceeding to **M5.1 (Model Design)** and **M5.2 (Model Training & Experimentation)** requires explicit user review and approval.
