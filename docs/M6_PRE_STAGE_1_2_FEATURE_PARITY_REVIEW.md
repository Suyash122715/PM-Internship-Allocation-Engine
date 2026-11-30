# PMIS M6 — Pre-Stage-1.2: Training–Inference Feature Parity Review

> **Document ID**: `docs/M6_PRE_STAGE_1_2_FEATURE_PARITY_REVIEW.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M6 — System Integration (Feature Parity & Execution Order Audit)  
> **Selected Model**: `EXP-09` — CatBoost Regressor ($w_{\text{LLM}}=0.25$, Kish $N_{\text{eff}}=20,791.40$)  
> **Reference Subsystem**: PMIS Allocation Engine (Milestone M3.2)  
> **Date**: November 2026  
> **Status**: COMPLETED — ZERO CODE OR ARTIFACT MODIFICATIONS — AWAITING STAGE 1 AUTHORIZATION  

---

## 1. Executive Summary

During the review of the Pre-Stage-1 discrepancy report, a fundamental architectural question was identified:
> **The Issue**: In the preliminary Stage 0 architecture, candidate–internship pairs were filtered for statutory and pair eligibility *before* generating the 12 model features. However, the production model `EXP-09` was trained and validated on a population containing both eligible and ineligible pairs. If pairs are filtered prior to feature generation, `is_education_eligible` becomes identically constant ($1.0$), and `education_tier_delta` is strictly left-truncated to non-negative values ($\ge 0$). Does this create a harmful training–inference distribution mismatch?

This document delivers a forensic empirical investigation of the canonical training dataset (`train_pairs.parquet`, $N=24,545$), the validation dataset (`val_pairs.parquet`, $N=4,988$), the candidate stated preferences (`allocation_preferences.parquet`, $N=20,725$), the serialized model tree splits (`model.json`), and the actual feature provenance.

### Core Audit Takeaways:
1. **Severe Truncation under Pre-Filtering (Option B)**: In the canonical training set, **$32.19\%$ of pairs are educationally ineligible** (`is_education_eligible = 0.0`), and `education_tier_delta` ranges from $-5.0$ to $+5.0$. CatBoost's native tree structure utilizes 3 distinct negative split borders (`-2.5`, `-1.5`, `-0.5`) on tier delta and a border at `0.5` on eligibility. Pre-filtering before scoring (Option B) forces `is_education_eligible` to constant $1.0$ (zero variance) and turns negative tree branches into dead code.
2. **Computational Cost Difference is Trivial**: In candidate stated preferences ($N=20,725$), scoring all stated choices (Option A) takes **$0.068$ seconds ($68$ ms)**. Pre-filtering and scoring only eligible choices (Option B, $11,537$ pairs) takes **$0.038$ seconds ($38$ ms)**. The difference is a negligible **$30$ milliseconds**, which provides zero justification for truncating the model's feature space.
3. **Debunking the "Statutory 36-Month Experience Cap"**: Forensic analysis of `train_pairs.parquet` proves that `experience_months` was **never clipped to 36 months** in the training preprocessor or dataset. Training values range from $0.0$ to **$180.0$ months** ($19.06\%$ of training pairs exceed 36 months), and tree splits extend to $174.0$ months. Furthermore, no statutory PMIS guideline mandates a 36-month experience cap.
4. **Debunking Continuous Haversine & 1,000 km Distance Rules**: In the canonical training data, `location_distance_km` is strictly a **3-valued discrete feature**: $\{0.0, 50.0, 450.0\}$ km. The model split borders are `[25.0, 250.0]`. No 1,000 km cap or continuous Haversine formula was used in training.
5. **Decisive Architectural Recommendation**: **Option A (Scoring all stated choices, followed by eligibility pruning)** is overwhelmingly superior. It preserves 100% mathematical feature parity, avoids out-of-distribution conditioning, enables transparent candidate rejection explanations with real compatibility scores, and guarantees identical allocation outcomes.

---

## 2. Forensic Analysis of Canonical Training & Validation Feature Distributions

An audit of the canonical training matrix ($N=24,545$) and validation matrix ($N=4,988$) was executed via `PMISPreprocessor.transform()` loaded directly from `experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib`.

```
════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
                             CANONICAL TRAINING FEATURE DISTRIBUTIONS (N=24,545 PAIRS)
════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
 # Feature Name           Dtype     Min     Max     Mean    Median  Std     25%     75%     95%     Nulls  Observed Distribution Shape
