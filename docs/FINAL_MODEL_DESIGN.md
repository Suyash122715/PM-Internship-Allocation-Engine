# PMIS — Final Compatibility Model Design
## Comprehensive Architectural Specification for Candidate–Internship Compatibility Scoring

> **Document ID**: `docs/FINAL_MODEL_DESIGN.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1 (Model Design — Part 1)  
> **Date**: November 2026  
> **Status**: APPROVED DESIGN — TARGETED FOR M5.2 TRAINING EXECUTION  

---

## 1. Executive Summary & Design Scope

The PMIS allocation platform connects youth applicants to corporate and public internship listings under the Prime Minister's Internship Scheme. The machine learning compatibility scoring engine serves as **Level 2** in the three-tier system architecture:

```mermaid
flowchart TD
    subgraph Level1["Level 1: Statutory Eligibility Engine"]
        L1A["Candidate Application"] --> L1B{"Statutory Rule Check<br>• Age 21–24<br>• Annual Income < 8L<br>• No Govt Employee in Family"}
        L1B -->|Disqualified| L1C["Excluded / Pruned"]
        L1B -->|Passed| L1D["Eligible Candidate Pool"]
    end

    subgraph Level2["Level 2: ML Compatibility Engine (M5)"]
        L1D --> L2A["Candidate Features<br>(Demographic-Blind)"]
        L2B["Internship Requirements<br>& Work Site"] --> L2C["Pair Feature Transformer<br>(12 Merit Features)"]
        L2A --> L2C
        L2C --> L2D["Final Compatibility Model S(c, j)<br>Predicts Scaled Fit [0, 100]"]
    end

    subgraph Level3["Level 3: Deferred Acceptance Allocation Engine (M3.2)"]
        L2D --> L3A["Candidate Preference List P(c)<br>(Submitted Choices 1 to 5)"]
        L2D --> L3B["Internship Priority Score P_j(c)<br>w_comp * S(c, j) + tie_breaker"]
        L3A --> L3C["Many-to-One Deferred Acceptance<br>with Open-Merit-First Vertical Quotas"]
        L3B --> L3C
        L3C --> L3D["Stable, Fair, Non-Envious Allocation"]
    end
```

### Purpose of Milestone M5.1
Milestone M5.1 is a **design-only phase**. In accordance with governance constraints, **no models are trained, tuned, or modified** during this milestone. The objectives are:
1. Reconcile historical discrepancies regarding synthetic and LLM label generation.
2. Define the mathematical and operational semantics of compatibility for both candidate-centric and internship-centric rankings.
3. Formulate candidate model architectures (XGBoost, LightGBM, CatBoost, and LambdaMART) and baseline comparators.
4. Establish training objectives, loss functions, and inference parity standards.
5. Provide a rigorous architectural blueprint for M5.2 training execution.

---

## 2. Reconciliation of Label Generation Findings

### 2.1 Resolution of the Synthetic Label Formula Discrepancy

A historical discrepancy existed between earlier documentation and the M5.0 Pretraining Audit report regarding the 4-part synthetic label formula:
- **Historical Documentation (Spec)**:
  $$\text{Score} = 0.40 \cdot \text{skill} + 0.25 \cdot \text{education} + 0.20 \cdot \text{location} + 0.15 \cdot \text{domain}$$
- **M5.0 Audit Formula (Parquet Schema)**:
  $$\text{Score} = 0.40 \cdot \text{skills\_score} + 0.25 \cdot \text{seniority\_score} + 0.20 \cdot \text{location\_score} + 0.15 \cdot \text{domain\_score}$$

#### Empirical & Code-Level Proof of Identity
A complete cross-tabulation and code audit of `compatibility_labels.parquet` and `candidate_internship_pairs.parquet` proved that **both formulas are 100% mathematically identical**:

```python
# Cross-tabulation: education_tier_delta vs seniority_score across all 25,000 synthetic pairs
seniority_score       0.0    25.0   70.0   90.0   100.0
education_tier_delta                                   
-5                      431      0      0      0      0
-4                     1215      0      0      0      0
-3                     2333      0      0      0      0
-2                     3188      0      0      0      0
-1                        0   3915      0      0      0
 0                        0      0      0      0   4380
 1                        0      0      0   3803      0
 2                        0      0   2718      0      0
 3                        0      0   1749      0      0
 4                        0      0   1034      0      0
 5                        0      0    234      0      0
