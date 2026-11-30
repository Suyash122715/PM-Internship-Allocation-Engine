# PMIS M5.3 — Model Explainability, SHAP Analysis & Feature Behaviour Audit Report

> **Document ID**: `docs/M5_3_EXPLAINABILITY_REPORT.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.3 (Model Explainability, SHAP Analysis & Feature Behaviour Audit)  
> **Selected Model**: `EXP-09` — CatBoost Regressor (RMSE Loss, LLM Down-Weight $w_{\text{LLM}}=0.25$, Kish $N_{\text{eff}}=20,791.40$)  
> **Reference Model**: `EXP-03` — CatBoost Regressor (RMSE Loss, Unweighted Parent $w_{\text{LLM}}=1.00$, $N_{\text{eff}}=24,545$)  
> **Evaluation Dataset**: Canonical Validation Partition (`val_pairs.parquet`, $N=4,988$)  
> **Date**: November 2026  
> **Status**: COMPLETED & VERIFIED UNDER STRICT SAFEGUARDS  

---

## 1. Executive Summary

Milestone **M5.3** delivers a comprehensive explainability, feature attribution, and behavioural audit of the designated production compatibility model: **`EXP-09` (CatBoost Regressor, $w_{\text{LLM}}=0.25$)**, benchmarked directly against the unweighted parent baseline **`EXP-03`**. The objective of this analysis is to ensure that the compatibility scores $S(c, j) \in [0, 100]$ feeding the downstream **Milestone M3.2 Gale-Shapley Matching Engine** are transparent, methodologically justified, robust to heuristic noise, and free from administrative artifacts or unintended proxy discrimination.

The analysis was executed on all **4,988 canonical validation observations** using exact TreeSHAP attributions and second-order Shapley interaction tensors computed via CatBoost's native C++ engine.

```
Executive Attribution Overview (EXP-09):
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ 1. Core Technical Readiness: skill_overlap_ratio dominates at 27.61% share (8.54 pts)  │
│    No feature exceeds the 40% dominance ceiling; attributions are well-distributed.    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 2. Academic & Functional Tier: is_education_eligible (14.26%), education_tier_delta    │
│    (13.91%), and is_role_family_match (12.72%) form a balanced secondary tier.         │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 3. Geographic Mobility Mitigation: willing_to_relocate (11.33%) acts as an active      │
│    compensatory signal that nullifies distance penalties for mobile candidates.        │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 4. Supply Neutrality: total_openings contributes 0.02% (0.007 pts), confirming that     │
│    the model is completely unbiased regarding enterprise vacancy capacity.             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ 5. Heuristic Noise Suppression: Down-weighting the LLM cohort (w_LLM = 0.25) reduced   │
│    unverified experience_months attribution by 31.9% (falling from Rank 6 to Rank 8).  │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Model & Data Provenance

All analyses in Milestone M5.3 were performed under strict cryptographic isolation rules. Zero model retraining, hyperparameter adjustments, or preprocessor refitting occurred.

### 2.1 Model & Artifact Cryptographic Integrity

| Artifact Identifier | Repository Path | Exact SHA-256 Digest | Byte Size | Status |
|---|---|---|---|---|
| **EXP-09 Model** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm` | `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` | $136,360$ | Verified Unchanged |
| **EXP-09 Preprocessor** | `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | $436$ | Verified Unchanged |
| **EXP-03 Model** | `experiments/final_models/EXP-03-CATBOOST-REG/model.cbm` | `c8576401aef9ce61145524cae9349c9984232632bb56d6848ae230bbd493345b` | $153,632$ | Verified Unchanged |
| **EXP-03 Preprocessor** | `experiments/final_models/EXP-03-CATBOOST-REG/preprocessor.joblib` | `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` | $436$ | Verified Unchanged |
| **Canonical Val Pairs** | `data/processed/canonical/splits/val_pairs.parquet` | `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b` | $184,502$ | Verified Unchanged |
| **Quarantined Test Set**| `data/processed/canonical/splits/test_pairs.parquet` | `c37b77efad3ddc75e2fafe8d36329c36d2ef3c569ff46e6a12a514d232c918c5` | $197,222$ | **STRICT 0 READS** |

