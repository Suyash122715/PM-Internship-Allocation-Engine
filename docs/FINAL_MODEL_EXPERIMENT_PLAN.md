# PMIS — Final Compatibility Model Experiment Plan
## Rigorous Controlled Experimentation Matrix for Milestone M5.2

> **Document ID**: `docs/FINAL_MODEL_EXPERIMENT_PLAN.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1 (Model Design — Part 2)  
> **Date**: November 2026  
> **Status**: APPROVED EXPERIMENTAL PLAN — AWAITING M5.2 EXECUTION  

---

## 1. Overview & Experimental Design Principles

Milestone M5.2 will execute controlled empirical training based on the architectural design established in `docs/FINAL_MODEL_DESIGN.md`.

### Core Experimental Principles:
1. **Preservation of Canonical Assets**: The canonical Parquet datasets (`data/processed/canonical/`) and frozen canonical split files (`data/processed/canonical/splits/`) will **never be modified, overwritten, or resplit**.
2. **Untouched Test Set**: The canonical test partition (`test_pairs.parquet`, 5,332 pairs) remains quarantined and **will not be accessed** during training, hyperparameter exploration, or model selection.
3. **Reproducibility & Seed Discipline**: All data samplers, cross-validation folds, tree construction algorithms, and tie-breaking hashes will utilize a fixed random seed ($\text{seed} = 42$).
4. **Isolated Experiment Storage**: All new experimental artifacts, metrics, and models will be written to dedicated subdirectories under:
   `experiments/final_models/`
   The existing baseline model (`models/baseline/`) and previous optimization trials (`experiments/optimization/`) will remain untouched.

---

## 2. Master Experimentation Matrix

The experimental roadmap for M5.2 comprises four structured investigation tracks:

```
M5.2 Master Experimentation Roadmap
├── Track 1: Model Architecture Exploration (XGBoost vs LightGBM vs CatBoost vs LambdaMART)
├── Track 2: Loss Function Exploration (L2 MSE vs Robust Huber Loss)
├── Track 3: Controlled Provenance Weighting (Synthetic-Only, LLM-Only, Weighted Combos)
└── Track 4: Split & Generalisation Suite (Candidate-Disjoint, Internship-Disjoint, Block-Disjoint)
```

### Experiment Count Accounting:
- **Canonical Experiment IDs**: Exactly **11 canonical experiment IDs** (`EXP-01` through `EXP-11`).
- **Operational Execution Entries**: Because `EXP-04` is formally partitioned into two directional ranking runs (`EXP-04a` for candidate-centric queries and `EXP-04b` for internship-centric queries) to respect the within-query feature invariance theorem, the execution matrix comprises **12 distinct experimental trials**.
- **Pointwise Primary Mandate**: Pointwise regression models (`EXP-01`, `EXP-02`, `EXP-03`, `EXP-05`, `EXP-08`, `EXP-09`) remain the primary candidates for the single-score allocation contract in M3.2 Deferred Acceptance. LambdaMART models are strictly ranking benchmarks.

| Exp ID | Model Family | Dataset & Provenance Weighting | Loss Function | Feature Configuration | Query Grouping | Validation Split | Primary Metrics | Production Scalar-Score Compatibility | Purpose & Comparison Baseline |
|:---|:---|:---|:---|:---|:---|:---|:---|:---|:---|
| **EXP-01** | `XGBoost Regressor` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, $N_{\text{eff}}=24,545$ | Squared Error ($L_2$ MSE) | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Val RMSE, Synth RMSE, LLM RMSE, Pure Latency | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | **Tuned Benchmark Reference**: Reproduction of `OPT-01-BEST-TUNED` architecture (distinguished from untuned M5.0 default baseline). |
| **EXP-02** | `LightGBM Regressor` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, $N_{\text{eff}}=24,545$ | Squared Error ($L_2$ MSE) | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Val RMSE, Synth RMSE, LLM RMSE, Pure Latency | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Evaluates whether leaf-wise trees improve ranking NDCG@5 vs depth-wise XGBoost (`EXP-01`). |
| **EXP-03** | `CatBoost Regressor` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, $N_{\text{eff}}=24,545$ | Squared Error ($L_2$ MSE) | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Val RMSE, Synth RMSE, LLM RMSE, Pure Latency | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Evaluates whether oblivious trees reduce overfitting on correlated features vs `EXP-01`. |
| **EXP-04a** | `LambdaMART (LGBM/XGB)` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, singletons pruned | Pairwise LambdaRank (NDCG loss) | Full 12 Approved Features (Candidate features static) | **Candidate-Centric** (`qid=candidate_id`) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Precision@5, Spearman $\rho$ (RMSE/MAE: `N/A`) | **Incompatible (M3.2 Single-Score)**: Relative margin output; blind to candidate credentials across openings | Candidate recommendation benchmark; compares pairwise ranking vs regression (`EXP-01`). |
| **EXP-04b** | `LambdaMART (LGBM/XGB)` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, singletons pruned | Pairwise LambdaRank (NDCG loss) | Full 12 Approved Features (Internship features static) | **Internship-Centric** (`qid=internship_id`) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Internship NDCG@5, Precision@5, Spearman $\rho$ (RMSE/MAE: `N/A`) | **Incompatible (M3.2 Single-Score)**: Relative margin output; blind to opening credentials across candidates | Employer screening benchmark; compares employer ranking vs regression (`EXP-01`). |
| **EXP-05** | `Best Regressor (T1)` | Canonical Train ($N=24,545$), $w=(1.0, 1.0)$, $N_{\text{eff}}=24,545$ | **Robust Huber Loss** ($\delta=3.0$) | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Val RMSE, Synth RMSE, LLM RMSE, Residual Std | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Evaluates whether robust linear penalization mitigates noisy LLM label distortion vs `EXP-01`. |
| **EXP-06** | `Best Model (T1-T2)` | **Synthetic-Only** ($N_s=17,711, N_l=0$, $w=(1.0, 0.0)$, $N_{\text{eff}}=17,711$) | Selected Best Loss | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Pooled, Synth 3,538, LLM 1,450) | Synth Val RMSE, Candidate NDCG@5, LLM Val RMSE | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Diagnostic upper-bound benchmark measuring precision on mathematically pure synthetic cohort. |
| **EXP-07** | `Best Model (T1-T2)` | **LLM-Only Diagnostic** ($N_s=0, N_l=6,834$, $w=(0.0, 1.0)$, $N_{\text{eff}}=6,834$) | Selected Best Loss | Full 12 Approved Features (7 features constant) | N/A (Pointwise) | Canonical Val (Pooled, Synth, LLM) | LLM Val RMSE, Synth Val RMSE, Candidate NDCG@5 | **Ineligible for Production**: Rank-deficient (7 constant features); diagnostic probe only | Diagnostic probe measuring ceiling of explanatory signal from 5 non-constant LLM features. |
| **EXP-08** | `Best Model (T1-T2)` | **Moderate Down-Weight** ($w=(1.0, 0.50)$, Mass $=21,128$, Kish $N_{\text{eff}}=\mathbf{22,987}$) | Selected Best Loss | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Internship NDCG@5, Synth RMSE, LLM RMSE, $J_{\text{reg}}$ | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Evaluates whether moderate LLM attenuation preserves text coverage while curbing synthetic distortion. |
| **EXP-09** | `Best Model (T1-T2)` | **Aggressive Down-Weight** ($w=(1.0, 0.25)$, Mass $=19,420$, Kish $N_{\text{eff}}=\mathbf{20,791}$) | Selected Best Loss | Full 12 Approved Features | N/A (Pointwise) | Canonical Val (Candidate-Disjoint, 4,988 pairs) | Candidate NDCG@5, Internship NDCG@5, Synth RMSE, LLM RMSE, $J_{\text{reg}}$ | **Fully Compatible**: Outputs calibrated score $\hat{y} \in [0, 100]$ | Evaluates aggressive LLM suppression approaching pure synthetic precision vs `EXP-08` and `EXP-01`. |
| **EXP-10** | `Top-2 Candidates` | Re-partitioned Train ($w_{\text{best}}$), zero label modification | Selected Best Loss | Full 12 Approved Features | N/A (Pointwise) | **Internship-Disjoint** ($\text{Int}_{\text{Train}} \cap \text{Int}_{\text{Val}} = \emptyset$) | Internship NDCG@5, Candidate NDCG@5, Generalisation Drop $\Delta_{\text{NDCG}}$ | Evaluates production compatibility on unseen employers | Evaluates generalisation to completely novel internships never seen during training. |
| **EXP-11** | `Top-2 Candidates` | Bipartite Block-Disjoint Train ($w_{\text{best}}$), zero label mod | Selected Best Loss | Full 12 Approved Features | N/A (Pointwise) | **Block-Disjoint** ($\text{Cand} \cap \text{Cand} = \emptyset, \text{Int} \cap \text{Int} = \emptyset$) | Generalisation Drop on unseen candidates AND unseen employers | Evaluates worst-case allocation stability bounds | Cold-start generalisation benchmark establishing lower bound of allocation fidelity. |

---

## 3. Detailed Specifications by Investigation Track

### 3.1 Track 1: Model Architecture Exploration

#### Goal
Determine which tree ensemble architecture provides the superior Pareto trade-off between regression accuracy, candidate ranking fidelity, explainability, and inference throughput.

#### Execution Parameters:
- **Common Features**: Full 12 approved features from `src/preprocessing/preprocessor.py`.
- **Preconditioning**: Preprocessor fitted strictly on `train_pairs.parquet` (24,545 records).
- **Validation**: Evaluated strictly on `val_pairs.parquet` (4,988 records).
- **Evaluation Outputs**:
  - Regression: Overall Val RMSE, MAE, $R^2$.
  - Provenance: Synthetic Val RMSE, LLM Val RMSE.
  - Candidate Ranking: NDCG@5, NDCG@10, Precision@5, Recall@5, Spearman $\rho$.
  - Internship Ranking: NDCG@5, NDCG@10, Precision@5, Recall@5, Spearman $\rho$.
  - Latency: Microseconds per pair, milliseconds per candidate cohort (50 pairs).

#### LambdaMART Technical Specification (`EXP-04a` & `EXP-04b`):
To eliminate implementation ambiguity and guarantee strict reproducibility:
1. **Authoritative Library & Class**:
   Both `EXP-04a` and `EXP-04b` will be implemented strictly using **LightGBM's `lightgbm.LGBMRanker`** (`lightgbm >= 4.5.0`).
   - *Rationale*: `LGBMRanker` provides native LambdaRank support, direct integer relevance processing, fast histogram binning, and native query group array passing without sparse matrix overhead.
   - *Single Implementation Mandate*: Only this single authoritative implementation will be evaluated for each directional query orientation. This strictly fixes the operational trial count at **12 distinct trials** across the **11 canonical experiment IDs** (`EXP-01` to `EXP-11`). (XGBoost `rank:ndcg` is not part of canonical trials).
2. **Ranking Objective**:
   - `objective="lambdarank"` with pairwise loss scaling by $\Delta\text{NDCG}$.
   - Evaluation metric: `metric="ndcg"`, `eval_at=[5]`.
3. **Query-Group Construction**:
   - **`EXP-04a` (Candidate-Centric)**:
     - Dataset sorted by `candidate_id`.
     - Query vector $g_{\text{cand}} = \text{df.groupby('candidate_id', sort=False).size().values}$.
     - Groups represent all internship opportunities evaluated by each candidate.
   - **`EXP-04b` (Internship-Centric)**:
     - Dataset sorted by `internship_id`.
     - Query vector $g_{\text{int}} = \text{df.groupby('internship_id', sort=False).size().values}$.
     - Groups represent all applicant candidates evaluated by each internship opening.
4. **Relevance Transformation**:
   The continuous target $y \in [0.0, 100.0]$ is converted into non-negative integer relevance grades:
   $$r_i = \text{clip}\left(\left\lfloor \frac{y_i}{10} \right\rfloor, 0, 10\right) \in \{0, 1, 2, \dots, 10\}$$
   This maps the continuous 0–100 scale into an 11-level discrete ordinal relevance scale ($0 \le r \le 10$).
5. **Singleton-Group Handling**:
   - Queries with $|q| < 2$ (only 1 pair) cannot form pairwise comparisons ($\Delta\text{NDCG} = 0$, zero gradient).
   - *Training*: All singleton query groups ($|q| < 2$) are explicitly pruned from training data prior to model fitting.
   - *Validation*: Evaluated candidates/internships are filtered to those with $n \ge 2$ pairs.
6. **Tie Handling**:
   - Within-query ties in relevance ($r_i = r_j$) produce zero pairwise gradient ($\lambda_{ij} = 0$). Trees do not split arbitrarily on tied relevance pairs.
   - Pairs with identical relevance contribute zero preference gradient, while other unequal-relevance pairs within the same query group remain fully eligible for gradient calculation.
   - In ranking metrics, remaining score ties are broken deterministically using `CRC32(candidate_id || internship_id)`.
7. **Early-Stopping Metric**:
   Monitored on the validation partition with `eval_metric="ndcg"`, `eval_at=[5]`, `early_stopping_rounds=30`.

#### M5.2 LambdaMART Implementation-Verification Checklist:
Prior to and during M5.2 model training, the following implementation assertions must be strictly verified in code:
- [ ] **Assertion 1 (Query Sorting)**: Rows are explicitly sorted by query ID (`candidate_id` for `EXP-04a`, `internship_id` for `EXP-04b`), ensuring contiguous query groupings.
- [ ] **Assertion 2 (Contiguous Group-Size Vector)**: Group size vectors $g_{\text{train}}$ and $g_{\text{val}}$ correspond exactly to contiguous row counts of query groups.
- [ ] **Assertion 3 (Identical Relevance Transformation)**: Identical mapping $r = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right)$ is applied to both train and validation labels.
- [ ] **Assertion 4 (Consistent Singleton Pruning)**: All singleton query groups ($|q| < 2$) are explicitly pruned from training data (zero gradient pairs); queries with $|q| < 2$ are filtered during validation NDCG calculation.
- [ ] **Assertion 5 (Valid Validation Query Groups)**: Validation NDCG@5 is computed strictly over query groups with $\ge 2$ pairs.
- [ ] **Assertion 6 (Orientation-Specific Early Stopping)**: `EXP-04a` monitors validation Candidate NDCG@5; `EXP-04b` monitors validation Internship NDCG@5.
- [ ] **Assertion 7 (Tied Relevance Gradient Isolation)**: Pairs with identical relevance grades ($r_i = r_j$) contribute zero preference gradient ($\lambda_{ij} = 0$), while other unequal-relevance pairs within the same query group remain eligible for pairwise loss calculation.

*(Note: This is a binding implementation checklist for future execution in Milestone M5.2. No LambdaMART models are trained in M5.1.5).*

---

### 3.2 Track 2: Loss Function Exploration & `EXP-05` Selection Procedure

#### Goal
Evaluate whether robust regression objectives prevent noisy, uncalibrated LLM heuristic labels from distorting decision boundaries on the clean synthetic cohort.

#### Formulations:
1. **Standard L2 Loss**:
   $$L_2 = \frac{1}{2}(y - \hat{y})^2$$
2. **Huber Loss ($\delta = 3.0$)**:
   $$L_{\delta}(y, \hat{y}) = \begin{cases} \frac{1}{2}(y - \hat{y})^2 & \text{if } |y - \hat{y}| \le 3.0 \\ 3.0 \cdot (|y - \hat{y}| - 1.5) & \text{otherwise} \end{cases}$$

#### Exact `EXP-05` Selection Procedure:
To ensure complete independence from test data and maintain split isolation:
1. **Candidate Pool**: The three architecture exploration regressors:
   - `EXP-01` (XGBoost Regressor, $L_2$ Loss)
   - `EXP-02` (LightGBM Regressor, $L_2$ Loss)
   - `EXP-03` (CatBoost Regressor, $L_2$ Loss)
2. **Evaluation Basis (Validation Only)**:
   Selection is conducted **strictly on canonical `val_pairs.parquet`** ($N=4,988$ pairs). The frozen test set `test_pairs.parquet` is strictly quarantined and NEVER accessed.
3. **Selection Hierarchy**:
   $$\mathcal{M}^* = \arg\max_{\mathcal{M} \in \{\text{EXP-01, EXP-02, EXP-03}\}} \text{Candidate NDCG@5}_{\text{val}}(\mathcal{M})$$
   - *Primary Rule*: Highest Candidate NDCG@5 on `val_pairs.parquet`.
   - *Tie-Breaker 1* (if $|\Delta \text{NDCG@5}| \le 0.0010$): Highest Internship NDCG@5 on `val_pairs.parquet`.
   - *Tie-Breaker 2*: Lowest Overall Val RMSE.
   - *Tie-Breaker 3*: Lowest Pure Inference Latency ($T_{\text{infer}}$).
4. **Execution of `EXP-05`**:
   The winning family $\mathcal{M}^*$ is trained with the **Robust Huber Loss** ($\delta = 3.0$) using the identical 12 features and training data ($w=1.0, 1.0$) as **`EXP-05`**.
5. **Direct Hypothesis Comparison**:
   `EXP-05` is compared directly against the corresponding squared-error model of the same family:
   - If XGBoost wins: compare `EXP-05` vs `EXP-01`.
   - If LightGBM wins: compare `EXP-05` vs `EXP-02`.
   - If CatBoost wins: compare `EXP-05` vs `EXP-03`.
   - *Evaluation Dimensions*: Synthetic Val RMSE, LLM Val RMSE, Candidate NDCG@5, and residual dispersion.

---

### 3.3 Track 3: Controlled Provenance Weighting

#### Goal
Systematically resolve the fundamental dataset dilemma: 71.71% of records are deterministic synthetic formula pairs, while 28.29% are LLM heuristic pairs with 7 degenerate constant features.

#### Weighting Terminology, Weight Mass & Kish Effective Sample Size:
In survey statistics and weighted machine learning, **total weight mass** ($\sum w_i$) is frequently conflated with **effective sample size**. We strictly distinguish both:

1. **Total Weight Mass ($\sum_{i=1}^N w_i$)**:
   $$\text{Mass} = N_{\text{synth}} \cdot w_{\text{synth}} + N_{\text{llm}} \cdot w_{\text{llm}} = 17,711 \cdot w_{\text{synth}} + 6,834 \cdot w_{\text{llm}}$$
   Measures the total scalar weight sum passed to the loss function.
2. **Kish's Effective Sample Size ($N_{\text{eff}}$)**:
   $$N_{\text{eff}} = \frac{\left( \sum_{i=1}^N w_i \right)^2}{\sum_{i=1}^N w_i^2} = \frac{\left( N_{\text{synth}} \cdot w_{\text{synth}} + N_{\text{llm}} \cdot w_{\text{llm}} \right)^2}{N_{\text{synth}} \cdot w_{\text{synth}}^2 + N_{\text{llm}} \cdot w_{\text{llm}}^2}$$
   Measures the information-equivalent sample size of an unweighted sample with identical estimator variance.
   - *Scale Invariance*: Kish's $N_{\text{eff}}$ is mathematically scale-invariant: multiplying all weights by a constant leaves $N_{\text{eff}}$ unchanged.
3. **Normalized Weights ($\tilde{w}_i$)**:
   $$\tilde{w}_i = w_i \cdot \frac{N_{\text{raw}}}{\sum_{k=1}^N w_k}$$
   Scales weights such that total weight mass exactly equals raw sample size ($\sum_{i=1}^N \tilde{w}_i = 24,545$).

#### Controlled Provenance Weighting Table:

| Config ID | Description | Synthetic Rows ($N_s$) | LLM Rows ($N_l$) | Raw Weights ($w_s, w_l$) | Total Weight Mass ($\sum w_i$) | Kish Effective Size ($N_{\text{eff}}$) | Effective Sample Share ($N_{\text{eff}} / N_{\text{raw}}$) | Normalized Weights ($\tilde{w}_s, \tilde{w}_l$) |
|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **EXP-06** | **Synthetic-Only** | 17,711 | 6,834 | $(1.00, 0.00)$ | $17,711.00$ | **17,711.00** | 72.16% | $(1.3859, 0.0000)$ |
| **EXP-07** | **LLM-Only Diagnostic**| 17,711 | 6,834 | $(0.00, 1.00)$ | $6,834.00$ | **6,834.00** | 27.84% | $(0.0000, 3.5916)$ |
| **EXP-01** | **Equal Weights** | 17,711 | 6,834 | $(1.00, 1.00)$ | $24,545.00$ | **24,545.00** | 100.00% | $(1.0000, 1.0000)$ |
| **EXP-08** | **Down-Weight 0.50** | 17,711 | 6,834 | $(1.00, 0.50)$ | $21,128.00$ | **22,986.81** | **93.65%** | $(1.1617, 0.5809)$ |
| **EXP-09** | **Down-Weight 0.25** | 17,711 | 6,834 | $(1.00, 0.25)$ | $19,419.50$ | **20,791.40** | **84.71%** | $(1.2639, 0.3160)$ |

#### Regularization Implications Across Model Families:
- **XGBoost**:
  Instance hessians are scaled by weights ($h_i = w_i \cdot h_i^0$). The tree-split gain formula is:
  $$\text{Gain} = \frac{1}{2} \left[ \frac{G_L^2}{H_L + \lambda} + \frac{G_R^2}{H_R + \lambda} - \frac{(G_L + G_R)^2}{H_L + H_R + \lambda} \right] - \gamma$$
  where $H = \sum_{i \in \text{leaf}} w_i h_i$.
  - *Unnormalized Weights Impact*: If unnormalized weights are used ($w = (1.0, 0.5)$), total hessian mass drops from $24,545$ to $21,128$. Because $\lambda$ (`reg_lambda`) is an unscaled constant added to $H$, decreasing total weight mass **artificially amplifies the relative strength of L2 regularization ($\lambda$)**. Furthermore, `min_child_weight` (which enforces minimum $H$ in a leaf) requires disproportionately more LLM instances to satisfy the threshold.
  - *Normalized Weights Impact*: Normalizing weights preserves $\sum \tilde{w}_i = 24,545$, maintaining the intended scale of $\lambda$ and `min_child_weight`.
- **LightGBM & CatBoost**:
  - In LightGBM, `min_child_samples` counts raw instance counts in default mode, but `min_sum_hessian_in_leaf` responds to instance weights.
  - In CatBoost, sample weights scale leaf variance estimates.
- **Critical Policy**:
  *Preserving total weight mass via normalization does NOT guarantee identical regularization behavior across model families*. Tree-building heuristics (leaf split thresholds, bin boundary approximations, and additive penalties) interact with sample weight distributions in model-specific ways. Therefore, both raw and normalized weight variants will be tracked in M5.2.

- **Diagnostic Nature of LLM-Only Training (`EXP-07`)**:
  Because 7 out of 12 features in LLM records are mathematically constant, the LLM-only training matrix has severe rank deficiency. Fitting LLM alone will produce an unstable model that cannot learn spatial or educational gradients. `EXP-07` is executed solely as a diagnostic probe to measure the ceiling of signal obtainable from the 5 non-constant LLM features.

#### Segmented Reporting Mandate:
Every provenance experiment must report metrics on **three distinct evaluation populations**:
1. **Pooled Validation Set** (4,988 pairs, unweighted raw metrics).
2. **Synthetic Validation Subset** (3,538 pairs, unweighted raw metrics).
3. **LLM Heuristic Validation Subset** (1,450 pairs, unweighted raw metrics).

---

### 3.4 Track 4: Split & Generalisation Suite

#### Goal
The canonical split is **candidate-disjoint**, meaning the validation set evaluates unseen candidates applying to **previously seen internships** (1,677 internships appear across both train and validation). Track 4 constructs supplementary experimental splits to measure generalisation across distinct market boundary conditions:

```
Split Generalisation Taxonomies:
├── Split A: Candidate-Disjoint (Canonical)   --> Evaluates unseen candidates on seen internships
├── Split B: Internship-Disjoint (Experimental) --> Evaluates seen candidates on unseen internships
└── Split C: Bipartite Block-Disjoint (Exper.) --> Evaluates unseen candidates on unseen internships
```

#### Exact Entity Counts & Verified Split Intersections:
Direct physical verification of the canonical Parquet files (`train_pairs.parquet`, `val_pairs.parquet`, `test_pairs.parquet`) established the following authoritative counts:

| Partition File | Pair Count | Proportion | Unique Candidates | Unique Internships | Candidate Overlap with Other Splits |
|:---|:---:|:---:|:---:|:---:|:---:|
| `train_pairs.parquet` | 24,545 | 70.40% | 3,933 | 3,164 | **0** (strictly disjoint) |
| `val_pairs.parquet` | 4,988 | 14.31% | 787 | 2,164 | **0** (strictly disjoint) |
| `test_pairs.parquet` | 5,332 | 15.29% | 838 | 2,158 | **0** (strictly disjoint) |
| **Total Canonical** | **34,865** | **100.0%** | **5,558** | **3,298** | **0 Candidate Overlap** |

#### Resolution of the 1,677 vs 2,087 Internship Overlap Discrepancy:
- **Pairwise Train–Validation Intersection**:
  $$\text{Internships}(\text{Train}) \cap \text{Internships}(\text{Val}) = \mathbf{2,087} \text{ internships}$$
- **Pairwise Train–Test Intersection**:
  $$\text{Internships}(\text{Train}) \cap \text{Internships}(\text{Test}) = \mathbf{2,088} \text{ internships}$$
- **Pairwise Validation–Test Intersection**:
  $$\text{Internships}(\text{Val}) \cap \text{Internships}(\text{Test}) = \mathbf{1,690} \text{ internships}$$
- **Three-Way Intersection Across All Partitions**:
  $$\text{Internships}(\text{Train}) \cap \text{Internships}(\text{Val}) \cap \text{Internships}(\text{Test}) = \mathbf{1,677} \text{ internships}$$
- **Resolution**:
  The M5.0 pretraining audit correctly reported **1,677 internships** as the 3-way intersection present across all three partitions, whereas **2,087** is the pairwise intersection between the Training and Validation sets. Both figures are mathematically accurate and refer to different intersection scopes of the same canonical partitions.

#### Machine-Checkable Disjointness Assertions:
The evaluation pipeline permanently enforces the following automated assertions:
```python
train_cands = set(train_df["candidate_id"])
val_cands = set(val_df["candidate_id"])
test_cands = set(test_df["candidate_id"])