```

#### Authoritative Findings:
1. **Schema Artifact**: In Phase 2/Phase 3 legacy prototypes, the database column was named `seniority_score` (inherited from general corporate hiring schemas). When Phase 4 generated PMIS-specific synthetic labels, the generator populated the `seniority_score` column with $S_{\text{education}}$ calculated strictly from `education_tier_delta`.
2. **Zero Experience Influence in Synthetic Labels**: Candidate tenure (`experience_months`) has **zero mathematical weight** in the synthetic labels. `seniority_score` is a pure piecewise-constant lookup function of `education_tier_delta`:
   $$S_{\text{education}} = \begin{cases} 0 & \text{if } \Delta_{\text{tier}} \le -2 \\ 25 & \text{if } \Delta_{\text{tier}} = -1 \\ 100 & \text{if } \Delta_{\text{tier}} = 0 \\ 90 & \text{if } \Delta_{\text{tier}} = 1 \\ 70 & \text{if } \Delta_{\text{tier}} \ge 2 \end{cases}$$
3. **Target Reconstructability at Inference**: 100% of the inputs to the synthetic formula are available at inference time. The target contains no hidden, delayed, or post-allocation signals.
4. **Conclusion**: Tree-based regression models achieve $R^2 = 0.9967$ on synthetic records because they trivially reconstruct this closed-form decision tree.

### 2.2 Reconciling the LLM-Heuristic Data

The 9,865 records labeled with `gemini-2.5-flash-lite+static` exhibit three structural defects discovered during M5.0:
1. **Seven Constant Features**: `location_distance_km = 0.0`, `is_same_district = True`, `is_same_state = True`, `education_tier_delta = 0`, `is_education_eligible = True`, `gpa_or_percentage = 75.0`, and `total_openings = 2` for **100% of the LLM records**.
2. **Truncated Lower Tail**: The minimum composite score in the LLM subset is **56.00** (mean $69.91 \pm 7.71$). There are zero negative pairs below 56.0.
3. **Experience Mismatch**: Candidate profiles in the LLM cohort have an average experience of **75.45 months (~6.3 years)**, up to 240 months, which contradicts the PMIS statutory cohort (unemployed youth aged 21–24).

#### Policy on LLM-Heuristic Data Treatment:
- **No Data Fabrication or In-Place Modification**: In accordance with strict constraints, the canonical Parquet files will **not be modified, imputed post-hoc, or regenerated**.
- **Role of the LLM Cohort in M5.2**:
  - The LLM cohort represents a distinct data generating process (natural language holistic assessment with collapsed tabular features).
  - Rather than discarding it or naively pooling it, M5.2 will conduct **controlled provenance weighting experiments** ($w_{\text{synth}}=1.0$ vs $w_{\text{llm}} \in \{0.0, 0.25, 0.50, 1.00\}$) with mandatory segmented reporting.
  - The LLM cohort serves as a critical diagnostic test for out-of-distribution robustness.

---

## 3. Operational Definition of the Prediction Problem

### 3.1 Two-Sided Matching Perspectives

In two-sided matching markets, allocation depends on preferences from both market sides:

```
Candidate-Centric Perspective:          Internship-Centric Perspective:
Candidate c evaluates listings {j}      Internship j evaluates applicants {c}
----------------------------------      -------------------------------------
1. J3 (Mobile Dev)   -> Score: 92       1. C7 (MCA Graduate)  -> Score: 95
2. J1 (Backend Java) -> Score: 85       2. C2 (B.Tech CS)     -> Score: 88
3. J2 (QA Testing)   -> Score: 71       3. C9 (B.Sc IT)       -> Score: 81
```

### 3.2 Single Scalar Compatibility Formulation

**Question**: Can a single scalar compatibility model $S(c, j) \in [0, 100]$ support both rankings, or are separate models required?

**Answer**: **A single symmetric pairwise compatibility predictor $S(c, j)$ is mathematically and operationally optimal**:
1. **Asymmetric Interaction Features**: Although $S(c, j)$ is a single scalar output, the input feature vector $X_{cj}$ is constructed from pairwise interaction functions:
   $$X_{cj} = \phi(\text{candidate } c, \text{internship } j)$$
   Because $X_{cj}$ captures candidate traits relative to internship requirements (e.g. skill overlap, tier delta, commute distance), $S(c, j)$ objectively measures the quality of the match between candidate $c$ and role $j$.
2. **Consumer in Deferred Acceptance**: In the M3.2 Deferred Acceptance engine:
   - Candidate preference lists $P(c)$ are either submitted directly by the candidate or constructed by presenting candidates with listings ordered by $S(c, j)$.
   - Internship priority ordering $P(j)$ ranks candidates strictly by:
     $$P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$$
     where $\tau_{cj}$ is the deterministic CRC32 tie-breaker and $w_{\text{pref}} = 0$ (per M3.2 strategy-proofness decoupling).
3. **Single Source of Truth**: Utilizing two separate models (one for candidates and one for employers) would introduce contradictory suitability assessments, double the inference latency, and violate the architectural contract of the M3.2 allocation engine.

### 3.3 Conceptual Separation of System Responsibilities

To avoid architectural confusion, the responsibilities of each engine are strictly demarcated:

| Engine Component | Responsible Module | Inputs | Output | Governance Rule |
|:---|:---|:---|:---|:---|
| **Eligibility Filter** | `src/allocation/eligibility.py` | Age, Income, Degree, Disqualifiers | Binary ($\text{Eligible} \in \{0, 1\}$) | Hard statutory gate. Ineligible pairs never reach ML. |
| **Compatibility Model** | `src/models/` (M5 Engine) | 12 Approved Merit & Logistic Features | Continuous Score $S(c, j) \in [0, 100]$ | Demographic-blind. Predicts purely technical & logistical fit. |
| **Candidate Preference** | `src/allocation/preference_builder.py` | Candidate submissions / top recommendations | Ordinal ranking $j_1 \succ_c j_2 \succ_c \dots$ | Candidate's sovereign choice over eligible listings. |
| **Internship Priority** | `src/allocation/internship_priority.py` | $S(c, j)$, Tie-breaker $\tau_{cj}$ | Composite priority score $P_j(c)$ | Strategy-proof: $w_{\text{pref}} = 0$. $P(j)$ is independent of candidate rank. |
| **Final Allocation** | `src/allocation/deferred_acceptance.py` | $P(c)$, $P_j(c)$, Quota Capacities | Stable Matching $\mu$ | Open-Merit-First DA. Handles vertical & horizontal reservations. |

---

## 4. Candidate Model Architectures

In Milestone M5.2, four primary machine learning model families and two baseline comparators will be benchmarked:

```mermaid
graph TD
    Data["Training Pairs (X, y, weights)"] --> M1["Candidate 1: XGBoost Regressor<br>(Depth-constrained GPU Hist)"]
    Data --> M2["Candidate 2: LightGBM Regressor<br>(Leaf-wise Best-First Growth)"]
    Data --> M3["Candidate 3: CatBoost Regressor<br>(Symmetric Oblivious Trees)"]
    Data --> M4["Candidate 4: LambdaMART Ranker<br>(Pairwise NDCG Optimization)"]
    Data --> B1["Baseline 1: Ridge Linear Regression"]
    Data --> B2["Baseline 2: Dummy Median Regressor"]