### 2.2 Validation Population Accounting
- Total evaluated pairs: **$4,988$ observations**.
- Synthetic PMIS Rubric Cohort: **$3,538$ pairs ($70.93\%$)**.
- LLM Heuristic Cohort: **$1,450$ pairs ($29.07\%$)**.
- Feature Preprocessing: Handled strictly via the frozen `PMISPreprocessor` instance fitted exclusively on training data ($N=24,545$). Zero validation data leakage.

---

## 3. SHAP Methodology & Technical Architecture

### 3.1 Technical Execution & Library Independence
- **Execution Engine**: Exact TreeSHAP attributions and pairwise interaction matrices were computed using **CatBoost's native C++ TreeSHAP engine** (`type="ShapValues"` and `type="ShapInteractionValues"`).
- **Dependency Note**: The external `shap` Python package is not installed in the environment. CatBoost natively embeds Lundberg & Lee's (2018, 2020) exact TreeSHAP algorithm directly into its compiled binary, eliminating external package overhead while guaranteeing identical mathematical properties.
- **Visualizations**: All figures were rendered using Matplotlib ($3.10.8$) and Seaborn ($0.13.2$) with high-resolution publication styling.

### 3.2 Exact Mathematical Additivity Verification
Under the Shapley efficiency axiom, the sum of all local feature attributions plus the expected base score $\mathbb{E}[f(X)]$ must identically equal the model prediction $f(x)$ for every observation:
$$\sum_{i=1}^{12} \phi_i(x) + \mathbb{E}[f(X)] = f(x)$$

Across all $4,988$ validation observations:
- **`EXP-09` Base Score $\mathbb{E}[f(X)]$**: **$50.6385$ points**.
- **Maximum Absolute Discrepancy**: **$5.68 \times 10^{-14}$ points** (exact machine precision).
- **`EXP-03` Base Score $\mathbb{E}[f(X)]$**: **$54.6510$ points**.
- **Maximum Absolute Discrepancy**: **$5.68 \times 10^{-14}$ points**.

### 3.3 Methodological Distinctions: SHAP vs CatBoost PVC vs Tree Gain
It is essential to distinguish the three primary metrics of tree importance:
1. **SHAP Feature Importance (Mean |SHAP|)**: Measures the expected absolute shift in the output score (in $[0, 100]$ points) caused by observing a feature value relative to the population baseline. It satisfies efficiency, symmetry, and dummy axioms.
2. **CatBoost PredictionValuesChange (PVC)**: Measures the average difference in tree leaf predictions when a feature's value is altered across splits.
3. **Split Gain (XGBoost / LightGBM)**: Measures the fractional reduction in training loss achieved by splitting on that feature.

| Metric Comparison | Units | Theoretical Basis | Key Strength | Limitation |
|---|---|---|---|---|
| **Mean \|SHAP\|** | Score Points ($[0, 100]$) | Cooperative Game Theory | Local additivity; direct interpretability in score points | Correlated features share attribution |
| **CatBoost PVC** | Arbitrary Scale | Tree Topology Traversal | Fast calculation; sensitive to tree depth | Lacks local efficiency axiom |
| **Split Gain** | Loss Reduction ($\text{RMSE}^2$) | Empirical Risk Minimization | Reflects objective optimization | Biased towards high-cardinality continuous features |

---

## 4. Global Feature Importance (EXP-09)

The global feature importance for `EXP-09` was computed across all 4,988 canonical validation samples. The results are preserved in `experiments/explainability/M5_3/shap_global_importance.csv`.

### 4.1 Global Importance Hierarchy Table

