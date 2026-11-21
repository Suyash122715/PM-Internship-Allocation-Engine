# PMIS — Final Compatibility Model Feature Governance
## Comprehensive Policy on Feature Specification, Preprocessing Parity, and Demographic Neutrality

> **Document ID**: `docs/FINAL_MODEL_FEATURE_GOVERNANCE.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1 (Model Design — Part 4)  
> **Date**: November 2026  
> **Status**: APPROVED GOVERNANCE POLICY — PRODUCTION BINDING  

---

## 1. Governance Principles & Ethical Foundation

The PM Internship Scheme is a flagship national affirmative outreach and skill development initiative. The machine learning compatibility scoring engine must operate under strict ethical, legal, and operational governance:

1. **Merit & Logistics Exclusivity**: Compatibility scores reflect purely objective technical qualification, educational readiness, and commute feasibility.
2. **Absolute Demographic Blindness**: The model must never ingest or utilize protected personal, demographic, or affirmative action attributes.
3. **Strict Separation of Powers**: Machine learning evaluates **fit**; statutory rules enforce **eligibility**; and the Gale-Shapley Deferred Acceptance engine enforces **social justice quotas**.
4. **Zero Inference Drift**: Feature extraction in production must be 100% mathematically identical to training transformations.

```
Three-Tier Separation of Responsibilities:
┌────────────────────────────────────────────────────────────────────────┐
│ LEVEL 1: POLICY & STATUTORY ENGINE (`src/allocation/eligibility.py`)   │
│ Rules: Age 21-24, Income < 8L, No Govt Employee in Family.             │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Eligible Candidates Only)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ LEVEL 2: COMPATIBILITY ENGINE (`src/models/` - M5 Engine)             │
│ Inputs: 12 Strictly Demographically-Blind Merit & Commute Features.    │
│ Output: Objective Compatibility Score S(c, j) in [0, 100].             │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Compatibility Scores S_ij)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ LEVEL 3: ALLOCATION ENGINE (`src/allocation/` - M3.2 Deferred Accept.) │
│ Mechanism: Quota DA with Open-Merit-First Compartments (SC/ST/OBC/EWS) │
│ & Horizontal Overlapping Reservations (Women 33%, PwD 4%).             │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Complete Inventory & Feature-Governance Taxonomy

The 12 features approved in `src/preprocessing/preprocessor.py` are governed under the following authoritative taxonomy:

### Feature Classification Taxonomy:
- **Merit-Related**: Directly measures candidate technical competencies, educational qualifications, or domain career alignment.
- **Contextual**: Measures logistical feasibility, candidate preferences, or organizational capacity that conditions match success.
- **Potentially Artifact-Prone**: Features that carry structural data generation artifacts (such as synthetic generation boundaries or LLM default fills) requiring rigorous monitoring.

