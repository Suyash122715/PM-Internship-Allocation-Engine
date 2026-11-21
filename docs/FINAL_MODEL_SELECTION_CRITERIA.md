# PMIS — Final Compatibility Model Selection Criteria
## Transparent Multi-Criteria Evaluation & Model Selection Framework

> **Document ID**: `docs/FINAL_MODEL_SELECTION_CRITERIA.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1.1 (Model Design Refinement)  
> **Date**: November 2026  
> **Status**: APPROVED REVISED SELECTION FRAMEWORK — BINDING FOR M5.3  

---

## 1. Executive Summary & Selection Philosophy

The PMIS compatibility engine predicts candidate–internship fit $S(c, j) \in [0, 100]$ to feed the downstream M3.2 Deferred Acceptance matching engine.

A central lesson established in the M5.0 Pretraining Audit is that **evaluating models solely on pooled validation RMSE or $R^2$ is fundamentally flawed**:
1. **The Synthetic Predictability Trap**: 71.71% of the canonical interaction pairs were synthesized using a deterministic linear rubric that gradient boosted trees can memorize with $R^2 = 0.9967$. A model that overfits to the synthetic generator easily minimizes pooled RMSE while failing completely on real-world qualitative assessment.
2. **Matching Utility is Rank-Driven**: In Deferred Acceptance, the priority score $P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$ and candidate choice lists $P(c)$ depend on **relative ordinal ranking**, not arbitrary absolute point precision.
3. **Multi-Dimensional Viability**: A production model must balance candidate-centric ranking, employer-centric ranking, qualitative robustness, administrative explainability, and low operational latency.

```
Three-Tier Evaluation Architecture:
┌────────────────────────────────────────────────────────────────────────┐
│ TIER 1: MANDATORY CORRECTNESS & GOVERNANCE REQUIREMENTS (Go / No-Go)  │
│ Strict Legal, Demographic, Output Validity, and Pipeline Integrity     │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (All Tier 1 Passed)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ TIER 2: QUANTITATIVE PERFORMANCE TARGETS (Comparative Benchmarks)     │
│ Candidate NDCG@5, Internship NDCG@5, Synthetic RMSE, LLM RMSE          │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ (Scored via Utility Index & Pareto)
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│ TIER 3: DIAGNOSTIC AUDITS & SANITY CHECKS (Exploratory Verification)   │
│ Multi-Method Feature Dependence Audit, Permutation, SHAP, Latency      │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 2. Deconstruction and Reclassification of Selection Criteria

The initial M5.1 draft proposed seven rigid gate thresholds. In this refinement, each criterion is critically deconstructed, supported with empirical evidence, and reclassified into:
- **Category 1: Mandatory Correctness & Governance Requirements** (Absolute Go/No-Go).
- **Category 2: Performance Targets** (Comparative optimization benchmarks; failure does not cause automatic disqualification).
- **Category 3: Diagnostic Metrics** (Investigative checks to detect shortcuts and anomalies).

### 2.1 Critical Review of the Seven Original Thresholds