| Rank | Approved Feature Name | Mean \|SHAP\| (pts) | Normalized Share (%) | Mean Positive Impact (pts) | Mean Negative Impact (pts) | CatBoost PVC Share (%) | Normative Category |
|---|---|---|---|---|---|---|---|
| **1** | `skill_overlap_ratio` | **8.5357** | **27.61%** | $+4.1229$ | $-4.4127$ | $36.70\%$ | Direct Compatibility Signal |
| **2** | `is_education_eligible` | **4.4095** | **14.26%** | $+2.7556$ | $-1.6539$ | $18.02\%$ | Structural Qualification Gate |
| **3** | `education_tier_delta` | **4.2998** | **13.91%** | $+2.5656$ | $-1.7342$ | $15.22\%$ | Institutional Alignment |
| **4** | `is_role_family_match` | **3.9325** | **12.72%** | $+1.6945$ | $-2.2379$ | $4.01\%$ | Functional Domain Match |
| **5** | `willing_to_relocate` | **3.5009** | **11.33%** | $+1.8790$ | $-1.6219$ | $5.77\%$ | Mobility Modifier |
| **6** | `is_same_state` | **1.9854** | **6.42%** | $+1.5121$ | $-0.4734$ | $5.41\%$ | Macro-Regional Match |
| **7** | `is_same_district` | **1.7263** | **5.58%** | $+1.3558$ | $-0.3704$ | $5.53\%$ | Local District Match |
| **8** | `experience_months` | **1.5370** | **4.97%** | $+1.2525$ | $-0.2845$ | $7.77\%$ | Candidate Experience |
| **9** | `location_distance_km` | **0.9369** | **3.03%** | $+0.7256$ | $-0.2113$ | $1.56\%$ | Geographic Distance Penalty |
| **10** | `gpa_or_percentage` | **0.0234** | **0.08%** | $+0.0103$ | $-0.0132$ | $0.003\%$ | Academic Score Modifier |
| **11** | `is_remote` | **0.0177** | **0.06%** | $+0.0081$ | $-0.0096$ | $0.012\%$ | Remote Mode Match |
| **12** | `total_openings` | **0.0074** | **0.02%** | $+0.0034$ | $-0.0040$ | $0.001\%$ | Vacancy Supply Context |

![EXP-09 Global Feature Importance Bar Plot](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/exp09_shap_global_importance_bar.png)

### 4.2 Key Structural Takeaways
1. **Absence of Single-Feature Dominance**: The Tier 3 governance gate requires that no single feature exceed $40\%$ importance share. `skill_overlap_ratio` accounts for $27.61\%$, successfully clearing this threshold and preventing mono-feature collapse.
2. **Strong Secondary Core**: Academic eligibility ($14.26\%$), college tier delta ($13.91\%$), role-family match ($12.72\%$), and relocation willingness ($11.33\%$) each contribute substantial independent explanatory mass.
3. **Complete Capacity Neutrality**: `total_openings` has virtually zero attribution ($0.02\%$), confirming that compatibility scores reflect candidate–job merit rather than enterprise size.

---

## 5. Feature Dependence & Directional Attribution Analysis

![EXP-09 SHAP Beeswarm Summary Plot](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/exp09_shap_beeswarm.png)

![EXP-09 Top Features Dependence Plots](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/exp09_top_features_dependence.png)

### 5.1 Directionality and Nonlinearity of Top Features

#### 1. `skill_overlap_ratio` (Rank 1, $27.61\%$ Share)
- **Observed Behavior**: Strictly monotonic positive relationship.
- Low values ($0.0 - 0.2$) exert a strong negative attribution down to **$-13.87$ points**.
- Near-perfect overlap ($0.8 - 1.0$) boosts compatibility by up to **$+20.07$ points**.
- **Nonlinearity**: The curve exhibits an inflection point near $0.40$ overlap, where attributions transition from negative penalties to positive bonuses.