| # | Feature Name | Dtype | Governance Classification | Reason for Inclusion | Known Provenance & Distributional Risks | Targeted Ablation? | Expected Directional Relationship |
|:---:|:---|:---:|:---:|:---|:---|:---:|:---|
| 1 | `skill_overlap_ratio` | `float32` | **Merit-Related** | Primary quantitative measure of technical qualification for role requirements. | LLM cohort average ($0.197$) is significantly lower than synthetic ($0.423$). | **No** (Core merit foundation) | **Positive**: Higher skill overlap increases compatibility monotonically. |
| 2 | `education_tier_delta` | `float32` | **Merit-Related** | Captures educational tier readiness, underqualification deficit, and overqualification discount. | **Constant 0.0 in 100% of LLM records**. Synthetic labels exhibit discrete piecewise mapping. | **Yes** (Evaluated in full feature suite) | **Non-Linear / Concave**: Highest at delta $0$ and $+1$; heavy penalty for delta $< 0$; slight discount for delta $\ge 2$. |
| 3 | `is_education_eligible` | `float32` | **Merit-Related (Statutory Floor)** | Encodes the hard educational tier floor ($\mathbb{I}[\text{Tier}_{\text{cand}} \ge \text{Tier}_{\text{floor}}]$). | **Constant 1.0 (True) in 100% of LLM records**. Tends to dominate gain in shallow trees ($51.1\%$). | **Yes** (`EXP-13` Ablation Target) | **Positive Step**: $1.0 \implies$ eligible; $0.0 \implies$ severe compatibility deficit. |
| 4 | `location_distance_km` | `float32` | **Potentially Artifact-Prone** | Quantifies commute friction, physical travel barriers, and relocation requirements. | **Severely bimodal**: 28.73% zero-km in LLM records; synthetic mean is 421 km (capped at 450 km). Over-leveraged in baseline ($44\%$ gain). | **Yes** (`EXP-12` Ablation & `EXP-14` Log-Transform Target) | **Negative**: Greater distance decreases compatibility, strongly moderated by `willing_to_relocate`. |
| 5 | `is_same_district` | `float32` | **Contextual** | Flags hyperlocal matches commutable without relocation. | **Constant 1.0 in 100% of LLM records**; only $1.2\%$ in synthetic cohort. | **No** (Essential local commuter anchor) | **Positive**: Same district yields highest logistical suitability. |
| 6 | `is_same_state` | `float32` | **Contextual** | Identifies intra-state regional opportunities sharing state language and administrative proximity. | **Constant 1.0 in 100% of LLM records**; only $7.1\%$ in synthetic cohort. | **No** | **Positive**: Intra-state preferred over interstate commutes. |
| 7 | `is_role_family_match` | `float32` | **Merit-Related** | Measures candidate declared role family affinity against the internship functional sector. | 71.8% match rate in synthetic vs 40.2% in LLM records. | **No** (Core vocational signal) | **Positive**: Role alignment substantially boosts domain score ($+22.6$ pts in linear OLS). |
| 8 | `willing_to_relocate` | `float32` | **Contextual** | Essential behavioral moderator for regional and interstate internship opportunities. | $35.4\%$ in synthetic vs $61.0\%$ in LLM records. | **No** (Key mobility moderator) | **Positive Moderator**: Buffers distance penalty for distant openings. |
| 9 | `experience_months` | `float32` | **Merit-Related (Contextualized)** | Quantifies prior practical internship, apprenticeship, or vocational exposure. | **Inflated in LLM cohort** (mean 75.5 months, max 240 months) vs synthetic (mean 5.5 months). Violates youth profile. | **Yes** (Clipped at 36 months) | **Saturated Positive**: Modest positive value for $0-24$ months; flat/neutral beyond 36 months. |
| 10 | `gpa_or_percentage` | `float32` | **Contextual (Secondary Merit)** | Provides fine-grained tie-breaking differentiation among candidates with identical credentials. | **Constant 75.0% in 100% of LLM records**; 25 missing values in candidates (median imputed to 65.0%). | **No** (Near-zero baseline gain, unharmful signal) | **Weakly Positive**: Higher academic standing modestly increases score. |
| 11 | `is_remote` | `float32` | **Contextual** | Flags telecommuting roles where geographic distance is completely neutralized. | Low frequency in dataset ($4.8\%$ of training pairs). | **No** | **Neutralizing Moderator**: When True, distance penalty should be nullified. |
| 12 | `total_openings` | `float32` | **Contextual** | Captures listing seat capacity and competitive cohort size. | **Constant 2.0 in 100% of LLM records**. Bounded in $[1, 10]$ in synthetic. | **No** | **Weakly Negative / Neutral**: Empirical correlation is slightly negative ($-0.17$). |

---

## 3. Methodological Principles: Permutation Triggers & SHAP Diagnostics

### 3.1 Permutation Importance as a Review Trigger (Not Automatic Rejection)
In Milestone M5.3, Permutation Feature Importance (PFI) will be computed on the validation set.
- **Review Trigger Policy**:
  If a non-merit feature (such as `location_distance_km`) exhibits $\text{PFI} > 30\%$, this event is **a review trigger, NOT an automatic rejection rule**.
  - *Engineering Action*: A trigger prompts mandatory inspection of the ablated model (`EXP-12`) and SHAP summary plots. If the model maintains identical candidate NDCG@5 without distance, distance was simply acting as a convenience split for data provenance, justifying deployment of the ablated or log-transformed model. If distance provides genuine ranking lift for local applicants, the reliance is legitimate.