```

### 4.1 Detailed Architectural Specifications

#### Candidate 1: Tuned XGBoost Regressor (`XGB-REG`)
- **Type**: Gradient Boosted Decision Tree (depth-wise growth).
- **Benchmark Base**: Continuation from `OPT-01-BEST-TUNED`.
- **Strengths**: Established benchmark, GPU-accelerated histogram construction (`tree_method='hist'`), proven exact TreeSHAP support.
- **Hyperparameter Grid Space**:
  - `max_depth`: $\{4, 5, 6\}$
  - `learning_rate`: $\{0.05, 0.07, 0.10\}$
  - `min_child_weight`: $\{3, 5, 10\}$
  - `subsample`: $0.85$, `colsample_bytree`: $0.85$
  - `reg_alpha`: $\{0.1, 0.3, 1.0\}$, `reg_lambda`: $\{1.0, 4.0, 10.0\}$
- **Inference Profile**: Fast C++ runtime via DMatrix / In-place predict ($\approx 8\mu s$/sample).

#### Candidate 2: LightGBM Regressor (`LGBM-REG`)
- **Type**: Gradient Boosted Decision Tree (leaf-wise best-first growth).
- **Rationale**: Leaf-wise growth can achieve lower loss with fewer splits than depth-wise trees; native histogram binning yields ultra-low latency; handles discrete step functions cleanly.
- **Strengths**: Fastest training and inference throughput; native support for sample weights and monotonic constraints.
- **Hyperparameter Grid Space**:
  - `num_leaves`: $\{15, 31, 63\}$
  - `max_depth`: $\{-1, 5, 7\}$
  - `learning_rate`: $\{0.03, 0.05, 0.08\}$
  - `min_child_samples`: $\{20, 50, 100\}$
  - `reg_alpha`: $\{0.1, 0.5, 2.0\}$, `reg_lambda`: $\{1.0, 5.0, 10.0\}$
- **Inference Profile**: Extremely lightweight native binary representation ($\approx 5\mu s$/sample).

#### Candidate 3: CatBoost Regressor (`CAT-REG`)
- **Type**: Oblivious (symmetric) decision trees.
- **Rationale**: Oblivious trees use identical split predicates across an entire tree level, acting as regularized memory tables. Highly resistant to overfitting on tabular interaction datasets where features exhibit collinearity (e.g., `location_distance_km` and `is_same_district`).
- **Strengths**: Superior out-of-the-box generalization; robust against target leakage and covariate shift; built-in GPU acceleration.
- **Hyperparameter Grid Space**:
  - `depth`: $\{4, 6, 8\}$
  - `learning_rate`: $\{0.03, 0.06, 0.10\}$
  - `l2_leaf_reg`: $\{1.0, 3.0, 5.0, 10.0\}$
  - `subsample`: $0.85$
- **Inference Profile**: Excellent batch inference latency via symmetric tree indexing.

#### Candidate 4: Directional Pairwise Learning-to-Rank / LambdaMART (`LGBM-RANK`)
- **Type**: Listwise/Pairwise Ranking Tree Engine (`objective='lambdarank'`).
- **Operational Scope**: Evaluated as an experimental ranking comparator, **not** as a universal scalar compatibility model.
- **Directional Query Formulations**:
  - *Candidate-Centric LambdaMART (`EXP-04a`, `qid = candidate_id`)*: Pairs are grouped contiguously by candidate ID. Directly optimizes candidate recommendation ordering (ranking internships for a candidate).
  - *Internship-Centric LambdaMART (`EXP-04b`, `qid = internship_id`)*: Pairs are grouped contiguously by internship ID. Directly optimizes employer priority ordering (ranking candidate applicants for an internship).
- **The Query-Level Feature Invariance Theorem & Directional Asymmetry**:
  - *Theorem*: Any feature that is constant across all candidate-internship pairs within a given query group has **zero within-query variance** ($\text{Var}_{i \in q}(x_{ij}) = 0$) and therefore provides **zero ranking gradient** in LambdaMART pairwise updates.
  - *Candidate Query Implication*: In candidate-centric queries (`qid = candidate_id`), candidate-level attributes (`experience_months`, `gpa_or_percentage`, candidate education tier) are identical for every pair in the query. Tree splits can only discriminate using *internship attributes* (`total_openings`, `is_remote`) and *pairwise interaction features* (`skill_overlap_ratio`, `location_distance_km`, `education_tier_delta`). The model cannot learn to penalize or reward candidate-level performance when ranking opportunities.
  - *Internship Query Implication*: Conversely, in internship-centric queries (`qid = internship_id`), internship attributes are constant within the query. Tree splits can only discriminate using candidate and interaction features, remaining blind to internship capacity or modality.
  - *Failure of Dual-Direction Ranking*: A model trained with `qid = candidate_id` has never learned pairwise gradients across different candidates competing for the same opening. It is **mathematically unsuited** to serve as an employer priority ranker.
- **Why Calibration Does NOT Solve the Directional Limitation**:
  - Post-hoc score calibration (Platt scaling or isotonic regression) applies a strictly monotonic scalar transformation $g: \mathbb{R} \to [0, 100]$ to the booster's raw margin $\hat{y}$.
  - Because $g(\cdot)$ is monotonic, it preserves the exact ranking order produced by the booster ($g(\hat{y}_a) > g(\hat{y}_b) \iff \hat{y}_a > \hat{y}_b$).
  - Monotonic calibration **cannot inject sensitivity to features that the tree ensemble ignored during training due to within-query invariance**. It scales the output range to $[0, 100]$, but does not fix the directional blind spot.
- **Architectural Primacy of Pointwise Regression for M3.2**:
  - The M3.2 Deferred Acceptance engine requires a single, consistent scalar compatibility score $S(c, j) \in [0, 100]$ to compute employer priority:
    $$P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$$
  - Pointwise regression models (`XGB-REG`, `LGBM-REG`, `CAT-REG`) optimize an absolute fit target $y_{cj}$ across all pairs without conditioning on a query entity. Consequently, regression models simultaneously evaluate candidate credentials and internship demands, naturally supporting **both candidate-centric and internship-centric rankings** from a single model artifact.
  - **Conclusion**: Pointwise regression remains the **primary candidate family** for production integration. Candidate-centric LambdaMART (`EXP-04a`) and internship-centric LambdaMART (`EXP-04b`) are retained strictly as specialized ranking benchmarks to establish theoretical ranking upper bounds.

- **Relevance Label Discretization**:
  - Raw composite scores ($y \in [0.0, 100.0]$) can be used as continuous graded relevance in LightGBM, or binned into a 5-tier discrete integer scale for standard NDCG formulation:
    $$\text{Rel}(y) = \begin{cases} 0 & \text{if } y < 35.0 \text{ (Severe Incompatibility)} \\ 1 & \text{if } 35.0 \le y < 50.0 \text{ (Sub-Threshold / Marginal)} \\ 2 & \text{if } 50.0 \le y < 65.0 \text{ (Acceptable / Eligible)} \\ 3 & \text{if } 65.0 \le y < 80.0 \text{ (Strong Match)} \\ 4 & \text{if } y \ge 80.0 \text{ (Exceptional Fit)} \end{cases}$$
- **Data Preprocessing & Grouping Constraints**:
  - *Group Sorting*: Input matrices must be strictly sorted by query ID, with a `group` array specifying slice lengths ($[n_{q_1}, n_{q_2}, \dots]$).
  - *Singleton Group Pruning*: Entities with exactly 1 pair ($n_q = 1$) provide zero pairwise combinations ($\binom{1}{2} = 0$), generating zero ranking gradient. They must be pruned from LambdaMART training data (though retained for regression models).
  - *Tied Relevance Handling*: Pairs with identical relevance values within a group ($y_i = y_j$) produce zero ranking gradient. LambdaMART gradients update strictly on strict inequalities ($y_i > y_j$).

#### Baseline Comparators:
1. **Ridge Linear Regression (`RIDGE-BASE`)**: L2-regularized linear model with $\alpha = 1.0$. Serves as the minimal linear benchmark to prove tree models add non-linear value over the linear formula.
2. **Dummy Median Regressor (`DUMMY-BASE`)**: Constant prediction of training cohort median ($y = 60.25$). Baseline anchor for regression and ranking metrics.

---

## 5. Architectural Comparison Matrix

| Dimension | Tuned XGBoost (`XGB-REG`) | LightGBM (`LGBM-REG`) | CatBoost (`CAT-REG`) | LambdaMART (`LGBM-RANK`) | Ridge Regression (`RIDGE-BASE`) |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Primary Objective** | Point Regression (MSE / Huber) | Point Regression (MSE / Huber) | Point Regression (MSE / Huber) | Pairwise NDCG Ranking | Point Regression (L2 MSE) |
| **Tree Splitting Strategy** | Depth-wise | Leaf-wise (Best-First) | Symmetric (Oblivious) | Leaf-wise | Linear Hyperplane |
| **Handling of Collinear Features** | Moderate (splits on greedy gain) | Moderate | **Superior** (symmetric regularization) | Moderate | Poor (unstable weights) |
| **Resistance to Provenance Shift** | Moderate | Moderate | **High** | High (ranking invariant to bias) | Low |
| **Output Calibration** | Direct continuous $[0, 100]$ | Direct continuous $[0, 100]$ | Direct continuous $[0, 100]$ | Requires post-calibration to $[0, 100]$ | Direct continuous $[0, 100]$ |
| **TreeSHAP Support** | Native, exact, fast | Native, exact, fast | Native, exact | TreeSHAP on ranking trees | Linear coefficients ($w_i$) |
| **Single-Pair Latency** | $\approx 8\mu s$ | $\approx \mathbf{5\mu s}$ | $\approx 10\mu s$ | $\approx 6\mu s$ | $\approx \mathbf{1\mu s}$ |
| **Batch Latency (1024 pairs)** | $\approx 1.2\text{ms}$ | $\approx \mathbf{0.8\text{ms}}$ | $\approx 1.5\text{ms}$ | $\approx 1.0\text{ms}$ | $\approx 0.2\text{ms}$ |
| **Deployment Dependencies** | `xgboost` / C++ runtime | `lightgbm` / C++ runtime | `catboost` runtime | `lightgbm` runtime | `scikit-learn` / `numpy` |
| **Implementation Complexity** | Low (existing pipeline) | Low | Low-Medium | Medium (grouping + calibration) | Very Low |

---

## 6. Training Objectives & Loss Formulations

### 6.1 Pointwise Regression Loss Functions

For regression candidates (`XGB-REG`, `LGBM-REG`, `CAT-REG`), two loss functions will be benchmarked:

#### 1. Mean Squared Error (L2 Loss)
$$L_{\text{MSE}}(y, \hat{y}) = \frac{1}{2} (y - \hat{y})^2$$
- **Behavior**: Standard objective. Heavily penalizes large errors.
- **Risk**: In the presence of noisy, uncalibrated LLM heuristic targets, L2 loss forces trees to fit extreme LLM outliers, distorting splits on the clean synthetic cohort.

#### 2. Huber Loss (Smooth L1 Loss)
$$L_{\delta}(y, \hat{y}) = \begin{cases} \frac{1}{2} (y - \hat{y})^2 & \text{for } |y - \hat{y}| \le \delta \\ \delta \cdot \left( |y - \hat{y}| - \frac{1}{2}\delta \right) & \text{otherwise} \end{cases}$$
- **Parameter**: $\delta = 3.0$ (transition threshold in compatibility score units).
- **Behavior**: Quadratic for small errors, linear for errors exceeding $\delta$.
- **Advantage**: Provides robust learning on synthetic records while preventing LLM anomalies from destabilizing tree split points.

### 6.2 Pairwise Ranking Objective (LambdaMART)

For `LGBM-RANK`, the objective directly optimizes listwise NDCG:
$$L_{\text{Lambda}}(y, \hat{y}) = \sum_{(i, j) \in \mathcal{P}} |\Delta \text{NDCG}_{ij}| \cdot \log_2 \left( 1 + e^{-\sigma (\hat{y}_i - \hat{y}_j)} \right)$$
where $\mathcal{P} = \{ (i, j) : y_i > y_j \}$ represents all pairwise pairs within candidate $c$'s group, and $|\Delta \text{NDCG}_{ij}|$ is the change in NDCG resulting from swapping items $i$ and $j$.

---

## 7. Inference Parity & Artifact Architecture

To guarantee exact parity between training experimentation and production inference:

```mermaid
flowchart LR
    subgraph Pipeline["Self-Contained Deployment Pipeline"]
        Raw["Raw Candidate (Dict) +<br>Raw Internship (Dict)"] --> Prep["PMISPreprocessor.transform()"]
        Prep --> Feats["12-Feature Matrix X (Float32)"]
        Feats --> Model["Frozen Model Booster (JSON/Txt)"]
        Model --> Clip["Output Scaler & Bounds Clamper<br>S = min(100.0, max(0.0, raw_pred))"]
        Clip --> Out["Scalar Compatibility Score S(c, j)"]
    end