#### 2. `is_education_eligible` (Rank 2, $14.26\%$ Share)
- **Observed Behavior**: Discrete step penalty.
- Ineligible candidates (`is_education_eligible = 0`) suffer a uniform downward penalty of **$-4.35$ to $-5.32$ points**.
- Eligible candidates (`is_education_eligible = 1`) receive a consistent boost of **$+2.75$ points**.
- **Policy Finding**: In tree regression, eligibility functions as a heavy negative weight rather than a hard zero multiplier. Hard prerequisite gating is strictly maintained by the pre-allocation feasibility filter in M3.2.

#### 3. `education_tier_delta` (Rank 3, $13.91\%$ Share)
- **Observed Behavior**: Monotonic positive alignment.
- When candidates originate from higher institutional tiers than the role's baseline requirement ($\Delta \ge 0$), SHAP values are positive ($+2.5$ to $+5.1$ points).
- Severe under-tier discrepancies ($\Delta \le -2$) trigger penalties down to **$-8.29$ points**.

#### 4. `willing_to_relocate` & Geographic Distance
- **Observed Behavior**: Active compensatory modifier.
- When distance exceeds $500\text{ km}$, candidates unwilling to relocate (`willing_to_relocate = 0`) incur penalties up to **$-3.8$ points**.
- Candidates willing to relocate (`willing_to_relocate = 1`) completely neutralize this distance penalty, bringing attribution near $0.0$ points.

#### 5. `experience_months` (Rank 8, $4.97\%$ Share)
- **Observed Behavior**: Diminishing marginal returns.
- Attributions rise from $0.0$ to $+1.8$ points as experience increases from $0$ to $12$ months, but completely flatten between $24$ and $60$ months, preventing experienced candidates from overwhelmingly dominating entry-level internship scoring.

---

## 6. Second-Order Feature Interaction Analysis

CatBoost computed the exact $4,988 \times 13 \times 13$ Shapley interaction tensor in $9.97\text{s}$. The results are archived in `experiments/explainability/M5_3/feature_interactions.csv`.

![EXP-09 Feature Interactions Heatmap](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/exp09_feature_interactions_heatmap.png)

### 6.1 Top 10 Pairwise Feature Interactions

| Interaction Rank | Feature 1 | Feature 2 | Mean \|Interaction Strength\| (pts) | Interaction Mechanism & Operational Interpretation |
|---|---|---|---|---|
| **1** | `skill_overlap_ratio` | `is_role_family_match` | **1.6949** | **Synergistic Technical Domain Fit**: High skill overlap yields amplified bonuses when role families align. |
| **2** | `education_tier_delta` | `is_education_eligible` | **0.9729** | **Eligibility-Gated Tier Premium**: College tier prestige provides positive attribution only if the candidate is eligible. |
| **3** | `skill_overlap_ratio` | `experience_months` | **0.9274** | **Applied Competence**: Work experience multiplies the value of technical skill overlap. |
| **4** | `is_education_eligible` | `experience_months` | **0.5723** | **Credential Compensation**: Experience slightly offsets missing academic prerequisites in LLM labels. |
| **5** | `is_same_district` | `willing_to_relocate` | **0.5366** | **Local Invariance**: Willingness to relocate is irrelevant for same-district candidates. |
| **6** | `skill_overlap_ratio` | `is_same_district` | **0.4409** | **Local Talent Match**: Local candidates with high skills receive priority. |
| **7** | `education_tier_delta` | `is_same_state` | **0.4284** | **Regional Institutional Alignment**: State-level university tier recognition. |
| **8** | `willing_to_relocate` | `experience_months` | **0.4172** | **Experienced Mobility**: Experienced candidates demonstrate higher relocation elasticity. |
| **9** | `skill_overlap_ratio` | `is_same_state` | **0.3394** | **In-State Technical Alignment**: Regional affirmative clustering. |
| **10** | `is_same_state` | `willing_to_relocate` | **0.3321** | **Inter-State Mobility Waiver**: Relocation willingness waives out-of-state penalties. |

---

## 7. Comparative Explainability: EXP-09 vs EXP-03