### 3.2 SHAP Directionality as a Diagnostic Tool
TreeSHAP summary beeswarm plots will be generated for all candidate models in M5.3.
- **Diagnostic Clarification**:
  SHAP attribution reflects the model's empirical decision logic across the training distribution. **SHAP directionality is a diagnostic tool, not proof of universal mathematical monotonicity**.
  - A small minority of non-monotonic points (e.g. edge cases where a high-distance candidate receives a high score due to exceptional skill overlap) does not invalidate a model.
  - The model is only flagged if the global macro-trend is systematically inverted (e.g., lower skills consistently predicting higher compatibility).

### 3.3 Re-Affirmation of Demographic Exclusion
Protected demographic attributes (`social_category`, `gender`, `pwd_status`, `income`, etc.) remain **strictly excluded** from all feature engineering, candidate models, and ranking objectives. Zero demographic attributes are permitted in Level 2 compatibility prediction. Affirmative action is handled exclusively at Level 3 via the M3.2 Deferred Acceptance Quota Engine.

---

## 3. Deep-Dive Governance of Critical Features

### 3.1 `location_distance_km` Governance (Mitigating Bimodality)
- **Observed Defect**: M5.0 revealed that 28.73% of training pairs (all 9,865 LLM records) have `location_distance_km = 0.0 km`, while synthetic records average 421 km. In the un-tuned baseline, this bimodal spike caused XGBoost to dedicate **43.99% of its total feature gain** to distance.
- **Production Policy**:
  1. **Tree Depth & Regularization Control**: Tree depth will be strictly constrained ($\text{max\_depth} \le 5$, `min_child_weight` $\ge 5$, `reg_lambda` $\ge 4.0$) to prevent trees from isolating the 0.0 km artifact.
  2. **Non-Linear Continuous Transformation**: M5.2 will benchmark a continuous logarithmic transform:
     $$\tilde{d} = \ln(1 + \text{distance\_km})$$
     Log-distance compresses extreme interstate distances ($> 500\text{km}$) while preserving linear sensitivity for local commutes ($0 - 50\text{km}$).
  3. **Cap on Maximum Distance**: Distances exceeding $1,000\text{km}$ are clipped to $1,000.0\text{km}$ to prevent leverage point distortion.

### 3.2 `is_education_eligible` vs `education_tier_delta`
- **Functional Roles**:
  - `is_education_eligible` ($\mathbb{I}[\Delta \ge 0]$): Acts as a coarse binary step function separating qualified from disqualified candidates.
  - `education_tier_delta`: Provides fine-grained gradient feedback.
- **Overqualification vs Underqualification**:
  - Underqualification ($\Delta < 0$): Heavily penalizes compatibility ($S_{\text{education}} \in \{0, 25\}$).
  - Overqualification ($\Delta \ge 2$): Slights downward adjustment ($S_{\text{education}} = 70$) to prevent graduates from crowding out 10th/12th/ITI candidates in vocational internships.

### 3.3 `experience_months` (Clipping Scheme Profile Skew)
- **Observed Defect**: The LLM heuristic dataset contains candidates with up to 240 months (20 years) of experience, which violates the statutory youth mandate of the PM Internship Scheme.
- **Production Policy**:
  - `experience_months` is clipped to a ceiling of **36 months (3.0 years)** during preprocessing:
    $$\text{experience}_{\text{clipped}} = \min(36.0, \max(0.0, \text{experience}))$$
  - Candidates with $> 36$ months experience are subjected to Level 1 statutory review. The ML model will not give escalating bonuses to mid-career candidates.

### 3.4 `skill_overlap_ratio` (Required-Skill Coverage Specification)
- **Tokenization & Extraction**:
  - Both candidate skills and internship required skills are converted to lowercase, stripped of non-alphanumeric characters, and matched against the canonical 350-term PMIS Skill Taxonomy.
  - Required-skill coverage is computed strictly over exact canonical skill IDs.