| # | Original Criterion | Original Value | Supporting Evidence & Empirical Basis | Reclassification | Model Scope | Risks of Relying Solely on Passing |
|:---:|:---|:---:|:---|:---:|:---:|:---|
| 1 | **Candidate NDCG@5** | $\ge 0.9900$ | Baseline achieved $0.9934$; tuned model (`OPT-01`) achieved $0.9932$. | **Performance Target** | All models | Synthetic formula dominance inflates NDCG@5. Passing does not guarantee good ranking on qualitative/LLM cases. |
| 2 | **Internship NDCG@5** | $\ge 0.8500$ | Employers evaluate larger candidate pools ($M \gg K$). No prior baseline recorded for internship queries. | **Performance Target** | All models | An arbitrary threshold. Should be benchmarked comparatively rather than used as a hard filter. |
| 3 | **Synthetic RMSE** | $\le 1.5000$ | Baseline achieved $1.1539$; `OPT-01` achieved $1.1397$. | **Performance Target** | Point regression models | A model could achieve RMSE $= 0.80$ by memorizing synthetic generation artifacts, increasing out-of-distribution error. |
| 4 | **LLM RMSE** | $\le 6.7000$ | Baseline achieved $6.7154$; `OPT-01` achieved $6.6103$. | **Performance Target** | Point regression models | Because 7 features in LLM records are constant, LLM RMSE is fundamentally bounded by unmodeled text variance. Passing $\le 6.70$ is easy; optimizing it directly without text embeddings is constrained. |
| 5 | **Max Feature Gain** | $\le 40.0\%$ | Baseline distance gain was $44.0\%$; `OPT-01` reduced it to $12.5\%$, but education floor was $51.1\%$. | **Diagnostic Metric** *(Replaced)* | Tree models | **Arbitrary & Flawed**: Legitimate matching domains often have a dominant criterion (e.g. education floor). Forcing flat distributions penalizes models that recognize true statutory gates. Replaced by multi-method audit. |
| 6 | **TreeSHAP Support** | 100% exact | Required for administrative transparency and legal auditability under SIH guidelines. | **Mandatory Requirement** *(for selected production model)* | Production candidate | Linear models have native coefficients; non-tree models may use KernelSHAP. Exact TreeSHAP is required only if a tree ensemble is deployed. |
| 7 | **Single-Pair Latency**| $\le 20\mu s$ | Preliminary micro-benchmarks on host CPU. | **Diagnostic / Sizing Target** | Production deployment | Interactive matching vs batch allocation have wildly different constraints. Should be measured empirically across 5 operational profiles before enforcing limits. |

---

## 3. Tier 1: Mandatory Correctness & Governance Requirements (Hard Go / No-Go)

A candidate model is **strictly disqualified** if it fails any of the following five non-negotiable operational requirements:

| Requirement ID | Verification Check | Passing Condition | Statutory & Engineering Justification |
|:---|:---|:---:|:---|
| **REQ-01: Demographic Blindness** | Inspection of model feature schema | **Zero Barred Attributes** | `APPROVED_FEATURE_COLUMNS` must not contain any protected attributes (`social_category`, `gender`, `pwd_status`, `income`, etc.). Affirmative action is handled strictly at Level 3. |
| **REQ-02: Output Range Validity** | Evaluation across all validation pairs | **$S(c, j) \in [0.0, 100.0]$** | Scores must be finite real numbers within $[0, 100]$. No NaNs, Infs, or negative values. Required for M3.2 allocation priority calculation. |
| **REQ-03: Preprocessing Parity** | Batch vs Single-pair inference test | **$\max \|S_{\text{single}} - S_{\text{batch}}\| \le 10^{-6}$** | Preprocessing pipeline must produce identical numeric feature vectors regardless of whether data is scored individually or in bulk. |
| **REQ-04: Test Set Quarantine** | File access auditing | **Zero Access to Test Set** | The canonical `test_pairs.parquet` partition must remain completely untouched during training, tuning, and model selection. |
| **REQ-05: Candidate Disjointness** | Split verification assertion | **$\text{Cand}_{\text{train}} \cap \text{Cand}_{\text{val}} = \emptyset$** | Training and validation partitions must share zero candidate IDs, ensuring evaluation tests generalisation to unseen individuals. |

---

## 4. Tier 2: Quantitative Performance Targets & Comparative Evaluation

Performance targets represent aspirational engineering benchmarks. Failure to meet a target does **not** disqualify a model; instead, models are scored comparatively via the Multi-Criteria Composite Utility Index $J(\mathcal{M})$ and plotted on a Pareto frontier:

| Metric Dimension | Benchmark Target | Baseline Reference (`OPT-01`) | Evaluation Cohort | Operational Objective |
|:---|:---:|:---:|:---:|:---|
| **Candidate NDCG@5** | $\ge 0.9900$ | $0.9932$ | Validation (All $n_c \ge 2$) | Candidate opportunity recommendations place top internships in top slots. |
| **Internship NDCG@5** | $\ge 0.8500$ | *Unmeasured in M5.0* | Validation (All $m_j \ge 2$) | Employer priority lists reliably order top-qualified applicants. |
| **Synthetic Subset RMSE** | $\le 1.5000$ | $1.1397$ | Synthetic Validation ($N=3,538$) | Fidelity to canonical technical qualification and eligibility rules. |
| **LLM Heuristic RMSE** | $\le 6.5000$ | $6.6103$ | LLM Validation ($N=1,450$) | Robustness to qualitative, text-derived score distributions. |
| **Candidate Precision@5** | $\ge 0.6000$ | $0.6055$ | Validation (All $n_c \ge 2$) | Proportion of top-5 recommendations that exceed statutory pass mark ($y \ge 50$). |

---

## 5. Tier 3: Diagnostic Audits & Sanity Checks

### 5.1 Multi-Method Feature-Dependence Audit (Replacing the 40% Gain Gate)

The rigid constraint (`Max Feature Gain <= 40%`) is **officially removed**. In real-world recruitment, certain criteria (e.g. minimum educational qualification or core technical skill match) legitimately dictate the majority of candidate suitability. 

Instead of an arbitrary ceiling, M5.2 and M5.3 will conduct a **Multi-Method Feature-Dependence Audit** combining four analytical techniques:

```mermaid
flowchart TD
    M[Candidate Model M] --> A1["1. Native Gain / Split Importance"]
    M --> A2["2. Permutation Feature Importance (Val)"]
    M --> A3["3. TreeSHAP Attribution (Mean |SHAP|)"]
    M --> A4["4. Targeted Feature Ablation Experiments"]
    A1 & A2 & A3 & A4 --> Eval{"Suspicious Dependence Detector<br>• Proxy over-reliance?<br>• Artifact exploitation?<br>• Counter-intuitive direction?"}
    Eval -->|Clean| Pass["Feature Balance Approved"]
    Eval -->|Flagged| Review["Flagged for Architecture Review"]
```

#### Diagnostic Techniques:
1. **Native Model Importance**: Measure fractional split gain, split cover, and split weight for tree models.
2. **Permutation Feature Importance**: Randomly shuffle each feature column on the validation set and measure the increase in validation RMSE:
   $$\Delta \text{RMSE}_f = \text{RMSE}(X_{\text{perm}(f)}) - \text{RMSE}(X)$$
   *Permutation importance is model-agnostic and directly measures true reliance on feature values, breaking collinearity.*
3. **TreeSHAP Attribution**: Compute mean absolute Shapley values ($\overline{|\phi_f|} = \frac{1}{N} \sum_i |\phi_{if}|$) and inspect summary beeswarm plots for intuitive monotonicity (e.g. distance has negative attribution, skill has positive attribution).
4. **Targeted Feature Ablation Comparisons**:
   - **Distance Ablation**: Benchmark model performance with `location_distance_km` removed (`OPT-02` finding: RMSE increased by only $0.003$, proving distance is largely redundant when administrative district/state matches are present).
   - **Education Eligibility Ablation**: Benchmark model performance with `is_education_eligible` removed to verify whether the model gracefully falls back onto `education_tier_delta` without collapsing.

#### Definition of "Suspicious Feature Dependence":
A model will be flagged for suspicious feature dependence if:
- **Condition A (Artifact Exploitation)**: A non-merit feature (e.g. `location_distance_km`) accounts for $> 30\%$ permutation importance, indicating the model is splitting on data generation artifacts (such as the bimodal 0km vs 450km boundary) rather than candidate qualifications.
- **Condition B (Fragile Proxy Reliance)**: Ablating a single non-merit feature causes candidate NDCG@5 to drop by $> 0.05$, revealing that the model lacks multi-attribute reasoning.
- **Condition C (Non-Monotonic Attribution)**: SHAP analysis reveals inverted real-world effects (e.g. higher commute distance increasing compatibility score).

---

## 6. Quantitative Composite Utility Index: $J(\mathcal{M})$ & Multi-Track Pareto Analysis

### 6.1 Two-Track Architectural Evaluation Framework