# Candidate-disjoint assertions
assert len(train_cands & val_cands) == 0, "Candidate leakage: Train & Val overlap!"
assert len(train_cands & test_cands) == 0, "Candidate leakage: Train & Test overlap!"
assert len(val_cands & test_cands) == 0, "Candidate leakage: Val & Test overlap!"

# Internship 3-way intersection assertion
train_ints = set(train_df["internship_id"])
val_ints = set(val_df["internship_id"])
test_ints = set(test_df["internship_id"])
assert len(train_ints & val_ints & test_ints) == 1677, "Internship 3-way intersection mismatch!"
assert len(train_ints & val_ints) == 2087, "Internship Train-Val 2-way intersection mismatch!"
```

*Safety Mandate*: Canonical split files in `data/processed/canonical/splits/` will **never be touched**. Supplementary splits are written exclusively to `experiments/splits/` and used strictly for diagnostic evaluation. Zero test set information is used for model selection.

#### Reproducible Partition Construction Specification for `EXP-10` and `EXP-11`:
To guarantee exact reproducibility and prevent data leakage:
1. **Permitted Pair Universe**:
   The partition universe $\mathcal{U}_{\text{exp}}$ is constructed **strictly from the concatenation of the canonical training and validation pairs**:
   $$\mathcal{U}_{\text{exp}} = \text{Train}_{\text{canonical}} \cup \text{Val}_{\text{canonical}} \quad (N = 24,545 + 4,988 = \mathbf{29,533} \text{ pairs})$$
   - Total distinct candidates in universe: **4,720 candidates**.
   - Total distinct internships in universe: **3,241 internships**.
   - *Test Set Quarantine*: The canonical test partition (`test_pairs.parquet`, 5,332 pairs) is **strictly quarantined and completely excluded** from $\mathcal{U}_{\text{exp}}$.
   - *Relational Integrity*: All pair attributes, candidate profiles, internship listings, features, composite labels, and sampling weights remain unmodified.

2. **`EXP-10`: Internship-Disjoint Split Specification**:
   - **Objective**: Evaluates model performance on **unseen internships** applied to by previously seen candidates.
   - **Procedure**:
     ```python
     # Deterministic random seed
     np.random.seed(42)
     all_ints = np.array(sorted(universe_df["internship_id"].unique())) # 3,241 internships
     np.random.shuffle(all_ints)
     split_idx = int(len(all_ints) * 0.80) # 80% train, 20% val
     exp10_train_ints = set(all_ints[:split_idx]) # 2,592 internships
     exp10_val_ints = set(all_ints[split_idx:])   # 649 internships

     exp10_train = universe_df[universe_df["internship_id"].isin(exp10_train_ints)] # 23,744 pairs
     exp10_val = universe_df[universe_df["internship_id"].isin(exp10_val_ints)]     # 5,789 pairs
     ```
   - **Verification Assertions**:
     ```python
     assert len(set(exp10_train["internship_id"]) & set(exp10_val["internship_id"])) == 0
     assert len(exp10_train) == 23744
     assert len(exp10_val) == 5789
     assert len(set(exp10_train["pair_id"]) & set(exp10_val["pair_id"])) == 0
     ```
   - **Output Path**: `experiments/splits/exp10_internship_disjoint/` (never modifying canonical files).

3. **`EXP-11`: Bipartite Block-Disjoint Split Specification**:
   - **Objective**: Evaluates model performance under extreme cold-start market conditions where **both candidates and internships are completely novel**.
   - **Procedure**:
     ```python
     # 1. Deterministic candidate partition (80/20)
     all_cands = np.array(sorted(universe_df["candidate_id"].unique())) # 4,720 candidates
     np.random.seed(42)
     np.random.shuffle(all_cands)
     cand_split = int(len(all_cands) * 0.80)
     cands_A = set(all_cands[:cand_split]) # 3,776 candidates
     cands_B = set(all_cands[cand_split:]) # 944 candidates

     # 2. Re-use disjoint internship blocks from EXP-10 (80/20)
     ints_A = exp10_train_ints # 2,592 internships
     ints_B = exp10_val_ints   # 649 internships

     # 3. Construct block-diagonal subsets (Block A x Block A vs Block B x Block B)
     exp11_train = universe_df[universe_df["candidate_id"].isin(cands_A) & universe_df["internship_id"].isin(ints_A)] # 19,050 pairs
     exp11_val = universe_df[universe_df["candidate_id"].isin(cands_B) & universe_df["internship_id"].isin(ints_B)]     # 1,151 pairs
     # Note: Off-diagonal cross pairs (cands_A x ints_B and cands_B x ints_A, 9,332 pairs) are explicitly discarded
     ```
   - **Verification Assertions**:
     ```python
     assert len(set(exp11_train["candidate_id"]) & set(exp11_val["candidate_id"])) == 0
     assert len(set(exp11_train["internship_id"]) & set(exp11_val["internship_id"])) == 0
     assert len(set(exp11_train["pair_id"]) & set(exp11_val["pair_id"])) == 0
     assert len(exp11_train) == 19050
     assert len(exp11_val) == 1151
     ```
   - **Output Path**: `experiments/splits/exp11_block_disjoint/` (never modifying canonical files).

4. **Validation Independence & Model Freezing Mandate**:
   - Because the permitted universe $\mathcal{U}_{\text{exp}}$ combines canonical training and validation pairs, and canonical validation was already utilized to select the model family (in `EXP-01` to `EXP-03`), select the loss function (in `EXP-05`), and evaluate provenance weights (in `EXP-08` and `EXP-09`), **the validation results of `EXP-10` and `EXP-11` are not fully independent of earlier model selection decisions**.
   - `EXP-10` and `EXP-11` serve strictly as **supplementary generalization diagnostics**, not as completely independent final performance estimates.
   - **Pre-Freezing Rule**: The selected model family, loss function, and hyperparameter configuration must be **completely frozen** prior to executing `EXP-10` and `EXP-11`.
   - **Prohibition on Retroactive Tuning**: Results from `EXP-10` and `EXP-11` **must not be used** to retroactively modify the model family, adjust weights, or retune hyperparameters.
   - To obtain a strictly independent generalization estimate across novel market structures, nested cross-validation or a separately reserved development split would be required. The canonical test partition (`test_pairs.parquet`) remains strictly quarantined for final unvarnished evaluation in M5.4.

5. **Precise Algorithmic Stability Language**:
   - `EXP-10` and `EXP-11` evaluate **empirical predictive generalisation under market covariate shift and cold-start conditions**.
   - They do **NOT** assess or represent formal Gale–Shapley allocation stability guarantees.
   - In matching theory, Deferred Acceptance stability strictly depends on the satisfaction of choice-function conditions (namely substitutability and the law of aggregate demand).
   - In our empirical benchmarks:
     - The **M3.2 quota-aware allocation mechanism produced zero observed blocking pairs in the evaluated canonical scenarios**.
     - Milestone **M4 verified zero observed blocking pairs across the evaluated PMIS benchmark markets**.
   - **Finite empirical testing does not establish universal substitutability or a general mathematical stability guarantee across all possible hypothetical market configurations**.
   - Any claim of universal stability across arbitrary market structures requires a formal mathematical proof that the choice function satisfies substitutability over that entire domain. Inaccurate compatibility predictions on unseen listings may perturb candidate preference orderings and alter final assignments, but the evaluated empirical stability within benchmark markets is documented strictly as observed results.

---

### 3.5 Track 5: Feature Dependence & Ablation Exploration

To support the Multi-Method Feature-Dependence Audit, Track 5 executes targeted ablation experiments:
- **EXP-12: Distance Ablation (`OPT-02` Style)**: Train the top model with `location_distance_km` removed (11 features). Measures whether the model genuinely requires continuous distance or whether discrete administrative matches (`is_same_district`, `is_same_state`) suffice.
- **EXP-13: Education Floor Ablation**: Train the top model with `is_education_eligible` removed (11 features). Measures whether the model gracefully falls back to `education_tier_delta` without collapsing.
- **EXP-14: Continuous Log-Distance Transformation**: Train with $\ln(1 + \text{distance\_km})$ (13 features). Evaluates whether compressing interstate commutes ($> 500\text{km}$) eliminates the bimodal 0km vs 450km artifact.

---

## 4. Reproducibility & Directory Architecture

To ensure strict experiment isolation and prevent artifact collisions:

```
experiments/final_models/
├── master_experiment_comparison.json     <-- Master tabular comparison of all trials
├── EXP-01-XGB-BASELINE/
│   ├── model.json                        <-- Serialized model booster
│   ├── preprocessor.joblib               <-- Frozen fitted preprocessor
│   ├── config.json                       <-- Hyperparameters, seeds, training time
│   └── metrics.json                      <-- Comprehensive regression & ranking metrics
├── EXP-02-LGBM-REG/
│   └── ...
├── EXP-03-CATBOOST-REG/
│   └── ...
├── EXP-04-LAMBDAMART/
│   └── ...
├── EXP-05-HUBER-LOSS/
│   └── ...
├── EXP-06-SYNTH-ONLY/
│   └── ...
├── EXP-07-LLM-DIAGNOSTIC/
│   └── ...
├── EXP-08-DOWNWEIGHT-050/
│   └── ...
└── EXP-09-DOWNWEIGHT-025/
    └── ...