- **Mathematical Formulation (Coverage / Recall)**:
  Physical inspection of the data generation implementation confirms that `skill_overlap_ratio` is **not symmetric Jaccard similarity**, but **asymmetric required-skill coverage** (containment ratio):
  $$\text{skill\_overlap\_ratio} = \frac{|\text{candidate\_skills} \cap \text{internship\_required\_skills}|}{\max(1, |\text{internship\_required\_skills}|)}$$
  - *Behavioral Distinction*: Unlike Jaccard similarity ($\frac{|A \cap B|}{|A \cup B|}$), which penalizes candidates for possessing extraneous skills not required by the internship, required-skill coverage evaluates what proportion of the listing's mandatory prerequisites the candidate satisfies ($[0.0, 1.0]$). A candidate who has mastered 10 skills including all 3 required by an internship receives a score of $3/3 = 1.0$ (100% coverage), rather than $3/10 = 0.30$.
  - *Feature Immutability Guarantee*: The physical column name (`skill_overlap_ratio`), feature values, preprocessor transformation, and canonical Parquet datasets remain completely untouched. Only the descriptive terminology in documentation is corrected.

---

## 4. Absolute Prohibition of Demographic Attributes

### 4.1 Exhaustive Audit of Barred Columns

The preprocessor maintains an explicit blocklist (`BARRED_COLUMNS`). Any attempt to include these attributes in feature extraction causes an immediate pipeline exception:

```python
BARRED_COLUMNS = [
    "social_category",           # Affirmative Action Category (GEN, OBC_NCL, SC, ST, EWS)
    "gender",                    # Candidate Gender (Female, Male, Transgender)
    "pwd_status",                # Persons with Disabilities Flag
    "pwd_type",                  # Disability Classification
    "annual_family_income_inr",  # Economic Status / EWS Income Floor
    "govt_job_family_member",    # Disqualification Filter
    "rural_background",          # Geographic Background Indicator
    "is_aspirational_district",  # Aspirational District Outreach Flag
    "candidate_id",              # Primary Entity Identifier
    "internship_id",             # Primary Entity Identifier
    "pair_id",                   # Composite Interaction Identifier
    "full_name",                 # PII (Personal Identifiable Information)
    "date_of_birth",             # PII
    "age",                       # Statutory Eligibility Parameter
]
```

### 4.2 Mathematical Isolation Proof
During M5.0, physical inspection verified that:
$$\text{APPROVED\_FEATURE\_COLUMNS} \cap \text{BARRED\_COLUMNS} = \emptyset$$
$$\text{Columns}(X_{\text{train}}) \cap \text{BARRED\_COLUMNS} = \emptyset$$

### 4.3 Proxy Correlation Analysis & Allocation Enforcement
The M5.0 audit detected empirical correlations between the target and certain demographic attributes due to dataset sampling:
- `rural_background` ($r = -0.2773$) and `is_aspirational_district` ($r = -0.1757$): Rural candidates experience greater average commute distances to corporate centers.
- `social_category` (GEN mean 59.06 vs Reserved categories ~48.8): Driven by overrepresentation of GEN profiles in the LLM heuristic cohort.

**Statutory Architecture Mandate**:
These proxy correlations **must not** be counteracted by adding demographic bonuses into the ML compatibility score. In M3.2, affirmative action is enforced through **Open-Merit-First Vertical Quotas**:
1. All candidates first compete strictly on merit ($P_j(c)$) for Open Merit (GEN) seats.
2. Reserved seats (`SC`, `ST`, `OBC_NCL`, `EWS`) are allocated strictly to eligible category candidates.
3. Horizontal reservations (Women 33%, PwD 4%) are filled via statutory choice functions.
This guarantees constitutionally mandated representation without compromising the objective validity of ML compatibility scores.

---

## 5. Preprocessing Parity & Production Integrity

### 5.1 Parity Test Specification
To ensure that production inference produces identical outputs to batch training:
1. `PMISPreprocessor` must be serialized as a single immutable `joblib` object containing fitted training statistics (median GPA = 65.0%).
2. In production, single candidate-internship pair evaluations must yield bitwise identical outputs to batch transformations:
   $$\max_{(c, j)} |S_{\text{single}}(c, j) - S_{\text{batch}}(c, j)| \le 10^{-6}$$
3. Automated regression tests verifying this parity are permanently integrated into `tests/unit/test_model_pipeline.py`.

---

## 6. M5.1.3 Reconciliation Results