To prevent apples-to-oranges comparisons, candidate models are evaluated within distinct architectural tracks before cross-track arbitration:

```
Two-Track Model Evaluation Framework:
┌────────────────────────────────────────────────────────────────────────┐
│ TRACK A: Pointwise Regression Models (XGB-REG, LGBM-REG, CAT-REG)      │
│ Scope: Primary single-score compatibility candidates for M3.2.         │
│ Evaluated on: Pointwise Accuracy (RMSE, MAE) AND Dual Ranking (NDCG).  │
│ Decision Aid: Evaluated via Composite Regression Utility J_reg(M).     │
└──────────────────────────────────┬─────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────┐
│ TRACK B: Directional Ranking Models (LGBM-RANK-CAND, LGBM-RANK-INT)   │
│ Scope: Specialized query-level ranking comparators.                    │
│ Evaluated on: Directional Ranking Metrics (NDCG@K, Precision@K).       │
│ Pointwise Accuracy: Marked N/A (Inapplicable). NOT evaluated with RMSE.│
│ Calibrated Variants: Evaluated separately in Track A if calibrated.   │
└────────────────────────────────────────────────────────────────────────┘
```

### 6.2 Mathematical Formulation of $J_{\text{reg}}(\mathcal{M})$ for Track A Models

To eliminate inconsistencies between latency anchors and deployment SLAs, **latency is removed from the scalar utility index $J(\mathcal{M})$** and evaluated directly on the mandatory Pareto frontier. This prevents ungrounded microsecond cutoffs from distorting predictive evaluation.

For Pointwise Regression models, the Composite Utility Index $J_{\text{reg}}(\mathcal{M}) \in [0.0, 1.0]$ focuses cleanly on predictive fit and dual ranking fidelity:

$$J_{\text{reg}}(\mathcal{M}) = 0.40 \cdot U_{\text{cand\_rank}} + 0.30 \cdot U_{\text{int\_rank}} + 0.20 \cdot U_{\text{synth\_acc}} + 0.10 \cdot U_{\text{llm\_robust}}$$

#### Component Formulations & Bounded Normalization Anchors:

1. **Candidate Ranking Utility ($w_1 = 0.40$)**:
   $$U_{\text{cand\_rank}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{cand}} - 0.9500}{0.0500}, 0.0, 1.0\right)$$
   - *Anchor Rationale*: Baseline XGBoost achieved $0.9934$ and `OPT-01` achieved $0.9932$. Candidate-side recommendation requires near-flawless ordering in top-5 slots; performance below $0.9500$ indicates unacceptable recommendation degradation, while $1.0000$ represents theoretical perfection.

2. **Internship Ranking Utility ($w_2 = 0.30$)**:
   $$U_{\text{int\_rank}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{int}} - 0.8000}{0.2000}, 0.0, 1.0\right)$$
   - *Anchor Rationale*: Employer queries contain significantly larger applicant pools ($M \gg K$), resulting in higher permutation entropy. The anchor $[0.8000, 1.0000]$ sets an achievable lower bound while strongly rewarding models that sort applicants accurately for employers.

3. **Synthetic Formula Accuracy Utility ($w_3 = 0.20$)**:
   $$U_{\text{synth\_acc}} = \text{clip}\left(\frac{3.0000 - \text{RMSE}_{\text{synth}}}{2.0000}, 0.0, 1.0\right)$$
   - *Anchor Rationale*: `OPT-01` achieves $\text{RMSE} = 1.1397$. A model with $\text{RMSE} \ge 3.0$ fails to capture the core statutory and technical qualification rules, while $\text{RMSE} \le 1.0$ indicates complete rule mastery.

4. **LLM Provenance Robustness Utility ($w_4 = 0.10$)**:
   $$U_{\text{llm\_robust}} = \text{clip}\left(\frac{8.0000 - \text{RMSE}_{\text{llm}}}{3.0000}, 0.0, 1.0\right)$$
   - *Anchor Rationale*: In LLM records, 7 features are constant and the target is uncalibrated text ratings (baseline $\text{RMSE} = 6.61$). Because unmodeled text variance cannot be explained by tabular features, $\text{RMSE} \le 5.0$ represents the empirical noise floor, while $\text{RMSE} \ge 8.0$ indicates severe model instability.