────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────
 1 skill_overlap_ratio    float32   0.000   1.000   0.360   0.333   0.245   0.167   0.500   0.833     0    Continuous right-skewed
 2 education_tier_delta   float32  -5.000   5.000  -0.145   0.000   1.758  -1.000   1.000   3.000     0    Discrete symmetric, mode 0
 3 is_education_eligible  float32   0.000   1.000   0.678   1.000   0.467   0.000   1.000   1.000     0    Binary: 67.8% 1s, 32.2% 0s
 4 location_distance_km   float32   0.000 450.000 303.846 450.000 208.725   0.000 450.000 450.000     0    Discrete: {0, 50, 450} km
 5 is_same_district       float32   0.000   1.000   0.287   0.000   0.453   0.000   1.000   1.000     0    Binary: 28.7% 1s, 71.3% 0s
 6 is_same_state          float32   0.000   1.000   0.329   0.000   0.470   0.000   1.000   1.000     0    Binary: 32.9% 1s, 67.1% 0s
 7 is_role_family_match   float32   0.000   1.000   0.630   1.000   0.483   0.000   1.000   1.000     0    Binary: 63.0% 1s, 37.0% 0s
 8 willing_to_relocate    float32   0.000   1.000   0.425   0.000   0.494   0.000   1.000   1.000     0    Binary: 42.5% 1s, 57.5% 0s
 9 experience_months      float32   0.000 180.000  24.930   8.000  41.664   4.000  12.000 144.000     0    Continuous heavy right-tail
10 gpa_or_percentage      float32  55.010  87.990  72.375  75.000   6.732  66.500  75.000  83.840     0    Continuous unimodal, spike 75
11 is_remote              float32   0.000   1.000   0.048   0.000   0.214   0.000   0.000   0.000     0    Binary: 4.8% 1s, 95.2% 0s
12 total_openings         float32   1.000  10.000   2.831   2.000   1.936   1.000   4.000   7.000     0    Discrete integer, mode 2
════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════════
```

---

## 3. Deep-Dive on Education Features: `is_education_eligible` & `education_tier_delta`

### 3.1 Empirical Breakdown Across Cohorts
```
Education Eligibility Breakdown:
┌───────────────────────────┬──────────────────────┬──────────────────────┬──────────────────────┐
│ Cohort / Split            │ Ineligible (0.0)     │ Eligible (1.0)       │ Total Pair Count     │
├───────────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Canonical Training Split  │  7,901 (32.19%)      │ 16,644 (67.81%)      │ 24,545 pairs         │
│ - Synthetic PMIS Cohort   │  7,901 (44.61%)      │  9,810 (55.39%)      │ 17,711 pairs         │
│ - LLM Heuristic Cohort    │      0 (0.00%)       │  6,834 (100.00%)     │  6,834 pairs         │
├───────────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Canonical Validation Split│  1,529 (30.65%)      │  3,459 (69.35%)      │  4,988 pairs         │
├───────────────────────────┼──────────────────────┼──────────────────────┼──────────────────────┤
│ Candidate Stated Choices  │  9,188 (44.33%)      │ 11,537 (55.67%)      │ 20,725 preferences   │
└───────────────────────────┴──────────────────────┴──────────────────────┴──────────────────────┘
```

### 3.2 Discrete Tier Delta Distribution in Training Data
```
education_tier_delta Frequencies in Training Data (N=24,545):
  -5.0:    311 ( 1.27%)  [Severe underqualification: 10th Pass applying for Graduate Technical]
  -4.0:    853 ( 3.48%)  [10th Pass applying for Graduate General, or 12th for Grad Tech]
  -3.0:  1,707 ( 6.95%)  [e.g., 10th Pass applying for Polytechnic Diploma]
  -2.0:  2,278 ( 9.28%)  [e.g., 12th Pass applying for Polytechnic Diploma]
  -1.0:  2,752 (11.21%)  [e.g., Polytechnic applying for Graduate Technical]
   0.0:  9,933 (40.47%)  [Exact tier match - includes all 6,834 LLM records]
  +1.0:  2,696 (10.98%)  [Grad General applying for Polytechnic]
  +2.0:  1,916 ( 7.81%)  [Grad Technical applying for Polytechnic]
  +3.0:  1,243 ( 5.06%)  [Grad Technical applying for ITI]
  +4.0:    700 ( 2.85%)  [Grad Technical applying for 12th Pass]
  +5.0:    156 ( 0.64%)  [Grad Technical applying for 10th Pass]