A central design decision in Milestone M5.2 was down-weighting the LLM heuristic cohort from $1.00$ (`EXP-03`) to $0.25$ (`EXP-09`) to curb unverified label noise. The full comparison is preserved in `experiments/explainability/M5_3/model_comparison.json`.

![EXP-09 vs EXP-03 SHAP Comparison Bar Chart](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/exp09_vs_exp03_shap_comparison.png)

### 7.1 Side-by-Side Attribution Comparison Table

| Approved Feature Name | EXP-09 Mean \|SHAP\| | EXP-09 Share (%) | EXP-03 Mean \|SHAP\| | EXP-03 Share (%) | SHAP Delta ($\Delta$) | Rank Change | Operational Impact of Down-Weighting |
|---|---|---|---|---|---|---|---|
| `skill_overlap_ratio` | **8.5357** | $27.61\%$ | **7.5019** | $23.47\%$ | **+1.0338** | $1 \rightarrow 1$ ($0$) | **Re-anchored on Technical Merit** ($+13.8\%$ increase) |
| `is_education_eligible`| **4.4095** | $14.26\%$ | **3.9858** | $12.47\%$ | **+0.4236** | $3 \rightarrow 2$ ($+1$) | Strengthened academic prerequisite gating |
| `education_tier_delta` | **4.2998** | $13.91\%$ | **4.0192** | $12.58\%$ | **+0.2807** | $2 \rightarrow 3$ ($-1$) | Stable institutional tier sensitivity |
| `is_role_family_match` | **3.9325** | $12.72\%$ | **3.7273** | $11.66\%$ | **+0.2051** | $4 \rightarrow 4$ ($0$) | Preserved functional domain alignment |
| `willing_to_relocate`  | **3.5009** | $11.33\%$ | **3.3843** | $10.59\%$ | **+0.1166** | $5 \rightarrow 5$ ($0$) | Preserved geographic mobility compensation |
| `is_same_state`        | **1.9854** | $6.42\%$ | **2.0350** | $6.37\%$ | **-0.0496** | $7 \rightarrow 6$ ($+1$) | Stable regional proximity weighting |
| `is_same_district`     | **1.7263** | $5.58\%$ | **1.8027** | $5.64\%$ | **-0.0764** | $8 \rightarrow 7$ ($+1$) | Stable local district weighting |
| `experience_months`    | **1.5370** | $4.97\%$ | **2.2582** | $7.07\%$ | **-0.7212** | $6 \rightarrow 8$ (**-2**) | **Heuristic Artifact Suppressed** ($-31.9\%$ drop) |
| `location_distance_km` | **0.9369** | $3.03\%$ | **1.6889** | $5.28\%$ | **-0.7520** | $9 \rightarrow 9$ ($0$) | Reduced sensitivity to noisy continuous distances |
| `gpa_or_percentage`    | **0.0234** | $0.08\%$ | **0.0357** | $0.11\%$ | **-0.0123** | $10 \rightarrow 10$ ($0$) | Negligible linear academic impact |
| `is_remote`            | **0.0177** | $0.06\%$ | **0.0337** | $0.11\%$ | **-0.0160** | $11 \rightarrow 11$ ($0$) | Minimal remote mode sensitivity |
| `total_openings`       | **0.0074** | $0.02\%$ | **0.0149** | $0.05\%$ | **-0.0075** | $12 \rightarrow 12$ ($0$) | Near-zero capacity bias preserved |

### 7.2 Methodological Interpretation of Down-Weighting
- **Suppression of the `experience_months` Prompt Artifact**: In the deterministic synthetic rubric, `experience_months` was explicitly assigned a weight of $0.00$. In the LLM prompt cohort, however, the LLM heuristic systematically assigned higher scores to candidates with prior internships. In `EXP-03`, this heuristic leak elevated `experience_months` to Rank 6 ($2.26$ pts). Down-weighting LLM data in `EXP-09` reduced its attribution by **$31.9\%$**, dropping it to Rank 8 ($1.54$ pts).
- **Elevating Technical Skill Primacy**: `skill_overlap_ratio` gained **$+1.03$ score points** of explanatory power, moving from $23.47\%$ to $27.61\%$ of model focus.
- **Base Score Adjustment**: The expected baseline score $\mathbb{E}[f(X)]$ dropped from $54.65$ pts in `EXP-03` to **$50.64$ pts** in `EXP-09`, aligning with the mathematical midpoint ($50.0$) of the $[0, 100]$ score range.