```

---

## 5. Execution Sequence & Resource Safeguards

### Resource Budget & Hardware Governance:
1. **GPU Acceleration**:
   - XGBoost: `tree_method='hist'`, `device='cuda'`.
   - LightGBM: GPU OpenCL device if compiled, CPU multi-threading fallback (16 vCPUs).
   - CatBoost: `task_type='GPU'`.
2. **System Memory Safeguards**:
   - DataLoader workers: Maintained at `0` for memory safety on the Windows host.
   - Peak RAM target: $< 4.0\text{GB}$.
   - Peak VRAM target: $< 3.0\text{GB}$.
3. **Execution Time Budget**:
   - Total planned trials: 9 canonical experiments + 2 generalization benchmarks.
   - Estimated runtime per GBDT trial: $\approx 15 - 35$ seconds.
   - Total estimated training execution time: $< 10$ minutes.

---

## 6. M5.1.3 Reconciliation Results

Following the formal engineering audit in Milestone M5.1.3, the experimentation matrix and canonical partition references have been fully reconciled:

### 6.1 Experiment Accounting Resolution
- **11 Canonical Experiment IDs**: `EXP-01` through `EXP-11` define the project milestones.
- **12 Operational Trials**: `EXP-04` is formally separated into two directional ranking runs:
  - `EXP-04a`: Candidate-Centric LambdaMART (`qid = candidate_id`), optimizing candidate-side recommendation lists.
  - `EXP-04b`: Internship-Centric LambdaMART (`qid = internship_id`), optimizing employer-side applicant screening lists.
- **Pointwise Primacy**: Pointwise regression models (`EXP-01`, `EXP-02`, `EXP-03`, `EXP-05`, `EXP-08`, `EXP-09`) are reaffirmed as the primary candidates for the single-score allocation contract in M3.2 Deferred Acceptance.

### 6.2 Canonical Split Verification & Discrepancy Resolution
Physical inspection and cryptographic hashing of all split files verified that the authentic canonical partitions are:
- `train_pairs.parquet`: **24,545 pairs** (SHA256: `40b1faa7228525b31fa3ca142221eacd9dc6599ba896a81568d3e4db98f94988`)
- `val_pairs.parquet`: **4,988 pairs** (SHA256: `d830c3b3d649a57f785ca86163fb704b24cccbd3607a99c5757e08211efeb76b`)
- `test_pairs.parquet`: **5,332 pairs** (SHA256: `04db18a93cfc9754acc669b1522ee8be7225124b6cf8a90a4a6c2ec63595fb94`)
- **Total Canonical Pairs**: **34,865 pairs** (100% matched with `candidate_internship_pairs.parquet` and `compatibility_labels.parquet`).
- **Discrepancy Clarification**: The figures 24,545 / 6,867 / 6,868 reported in M5.1.2 review documentation were an unverified documentation artifact from an abstract 64/18/18 model projection. No dataset or file with 6,867 or 6,868 rows exists in the repository.

---

## 7. M5.1.4 Final Experiment Specification Clarifications

Milestone M5.1.4 formalizes five critical technical clarifications prior to M5.2 model training:

### 7.1 Required-Skill Coverage Terminology
The feature `skill_overlap_ratio` is formally clarified as **asymmetric required-skill coverage** (or recall / containment of required skills), defined by:
$$\text{skill\_overlap\_ratio} = \frac{|\text{candidate\_skills} \cap \text{internship\_required\_skills}|}{\max(1, |\text{internship\_required\_skills}|)}$$
It is **not symmetric Jaccard similarity**. Jaccard similarity divides by the union of all candidate and internship skills, which would penalize candidates for possessing additional skills not demanded by the internship. Required-skill coverage measures the fraction of mandatory prerequisites satisfied. The physical column name and canonical datasets remain 100% immutable.

### 7.2 Permitted Universe & Partition Construction for `EXP-10` and `EXP-11`
- **Permitted Pair Universe**: Formed exclusively from canonical `train_pairs.parquet` ($24,545$) and `val_pairs.parquet` ($4,988$), yielding exactly **29,533 pairs** (4,720 candidates, 3,241 internships).
- **Test Set Quarantine**: The canonical test partition (`test_pairs.parquet`, 5,332 pairs) is strictly quarantined and excluded.
- **EXP-10 (Internship-Disjoint)**: 80% train internships (2,592 ints, 23,744 pairs) and 20% val internships (649 ints, 5,789 pairs) with random seed 42. Verified $|\text{Int}_{\text{Train}} \cap \text{Int}_{\text{Val}}| = \mathbf{0}$.
- **EXP-11 (Bipartite Block-Disjoint)**: 80/20 candidate partition ($C_A=3,776, C_B=944$) and 80/20 internship partition ($I_A=2,592, I_B=649$) with seed 42. Block A ($C_A \times I_A$) has 19,050 train pairs; Block B ($C_B \times I_B$) has 1,151 val pairs. Off-diagonal cross pairs (9,332 pairs) are discarded. Verified zero candidate overlap and zero internship overlap.
- **Generalization vs Allocation Stability**: These experiments assess empirical out-of-distribution generalisation, not formal Gale–Shapley stability guarantees. Deferred Acceptance stability depends on choice-function properties (substitutability and law of aggregate demand). While M3.2 and M4 produced zero observed blocking pairs in evaluated PMIS benchmark markets, finite empirical testing does not establish universal mathematical stability across arbitrary hypothetical domains.
- **Validation Independence Limitation**: Because canonical validation data is pooled into the universe $\mathcal{U}_{\text{exp}}$, EXP-10 and EXP-11 validation results are not fully independent of earlier model selection. Evaluated models must be completely frozen beforehand, and results must not be used for retroactive tuning.

### 7.3 Unambiguous LambdaMART Specification (`EXP-04a` & `EXP-04b`)
- **Authoritative Library & Class**: Strictly **LightGBM's `lightgbm.LGBMRanker`** (`objective="lambdarank"`). Only this single implementation is evaluated per orientation, strictly fixing the trial count at **12 operational trials** across the **11 canonical experiment IDs**.
- **Relevance Transformation**: $r = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right) \in \{0, 1, \dots, 10\}$.
- **Singleton Handling**: Queries with $|q| < 2$ are pruned from training data (zero gradient) and filtered in validation.
- **Tie Handling**: Tied relevance ($r_i = r_j$) produces $\lambda_{ij} = 0$. Evaluator tie-breaking uses `CRC32(candidate_id || internship_id)`.
- **Early Stopping**: Monitored on validation NDCG@5 (`eval_metric="ndcg"`, `eval_at=[5]`, `early_stopping_rounds=30`).

### 7.4 Rigorous `EXP-05` Selection Procedure
- The best regressor family $\mathcal{M}^* \in \{\text{EXP-01, EXP-02, EXP-03}\}$ is selected **strictly based on validation Candidate NDCG@5 on canonical `val_pairs.parquet`** (with secondary tie-breakers: Internship NDCG@5, Overall Val RMSE, inference latency).
- The frozen test set `test_pairs.parquet` is **strictly quarantined and NEVER used to choose model family or loss**.
- The winning family $\mathcal{M}^*$ is trained with Robust Huber Loss ($\delta = 3.0$) on canonical train data ($w=1.0, 1.0$) as **`EXP-05`** and compared directly against its squared-error parent.

### 7.5 Methodological Boundaries & Absence of Human Ground Truth
- **Synthetic RMSE**: Measures mathematical reconstruction of the deterministic synthetic generation formula.
- **LLM RMSE**: Measures empirical agreement with LLM heuristic pseudo-labels.
- **Ranking Metrics (NDCG@5, Precision@5)**: Measure alignment with rankings induced by available proxy labels.
- **No Proof of Real-World Suitability**: These metrics **do not independently establish** real-world workplace competence, intern retention, employer satisfaction, social fairness, or statutory policy compliance.
- **Absence of Human-Verified Ground Truth**: 0.0% human-verified ground-truth outcome labels exist in the dataset; all models are trained and benchmarked entirely on synthetic/heuristic pseudo-labels.

---

## 8. M5.1.5 Final Validation Independence, Stability Language & Implementation Assertions

Milestone M5.1.5 establishes the following binding constraints:

### 8.1 Validation Independence & Pre-Freezing Mandate for `EXP-10` & `EXP-11`
- **Universe Origin**: The partition universe $\mathcal{U}_{\text{exp}}$ combines canonical training ($24,545$) and canonical validation ($4,988$) records.
- **Lack of Total Selection Independence**: Because canonical validation was already utilized to select the winning architecture family in `EXP-01` to `EXP-03`, choose the Huber loss in `EXP-05`, and evaluate provenance weights in `EXP-08`/`EXP-09`, validation outcomes in `EXP-10` and `EXP-11` are **not fully independent of earlier model selection decisions**.
- **Role as Supplementary Generalization Diagnostics**: `EXP-10` and `EXP-11` serve strictly as diagnostic sensitivity probes against market covariate shift and cold-start conditions, not as independent final performance estimates.
- **Pre-Freezing Constraint**: The selected model configuration must be completely frozen before evaluating `EXP-10` and `EXP-11`.
- **Prohibition on Retroactive Modification**: Results from `EXP-10` and `EXP-11` **must never be used to retroactively select model families, adjust weights, or tune hyperparameters**.
- **Nested Validation Requirement**: Obtaining an independent final generalization estimate after model selection would require nested cross-validation or a separately reserved development split. The canonical test set `test_pairs.parquet` remains strictly quarantined until Milestone M5.4.

### 8.2 Precise Algorithmic Stability Language
- In matching theory, Deferred Acceptance stability strictly depends on choice-function assumptions (substitutability and the law of aggregate demand).
- The M3.2 quota-aware mechanism produced **zero observed blocking pairs in the evaluated canonical scenarios**.
- Milestone M4 verified **zero observed blocking pairs in the evaluated PMIS benchmark markets**.
- **Finite empirical testing does not establish universal substitutability or a general mathematical stability guarantee**.
- Any universal claim requires a formal proof of the relevant choice-function properties over the intended domain. Inaccurate compatibility predictions on unseen listings may alter relative candidate preferences, but the evaluated empirical stability within benchmark markets is documented strictly as observed results.

### 8.3 M5.2 LambdaMART Implementation-Verification Checklist
Prior to executing `EXP-04a` and `EXP-04b` in Milestone M5.2, the training harness must verify:
1. **Query Sorting**: Rows sorted contiguously by query ID (`candidate_id` or `internship_id`).
2. **Contiguous Group Sizes**: Group vectors $g_{\text{train}}$ and $g_{\text{val}}$ correspond exactly to contiguous query row counts.
3. **Identical Relevance Transformation**: Identical mapping $r = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right)$ applied to train and validation.
4. **Consistent Singleton Pruning**: All singleton query groups ($|q| < 2$) pruned from training; handled consistently in validation.
5. **Valid Validation Query Groups**: Validation NDCG@5 computed strictly over query groups with $\ge 2$ pairs.
6. **Orientation-Specific Early Stopping**: `EXP-04a` monitors candidate NDCG@5; `EXP-04b` monitors internship NDCG@5.
7. **Tied Relevance Gradient Isolation**: Pairs with identical relevance ($r_i = r_j$) contribute zero preference gradient ($\lambda_{ij} = 0$), while other unequal-relevance pairs in the same query remain eligible for pairwise loss calculation.

---

> [!IMPORTANT]
> **Experimental Plan Formalized**:
> This document specifies the exact 11-experiment matrix, hyperparameter ranges, and provenance configurations. Proceeding to execution in M5.2 requires approval of the accompanying feature governance, evaluation protocol, and selection criteria documents.