### 6.1 Authoritative Feature Schema Definition
Physical inspection of the code repository confirms that the authoritative feature definition is specified in [`src/preprocessing/preprocessor.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/preprocessing/preprocessor.py#L16-L29) via `APPROVED_FEATURE_COLUMNS`.

This definition is 100% consistent across:
- Preprocessing source code (`src/preprocessing/preprocessor.py`)
- Serialized baseline model (`models/baseline/xgboost_model.json` learner feature names)
- Serialized best-tuned model (`experiments/optimization/OPT-01-BEST-TUNED/model.json`)
- Milestone M5.0 Pretraining Audit (`docs/FINAL_MODEL_PRETRAINING_AUDIT.md`, Section 4.1)
- Milestone M5.1 Design Document (`docs/FINAL_MODEL_DESIGN.md`)
- Canonical training partition transformed matrix $X_{\text{train}}$ (`shape = (24545, 12)`)

### 6.2 Exact Authoritative Feature Reconciliation Table

| # | Approved Feature Name | Actual Implementation Name | Data Type | Source Column or Derivation | Presence in Canonical Training Data | Governance Classification | Known Provenance Risk |
|:---:|:---|:---|:---:|:---|:---|:---:|:---|
| 1 | `skill_overlap_ratio` | `skill_overlap_ratio` | `float32` | Required-skill coverage: $\frac{\vert\text{cand\_skills} \cap \text{int\_req\_skills}\vert}{\max(1, \vert\text{int\_req\_skills}\vert)}$ | Present directly in `train_pairs.parquet` (col 7) | **Merit-Related** | Synthetic mean is 0.423; LLM mean is lower (0.197) due to qualitative resume text. |
| 2 | `education_tier_delta` | `education_tier_delta` | `float32` | Integer difference: $\text{Tier}_{\text{cand}} - \text{Tier}_{\text{floor}}$ | Present directly in `train_pairs.parquet` (col 8) | **Merit-Related** | **100% constant at 0.0 in LLM heuristic cohort** (all 6,834 records have delta=0). |
| 3 | `is_education_eligible` | `is_education_eligible` | `float32` | Binary floor flag: $\mathbb{I}[\text{Tier}_{\text{cand}} \ge \text{Tier}_{\text{floor}}]$ | Present directly in `train_pairs.parquet` (col 9) | **Merit-Related (Statutory Floor)** | **100% constant at 1.0 in LLM cohort**. Drives 51.12% gain in shallow tree baselines. |
| 4 | `location_distance_km` | `location_distance_km` | `float32` | Haversine geodesic distance (km) between centroids | Present directly in `train_pairs.parquet` (col 10) | **Contextual** | **100% constant at 0.0 km in LLM cohort**; acts as surrogate indicator for label provenance. |
| 5 | `is_same_district` | `is_same_district` | `float32` | Binary string equality: $\text{District}_{\text{cand}} == \text{District}_{\text{int}}$ | Present directly in `train_pairs.parquet` (col 11) | **Contextual** | **100% constant at 1.0 in LLM cohort**; in synthetic cohort only 1.2% match. |
| 6 | `is_same_state` | `is_same_state` | `float32` | Binary string equality: $\text{State}_{\text{cand}} == \text{State}_{\text{int}}$ | Present directly in `train_pairs.parquet` (col 12) | **Contextual** | **100% constant at 1.0 in LLM cohort**; in synthetic cohort only 7.1% match. |
| 7 | `is_role_family_match` | `is_role_family_match` | `float32` | Binary match: candidate role preference $\cap$ internship sector | Present directly in `train_pairs.parquet` (col 13) | **Merit-Related** | Non-constant in both cohorts (71.8% synthetic, 40.2% LLM); low provenance distortion. |
| 8 | `willing_to_relocate` | `willing_to_relocate` | `float32` | Self-declared mobility flag from candidate profile | In `candidates.parquet`, joined on `candidate_id` by preprocessor | **Contextual** | Higher in LLM cohort (61.0%) than synthetic (35.4%); negative correlation with LLM target. |
| 9 | `experience_months` | `experience_months` | `float32` | Self-declared practical experience (months) | In `candidates.parquet`, joined on `candidate_id` by preprocessor | **Merit-Related** | Severely inflated in LLM cohort (mean 75.45 mos, max 240 mos) vs synthetic (mean 5.52 mos). |
| 10 | `gpa_or_percentage` | `gpa_or_percentage` | `float32` | Candidate academic score, training median imputed | In `candidates.parquet`, joined on `candidate_id` by preprocessor | **Merit-Related** | **100% constant at 75.0% in LLM cohort**; normal distribution in synthetic cohort. |
| 11 | `is_remote` | `is_remote` | `float32` | Listing work modality indicator (remote / physical) | In `internships.parquet`, joined on `internship_id` by preprocessor | **Contextual** | Low frequency (4.8% remote overall); negligible correlation with target ($r=+0.0385$). |
| 12 | `total_openings` | `total_openings` | `float32` | Listing administrative seat capacity | In `internships.parquet`, joined on `internship_id` by preprocessor | **Potentially Artifact-Prone** | **100% constant at 2.0 in LLM cohort**; range 1–10 in synthetic; pure capacity parameter. |

### 6.3 Resolution of M5.1.2 Placeholder Discrepancy
During Milestone M5.1.2, a theoretical feature taxonomy table was drafted in review documentation utilizing generic conceptual descriptors. The table below formally maps those conceptual terms to the authoritative, physical implementation columns:

| M5.1.2 Conceptual Term | Authoritative Physical Column | Resolution & Action Taken |
|:---|:---|:---|
| `skill_overlap_score` | `skill_overlap_ratio` | Reconciled to exact preprocessor column name. |
| `education_level_match` | `is_education_eligible` & `education_tier_delta` | Reconciled to the dual binary floor and tier delta columns. |
| `domain_relevance_score` | `is_role_family_match` | Reconciled to exact preprocessor column name. |
| `candidate_gpa` | `gpa_or_percentage` | Reconciled to exact preprocessor column name. |
| `candidate_experience_level`| `experience_months` | Reconciled to exact preprocessor column name. |
| `location_match` | `location_distance_km`, `is_same_district`, `is_same_state` | Reconciled to the tripartite geodesic and administrative match columns. |
| `sector_growth_score` | *None (Not in pipeline)* | Identified as unapproved placeholder; excluded. No such feature exists in canonical data. |
| `internship_stipend` | *None (Not in pipeline)* | Identified as unapproved placeholder; excluded. No stipend feature is ingested by ML. |
| `candidate_degree_level` | Handled via `education_tier_delta` | Subsumed by normalized tier delta. |
| `internship_capacity` | `total_openings` | Reconciled to exact preprocessor column name. |
| `internship_duration_months`| *None (Constant)* | Standard 12-month tenure is statutory policy constant; excluded from ML features. |
| `candidate_skills_count` | *None (Not in pipeline)* | Identified as unapproved placeholder; excluded to prevent resume keyword stuffing. |

**Zero Feature Modification Guarantee**: No features have been added, deleted, or substituted in `src/preprocessing/preprocessor.py`. The preprocessor and canonical feature schemas remain 100% immutable.

---

## 7. M5.1.4 Clarifications: Required-Skill Coverage Terminology

### 7.1 Verification of Actual Mathematical Implementation
Inspection of [`scripts/generate_synthetic_pmis.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/scripts/generate_synthetic_pmis.py#L434-L435) verifies the exact computation:
```python
inter_req = len(c_skills.intersection(j_req_skills))
skill_ratio = inter_req / max(1, len(j_req_skills))
```
- **Authoritative Definition**:
  $$\text{skill\_overlap\_ratio} = \frac{|\text{candidate\_skills} \cap \text{internship\_required\_skills}|}{\max(1, |\text{internship\_required\_skills}|)}$$
- **Terminology Correction**:
  - This metric represents **Required-Skill Coverage** (or recall / containment of required skills), **NOT Jaccard similarity**.
  - Jaccard similarity ($\frac{|A \cap B|}{|A \cup B|}$) divides by the total union of candidate and listing skills, which penalizes well-rounded candidates for possessing extraneous skills beyond the listing's minimum requirements.
  - Required-skill coverage measures the fraction of mandatory prerequisites satisfied, which aligns with statutory PMIS merit evaluation.
- **Strict Immutability Guarantee**:
  The physical feature name (`skill_overlap_ratio`), feature values, preprocessing pipeline, and canonical datasets remain 100% untouched. Only the descriptive terminology in documentation is clarified.

---

> [!IMPORTANT]
> **Governance Policy Approved**:
> This document establishes the binding feature set, imputation policies, and demographic boundaries for Milestone M5.2 training and deployment.