```

### Artifact Packaging Standards:
1. **Preprocessor State**: Saved via `joblib` containing fitted medians, column order, and barred column verification (`preprocessing_pipeline.joblib`).
2. **Model State**: Saved in universal JSON format (`xgboost_model.json` or `model.json`), independent of Python serialization quirks.
3. **Parity Unit Test**: Mandatory automated parity test verifying:
   $$|S_{\text{batch}}(c, j) - S_{\text{single}}(c, j)| < 10^{-6}$$
   across 100 randomly sampled production pairs.

---

## 8. Open Decisions & Unresolved Questions

In accordance with strict M5.1 instructions, any design aspects with insufficient empirical justification are documented here:
1. **Calibration of LambdaMART Scores**: While LambdaMART optimizes relative ranking order, the M3.2 allocation engine priority formula ($P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$) expects absolute scores in $[0, 100]$ to balance against statutory reservation thresholds. If LambdaMART is selected, an isotonic or platt calibration step must be formalized in M5.2.
2. **Post-Hoc Coordinate Calculation for LLM Records**: Computing geodesic distance for LLM records from raw district coordinates was rejected for M5.1/M5.2 because canonical datasets must remain untouched. Whether an auxiliary feature pipeline can compute dynamic distance without altering stored Parquet files remains an open architectural consideration for future minor releases.

---

> [!IMPORTANT]
> **Design Milestone Formalized**:
> This document formalizes the candidate model selection, loss functions, and architectural framing. Proceeding to training execution requires completing the supporting experiment plan, feature governance, evaluation protocol, and selection criteria documents.