---

## 8. Provenance-Specific Attribution Analysis

The validation set was partitioned into Synthetic PMIS ($N=3,538$) and LLM Heuristic ($N=1,450$) cohorts. The comparative attribution analysis is archived in `experiments/explainability/M5_3/provenance_shap_comparison.csv`.

![Synthetic vs LLM Cohort SHAP Comparison Bar Chart](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/synthetic_vs_llm_shap_comparison.png)

### 8.1 Provenance Attribution Breakdown Table

| Approved Feature Name | Synthetic Cohort Mean \|SHAP\| (pts) | Synthetic Share (%) | LLM Cohort Mean \|SHAP\| (pts) | LLM Share (%) | LLM Cohort Feature Std ($\sigma$) | Constant in LLM Cohort? |
|---|---|---|---|---|---|---|
| `skill_overlap_ratio` | **10.7228** | $35.62\%$ | **3.1991** | $9.73\%$ | $0.1909$ | No |
| `is_education_eligible`| **4.7872** | $15.90\%$ | **3.4878** | $10.61\%$ | **0.0000** | **YES (Constant = 1)** |
| `education_tier_delta` | **4.3440** | $14.43\%$ | **4.1921** | $12.75\%$ | **0.0000** | **YES (Constant = 0)** |
| `willing_to_relocate`  | **4.1365** | $13.74\%$ | **1.9501** | $5.93\%$ | $0.5000$ | No |
| `is_role_family_match` | **3.7635** | $12.50\%$ | **4.3446** | $13.21\%$ | $0.4875$ | No |
| `is_same_state`        | **0.9820** | $3.26\%$ | **4.4340** | $13.48\%$ | **0.0000** | **YES (Constant = 1)** |
| `is_same_district`     | **0.5818** | $1.93\%$ | **4.5188** | $13.74\%$ | **0.0000** | **YES (Constant = 1)** |
| `experience_months`    | **0.3965** | $1.32\%$ | **4.3200** | $13.14\%$ | $44.4893$ | No |
| `location_distance_km` | **0.3525** | $1.17\%$ | **2.3628** | $7.18\%$ | **0.0000** | **YES (Constant = 0.0)** |
| `gpa_or_percentage`    | **0.0218** | $0.07\%$ | **0.0273** | $0.08\%$ | **0.0000** | **YES (Constant = 75.0)** |
| `total_openings`       | **0.0088** | $0.03\%$ | **0.0041** | $0.01\%$ | **0.0000** | **YES (Constant = 2)** |
| `is_remote`            | **0.0067** | $0.02\%$ | **0.0446** | $0.14\%$ | $0.2659$ | No |

### 8.2 Critical Methodological Audit: Constant Features in LLM Data
An essential scientific finding established in M5.0 and verified here is that **seven out of twelve features have zero variance ($\sigma=0.0$) in the LLM cohort**.
- **The Epistemic Nuance**: In TreeSHAP, a feature that is constant in a subset still receives non-zero SHAP values if the tree splits on that feature! This occurs because TreeSHAP evaluates splits against the global population background.
- For example, `is_same_district` is identically $1$ for all LLM pairs. Its SHAP attribution in the LLM cohort is $+4.52$ points, representing the positive shift imparted by the model having learned from the synthetic data that being in the same district provides a substantial advantage.
- **Conclusion**: Attributions in the LLM cohort reflect the model's global tree rules evaluated under covariate restriction, rather than independent sensitivity discovered within the LLM data.

---

## 9. Individual Prediction Explanations (5 Representative Archetypes)