```

### 3.3 CatBoost Tree Split Border Evidence
Direct inspection of `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.json` proves that `EXP-09` explicitly learned split boundaries in the negative domain:
- **`education_tier_delta` split borders**: `[-2.5, -1.5, -0.5, 0.5, 1.5]`.
  * **3 out of 5 learned borders are negative!**
  * `delta < -2.5`: Detects extreme tier mismatch (10th pass applying for engineering roles).
  * `-2.5 <= delta < -1.5`: Detects moderate tier deficits.
  * `-1.5 <= delta < -0.5`: Detects borderline single-tier deficits.
- **`is_education_eligible` split border**: `[0.5]`.
  * Encodes the hard discrete drop in compatibility between eligible ($\ge 0.5$) and ineligible ($< 0.5$) applicants.

> [!CRITICAL]
> **CONSEQUENCE OF PRE-FILTERING (OPTION B)**:  
> If ineligible candidate-internship pairs are filtered *before* calling `EXP-09`, every single surviving pair satisfies the tier floor ($\Delta \ge 0$).  
> - `is_education_eligible` will be **identically 1.0 (zero variance)**.  
> - `education_tier_delta` will be **strictly non-negative ($\ge 0$)**.  
> - All 3 negative tree borders (`-2.5`, `-1.5`, `-0.5`) and the `< 0.5` eligibility split become **dead code**.  
> - In M5.3, these two features commanded **$28.17\%$ of total model importance** ($14.26\%$ eligibility + $13.91\%$ tier delta). Evaluating `EXP-09` strictly on eligible pairs forces the model to operate in an artificial, left-truncated subspace.

---

## 4. Architectural Comparison: Option A vs Option B

We formally compare the two candidate production architectures:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ OPTION A: Score Stated Preferences, Then Filter Ineligibles (RECOMMENDED)              │
│                                                                                        │
│ Candidate Stated Choices (≤ 28,700 pairs)                                              │
│   │                                                                                    │
│   ▼                                                                                    │
│ 1. Feature Generation: Generate 12 features on ALL stated candidate preferences        │
│    (Spans full training support: Δ in [-5, +5], eligibility in {0, 1}).                │
│   │                                                                                    │
│   ▼                                                                                    │
│ 2. Compatibility Scoring: EXP-09 evaluates all stated choices (Takes 68 ms)            │
│    (Ineligible choices naturally receive low scores, e.g. 15-25 points).               │
│   │                                                                                    │
│   ▼                                                                                    │
│ 3. Eligibility Filter & Preference Pruning: EligibilityEngine evaluates pair rules     │
│    Ineligible choices pruned into `pruned_records` with their compatibility score!     │
│   │                                                                                    │
│   ▼                                                                                    │
│ 4. Deferred Acceptance Matching: Executes strictly on surviving eligible choices       │
└────────────────────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────────────────────┐
│ OPTION B: Filter Ineligibles First, Then Score Surviving Choices                       │
│                                                                                        │
│ Candidate Stated Choices (≤ 28,700 pairs)                                              │
│   │                                                                                    │
│   ▼                                                                                    │
│ 1. Eligibility Filter: EligibilityEngine prunes pairs failing tier floor or vetoes    │
│    (44.33% of stated choices discarded immediately without an ML score).              │
│   │                                                                                    │
│   ▼                                                                                    │
│ 2. Feature Generation: Generated ONLY on surviving eligible pairs                      │
│    (is_education_eligible is constant 1.0; tier delta restricted to [0, +5]).          │
│   │                                                                                    │
│   ▼                                                                                    │
│ 3. Compatibility Scoring: EXP-09 evaluates truncated feature space (Takes 38 ms)       │
│    (Dead code in 3 negative tree splits; zero variance in eligibility feature).        │
│   │                                                                                    │
│   ▼                                                                                    │
│ 4. Deferred Acceptance Matching: Executes on surviving eligible choices                │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 4.1 Comparative Evaluation Matrix

| Evaluation Dimension | Option A (Score First, Filter After) | Option B (Filter First, Score After) | Architectural Verdict |
|---|---|---|---|
| **Feature Distribution Parity** | **Full Parity**: Spans $\Delta \in [-5, +5]$, `eligibility` $\in \{0, 1\}$. Matches training distribution. | **Truncated**: `eligibility` is constant $1.0$; $\Delta$ restricted to $[0, +5]$. | **Option A is mathematically superior** |
| **Model Tree Utilization** | **100% Tree Utilization**: All 5 delta splits and eligibility split actively utilized. | **Partial Tree Utilization**: 3 negative delta splits and $<0.5$ eligibility split are dead code. | **Option A is superior** |
| **Batch Inference Latency** | $20,725 \text{ pairs} \times 3.28\ \mu\text{s} = \mathbf{0.068\ \text{\textbf{seconds (68 ms)}}}$ | $11,537 \text{ pairs} \times 3.28\ \mu\text{s} = \mathbf{0.038\ \text{\textbf{seconds (38 ms)}}}$ | **Negligible difference ($\Delta = 30$ ms)** |
| **Memory Footprint** | Transient vector: $\approx 1.2\text{ MB}$ RAM | Transient vector: $\approx 0.6\text{ MB}$ RAM | **Negligible difference ($< 1\text{ MB}$)** |
| **Final Matching Outcome** | **100% Identical**: Ineligible pairs are pruned prior to Gale-Shapley matching. | **100% Identical**: Ineligible pairs are pruned prior to Gale-Shapley matching. | **Tied (Exact same match)** |
| **Candidate Audit Explanations** | **Superior**: Candidate sees their true compatibility score alongside the eligibility rejection reason. | **Inferior**: Ineligible preferences have no score (or dummy $0.0$), obscuring whether skills matched. | **Option A is superior** |
| **Future Policy Flexibility** | **High**: Supports soft-pruning, discretionary review, or waitlist re-scoring without re-engineering. | **Brittle**: Any relaxation of tier floors forces re-architecting the feature pipeline. | **Option A is superior** |

### 4.2 Conclusion on Architecture
Option B saves only **$30$ milliseconds** on the entire national preference set, but at the cost of crippling feature variance and truncating $28.17\%$ of the model's decision architecture. **Option A is the correct, robust, and rigorous choice.**

---

## 5. Feature Provenance Investigation & Myth Dispelling

To guarantee that Stage 2 feature engineering reflects ground truth rather than unverified documentation proposals, four key features were audited at the source-code level.

### 5.1 `experience_months` Provenance & The "36-Month Cap" Myth
- **The Claim in M6 Stage 0**: *"experience_months is clipped to a ceiling of 36 months during preprocessing... statutory youth ceiling"*.
- **Forensic Verification**:
  1. *Training Dataset*: In `train_pairs.parquet`, `experience_months` spans from $0.0$ to **$180.0$ months** ($15.0$ years). Exactly **$4,678$ training pairs ($19.06\%$) exceed 36 months**.
  2. *Candidate Profiles*: In `candidates.parquet`, values range from $0.0$ to **$240.0$ months** ($20.0$ years). Exactly $501$ candidates ($8.73\%$) exceed 36 months.
  3. *Preprocessor Implementation*: In `src/preprocessing/preprocessor.py` line 137:
     ```python
     df["experience_months"] = df["experience_months"].astype(np.float32)
     ```
     **There is NO clipping code in `PMISPreprocessor`!** The values were passed raw.
  4. *CatBoost Model Splits*: In `EXP-09`'s `model.json`, tree borders exist at:
     `[0.5, 2.5, 7.5, 8.5, 9.5, 10.5, 11.5, 18.0, 30.0, 42.0, 54.0, 66.0, 78.0, 90.0, 102.0, 114.0, 126.0, 138.0, 150.0, 162.0, 174.0]`.
     The model learned meaningful distinctions between 3 years ($36$ mo), 6 years ($72$ mo), and 10+ years ($120+$ mo).
  5. *Statutory Policy Check*: In `src/allocation/eligibility.py` and official PMIS guidelines, statutory eligibility is governed by age ($21-24$ years) and education, **not by an arbitrary 36-month experience cap**.
- **Resolution**: **Do NOT clip `experience_months` at 36 months**. Pass the raw numeric value `float(candidate.experience_months)` directly to preserve exact parity with `EXP-09` training.

### 5.2 `location_distance_km` Provenance & The "1,000 km Cap" Myth
- **The Claim in M6 Stage 0**: *"clipped to 1,000 km, or continuous Haversine"*.
- **Forensic Verification**:
  1. In `scripts/generate_synthetic_pmis.py` line 447:
     ```python
     dist_km = 0.0 if is_same_dist else (50.0 if is_same_st else 450.0)
     ```
  2. In `scripts/build_canonical_dataset.py` line 284:
     `"location_distance_km": 0.0` (all legacy LLM records set to 0.0).
  3. In `train_pairs.parquet`, the values are **$100\%$ discrete**:
     * $450.0\text{ km}$: $16,458$ pairs ($67.05\%$)
     * $0.0\text{ km}$: $7,051$ pairs ($28.73\%$)
     * $50.0\text{ km}$: $1,036$ pairs ($4.22\%$)
     * Max distance observed is **$450.0\text{ km}$**.
  4. In `EXP-09`'s `model.json`, the only two learned split borders are:
     `[25.0, 250.0]`.
     * $< 25.0$: Local commute ($0.0\text{ km}$).
     * $25.0 - 250.0$: Regional state commute ($50.0\text{ km}$).
     * $\ge 250.0$: Interstate / remote ($450.0\text{ km}$).
- **Resolution**: In production feature generation, compute `location_distance_km` using the canonical 3-tier mapping:
  $$d = \begin{cases} 0.0 & \text{if } \text{is\_remote} \lor \text{is\_same\_district} \\ 50.0 & \text{elif } \text{is\_same\_state} \\ 450.0 & \text{otherwise} \end{cases}$$
  This perfectly matches the model's split borders ($25.0$ and $250.0$) and avoids artificial distortion.

### 5.3 `is_role_family_match` Provenance & Sector Mapping
- **Training Reality**:
  * In synthetic data ($70\%$): Exact match `cand.role_family_preference == job.role_family`.
  * In LLM legacy data ($30\%$): Both profile and job functional family were tagged as `"technology"`, while the specific job was categorized as `frontend`, `backend`, `fullstack`, `data`, `devops`, `mobile`, `product`.
- **Resolution**:
  * Return `1.0` if `cand.role_family_preference.strip().lower() == job.role_family.strip().lower()`.
  * Return `1.0` if candidate selected `it` or `technology` and internship belongs to the technology sub-discipline set (`{"backend", "frontend", "fullstack", "data", "devops", "mobile", "it", "technology", "product"}`).
  * Otherwise, return `0.0`.

---

## 6. Authoritative Production Execution Pipeline

The certified production pipeline executes according to **Option A**:

```mermaid
flowchart TD
    A["Candidate Pool & Stated Preferences P(c)"] --> B["Pair Feature Generation (PairFeatureGenerator)"]
    C["Internship Listings Pool"] --> B
    
    B -->|12 Features: Δ in [-5, 5], Elig in {0, 1}| D["Batch Model Scoring (EXP-09 CatBoost)"]
    D -->|Predictions S_model| E["Production Clipping: clip(0.0, 100.0)"]
    
    E -->|Scalar S(c, j)| F["EligibilityEngine & PreferenceBuilder"]
    F -->|Prunes Ineligible Choices (Tier Floor, Vetoes)| G["Pruned Preference Lists & Rejection Audit Records"]
    
    F -->|Clean Eligible Preferences P_clean(c)| H["InternshipPriorityEngine"]
    E -->|S(c, j)| H
    H -->|Priority = S(c, j) + CRC32(c, j)| I["Employer Priority Queues P(j)"]
    
    G -.->|Audit Narratives| M["ExplanationGenerator"]
    H --> J["QuotaDeferredAcceptanceEngine (Gale-Shapley)"]
    I --> J
    J -->|Tentative Match| K["DeReservationManager (Case B Rematch)"]
    K -->|Final Match| L["AllocationValidator (Invariants & Stability)"]
    L --> M
    M --> N["Certified Final PMIS Allocation Report"]
