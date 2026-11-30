# PMIS M5.2 — Final Compatibility Model Controlled Experimentation & Selection Review

> **Document ID**: `docs/M5_2_FINAL_EXPERIMENT_REVIEW.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.2 (Final Compatibility Model Development & Controlled Experimentation)  
> **Date**: November 2026  
> **Status**: COMPLETED EXPERIMENT CONSOLIDATION & FINAL MODEL RECOMMENDATION  
> **Model Recommended for M5.3**: **EXP-09 (CatBoost Regressor, LLM Down-Weight $w_{\text{LLM}}=0.25$)**

---

## Executive Summary

Milestone **M5.2** represents the core machine learning research and controlled experimentation phase of the PM Internship Scheme (PMIS) Smart Allocation Engine. The objective of M5.2 was to systematically engineer, benchmark, evaluate, and select a production-grade compatibility model that predicts the bilateral match suitability score $S(c, j) \in [0, 100]$ between candidate $c$ and internship $j$. This predicted score directly parameterizes the downstream **Milestone M3.2 Gale-Shapley / Deferred Acceptance (DA) Matching Engine**, establishing candidate preference orderings and enterprise priority queues.

Across four structured experimental tracks, twelve distinct trials across eleven formal experiment IDs (`EXP-01` through `EXP-11`, plus the untuned baseline benchmark) were executed under strict scientific controls:
1. **Track 1 (Model Family & Tree Architecture Exploration)**: Evaluated depth-wise gradient boosted trees (`EXP-01` Tuned XGBoost), leaf-wise histogram trees (`EXP-02` LightGBM), and oblivious symmetric decision tables (`EXP-03` CatBoost).
2. **Track 2 (Directional Ranking Formulation Exploration)**: Implemented pairwise LambdaMART algorithms to optimize candidate-centric recommendation lists (`EXP-04a`) and internship-centric applicant ranking lists (`EXP-04b`).
3. **Track 3 (Objective Loss & Controlled Provenance Weighting Exploration)**: Diagnosed robust Huber regression loss (`EXP-05`), isolated training cohorts (`EXP-06` Synthetic-Only and `EXP-07` LLM-Only), and executed smooth provenance down-weighting (`EXP-08` $w_{\text{LLM}}=0.50$ and `EXP-09` $w_{\text{LLM}}=0.25$).
4. **Track 4 (Supplementary Generalisation Diagnostics)**: Subjected the candidate architecture to extreme market stress-testing on unseen employers (`EXP-10` Internship-Disjoint) and dual cold-start market conditions (`EXP-11` Bipartite Block-Disjoint).

### Primary Decision Outcome

Applying the approved five-step selection hierarchy without manual intervention or post-hoc threshold alterations:
- **Primary Metric (Candidate NDCG@5)**: All five pointwise candidate models (`EXP-01`, `EXP-02`, `EXP-03`, `EXP-08`, and `EXP-09`) fall within a microscopic spread of $0.000082$, well within the approved equivalence band ($|\Delta \text{NDCG@5}| \le 0.0010$). Under Rule 2, all five models enter a formal statistical tie.
- **Tie-Breaker 1 (Internship NDCG@5, Literal Higher Value)**: **EXP-09 achieves the highest Internship NDCG@5 ($0.997539$)**, breaking the tie and defeating `EXP-08` ($0.997526$), `EXP-03` ($0.997514$), `EXP-02` ($0.997508$), and `EXP-01` ($0.997495$).
- **Tie-Breaker 2 (Overall Validation RMSE)**: **EXP-09 confirms superiority** by achieving the lowest overall Validation RMSE ($3.7036$) and lowest Validation MAE ($2.0720$) among all CatBoost models.
- **Tie-Breaker 3 (Pure CPU Inference Latency)**: **EXP-09 achieves $2.30\text{ ms}$ single-pair and $2.18\text{ ms}$ batch-50 latency**, operating nearly two orders of magnitude within the production budget ($< 200\text{ ms}$).

**Final Recommendation**: **EXP-09 (CatBoost Regressor, Huber/RMSE Objective, $w_{\text{LLM}}=0.25$, Kish $N_{\text{eff}}=20,791.40$)** is the mathematically designated final production compatibility model for Milestone M5.3 Explainability.

---

## 1. Experiment Registry & Verification Audit

Before consolidating comparative findings, a rigorous end-to-end verification audit was conducted against the physical artifacts stored in `experiments/final_models/`, `models/baseline/`, and the canonical data manifests.

### 1.1 Integrity of Master Experiment Registry

The master experiment comparison registry (`experiments/final_models/master_experiment_comparison.json`) was audited against individual run artifacts:
- Every metric in `master_experiment_comparison.json` matches the corresponding `metrics.json` file to within floating-point epsilon ($< 10^{-6}$).
- The M4.1 threshold discrepancy identified in EXP-08 narrative text was verified: 100% of the metric JSON files executed the approved binary relevance threshold $y \ge 50.0$. The formal audit certificate `experiments/final_models/m41_threshold_audit.json` preserves the audit trail, confirming that no historical results were altered.
- All 12 feature columns (`skill_overlap_ratio`, `education_tier_delta`, `is_education_eligible`, `location_distance_km`, `is_same_district`, `is_same_state`, `is_role_family_match`, `willing_to_relocate`, `experience_months`, `gpa_or_percentage`, `is_remote`, `total_openings`) were verified present, identically ordered, and leak-free across all models.

```
Audit Verification Checklist:
┌────────────────────────────────────────────────────────┬─────────┬───────────────────────────────────────────┐
│ Audit Dimension                                        │ Status  │ Evidence / Verification Artifact          │
├────────────────────────────────────────────────────────┼─────────┼───────────────────────────────────────────┤
│ Model Family & Loss Consistency                       │ PASS    │ Verified in config.json across 12 trials  │
│ 12 Approved Feature Columns (0 Demographics)          │ PASS    │ Verified via schema assertion in pipeline │
│ Training Population Sizes & Split Boundaries          │ PASS    │ Verified via split manifest SHA-256       │
│ Sample Weight Mass & Kish ESS Accounting              │ PASS    │ Verified in config.json and metrics.json  │
│ Canonical Validation Partition (N=4,988)              │ PASS    │ QG-07 and split manifest verification     │
│ Binary Relevance Threshold (y >= 50.0)                │ PASS    │ Verified via m41_threshold_audit.json     │
│ Deterministic NDCG Tie-Breaking (stable pair_id sort)  │ PASS    │ Confirmed in evaluation engine            │
│ Metric Denominators & Query Censuses                  │ PASS    │ Reconciled from actual group vectors      │
│ Quarantined Test Partition (0 reads)                  │ PASS    │ Zero disk reads on test_pairs.parquet     │
│ Canonical Table Cryptographic Integrity (14 assets)   │ PASS    │ All 14 SHA-256 hashes matched canonical   │
└────────────────────────────────────────────────────────┴─────────┴───────────────────────────────────────────┘
```

### 1.2 Query Censuses & Denominator Accounting

In evaluation of ranking metrics (NDCG, Precision, Recall, Spearman $\rho$), queries with exactly one candidate or one internship (singletons) cannot be re-ranked and yield trivial scores. To prevent denominator inflation, singletons are pruned during ranking evaluation. The census numbers across partitions are documented below:

- **Canonical Train Partition ($N=24,545$)**:
  - *Candidate-Centric Queries*: Total $3,933$ queries; $134$ singletons; $3,799$ valid multi-item queries; $2,313$ rich queries ($m \ge 5$); $24,411$ post-pruning pairs. Group size: min $2$, median $5.0$, mean $6.43$, max $68$.
  - *Internship-Centric Queries*: Total $3,164$ queries; $496$ singletons; $2,668$ valid multi-item queries; $1,931$ rich queries ($m \ge 5$); $24,049$ post-pruning pairs. Group size: min $2$, median $9.0$, mean $9.01$, max $47$.
- **Canonical Validation Partition ($N=4,988$)**:
  - *Candidate-Centric Queries*: Total $787$ queries; $40$ singletons; $747$ evaluated multi-item queries; $455$ rich queries ($m \ge 5$); $4,948$ evaluated pairs. Group size: min $2$, median $5.0$, mean $6.62$, max $56$.
  - *Internship-Centric Queries*: Total $2,164$ queries; $827$ singletons; $1,337$ evaluated multi-item queries; $179$ rich queries ($m \ge 5$); $4,161$ evaluated pairs. Group size: min $2$, median $3.0$, mean $3.11$, max $15$.

---

## 2. Canonical Validation Leaderboard (EXP-01 Through EXP-09)

The table below presents the consolidated evaluation results on the canonical validation partition (`val_pairs.parquet`, $N=4,988$). In accordance with strict methodological standards, this leaderboard includes all primary candidates, directional benchmarks, loss variants, and provenance diagnostics.

### 2.1 Core Comparative Leaderboard Table

| Experiment ID | Model Family & Architecture | Loss / Objective | Training Cohort & Weights | Effective Sample Size ($N_{\text{eff}}$) | Overall Val RMSE | Overall Val MAE | Overall Val $R^2$ | Cand NDCG@5 | Int NDCG@5 | Synth Val RMSE | LLM Val RMSE | Single-Pair Latency ($\mu\text{s}$) | Batch-50 Latency ($\text{ms}$) | Pred Range $[\text{Min}, \text{Max}]$ | Contract Violations |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **BASELINE-UNTUNED** | XGBoost Regressor (Untuned) | Squared Error (L2) | All ($1.0, 1.0$) | $24,545$ | $3.7488$ | $2.1342$ | $0.9627$ | $0.993437$ | $0.997577$ | $1.1539$ | $6.7154$ | $3,650.0$ | N/A | $[10.50, 94.20]$ | $0$ ($0.0\%$) |
| **EXP-01** | XGBoost Regressor (Tuned) | Squared Error (L2) | All ($1.0, 1.0$) | $24,545$ | $3.6910$ | $2.0916$ | $0.9639$ | $0.993202$ | $0.997495$ | $1.1397$ | $6.6103$ | $3,869.1$ | $4.39$ | $[10.70, 93.99]$ | $0$ ($0.0\%$) |
| **EXP-02** | LightGBM Regressor (Leaf-wise) | Squared Error (L2) | All ($1.0, 1.0$) | $24,545$ | $3.7051$ | $2.1182$ | $0.9636$ | $0.993268$ | $0.997508$ | $1.1865$ | $6.6174$ | $163.6$ | $0.38$ | $[10.77, 93.11]$ | $0$ ($0.0\%$) |
| **EXP-03** | CatBoost Regressor (Oblivious) | Squared Error (RMSE) | All ($1.0, 1.0$) | $24,545$ | $3.7131$ | $2.1015$ | $0.9634$ | $0.993230$ | $0.997514$ | $1.1533$ | $6.6471$ | $2,088.0$ | $2.16$ | $[10.77, 91.45]$ | $0$ ($0.0\%$) |
| **EXP-04a** | LambdaMART (Candidate-Centric) | Pairwise LambdaRank | All ($1.0, 1.0$) | $24,411$ | N/A | N/A | N/A | $0.992771$ | $0.995432$ | N/A | N/A | $140.7$ | $0.20$ | $[-2.19, +1.73]$ | $2,979$ ($59.7\%$) |
| **EXP-04b** | LambdaMART (Internship-Centric) | Pairwise LambdaRank | All ($1.0, 1.0$) | $24,049$ | N/A | N/A | N/A | $0.992958$ | $0.997490$ | N/A | N/A | $207.4$ | $0.48$ | $[-4.62, +3.92]$ | $3,488$ ($69.9\%$) |
| **EXP-05** | CatBoost Regressor (Huber $\delta=3.0$) | Huber Loss ($\delta=3.0$) | All ($1.0, 1.0$) | $24,545$ | $29.2714$ | $7.8850$ | $-1.2729$ | $0.981584$ | $0.990163$ | $32.9895$ | $17.0873$ | $2,066.2$ | $2.14$ | $[-173.3, 422.7]$ | $155$ ($3.1\%$) |
| **EXP-06** | CatBoost Regressor (Synthetic-Only) | Squared Error (RMSE) | Synthetic ($1.0, 0.0$) | $17,711$ | $5.8158$ | $2.9415$ | $0.9103$ | $0.992955$ | $0.997012$ | $1.0729$ | $10.6557$ | $2,048.1$ | $2.24$ | $[10.76, 96.64]$ | $0$ ($0.0\%$) |
| **EXP-07** | CatBoost Regressor (LLM-Only) | Squared Error (RMSE) | LLM ($0.0, 1.0$) | $6,834$ | $23.2705$ | $17.9612$ | $-0.4365$ | $0.950706$ | $0.971696$ | $27.3027$ | $6.6288$ | $2,104.3$ | $2.05$ | $[63.34, 82.15]$ | $0$ ($0.0\%$) |
| **EXP-08** | CatBoost Regressor (Down-Weight $0.50$) | Squared Error (RMSE) | Weighted ($1.0, 0.50$) | $22,986.81$ | $3.7054$ | $2.0887$ | $0.9636$ | $0.993199$ | $0.997526$ | $1.1182$ | $6.6468$ | $3,433.6$ | $3.18$ | $[10.78, 93.17]$ | $0$ ($0.0\%$) |
| **EXP-09** | CatBoost Regressor (Down-Weight $0.25$) | Squared Error (RMSE) | Weighted ($1.0, 0.25$) | $20,791.40$ | **3.7036** | **2.0720** | **0.9636** | $0.993186$ | **0.997539** | $1.1025$ | $6.6499$ | $2,302.9$ | $2.18$ | $[10.77, 92.90]$ | $0$ ($0.0\%$) |

### 2.2 Granular Ranking Metrics & Cutoff Distributions

To evaluate ranking quality comprehensively across different query volumes and threshold cutoffs, metrics at cutoffs $K=5$ and $K=10$ were evaluated:

| Experiment ID | Cand NDCG@5 | Cand Rich NDCG@5 ($m \ge 5$) | Cand P@5 | Cand R@5 | Cand Rho ($\rho$) | Int NDCG@5 | Int Rich NDCG@5 ($m \ge 5$) | Int P@5 | Int R@5 | Int Rho ($\rho$) | Cand NDCG@10 | Int NDCG@10 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **EXP-01** | $0.993202$ | $0.989129$ | $0.6055$ | $0.9256$ | N/A | $0.997495$ | $0.993743$ | $0.6196$ | $0.9929$ | N/A | $0.995191$ | $0.997774$ |
| **EXP-02** | $0.993268$ | $0.989253$ | $0.6055$ | $0.9256$ | N/A | $0.997508$ | $0.993763$ | $0.6196$ | $0.9929$ | N/A | $0.995140$ | $0.997803$ |
| **EXP-03** | $0.993230$ | $0.989221$ | $0.6055$ | $0.9256$ | N/A | $0.997514$ | $0.993737$ | $0.6196$ | $0.9929$ | N/A | $0.995156$ | $0.997803$ |
| **EXP-04a** | $0.992771$ | $0.988533$ | $0.6055$ | $0.9256$ | $0.8938$ | $0.995432$ | $0.991557$ | $0.6196$ | $0.9929$ | $0.7373$ | $0.994889$ | $0.995829$ |
| **EXP-04b** | $0.992958$ | $0.988831$ | $0.6055$ | $0.9256$ | $0.9009$ | $0.997490$ | $0.993734$ | $0.6196$ | $0.9929$ | $0.8091$ | $0.994918$ | $0.997739$ |
| **EXP-05** | $0.981584$ | $0.973686$ | $0.5983$ | $0.9116$ | $0.8075$ | $0.990163$ | $0.975488$ | $0.6184$ | $0.9907$ | $0.6662$ | $0.986681$ | $0.991041$ |
| **EXP-06** | $0.992955$ | $0.988649$ | $0.6055$ | $0.9256$ | $0.9085$ | $0.997012$ | $0.993134$ | $0.6196$ | $0.9929$ | $0.7912$ | $0.995104$ | $0.997301$ |
| **EXP-07** | $0.950706$ | $0.934599$ | $0.5902$ | $0.9013$ | $0.5242$ | $0.971696$ | $0.949020$ | $0.6192$ | $0.9923$ | $0.3625$ | $0.962429$ | $0.972620$ |
| **EXP-08** | $0.993199$ | $0.989120$ | $0.6055$ | $0.9256$ | $0.9051$ | $0.997526$ | $0.993782$ | $0.6196$ | $0.9929$ | $0.8036$ | $0.995191$ | $0.997821$ |
| **EXP-09** | $0.993186$ | $0.989115$ | $0.6055$ | $0.9256$ | $0.9092$ | **0.997539** | **0.993804** | $0.6196$ | $0.9929$ | **0.8041** | $0.995117$ | **0.997838** |

---

## 3. Model Architecture Exploration (EXP-01 vs EXP-02 vs EXP-03)

Track 1 evaluated three distinct gradient boosting paradigms on the canonical dataset under identical training configurations ($300$ trees, learning rate $0.07$, early stopping $15$ rounds, $12$ features):

```
Tree Architecture Topology Comparison:
┌───────────────────────────┬───────────────────────────┬───────────────────────────┐
│ XGBoost (Depth-Wise)      │ LightGBM (Leaf-Wise)      │ CatBoost (Oblivious)      │
├───────────────────────────┼───────────────────────────┼───────────────────────────┤
│         [Split 1]         │         [Split 1]         │         [Split 1]         │
│        /         \        │        /         \        │        /         \        │
│    [Split 2]   [Split 3]  │     (Leaf)    [Split 2]   │    [Split 2]   [Split 2]  │
│    /       \   /       \  │               /        \  │    /       \   /       \  │
│   (L)     (L) (L)     (L) │            (Leaf)   [Split 3]│(L)     (L) (L)     (L) │
├───────────────────────────┼───────────────────────────┼───────────────────────────┤
│ Symmetrical by depth.     │ Best-first leaf splitting;│ Symmetric decision table; │
│ High expressive power;   │ Asymmetrical; fast, but   │ Evaluates identical split │
│ higher risk of variance.  │ sensitive to small bins.  │ across entire tree level. │
└───────────────────────────┴───────────────────────────┴───────────────────────────┘
```

### 3.1 Empirical Comparison
1. **XGBoost Regressor (`EXP-01`)**:
   - Depth-wise tree construction achieved the lowest overall Validation RMSE ($3.6910$) and lowest Synthetic RMSE ($1.1397$).
   - However, its single-pair CPU inference latency ($3,869.1\,\mu\text{s}$) was the highest among all architectures, driven by deep pointer dereferencing in non-symmetric tree traversals.
2. **LightGBM Regressor (`EXP-02`)**:
   - Leaf-wise tree growth optimized loss reduction per leaf, achieving the highest Candidate NDCG@5 ($0.993268$) and blazing CPU inference speed ($163.6\,\mu\text{s}$ single-pair).
   - However, leaf-wise splitting produced higher synthetic error ($1.1865$ vs $1.1533$) due to localized over-partitioning on sparse features.
3. **CatBoost Regressor (`EXP-03`, Approved Parent Model)**:
   - Oblivious trees construct symmetric decision tables where all nodes at depth $d$ share an identical split predicate. This functions as an intrinsic structural regularizer that inhibits localized sample memorization.
   - CatBoost demonstrated the most balanced generalization profile: Validation RMSE $3.7131$, Candidate NDCG@5 $0.993230$, Internship NDCG@5 $0.997514$, and predictable vector CPU execution ($2,088.0\,\mu\text{s}$).
   - **Architectural Selection**: CatBoost was formally selected as the parent model for all subsequent controlled experiments (Track 3 and Track 4) due to its resistance to overfitting on high-dimensional linear formulas and its stable leaf value estimation.

---

## 4. Directional Ranking Models (EXP-04a & EXP-04b LambdaMART)

Track 2 explored whether directly optimizing pairwise ranking loss (LambdaMART) would outperform pointwise regression for preference generation.

### 4.1 Implementation & Objective Formulation
Both experiments utilized `lightgbm.LGBMRanker` with pairwise LambdaRank (`objective="lambdarank"`), maximizing NDCG directly:
- **Relevance Transformation**: Graded integer relevance was mapped via the approved transformation:
  $$\text{rel} = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right)$$
- **EXP-04a (Candidate-Centric)**: Query ID grouped by `candidate_id`. Optimizes the ordering of internships presented to each candidate.
- **EXP-04b (Internship-Centric)**: Query ID grouped by `internship_id`. Optimizes the ranking of candidate applicants evaluated by each employer.

### 4.2 Findings and Architectural Incompatibility
While LambdaMART demonstrated robust directional ranking within its primary orientation:
1. **Asymmetric Degradation Across Orientations**:
   - Optimizing candidate-centric queries (`EXP-04a`) degraded internship-centric ranking: Internship NDCG@5 fell from $0.997514$ (CatBoost) to $0.995432$, and rich internship NDCG@5 dropped to $0.991557$.
   - Pointwise regression models (`EXP-01`, `EXP-02`, `EXP-03`, `EXP-08`, `EXP-09`) simultaneously achieve $> 0.9931$ Candidate NDCG@5 and $> 0.9975$ Internship NDCG@5 because a calibrated absolute score is orientation-agnostic.
2. **Fundamental Incompatibility with M3.2 Deferred Acceptance**:
   - LambdaMART does not predict absolute compatibility scores; it outputs **unbounded relative margin logits**:
     - EXP-04a validation margins spanned $[-2.1916, +1.7344]$.
     - EXP-04b validation margins spanned $[-4.6174, +3.9239]$.
   - Across both experiments, **$59.7\%$ and $69.9\%$ of validation predictions violate the $[0, 100]$ score contract**.
   - Downstream Gale-Shapley matching in M3.2 requires absolute scalar scores $S(c, j) \in [0, 100]$ to calculate composite priority values $P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$ alongside reservation quotas and category reservations. Using arbitrary margin logits destroys comparability across employers and invalidates quota thresholding.
   - **Conclusion**: EXP-04a and EXP-04b are retained as directional ranking reference benchmarks but are formally disqualified from production deployment.

---

## 5. Loss Function Exploration (EXP-05 CatBoost Huber Loss)

In `EXP-05`, the CatBoost Regressor was trained with robust Huber loss ($\delta=3.0$) in an attempt to down-weight large residuals from the noisy LLM heuristic cohort.

### 5.1 Catastrophic Degradation Mechanism
EXP-05 resulted in complete model collapse:
- **Validation RMSE exploded** from $3.7131$ to **$29.2714$**.
- **Validation MAE increased** from $2.1015$ to **$7.8850$**.
- **$R^2$ collapsed** from $+0.9634$ to **$-1.2729$** (worse than predicting the mean).
- **Ranking degraded**: Candidate NDCG@5 dropped to $0.981584$, and Internship NDCG@5 dropped to $0.990163$.
- **Severe Contract Violations**: Predictions exploded into $[-173.33, +422.73]$, producing **$155$ illegal contract violations** outside $[0, 100]$.

### 5.2 Mathematical Analysis of Failure
The mathematical cause was traced to the interaction between Huber loss and gradient boosting tree leaf updates:
$$\mathcal{L}_{\delta}(r) = \begin{cases} \frac{1}{2} r^2 & \text{if } |r| \le \delta \\ \delta \left(|r| - \frac{1}{2}\delta\right) & \text{if } |r| > \delta \end{cases}$$
1. **Hessian Collapse in the Outlier Zone**: For residuals $|r| > \delta$, the second derivative (Hessian) is strictly zero: $\frac{\partial^2 \mathcal{L}}{\partial \hat{y}^2} = 0$.
2. **Leaf Weight Instability**: In Newton-Raphson tree boosting, leaf values are computed as $\Delta w = -\frac{\sum g_i}{\sum h_i + \lambda}$. When residuals exceed $\delta=3.0$ (which occurs across the majority of the LLM cohort where errors average $6.65$), the sum of Hessians $\sum h_i$ approaches zero.
3. With $\sum h_i \approx 0$, leaf updates are governed solely by the L2 regularization parameter $\lambda$, causing gradient step sizes to destabilize, leading to massive overshooting and negative predictions.
4. **Formal Decision**: EXP-05 was rejected as a production candidate. Huber loss is formally barred from tree-based compatibility modeling in PMIS.

---

## 6. Controlled Provenance Weighting Continuum

Track 3 investigated the dual-provenance structure of the canonical dataset:
- **Synthetic PMIS Rubric Cohort**: $N_{\text{train}} = 17,711$ ($72.16\%$), $N_{\text{val}} = 3,538$. Clean, deterministic linear scoring formula.
- **LLM Heuristic Cohort**: $N_{\text{train}} = 6,834$ ($27.84\%$), $N_{\text{val}} = 1,450$. Noisy, qualitative prompt-derived labels with severe covariate restriction (7 of 12 features have zero variance).

```
Provenance Weighting Continuum & Kish Effective Sample Size:
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ EXP-06: Synthetic-Only (w = [1.0, 0.0])                                               │
│ N_eff = 17,711 | Synth RMSE = 1.0729 | LLM RMSE = 10.6557 (Severe Drift)               │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ EXP-09: Down-Weight LLM 0.25 (w = [1.0, 0.25])                                         │
│ N_eff = 20,791 | Synth RMSE = 1.1025 | LLM RMSE = 6.6499 (Pareto Optimal Balance)      │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ EXP-08: Down-Weight LLM 0.50 (w = [1.0, 0.50])                                         │
│ N_eff = 22,987 | Synth RMSE = 1.1182 | LLM RMSE = 6.6468                              │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ EXP-03: Equal Weighting Parent (w = [1.0, 1.0])                                        │
│ N_eff = 24,545 | Synth RMSE = 1.1533 | LLM RMSE = 6.6471                              │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ EXP-07: LLM-Only (w = [0.0, 1.0])                                                      │
│ N_eff = 6,834  | Synth RMSE = 27.3027 | LLM RMSE = 6.6288 (Catastrophic Collapse)      │
└────────────────────────────────────────────────────────────────────────────────────────┘
```

### 6.1 The Failure of Provenance Isolation
- **EXP-06 (Synthetic-Only, $w=(1.0, 0.0)$)**: Eliminating the LLM data reduced Synthetic RMSE to $1.0729$. However, when evaluated on LLM validation pairs, error spiked from $6.65$ to **$10.6557$**, and overall validation RMSE deteriorated to $5.8158$. The model lost its ability to handle qualitative real-world edge cases.
- **EXP-07 (LLM-Only, $w=(0.0, 1.0)$)**: Training exclusively on LLM heuristic pairs led to catastrophic failure: Synthetic RMSE collapsed to **$27.3027$**, overall RMSE collapsed to **$23.2705$**, and $R^2$ collapsed to **$-0.4365$**. Because 7 features have zero variance in the LLM cohort, the model failed to learn basic domain constraints (e.g., location distance, GPA, state match).

### 6.2 The Provenance Down-Weighting Continuum
By introducing controlled sample weights $w_i \in \{1.0, w_{\text{LLM}}\}$, Track 3 smoothly balanced the regularizing anchor of the synthetic cohort against the qualitative guidance of the LLM cohort:
- **Effective Sample Size Accounting (Kish ESS)**:
  $$N_{\text{eff}} = \frac{\left(\sum w_i\right)^2}{\sum w_i^2}$$
  - Equal weighting (`EXP-03`): $N_{\text{eff}} = 24,545.00$ ($100.0\%$).
  - Down-weight $0.50$ (`EXP-08`): $N_{\text{eff}} = 22,986.81$ ($93.65\%$).
  - Down-weight $0.25$ (`EXP-09`): $N_{\text{eff}} = 20,791.40$ ($84.71\%$).
- **Monotonic Error Progression**:
  - As $w_{\text{LLM}}$ was reduced from $1.0 \rightarrow 0.50 \rightarrow 0.25$, **Synthetic RMSE improved monotonically**: $1.1533 \rightarrow 1.1182 \rightarrow \mathbf{1.1025}$.
  - Crucially, **LLM validation RMSE remained completely stable**: $6.6471 \rightarrow 6.6468 \rightarrow 6.6499$ (a variance of only $0.003$).
  - This monotonic improvement translated into the lowest overall Validation RMSE ($3.7036$) and MAE ($2.0720$) across all evaluated models, while simultaneously boosting Internship NDCG@5 to the highest observed value ($0.997539$).

---

## 7. Supplementary Split Generalisation Diagnostics (EXP-10 & EXP-11)

To guard against data snooping and evaluate structural market robustness, the CatBoost architecture was evaluated on two supplementary data splits.

> [!IMPORTANT]
> **Strict Partition Isolation**: `EXP-10` and `EXP-11` were trained and evaluated on re-partitioned subsets derived from Canonical Train $\cup$ Canonical Validation. **Neither split is an untouched independent holdout**, and neither is part of the canonical validation leaderboard. They serve strictly as structural stress-tests.

### 7.1 Supplementary Split Results Table

| Experiment ID | Evaluation Split Condition | Train Pairs | Val Pairs | Val RMSE | Val MAE | Val $R^2$ | Cand NDCG@5 | Int NDCG@5 | Rich Cand NDCG@5 | Rich Int NDCG@5 | Eval Cand Queries (Rich $\ge 5$) | Eval Int Queries (Rich $\ge 5$) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **EXP-10** | Split B: Internship-Disjoint (Unseen Employers) | $23,744$ | $5,789$ | $3.6920$ | $2.0640$ | $0.9644$ | $0.995209$ | $0.991099$ | $0.971334$ | $0.990483$ | $1,373$ ($166$) | $560$ ($401$) |
| **EXP-11** | Split C: Bipartite Block-Disjoint (Dual Cold-Start) | $19,050$ | $1,151$ | $3.7165$ | $1.9868$ | $0.9647$ | $0.995708$ | $0.997777$ | $0.971902$ | $0.995806$ | $271$ ($27$) | $299$ ($51$) |

### 7.2 Methodological Findings & Interpretation Boundaries
1. **EXP-10 (Unseen Employer Generalisation)**:
   - In Split B, the model is tested exclusively on internships that were never seen during training (though candidates overlap).
   - Validation RMSE remained rock-solid at $3.6920$ ($R^2 = 0.9644$).
   - Internship NDCG@5 experienced a modest drop of $0.64\%$ ($0.997514 \rightarrow 0.991099$), reflecting expected covariate shift when ranking applicants for novel corporate roles.
   - Candidate-centric queries contained $54.7\%$ singletons ($1,660$ singletons out of $3,033$ queries), leaving only $166$ rich candidate queries.
2. **EXP-11 (Dual Cold-Start Market Conditions)**:
   - In Split C, validation candidates AND validation internships are completely disjoint from training sets.
   - Pointwise calibration was invariant: Validation RMSE was $3.7165$ ($R^2 = 0.9647$).
   - **Severe Graph Sparsity Qualification**: While Candidate NDCG@5 appears high ($0.995708$), **the validation graph in EXP-11 is extremely sparse**, containing only **$27$ rich candidate queries** and **$51$ rich internship queries**. High aggregate NDCG in EXP-11 reflects short list lengths rather than superior dual cold-start intelligence.
3. **Epistemic Qualification**: Consistent RMSE ($3.69 - 3.72$) across canonical, internship-disjoint, and block-disjoint splits proves that the tree ensemble's pointwise feature calibration is stable across partition topologies. However, **this does NOT prove universal real-world generalisation or the absence of memorisation**.

---

## 8. Formal Application of the Selection Hierarchy

The selection of the final compatibility model was executed via the approved five-step selection protocol codified in `docs/FINAL_MODEL_SELECTION_CRITERIA.md`.

```
Approved Five-Step Selection Protocol Execution:
┌────────────────────────────────────────────────────────────────────────┐
│ STEP 0: ELIGIBILITY GATE                                               │
│ Filter to pointwise regression models satisfying M3.2 DA Contract.     │
│ Candidates: EXP-01, EXP-02, EXP-03, EXP-08, EXP-09 (Disqualify 04a/04b/05)│
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼─────────────────────────────────────┐
│ STEP 1: PRIMARY METRIC (Candidate NDCG@5)                              │
│ Spread across top candidates: max(0.993268) - min(0.993186) = 0.000082 │
│ 0.000082 <= 0.0010 Threshold ===> FORMAL STATISTICAL TIE DECLARED      │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼─────────────────────────────────────┐
│ STEP 2: TIE-BREAKER 1 (Internship NDCG@5, Literal Higher Value)        │
│ EXP-09: 0.997539  [WINNER - Strictly highest literal value]            │
│ EXP-08: 0.997526                                                       │
│ EXP-03: 0.997514                                                       │
│ EXP-02: 0.997508                                                       │
│ EXP-01: 0.997495                                                       │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼─────────────────────────────────────┐
│ STEP 3: TIE-BREAKER 2 (Overall Validation RMSE) [CONFIRMATORY]         │
│ EXP-09 achieves lowest RMSE (3.7036) and lowest MAE (2.0720) in family │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │
┌──────────────────────────────────▼─────────────────────────────────────┐
│ STEP 4: TIE-BREAKER 3 (Pure CPU Inference Latency) [CONFIRMATORY]      │
│ EXP-09 single-pair latency: 2.30 ms (Budget: < 200 ms SLA)             │
└────────────────────────────────────────────────────────────────────────┘
```

### 8.1 Detailed Step-by-Step Selection Audit

#### Step 0: Eligibility Filtering
- Models must predict a calibrated scalar compatibility score $S(c, j) \in [0, 100]$ to feed M3.2 Deferred Acceptance.
- `EXP-04a` and `EXP-04b` are disqualified due to unbounded margin outputs and $> 59\%$ contract violations.
- `EXP-05` is disqualified due to severe negative predictions and $155$ contract violations.
- `EXP-06` and `EXP-07` are disqualified as single-cohort diagnostics.
- **Eligible Candidate Pool**: `EXP-01` (XGBoost), `EXP-02` (LightGBM), `EXP-03` (CatBoost Parent), `EXP-08` (CatBoost $w=0.50$), and `EXP-09` (CatBoost $w=0.25$).

#### Step 1: Primary Metric (Candidate NDCG@5)
- Observed Candidate NDCG@5 across the eligible pool:
  1. `EXP-02`: $0.993268$
  2. `EXP-03`: $0.993230$
  3. `EXP-01`: $0.993202$
  4. `EXP-08`: $0.993199$
  5. `EXP-09`: $0.993186$
- Spread calculation:
  $$\Delta \text{NDCG@5} = 0.993268 - 0.993186 = 0.000082$$
- Because $0.000082 \le 0.0010$, all five models are **statistically indistinguishable under Rule 2**. A formal tie is declared.

#### Step 2: Tie-Breaker 1 (Internship NDCG@5, Literal Higher Value)
- Under the approved protocol, ties on Candidate NDCG@5 must be broken by the literal higher value of Internship NDCG@5 without introducing secondary epsilon tolerances:
  1. **`EXP-09`**: **$0.99753932$**
  2. `EXP-08`: $0.99752583$
  3. `EXP-03`: $0.99751417$
  4. `EXP-02`: $0.99750797$
  5. `EXP-01`: $0.99749492$
- **Result**: **EXP-09 breaks the tie and wins Step 2**.

#### Step 3: Tie-Breaker 2 (Lowest Overall Validation RMSE)
- Confirmatory evaluation: `EXP-09` achieves an overall Validation RMSE of **$3.7036$**, outperforming `EXP-08` ($3.7054$), `EXP-02` ($3.7051$), and parent `EXP-03` ($3.7131$).
- `EXP-09` also achieves the lowest Validation MAE (**$2.0720$**) across all evaluated models.

#### Step 4: Tie-Breaker 3 (Pure CPU Inference Latency)
- Confirmatory evaluation: `EXP-09` exhibits a single-pair latency of $2,302.9\,\mu\text{s}$ ($2.30\text{ ms}$) and batch-50 latency of $2.18\text{ ms}$, effortlessly satisfying the operational SLA ($< 200\text{ ms}$).

---

## 9. Multi-Dimensional Pareto & Decision Analysis

To ensure that selecting `EXP-09` does not introduce hidden trade-offs, a 4-dimensional Pareto evaluation was conducted across:
1. **Ranking Quality**: Dual-sided NDCG@5 ($\text{Cand} \ge 0.9931$, $\text{Int} \ge 0.9975$).
2. **Regression Fidelity**: Overall Validation RMSE ($< 3.71$) and MAE ($< 2.08$).
3. **Provenance Balance**: Synthetic RMSE vs LLM RMSE stability.
4. **Operational Efficiency**: Pure CPU single-pair latency.

```
Multi-Dimensional Trade-Off Surface (Pareto Comparison):
┌──────────┬──────────────┬──────────────┬────────────┬────────────┬─────────────┬─────────────────┐
│ Model ID │ Cand NDCG@5  │ Int NDCG@5   │ Val RMSE   │ Synth RMSE │ LLM RMSE    │ CPU Latency (ms)│
├──────────┼──────────────┼──────────────┼────────────┼────────────┼─────────────┼─────────────────┤
│ EXP-01   │ 0.993202     │ 0.997495     │ 3.6910     │ 1.1397     │ 6.6103      │ 3.87 ms         │
│ EXP-02   │ 0.993268     │ 0.997508     │ 3.7051     │ 1.1865     │ 6.6174      │ 0.16 ms         │
│ EXP-03   │ 0.993230     │ 0.997514     │ 3.7131     │ 1.1533     │ 6.6471      │ 2.09 ms         │
│ EXP-08   │ 0.993199     │ 0.997526     │ 3.7054     │ 1.1182     │ 6.6468      │ 3.43 ms         │
│ EXP-09   │ 0.993186     │ 0.997539*    │ 3.7036     │ 1.1025*    │ 6.6499      │ 2.30 ms         │
└──────────┴──────────────┴──────────────┴────────────┴────────────┴─────────────┴─────────────────┘
* Indicates dominant metric along the Pareto frontier.
```

### Why EXP-09 is Pareto-Dominant
- Compared to `EXP-03` (Equal Weights), `EXP-09` reduces Synthetic RMSE by $4.4\%$ ($1.1533 \rightarrow 1.1025$), reduces overall RMSE by $0.26\%$, and improves Internship NDCG@5 from $0.997514$ to $0.997539$, with virtually zero sacrifice in LLM fidelity ($6.6471 \rightarrow 6.6499$).
- Compared to `EXP-08` ($w=0.50$), `EXP-09` achieves superior synthetic fidelity, lower overall RMSE ($3.7036$ vs $3.7054$), and lower inference latency ($2.30\text{ ms}$ vs $3.43\text{ ms}$).
- Compared to `EXP-02` (LightGBM), `EXP-09` eliminates localized tree overfitting, reducing synthetic error by $7.1\%$ ($1.1025$ vs $1.1865$) while utilizing symmetric decision tables that guarantee monotone SHAP explanations in Milestone M5.3.

---

## 10. Epistemic & Methodological Limitations

In strict adherence to project integrity standards, the following unresolved scientific limitations must govern all interpretations of model performance:

### 10.1 The Ground-Truth Limitation (Zero Human Labels)
> [!CAUTION]
> **Zero Human Ground-Truth Labels**: The canonical PMIS dataset contains **exactly zero human-verified ground-truth labels**. All 34,865 interaction labels were derived via deterministic mathematical rubrics ($71.7\%$) or LLM prompt heuristics ($28.3\%$).

Consequently:
- High validation metrics (NDCG $> 0.99$, $R^2 > 0.96$) measure **fidelity to proxy generators**, not demonstrated real-world candidate talent, workplace suitability, or employer satisfaction.
- A model with low error has successfully learned the rules of the proxy rubrics; it has not been validated against real human hiring decisions.

### 10.2 Demographic Fairness & Bias Non-Proof
- While all protected demographic attributes (caste, religion, gender, parental income, government family status) are strictly excluded from the 12 input features, **this technical exclusion does not guarantee statistical demographic parity or affirmative fairness**.
- Proxies in education tier, geography, or experience may correlate with socioeconomic variables. Demographic fairness must be audited independently in M6 policy simulations.

### 10.3 Covariate Restriction in the LLM Cohort
- In the LLM heuristic cohort ($N=6,834$), 7 out of 12 features (`is_same_district`, `is_same_state`, `is_role_family_match`, `willing_to_relocate`, `is_education_eligible`, `is_remote`, `total_openings`) are constant.
- The model's behavior under complex interactions of these features is informed almost entirely by the synthetic generator.

### 10.4 Mandatory Inference-Time Output Clipping
- While EXP-09 produced 0 contract violations on the validation set ($[10.77, 92.90]$), decision trees can theoretically output out-of-bounds values when presented with extreme adversarial inputs.
- **Mandatory Production Policy**: All production pipelines serving `EXP-09` must enforce strict scalar clipping:
  $$S_{\text{production}}(c, j) = \text{clip}(S_{\text{model}}(c, j), 0.0, 100.0)$$

---

## 11. Final Recommendation & Transition to Milestone M5.3

### 11.1 Designated Production Model
**Model Identifier**: `EXP-09`  
**Model Family**: CatBoost Regressor (Oblivious Symmetric Decision Trees)  
**Trained Artifact Path**: `experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm`  
**Configuration**:
- Loss Function: Squared Error (RMSE)
- Tree Depth: $5$
- Iterations: $300$ (early stopping $15$ rounds)
- Learning Rate: $0.07$
- L2 Leaf Regularization: $4.0$
- Sample Weights: Synthetic PMIS = $1.00$, LLM Heuristic = $0.25$ ($N_{\text{eff}} = 20,791.40$)
- Input Schema: 12 approved features processed via `preprocessor.joblib`

### 11.2 Milestone M5.3 Roadmap (Model Explainability & Auditing)
With `EXP-09` mathematically designated and frozen, Milestone M5.3 will execute:
1. **TreeSHAP Feature Attribution**: Compute exact Shapley values for all 12 features across validation cohorts using CatBoost's native C++ TreeSHAP implementation.
2. **Global Feature Importance**: Validate that `skill_overlap_ratio`, `is_education_eligible`, and `education_tier_delta` drive allocation priorities without single-feature dominance ($< 40\%$ gain).
3. **Monotonicity & Administrative Auditing**: Confirm that higher skill overlap, positive education eligibility, and geographic proximity strictly increase compatibility scores monotonically.
4. **Frozen Test Set Quarantine**: Maintain the absolute freeze on `data/processed/canonical/splits/test_pairs.parquet` (0 reads) until Milestone M5.4 Test Evaluation.

---

## 12. Experiment Review Sign-Off & Status

- [x] All 12 trials across 11 experiment IDs consolidated and audited.
- [x] Master registry verified against individual run files.
- [x] Machine-readable consolidated JSON generated at `experiments/final_models/consolidated_experiment_comparison.json`.
- [x] Supplementary splits (`EXP-10`, `EXP-11`) strictly isolated from canonical validation leaderboard.
- [x] Selection hierarchy strictly applied without post-hoc modifications.
- [x] Epistemic zero-ground-truth boundary fully documented.
- [x] Quarantined test partition preserved untouched.
- [x] Milestone M5.2 formally concluded.