### 6.3 Policy on Inapplicable Metrics & Track B Ranking Models

1. **No Artificial Zero Penalties**:
   Uncalibrated LambdaMART models (`EXP-04a`, `EXP-04b`) produce raw margins $\hat{y} \in (-\infty, +\infty)$ and cannot compute RMSE.
   - *Policy*: These metrics are officially designated as **`N/A` (Inapplicable)**. The model is **not** assigned zero utility or penalized as an engineering failure; it is evaluated strictly on its ranking performance.
2. **Calibration as a Separate Evaluation Stage**:
   If a ranking model is calibrated (via Platt scaling or isotonic regression), its calibrated predictions $S_{\text{calib}}(c, j) \in [0, 100]$ enter Track A as a separate experimental variant, where pointwise RMSE, MAE, and score distribution properties are measured.
3. **Mandatory Pareto Analysis**:
   $J_{\text{reg}}(\mathcal{M})$ serves strictly as a secondary decision aid. In M5.3, all candidate models will be evaluated across:
   - **Pareto Curve 1**: Candidate NDCG@5 vs Pooled Validation RMSE.
   - **Pareto Curve 2**: Candidate NDCG@5 vs Internship NDCG@5.
   - **Pareto Curve 3**: Ranking Performance vs Pure Model Inference Latency (across all 5 operational profiles).

---

## 7. Operational Tie-Breaking Rules

If the top two candidates have virtually identical utility scores ($|\Delta J| \le 0.005$) and lie on the same Pareto frontier:
1. **First Tie-Breaker (Deployment Simplicity)**: Prefer the model with standard C++ runtime bindings, smaller binary artifact size, and fewest external library dependencies (favoring LightGBM / XGBoost over complex ensemble wrappers).
2. **Second Tie-Breaker (Native Calibration)**: Prefer the model that natively outputs calibrated $[0, 100]$ predictions over a model requiring auxiliary scaling stages.
3. **Third Tie-Breaker (Explainability Monotonicity)**: Prefer the model whose TreeSHAP attribution displays strictly intuitive directionality across all 12 features.

---

## 8. Methodological Boundaries & Evaluation Interpretation Limitations

All selection decisions in Milestone M5.3 must strictly acknowledge the following evaluation boundaries:

1. **Synthetic RMSE Interpretation**:
   Measures mathematical reconstruction of the deterministic synthetic generation formula. Low error confirms that the tree ensemble has memorized the synthetic logic, not that it exhibits superior human judgment.
2. **LLM RMSE Interpretation**:
   Measures empirical agreement with text-prompted heuristic pseudo-labels. Given that 7 out of 12 features are constant in this cohort, error metrics reflect fit under extreme covariate restriction.
3. **Ranking Metrics Interpretation**:
   NDCG@5 and Precision@5 measure fidelity to the orderings induced by the synthetic and LLM pseudo-labels. High scores reflect alignment with existing proxy labels, not external validation of real-world intern talent.
4. **Non-Proof of Real-World Suitability**:
   Quantitative benchmark performance **does not independently establish**:
   - Workplace competence, technical productivity, or intern retention.
   - Employer satisfaction with allocated candidates.
   - Social justice compliance or real-world demographic fairness.
5. **Absence of Ground Truth**:
   The canonical PMIS dataset contains **0.0% human-verified ground-truth internship outcome labels**. All selection decisions compare models relative to synthetic/heuristic proxies. Downstream statutory fairness and quota compliance are enforced strictly at Level 1 (eligibility) and Level 3 (Gale-Shapley Deferred Acceptance with Open-Merit-First quotas).

---

> [!IMPORTANT]
> **Framework Approved**:
> This document replaces the rigid Go/No-Go gates with a rigorous three-tier evaluation system, removes the arbitrary 40% gain gate in favor of a multi-method dependence audit, and defines complete, bounded utility formulations.