```

### Key Execution Invariants:
1. **Model Scoring Scope**: Scored for all stated preferences ($N \le 28,700$ pairs) before eligibility pruning. Runtime is $< 70$ milliseconds.
2. **Matching Engine Input**: Deferred Acceptance receives **only eligible, validated preferences**. Ineligible pairs never receive proposals and can never be tentatively held or allocated.
3. **Audit Completeness**: Candidate explanations contain both the candidate's objective compatibility score and the exact statutory or pair-level rejection reason if pruned.

---

## 7. Cryptographic Verification & Safeguards

```
══════════════════════════════════════════════════════════════════════════════════════════════════════
                            PRE-STAGE-1.2 CRYPTOGRAPHIC BASELINE VERIFICATION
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
- **Unit Tests**: 44/44 passing (`python -m pytest tests/unit/`).
- **Phase 4 Automated Quality Gates**: 12/12 passing (`python scripts/verify_quality_gates.py`).
- **Source Code Changes**: Exactly 0 source files modified.

---

## 8. Mandatory Stop Condition Checkpoint

> [!CAUTION]
> **PRE-STAGE-1.2 REVIEW COMPLETE — AWAITING EXPLICIT AUTHORIZATION**:  
> All feature distributions, tree borders, and architectural options have been investigated and codified in this report.  
> **Zero production source code, unit tests, models, or datasets have been modified.**  
> **I have halted all execution and await your explicit approval to proceed with Stage 1 (Model Inference Service).**

---
*Report certified by the PMIS Integration & Allocation Engineering Team — November 2026.*