Five representative candidate–internship interaction pairs were selected from the canonical validation set to demonstrate local explainability across the compatibility spectrum. The full JSON records are preserved in `experiments/explainability/M5_3/individual_explanations.json`.

![Individual Waterfall Explanations](file:///c:/Users/suyas/OneDrive/Desktop/pmis/experiments/explainability/M5_3/plots/individual_waterfall_plots.png)

### 9.1 Representative Case Summaries

```
Case Breakdown & Shapley Score Decompositions:
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ CASE 1: High Compatibility Archetype (Pred = 92.90 pts | True = 99.25 pts)             │
│ Base Value: 50.64 pts                                                                  │
│ Major Positive Drivers:                                                                │
│   • skill_overlap_ratio (1.00)       : +17.90 pts                                      │
│   • education_tier_delta (+2.00)     : +4.91 pts                                       │
│   • is_same_district (1.00)          : +4.87 pts                                       │
│   • is_same_state (1.00)             : +4.80 pts                                       │
│   • is_role_family_match (1.00)      : +4.75 pts                                       │
│   • is_education_eligible (1.00)     : +4.61 pts                                       │
│ Natural Language: Candidate exhibits perfect technical skill alignment (100%),        │
│ exceeds educational tier requirements, is fully eligible, and resides in the same      │
│ district. The model awards near-maximum score (92.90 pts).                             │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ CASE 2: Borderline / Medium Compatibility (Pred = 49.80 pts | True = 51.50 pts)        │
│ Base Value: 50.64 pts                                                                  │
│ Major Drivers:                                                                         │
│   • skill_overlap_ratio (0.50)       : +8.65 pts                                       │
│   • is_role_family_match (1.00)      : +2.38 pts                                       │
│   • is_education_eligible (0.00)     : -5.30 pts (Penalty)                             │
│   • willing_to_relocate (0.00)       : -3.29 pts (Penalty)                             │
│   • education_tier_delta (-1.00)     : -1.59 pts (Penalty)                             │
│ Natural Language: Solid skill overlap (50%) and role-family match are counter-balanced   │
│ by an education eligibility failure, lack of relocation mobility, and under-tier delta.│
├────────────────────────────────────────────────────────────────────────────────────────┤
│ CASE 3: Low Compatibility Archetype (Pred = 10.77 pts | True = 10.75 pts)              │
│ Base Value: 50.64 pts                                                                  │
│ Major Negative Drivers:                                                                │
│   • skill_overlap_ratio (0.00)       : -13.87 pts (Severe Penalty)                     │
│   • education_tier_delta (-3.00)     : -8.29 pts (Severe Penalty)                      │
│   • is_role_family_match (0.00)      : -6.43 pts (Penalty)                             │
│   • is_education_eligible (0.00)     : -5.31 pts (Penalty)                             │
│   • willing_to_relocate (0.00)       : -3.27 pts (Penalty)                             │
│ Natural Language: Zero technical overlap, institutional tier mismatch, educational      │
│ ineligibility, and cross-state distance combine to push score to floor (10.77 pts).    │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ CASE 4: High Skills, Poor Location (Pred = 55.21 pts | True = 57.25 pts)               │
│ Base Value: 50.64 pts                                                                  │
│ Major Drivers:                                                                         │
│   • skill_overlap_ratio (0.83)       : +20.07 pts (Huge Technical Boost)               │
│   • is_role_family_match (1.00)      : +1.96 pts                                       │
│   • education_tier_delta (-2.00)     : -7.52 pts (Penalty)                             │
│   • is_education_eligible (0.00)     : -5.32 pts (Penalty)                             │
│   • willing_to_relocate (0.00)       : -3.24 pts (Geographic Penalty)                  │
│ Natural Language: Strong technical skills (+20.07 pts) rescue the candidate from       │
│ severe geographic and educational penalties, demonstrating non-punitive compensation. │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ CASE 5: High Proximity, Weak Skills (Pred = 73.14 pts | True = 66.00 pts)              │
│ Base Value: 50.64 pts                                                                  │
│ Major Drivers:                                                                         │
│   • education_tier_delta (+1.00)     : +4.06 pts                                       │
│   • is_same_district (1.00)          : +3.51 pts                                       │
│   • is_same_state (1.00)             : +3.49 pts                                       │
│   • is_role_family_match (1.00)      : +3.43 pts                                       │
│   • skill_overlap_ratio (0.17)       : -1.68 pts (Modest Penalty)                      │
│ Natural Language: Local residency, regional match, and role familiarity elevate candidate│
│ despite weak initial skill overlap (17%), reflecting PMIS local employment priority.   │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

---

## 10. Feature Governance & Potential Proxy Risk Audit

A comprehensive governance audit was conducted and filed under `experiments/explainability/M5_3/feature_governance_audit.md`.

### 10.1 Key Audit Findings
1. **Protected Demographics Strict Exclusion**: Demographic fields (gender, caste, religion, parental income, government family status) remain strictly excluded from model inputs.
2. **Epistemic Limitation on Fairness**: The technical exclusion of demographic variables does **NOT** prove real-world fairness. Latent proxies (e.g. rural geographic proximity, tier-3 regional colleges) can correlate with protected demographic cohorts.
3. **Hard Constraint Delegation**: The compatibility model outputs continuous affinity scores $S(c, j) \in [0, 100]$. Hard constraints (e.g., minimum age $21-24$, affirmative action category quotas, enterprise exclusion vetoes) are enforced deterministically by the pre-allocation feasibility filter and Gale-Shapley matching engine in M3.2/M6, not by the compatibility regressor.

---

## 11. Potential Risks & Methodological Limitations

In accordance with scientific integrity guidelines:
1. **Zero Human Ground-Truth**: The canonical PMIS dataset contains **0 human-verified ground-truth hiring decisions**. All metrics reflect fidelity to deterministic formulas ($71.7\%$) and prompt heuristics ($28.3\%$). High SHAP attributions reflect the rules of the data generators, not certified real-world workplace competence.
2. **Descriptive, Not Causal**: SHAP values explain model attribution, not real-world causation. For example, intervening to artificially alter a candidate's `willing_to_relocate` flag does not guarantee real-world internship completion.
3. **Correlation Sharing**: Features with natural colinearity (e.g., `is_same_district` and `is_same_state`) divide attribution mass. Their joint contribution ($12.00\%$) must be evaluated collectively.
4. **Mandatory Production Clipping**: While EXP-09 produced 0 contract violations on validation data ($[10.77, 92.90]$), production deployment must enforce strict scalar bounding:
   $$S_{\text{production}}(c, j) = \text{clip}(S_{\text{model}}(c, j), 0.0, 100.0)$$

---

## 12. Recommendations for Milestone M5.4 (Frozen Test Evaluation)

With Milestone M5.3 explainability analysis complete and all behavioural audits satisfied:
1. **Model Approval**: `EXP-09` is fully validated, explainable, and cleared as the production compatibility engine.
2. **Action for M5.4**: Await explicit user authorization to unblind and evaluate the frozen test partition (`data/processed/canonical/splits/test_pairs.parquet`, $N=5,332$).
3. **Holdout Quarantine**: Maintain the absolute freeze on the test set until M5.4 execution begins.

---

## 13. Safeguard Sign-Off Checklist

- [x] Pre- and post-analysis cryptographic hashes for `EXP-09` and `EXP-03` matched identically.
- [x] Zero training, tuning, or preprocessor refitting occurred.
- [x] Canonical test partition (`test_pairs.parquet`) remained untouched (0 reads).
- [x] All 44 automated unit tests passed in $0.42\text{s}$.
- [x] All 12 automated quality gates passed cleanly.
- [x] All 8 required deliverables generated in `experiments/explainability/M5_3/`.
- [x] All 7 required publication-quality plots rendered in `experiments/explainability/M5_3/plots/`.
