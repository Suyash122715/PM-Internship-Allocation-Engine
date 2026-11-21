# PMIS — Milestone M5.1.1: Final Model Design Review
## Formal Engineering Review & Refinement of Compatibility Model Design Before Training

> **Document ID**: `docs/FINAL_MODEL_DESIGN_REVIEW.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1.2 (Final Model Design Corrections)  
> **Date**: November 2026  
> **Status**: COMPLETED — AWAITING USER REVIEW & APPROVAL TO PROCEED TO M5.2  

---

## 1. Executive Summary & Review Scope

Following the review of Milestone M5.1, this document provides the formal engineering record of refinements applied to the final compatibility model design prior to Milestone M5.2 model training.

**Strict Governance Adherence**: Milestone M5.1.1 remains a **design-only milestone**. No models were trained or tuned, no hyperparameters were adjusted, no canonical datasets or splits were modified, and all existing baseline artifacts and allocation engines remain untouched.

### Summary of Major Refinements:
1. **Reclassification of Selection Gates**: Deconstructed the original seven thresholds into Mandatory Governance Requirements (Hard Go/No-Go), Quantitative Performance Targets (Comparative Benchmarks), and Diagnostic Metrics.
2. **Replacement of the 40% Feature Gain Gate**: Removed the arbitrary single-feature gain ceiling; instituted a multi-method **Feature-Dependence Audit** combining native gain, validation permutation importance, TreeSHAP attribution, and targeted feature ablation.
3. **Latency Benchmarking Protocol Refinement**: Retained all five operational profiles, decoupled pure model inference from preprocessing/data-loading, specified hardware/software test conditions (warm-ups, 50 repetitions, multi-percentiles), and distinguished experimental observations from deployment SLAs.
4. **LambdaMART Theoretical & Operational Specification**: Defined query grouping (`qid = candidate_id` vs `qid = internship_id`), singleton pruning, tied relevance gradients, proved the fundamental directional asymmetry of query-level ranking, and decoupled score calibration from ranking optimization.
5. **Complete Formulation of Composite Utility $J(\mathcal{M})$ & Pareto Analysis**: Provided closed-form formulas with bounded normalizations, justified weights as explicit design choices, defined handling of missing metrics, and mandated two-dimensional and three-dimensional Pareto frontier analysis.
6. **Provenance Weighting Mechanics**: Formalized sample weight normalization, effective training size ($N_{\text{eff}} = \sum w_i$), and clarified why LLM-only training is strictly a diagnostic baseline.
7. **Entity-Disjoint Split Assertions**: Documented formal set-theoretic disjointness assertions for candidate-disjoint, internship-disjoint, and bipartite block-disjoint partitions.

---

## 2. Refinement 1: Revision and Reclassification of Selection Gates

The seven original criteria have been deconstructed and mapped into an objective three-tier hierarchy:

```mermaid
flowchart TD
    subgraph Tier1["Tier 1: Mandatory Correctness & Governance (Hard Go/No-Go)"]
        R1["REQ-01: Zero Barred Demographic Attributes"]
        R2["REQ-02: Output Range Validity [0.0, 100.0]"]
        R3["REQ-03: Preprocessing Parity |S_single - S_batch| <= 1e-6"]
        R4["REQ-04: Test Set Quarantine (Zero Access)"]
        R5["REQ-05: Candidate Disjointness Assertion Passed"]
    end

    subgraph Tier2["Tier 2: Quantitative Performance Targets (Comparative Optimization)"]
        T1["Target 1: Candidate NDCG@5 >= 0.9900 (Baseline = 0.9932)"]
        T2["Target 2: Internship NDCG@5 >= 0.8500"]
        T3["Target 3: Synthetic Cohort RMSE <= 1.5000 (Baseline = 1.1397)"]
        T4["Target 4: LLM Cohort RMSE <= 6.5000 (Baseline = 6.6103)"]
        T5["Target 5: Candidate Precision@5 >= 0.6000 (Baseline = 0.6055)"]
    end

    subgraph Tier3["Tier 3: Diagnostic Metrics & Sanity Audits"]
        D1["Multi-Method Feature Dependence Audit"]
        D2["Provenance Gap (RMSE_llm - RMSE_synth)"]
        D3["Split Generalization Degradation Matrix"]
        D4["Multi-Profile Pure Inference Latency"]
    end

    Tier1 -->|All Must Pass| Tier2
    Tier2 -->|Scored via J(M) & Pareto| Tier3
```

### Detailed Deconstruction of Original Thresholds:
- **Candidate NDCG@5 ($\ge 0.9900$)**: Reclassified as a **Performance Target**. Baseline achieved $0.9934$ and `OPT-01` achieved $0.9932$. While high candidate NDCG is vital, failing by $0.001$ on an experimental variant that offers massive robustness gains should not cause automatic disqualification.
- **Internship NDCG@5 ($\ge 0.8500$)**: Reclassified as a **Performance Target**. Employers evaluate much larger candidate pools ($M \gg K$). Because this was unmeasured in baseline experiments, $0.8500$ serves as an optimization benchmark.
- **Synthetic RMSE ($\le 1.5000$)**: Reclassified as a **Performance Target**. Models easily achieve $\approx 1.14$ due to closed-form rubric rules. A model achieving $1.52$ with superior LLM transferability should not be arbitrarily discarded.
- **LLM RMSE ($\le 6.7000$)**: Reclassified as a **Performance Target**. In the LLM cohort, 7 features are constant; variance is driven by unmodeled text. It represents an aspirational bound.
- **Max Feature Gain ($\le 40\%$)**: **Removed as a universal threshold**. In many matching problems, a statutory floor (e.g. educational eligibility) legitimately accounts for over half the initial variance. Replaced by a multi-method dependence audit.
- **TreeSHAP Compatibility (100%)**: Reclassified as a **Mandatory Requirement for the selected production tree model**. If an alternative architecture (e.g. Ridge regression) is selected, native coefficients provide equivalent transparency.
- **Single-Pair Latency ($\le 20\mu s$)**: Reclassified as a **Diagnostic Sizing Target**. Evaluated across 5 realistic profiles rather than used as a premature cutoff.

---

## 3. Refinement 2: Multi-Method Feature-Dependence Audit

Rather than enforcing an artificial $40\%$ gain ceiling, M5.2 and M5.3 will deploy a four-part dependence audit:

```
Multi-Method Dependence Audit Architecture:
├── 1. Native Split Gain & Frequency Share (model-specific)
├── 2. Permutation Feature Importance (PFI) on Validation Set (model-agnostic)
├── 3. TreeSHAP Attribution Magnitude (|SHAP|) & Directional Monotonicity
└── 4. Controlled Feature Ablation Comparisons (Distance, Education Floor)
```

### Identifying "Suspicious Feature Dependence":
A model will be flagged for pathological dependence if:
1. **Artifact Exploitation**: A non-merit feature (such as `location_distance_km`) accounts for $> 30\%$ of total validation permutation importance, indicating the model is splitting on data generation artifacts (such as the bimodal 0km vs 450km spike).
2. **Fragile Proxy Reliance**: Ablating a single non-merit feature causes candidate NDCG@5 to collapse by $> 0.05$.
3. **Inverted Attribution Directionality**: SHAP summary plots indicate that higher commute distances increase compatibility, or higher skill overlap decreases compatibility.

---

## 4. Refinement 3: Latency Benchmarking Protocol & Measurement Profiles

Latency will be benchmarked across five explicit operational profiles without premature cutoffs:

| Profile | Batch Size ($B$) | Target Operational Context | Target Measurement | Production SLA Target |
|:---|:---:|:---|:---|:---|
| **Profile 1: Single Pair** | $B = 1$ | Candidate interactive editing preview | Microseconds ($\mu s$) / pair | $\le 50\text{ms}$ end-to-end |
| **Profile 2: Batch Pair** | $B = 1024$ | Ingestion bulk scoring | Total ms & $\mu s$ / pair | $\ge 10,000$ pairs / sec |
| **Profile 3: Candidate Top-50** | $B = 50$ | Real-time candidate recommendation feed | Milliseconds (ms) / candidate | $\le 150\text{ms}$ UI response |
| **Profile 4: Internship Top-500** | $B = 500$ | Employer applicant review dashboard | Milliseconds (ms) / listing | $\le 500\text{ms}$ UI response |
| **Profile 5: Full Market Round** | $N = 50,000$ | Complete batch scoring prior to M3.2 DA | Seconds (s) / full market | $\le 60\text{s}$ offline window |

### Pipeline Latency Decoupling:
The measurement harness explicitly separates:
- $T_{\text{preprocess}}$: Merging candidate and internship tables, imputing missing values, and assembling float32 array $X$.
- $T_{\text{inference}}$: Pure model booster forward pass ($\text{Booster.predict}(X)$).
- $T_{\text{postprocess}}$: Clamping to $[0, 100]$ and sorting by priority.
- Multi-percentile reporting: Mean, P50, P90, P95, and P99 over 10 warm-up runs and 50 timed iterations.

---

## 5. Refinement 4: Detailed LambdaMART Design Specification

### 5.1 Query Grouping & Group Construction
- **Candidate-Centric Querying**: `qid = candidate_id`. Training pairs are grouped contiguously by candidate ID with a `group` array specifying group lengths ($[n_{c_1}, n_{c_2}, \dots]$).
- **Internship-Centric Querying**: `qid = internship_id`. Pairs grouped contiguously by internship ID.
- **Singleton Group Handling**: Candidates with $n_c = 1$ provide zero pairwise comparisons ($\binom{1}{2} = 0$) and produce zero ranking gradient. They are **pruned from LambdaMART training data** (though retained for regression models).
- **Tied Relevance Handling**: Pairs with identical relevance within a query group produce zero gradient ($y_i = y_j \implies (i, j) \notin \mathcal{P}$).
- **Relevance Label Discretization**: Both continuous graded relevance ($y \in [0, 100]$) and a 5-tier binned discrete scale ($\{0, 1, 2, 3, 4\}$) will be benchmarked.

### 5.2 The Query-Level Asymmetry Problem
**Can one LambdaMART model support both ranking directions?**
- **Theoretical Breakdown**:
  In query-level ranking, the pairwise gradient for pair $(i, j)$ inside query $q$ is:
  $$\lambda_{ij} \propto \frac{\partial L}{\partial (\hat{y}_i - \hat{y}_j)}$$
  When $q = \text{candidate}$, the candidate attributes are held constant ($\Delta \text{Candidate} = 0$). The tree splits are optimized strictly to discriminate *between internship features* (capacity, sector, location).
  When this model is evaluated on an internship query (fixing $j$, varying candidates), candidate traits vary while internship traits are constant. The tree splits were never optimized to compare two candidates against one internship!
- **Operational Trade-Off**:
  - Deploying separate models ($M_{\text{cand}}$ and $M_{\text{int}}$) introduces contradictory compatibility ratings for the same pair and doubles maintenance/latency.
  - In contrast, **Pointwise Continuous Regression** ($S(c, j)$) learns an absolute suitability function that is inherently query-agnostic, supporting candidate ranking and employer priority sorting with mathematical consistency.

### 5.3 Score Calibration & M3.2 Deferred Acceptance Integration
- LambdaMART outputs uncalibrated ranking margins $\hat{y} \in (-\infty, +\infty)$.
- The M3.2 allocation priority formula ($P_j(c) = w_{\text{comp}} \cdot S(c, j) + \tau_{cj}$) expects absolute scores in $[0, 100]$.
- **Evaluation Mandate**: Calibration will be evaluated as a distinct second-stage experiment using Platt sigmoid scaling and isotonic regression. If isotonic regression creates flat plateau steps that destroy priority tie-breaking resolution, LambdaMART cannot be deployed as the primary compatibility engine.

---

## 6. Refinement 5: Complete Formulation of Composite Utility $J(\mathcal{M})$ & Pareto Analysis

### 6.1 Formula & Bounded Normalization
$$J(\mathcal{M}) = 0.35 \cdot U_{\text{cand\_rank}} + 0.25 \cdot U_{\text{int\_rank}} + 0.20 \cdot U_{\text{synth\_acc}} + 0.10 \cdot U_{\text{llm\_robust}} + 0.10 \cdot U_{\text{latency}}$$

All components are strictly bounded in $[0.0, 1.0]$:
1. $U_{\text{cand\_rank}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{cand}} - 0.9500}{0.0500}, 0.0, 1.0\right)$
2. $U_{\text{int\_rank}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{int}} - 0.8000}{0.2000}, 0.0, 1.0\right)$
3. $U_{\text{synth\_acc}} = \text{clip}\left(\frac{3.0000 - \text{RMSE}_{\text{synth}}}{2.0000}, 0.0, 1.0\right)$
4. $U_{\text{llm\_robust}} = \text{clip}\left(\frac{8.0000 - \text{RMSE}_{\text{llm}}}{3.0000}, 0.0, 1.0\right)$
5. $U_{\text{latency}} = \text{clip}\left(\frac{50.0 - T_{\text{batch}}(\mu s/\text{pair})}{40.0}, 0.0, 1.0\right)$

### 6.2 Treatment of Missing Metrics & Incompatible Models
- If a model (such as uncalibrated LambdaMART) cannot output valid pointwise point predictions, its regression utilities ($U_{\text{synth\_acc}}$ and $U_{\text{llm\_robust}}$) are assigned $0.0$, reflecting its inability to serve as a drop-in priority score provider without calibration.
- If a subgroup contains fewer than 2 pairs for an entity, that entity is omitted from macro averages.

### 6.3 Mandatory Pareto Frontier Analysis
$J(\mathcal{M})$ is an initial sorting index, **not a black-box decision maker**. In M5.3, all passing models will be plotted on:
- **2D Pareto Curve**: Candidate NDCG@5 vs Pooled Validation RMSE.
- **3D Trade-Off Surface**: Candidate NDCG@5 vs LLM Robustness vs Batch Latency.
A model that dominates the Pareto frontier will be preferred over a model with higher scalar utility driven by a single over-weighted dimension.

---

## 7. Refinement 6: Provenance Experimentation Methodology

### 7.1 Sample Weight Normalization Mechanics
In gradient boosting, instance weights $w_i$ scale the loss gradient $g_i$ and hessian $h_i$. 
- **Unnormalized Weights**: Down-weighting LLM pairs to $w_i = 0.5$ reduces total hessian mass ($\sum h_i$), artificially increasing tree regularization via `min_child_weight`.
- **Normalized Weights**:
  $$\tilde{w}_i = w_i \cdot \frac{N}{\sum_{k=1}^N w_k}$$
  ensures $\sum_{i=1}^N \tilde{w}_i = N = 24,545$, preserving the hyperparameter balance. Both unnormalized and normalized variants will be recorded in M5.2.

### 7.2 Effective Sample Size Table:
- $w = (1.0, 1.0) \implies N_{\text{eff}} = 24,545$ (Synthetic = $72.2\%$)
- $w = (1.0, 0.5) \implies N_{\text{eff}} = 21,128$ (Synthetic = $83.8\%$)
- $w = (1.0, 0.25) \implies N_{\text{eff}} = 19,420$ (Synthetic = $91.2\%$)
- $w = (1.0, 0.0) \implies N_{\text{eff}} = 17,711$ (Synthetic = $100.0\%$)

---

## 8. Refinement 7: Entity-Disjoint Split Assertions

All generalisation benchmarks must satisfy exact set-theoretic assertions:

```
Split Isolation Taxonomy:
┌────────────────────────────────────────────────────────────────────────┐
│ Split A: Candidate-Disjoint (Canonical Frozen Split)                   │
│ Cand(Train) ∩ Cand(Val) = ∅  |  Int(Train) ∩ Int(Val) = 2,087 overlap  │
└────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────┐
│ Split B: Internship-Disjoint (Experimental Artifact)                  │
│ Int(Train) ∩ Int(Val) = ∅    |  Cand(Train) ∩ Cand(Val) ≠ ∅            │
└────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────┐
│ Split C: Bipartite Block-Disjoint (Experimental Artifact)              │
│ Cand(Train) ∩ Cand(Val) = ∅  AND  Int(Train) ∩ Int(Val) = ∅           │
└────────────────────────────────────────────────────────────────────────┘
```

- **Integrity Guarantee**: Canonical split files in `data/processed/canonical/splits/` will **never be modified**. Additional splits are stored exclusively under `experiments/splits/`.
- **Zero Test Leakage**: The canonical test partition (`test_pairs.parquet`) remains strictly quarantined until Milestone M5.4.

---

## 9. Deliverables & Documentation Update Summary

All relevant project documents have been synchronized with the M5.1.1 refinements:
1. [`docs/FINAL_MODEL_DESIGN.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_DESIGN.md) — Updated with LambdaMART query grouping, singleton handling, directional asymmetry analysis, and calibration constraints.
2. [`docs/FINAL_MODEL_EXPERIMENT_PLAN.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_EXPERIMENT_PLAN.md) — Updated with sample weight normalization mechanics, effective sample sizes, Track 5 feature ablation experiments, and formal split assertions.
3. [`docs/FINAL_MODEL_SELECTION_CRITERIA.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_SELECTION_CRITERIA.md) — Updated with the three-tier hierarchy, deconstruction of the original 7 thresholds, removal of the 40% gain gate, multi-method feature dependence audit, bounded utility formulations, and Pareto analysis mandate.
4. [`docs/FINAL_MODEL_EVALUATION_PROTOCOL.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_EVALUATION_PROTOCOL.md) — Updated with latency component decoupling ($T_{\text{preproc}}, T_{\text{infer}}, T_{\text{post}}$), 5 measurement profiles, standardized benchmarking harness, and permutation feature importance protocol.
5. [`docs/FINAL_MODEL_FEATURE_GOVERNANCE.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_FEATURE_GOVERNANCE.md) — Binding inventory of 12 approved features and demographic exclusion proofs.
6. [`docs/FINAL_MODEL_DESIGN_REVIEW.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_DESIGN_REVIEW.md) — Formal review and change log.
7. [`ROADMAP.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/ROADMAP.md) — Updated to track M5.1.1 completion.

---

## 10. Remaining Unresolved Empirical Questions Prior to Training

The following empirical questions cannot be decided a priori and will be resolved through controlled execution in M5.2:
1. **Empirical Directional Asymmetry in LambdaMART**: The empirical magnitude of directional degradation between candidate-centric LambdaMART (`EXP-04a`) and internship-centric LambdaMART (`EXP-04b`) across candidate vs internship NDCG@5.
2. **Optimal Provenance Gradient Weight**: Whether down-weighting LLM pairs to $w = 0.50$ (`EXP-08`, Kish $N_{\text{eff}} = 22,987$) or $w = 0.25$ (`EXP-09`, Kish $N_{\text{eff}} = 20,791$) maximizes candidate NDCG@5 without catastrophic loss of generalisation on qualitative text data.
3. **Huber Loss Outlier Threshold**: Whether $\delta = 3.0$ strikes the optimal balance between synthetic precision and LLM outlier dampening.

---

## 11. Milestone M5.1.2 Final Design Corrections

Following the final design review prior to M5.2 training, Milestone M5.1.2 resolved six critical mathematical, ranking-objective, sample-weight, latency, feature-governance, and split-verification issues.

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        M5.1.2 DESIGN CORRECTION ARCHITECTURE                          │
├──────────────────────────┬─────────────────────────────┬───────────────────────────────┤
│ 1. LambdaMART Objective  │ 2. Sample-Weight Rigor      │ 3. Latency Decoupling         │
│ • Within-query invariance│ • Weight mass ≠ Sample size │ • 50μs vs 100μs SLA resolved  │
│ • Directional asymmetry  │ • Kish N_eff calculated     │ • Removed from scalar utility │
│ • Calibration limitation │ • Regularization dynamics   │ • Pure inference isolated     │
│ • EXP-04a / EXP-04b split│ • Hessian mass preserved    │ • 5 profiles retained         │
├──────────────────────────┼─────────────────────────────┼───────────────────────────────┤
│ 4. Two-Track Selection   │ 5. Feature Taxonomy         │ 6. Split Verification         │
│ • Track A: Regression    │ • Complete 12-feature table │ • Verified on Parquet files   │
│ • Track B: Ranking       │ • Merit/Context/Artifact    │ • 2,087 (2-way) resolved      │
│ • Normalization anchors  │ • Provenance risks defined  │ • 1,677 (3-way) resolved      │
│ • Inapplicable RMSE rule │ • Permutation triggers      │ • Disjointness assertions     │
└──────────────────────────┴─────────────────────────────┴───────────────────────────────┘
```

### 11.1 LambdaMART Directional Objective & Theoretical Asymmetry Proof

Milestone M5.1.2 formalized the directional objective limitation of Learning-to-Rank (LTR) algorithms when applied to bipartite two-sided matching:

1. **Query Construction**:
   - **Candidate-centric queries** (`qid = candidate_id`): Groups all internship opportunities evaluated by candidate $i$.
   - **Internship-centric queries** (`qid = internship_id`): Groups all candidate applicants evaluated by internship $j$.

2. **Within-Query Feature Invariance Theorem**:
   In LambdaMART, trees are constructed by finding split thresholds on features that maximize the gain derived from Lambda gradients $\lambda_{ij}$. For any query group $q$ and any feature $k$:
   $$\text{If } x_{ik} = c_q \quad \forall i \in q \implies \Delta s_{ij} = x_{ik} - x_{jk} = 0 \quad \forall i, j \in q$$
   Because the feature value is constant across all documents within the query group, its variance within $q$ is zero. The split gain for feature $k$ across all pairs in $q$ is identically zero:
   $$G_k(q) = 0$$

3. **Directional Blind Spot & Consequence**:
   - When trained with `qid = candidate_id`, candidate attributes (`candidate_gpa`, `candidate_experience_level`, `candidate_degree_level`, etc.) are constant within every query group. LambdaMART cannot split on candidate features to optimize candidate-centric ranking. The tree splits **exclusively on internship attributes and cross-interaction features**.
   - Consequently, when evaluated in an internship-centric context (`qid = internship_id`), where candidate attributes vary but internship attributes are constant, the candidate-centric model is blind to candidate credentials and cannot rank applicants effectively.
   - Symmetrically, training with `qid = internship_id` produces a model blind to internship attributes when evaluated for candidates.

4. **Score Calibration Does Not Solve Directional Invariance**:
   Applying post-hoc calibration (Platt scaling or Isotonic regression) learns a scalar monotonic mapping $g: \mathbb{R} \to [0, 100]$:
   $$\hat{y}_{\text{cal}} = g(\hat{y}_{\text{rank}}), \quad g'(z) \ge 0$$
   Because $g$ is strictly monotonic, it preserves the exact permutation ordering within any query group:
   $$\hat{y}_{\text{rank}}(a) > \hat{y}_{\text{rank}}(b) \iff g(\hat{y}_{\text{rank}}(a)) > g(\hat{y}_{\text{rank}}(b))$$
   Calibration rescales margins to a bounded interval, but cannot introduce sensitivity to candidate features that were never split upon during tree induction.

5. **Operational Decision**:
   - **Pointwise Regression** remains the primary model family for the PMIS single-compatibility-score contract in Deferred Acceptance (M3.2).
   - LambdaMART is partitioned into two distinct experimental tracks in M5.2:
     - `EXP-04a`: Candidate-Centric LambdaMART (`qid = candidate_id`). Evaluated as a candidate recommendation engine.
     - `EXP-04b`: Internship-Centric LambdaMART (`qid = internship_id`). Evaluated as an employer applicant screening tool.
     - Neither variant is eligible for single-score M3.2 allocation deployment unless explicitly benchmarked against the Pointwise primary model.

---

### 11.2 Sample-Weight Terminology, Kish Effective Sample Size & Regularization Dynamics

Milestone M5.1.2 corrected the conflation of raw weight sum ($\sum w_i$) with effective sample size:

1. **Definitions**:
   - **Total Weight Mass**: $W = \sum_{i=1}^N w_i$. This represents the total unnormalized gradient scaling mass.
   - **Kish Effective Sample Size**: Under unequal weighting, sampling variance increases by $1 + \text{CV}^2(w)$. The Kish effective sample size represents the equivalent number of independent, equally-weighted observations:
     $$N_{\text{eff}} = \frac{\left(\sum_{i=1}^N w_i\right)^2}{\sum_{i=1}^N w_i^2}$$

2. **Provenances and Effective Sample Sizes Across Experiments**:
   Canonical training set ($N_{\text{total}} = 24,545$: $N_{\text{synth}} = 17,711$ [72.16%], $N_{\text{llm}} = 6,834$ [27.84%]):

| Experiment | Configuration | Synthetic Weight $w_{\text{synth}}$ | LLM Weight $w_{\text{llm}}$ | Total Weight Mass $\sum w_i$ | Kish $N_{\text{eff}}$ | Kish % of Raw | Normalized $w_{\text{synth}}$ | Normalized $w_{\text{llm}}$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **EXP-06** | Synth-Only Diagnostic | 1.00 | 0.00 | 17,711.00 | **17,711.00** | 72.16% | 1.3859 | 0.0000 |
| **EXP-07** | LLM-Only Diagnostic | 0.00 | 1.00 | 6,834.00 | **6,834.00** | 27.84% | 0.0000 | 3.5916 |
| **EXP-01** | Equal Weighting (Baseline) | 1.00 | 1.00 | 24,545.00 | **24,545.00** | 100.00% | 1.0000 | 1.0000 |
| **EXP-08** | LLM Down-Weight 0.50 | 1.00 | 0.50 | 21,128.00 | **22,986.81** | **93.65%** | 1.1617 | 0.5809 |
| **EXP-09** | LLM Down-Weight 0.25 | 1.00 | 0.25 | 19,419.50 | **20,791.40** | **84.71%** | 1.2639 | 0.3160 |

3. **Model Regularization Dynamics**:
   - In gradient boosted decision trees (XGBoost / LightGBM), leaf weight optimization solves:
     $$w_j^* = -\frac{G_j}{H_j + \lambda} = -\frac{\sum_{i \in I_j} w_i g_i}{\sum_{i \in I_j} w_i h_i + \lambda}$$
   - When raw weights reduce total weight mass (e.g. from 24,545 to 21,128 in EXP-08), the effective regularization parameter $\lambda$ is amplified relative to the Hessian mass $H_j$, and `min_child_weight` (which checks $\sum_{i \in \text{leaf}} h_i \ge \text{threshold}$) prunes splits more aggressively.
   - **Policy**: Normalization of sample weights such that $\sum w_i = N$ preserves total Hessian mass across experiments, isolating the provenance relative-weight effect from global shrinkage. However, scikit-learn models (HuberRegressor, Ridge) treat sample weights differently; all models will document their specific sample-weight handling.

---

### 11.3 Latency Decoupling & Elimination of Utility Distortion

Milestone M5.1.2 eliminated the mathematical inconsistency between the experimental 50 $\mu s$/pair benchmark and the production 10,000 pairs/sec ($100 \mu s$/pair) batch SLA:

1. **Resolution of Discrepancy**:
   - The production batch SLA ($100 \mu s$/pair end-to-end) includes candidate loading, feature vectorized transformation, model inference, and output dictionary formatting.
   - The 50 $\mu s$/pair metric was an isolated micro-benchmark reference for raw single-pair in-memory inference.

2. **Pipeline Decoupling**:
   Latency measurement is formally decoupled into three non-overlapping components:
   $$T_{\text{total}} = T_{\text{preproc}} + T_{\text{infer}} + T_{\text{post}}$$
   Model selection benchmarks report pure inference latency ($T_{\text{infer}}$) separately from end-to-end pipeline latency ($T_{\text{total}}$).

3. **Removal from Scalar Utility Index**:
   - Including latency in a scalar index $J(\mathcal{M})$ distorted predictive model evaluation: a model with 0.999 NDCG could score lower than a 0.950 NDCG model simply due to thread scheduling noise or nanosecond differences.
   - Latency was removed from $J(\mathcal{M})$.
   - The four predictive components were re-allocated:
     $$J_{\text{reg}}(\mathcal{M}) = 0.40 \cdot U_{\text{cand}}(\mathcal{M}) + 0.30 \cdot U_{\text{int}}(\mathcal{M}) + 0.20 \cdot U_{\text{synth}}(\mathcal{M}) + 0.10 \cdot U_{\text{llm}}(\mathcal{M})$$
   - All five latency profiles (Single-Pair Warm, Single-Pair Cold, Small-Batch 100, Allocation Batch 1,000, Full-Catalog Batch 10,000) remain mandatory operational profiling requirements and will be analyzed via 2D/3D Pareto analysis (Latency vs NDCG@5).

---

### 11.4 Two-Track Model Selection Framework & Inapplicable Metric Policy

Milestone M5.1.2 established a two-track evaluation framework to prevent invalid cross-family metric comparisons:

1. **Two-Track Framework**:
   - **Track A (Pointwise Regression)**: Models outputting calibrated scores $\hat{y} \in [0, 100]$ (XGBoost, LightGBM, CatBoost, Ridge, Huber). Evaluated on both Ranking (NDCG, Precision) and Calibration/Error (RMSE, MAE).
   - **Track B (Directional Ranking / LambdaMART)**: Models outputting query-relative ranking margins. Evaluated on within-query ranking metrics (NDCG@5, Precision@5) for the respective query orientation.

2. **Policy for Inapplicable Metrics**:
   - Raw uncalibrated LambdaMART margins cannot be compared against regression models using RMSE or MAE. For uncalibrated LambdaMART models, RMSE and MAE are marked **`N/A - Inapplicable`** and excluded from utility computations.
   - For post-hoc calibrated LambdaMART, calibrated RMSE is reported separately but marked as secondary.

3. **Utility Normalization Anchors**:
   Linear min-max normalization anchors were formally justified based on baseline performance:
   - $U_{\text{cand}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{cand}} - 0.9500}{1.0000 - 0.9500}, 0, 1\right)$ (Baseline = 0.9932 $\to$ 0.864)
   - $U_{\text{int}} = \text{clip}\left(\frac{\text{NDCG@5}_{\text{int}} - 0.7000}{0.9000 - 0.7000}, 0, 1\right)$ (Baseline = 0.8687 $\to$ 0.844)
   - $U_{\text{synth}} = \text{clip}\left(\frac{3.0000 - \text{RMSE}_{\text{synth}}}{3.0000 - 1.0000}, 0, 1\right)$ (Baseline = 1.1397 $\to$ 0.930)
   - $U_{\text{llm}} = \text{clip}\left(\frac{10.0000 - \text{RMSE}_{\text{llm}}}{10.0000 - 5.0000}, 0, 1\right)$ (Baseline = 6.6103 $\to$ 0.678)
   - Composite utility serves strictly as a **secondary decision aid**. Final selection requires multi-dimensional **Pareto frontier analysis** across Candidate NDCG@5, Internship NDCG@5, and Inference Latency.

---

### 11.5 Complete 12-Feature Governance Taxonomy Table

Milestone M5.1.2 established the feature governance taxonomy for the 12 approved features from `src/preprocessing/preprocessor.py`:

| # | Feature Name | Dtype | Governance Category | Reason for Inclusion | Known Provenance & Distributional Risks | Targeted Ablation? | Expected Directional Relationship |
|:---:|:---|:---:|:---|:---|:---|:---:|:---|
| 1 | `skill_overlap_ratio` | `float32` | **Merit-Related** | Primary quantitative measure of technical qualification. | LLM cohort mean is lower ($0.197$) vs synthetic ($0.423$). | **No** (Core merit foundation) | **Positive**: Monotonically positive ($\partial \hat{y} / \partial x > 0$). |
| 2 | `education_tier_delta` | `float32` | **Merit-Related** | Captures educational tier readiness and qualification gap. | **Constant 0.0 in 100% of LLM records**. Varies only in synthetic. | **Yes** (Evaluated in full suite) | **Concave**: Peak at delta $0$ and $+1$; heavy penalty for delta $< 0$. |
| 3 | `is_education_eligible` | `float32` | **Merit-Related (Floor)** | Statutory educational tier floor ($\mathbb{I}[\text{Tier}_{\text{cand}} \ge \text{Tier}_{\text{floor}}]$). | **Constant 1.0 in 100% of LLM records**. High gain ($51.1\%$) in shallow trees. | **Yes** (`EXP-13` Target) | **Positive Step**: $1.0 \implies$ eligible; $0.0 \implies$ severe deficit. |
| 4 | `location_distance_km` | `float32` | **Contextual** | Quantifies commute friction and physical travel barriers. | **Bimodal**: 28.73% zero-km in LLM records; synthetic mean 421 km. | **Yes** (`EXP-12` & `EXP-14` Target) | **Negative**: Greater distance decreases compatibility. |
| 5 | `is_same_district` | `float32` | **Contextual** | Flags hyperlocal matches commutable without relocation. | **Constant 1.0 in 100% of LLM records**; only $1.2\%$ in synthetic cohort. | **No** (Local commuter anchor) | **Positive**: Same district yields highest logistical suitability. |
| 6 | `is_same_state` | `float32` | **Contextual** | Identifies intra-state regional opportunities. | **Constant 1.0 in 100% of LLM records**; only $7.1\%$ in synthetic cohort. | **No** | **Positive**: Intra-state preferred over interstate commutes. |
| 7 | `is_role_family_match` | `float32` | **Merit-Related** | Measures candidate declared role family affinity against sector. | 71.8% match in synthetic vs 40.2% in LLM records. | **No** (Core vocational signal) | **Positive**: Substantially boosts domain score. |
| 8 | `willing_to_relocate` | `float32` | **Contextual** | Essential behavioral moderator for regional commutes. | $35.4\%$ in synthetic vs $61.0\%$ in LLM records. | **No** (Key mobility moderator) | **Positive Moderator**: Buffers distance penalty for distant openings. |
| 9 | `experience_months` | `float32` | **Merit-Related** | Quantifies prior practical internship/vocational exposure. | **Inflated in LLM cohort** (mean 75.5 months, max 240 months). | **Yes** (Clipped at 36 months) | **Saturated Positive**: Modest gain for $0-24$ mos; flat beyond 36 mos. |
| 10 | `gpa_or_percentage` | `float32` | **Merit-Related** | Fine-grained differentiation for candidates with identical credentials.| **Constant 75.0% in 100% of LLM records**; median imputed on missing. | **No** | **Weakly Positive**: Higher academic standing modestly lifts score. |
| 11 | `is_remote` | `float32` | **Contextual** | Flags telecommuting roles where distance is neutralized. | Low frequency ($4.8\%$ of training pairs). | **No** | **Neutralizing Moderator**: Distance penalty nullified when True. |
| 12 | `total_openings` | `float32` | **Potentially Artifact-Prone** | Captures listing seat capacity and cohort size. | **Constant 2.0 in 100% of LLM records**; range 1–10 in synthetic. | **No** | **Flat / Weakly Negative**: Administrative capacity parameter. |

- **Permutation Importance Triggers**: Permutation importance drops exceeding 35% are formally defined as **review triggers**, not automatic rejections.
- **TreeSHAP Attributions**: Clarified as a diagnostic tool for identifying feature attribution profiles, not mathematical proof of universal monotonicity across unobserved domains.

---

### 11.6 Canonical Split Statistics Verification & Scope Resolution

Physical inspection and automated verification on the canonical Parquet files established:

1. **Exact Set Cardinalities**:
   - Total rows: $\text{Train} = 24,545$, $\text{Val} = 4,988$, $\text{Test} = 5,332$. (Total: $34,865$).
   - Distinct Candidates: $\text{Train} = 3,933$, $\text{Val} = 787$, $\text{Test} = 838$. (Total: $5,558$).
   - Distinct Internships: $\text{Train} = 3,164$, $\text{Val} = 2,164$, $\text{Test} = 2,158$. (Total: $3,298$).

2. **Resolution of the 1,677 vs 2,087 Discrepancy**:
   - **Pairwise 2-Way Overlap**: $|\text{Internships}_{\text{Train}} \cap \text{Internships}_{\text{Val}}| = \mathbf{2,087}$.
   - **Pairwise 2-Way Overlap**: $|\text{Internships}_{\text{Train}} \cap \text{Internships}_{\text{Test}}| = \mathbf{2,088}$.
   - **Pairwise 2-Way Overlap**: $|\text{Internships}_{\text{Val}} \cap \text{Internships}_{\text{Test}}| = \mathbf{1,690}$.
   - **3-Way Intersection**: $|\text{Internships}_{\text{Train}} \cap \text{Internships}_{\text{Val}} \cap \text{Internships}_{\text{Test}}| = \mathbf{1,677}$.
   - **Conclusion**: Both numbers are mathematically correct under their respective scopes. 2,087 is the pairwise Train–Val overlap relevant to validation generalisation; 1,677 is the 3-way intersection across all three partitions.

3. **Candidate Disjointness Verification**:
   - $|\text{Candidates}_{\text{Train}} \cap \text{Candidates}_{\text{Val}}| = \mathbf{0}$.
   - $|\text{Candidates}_{\text{Train}} \cap \text{Candidates}_{\text{Test}}| = \mathbf{0}$.
   - $|\text{Candidates}_{\text{Val}} \cap \text{Candidates}_{\text{Test}}| = \mathbf{0}$.
   - The canonical splits strictly guarantee zero candidate data leakage across all partitions.

---

### 11.7 Synthesis of Deliverables & Governance Compliance

All design documentation has been fully reconciled and updated:
1. [`docs/FINAL_MODEL_DESIGN.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_DESIGN.md)
2. [`docs/FINAL_MODEL_EXPERIMENT_PLAN.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_EXPERIMENT_PLAN.md)
3. [`docs/FINAL_MODEL_SELECTION_CRITERIA.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_SELECTION_CRITERIA.md)
4. [`docs/FINAL_MODEL_FEATURE_GOVERNANCE.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_FEATURE_GOVERNANCE.md)
5. [`docs/FINAL_MODEL_EVALUATION_PROTOCOL.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_EVALUATION_PROTOCOL.md)
6. [`docs/FINAL_MODEL_DESIGN_REVIEW.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/FINAL_MODEL_DESIGN_REVIEW.md)
7. [`ROADMAP.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/ROADMAP.md)

---

## 12. M5.1.3 Reconciliation Results

Milestone M5.1.3 conducted an independent, read-only audit to resolve remaining feature schema, split integrity, and experiment matrix inconsistencies prior to Milestone M5.2 execution:

### 12.1 Task 1: Authoritative Feature Schema Reconciliation
- **Physical Preprocessor Authority**: `src/preprocessing/preprocessor.py` defines `APPROVED_FEATURE_COLUMNS`.
- **Pretraining Audit & Baseline Verification**: M5.0 audit and serialized baseline models (`models/baseline/xgboost_model.json`, `experiments/optimization/OPT-01-BEST-TUNED/model.json`) confirm that all 12 model features have remained 100% identical since Milestone M2.
- **Resolution of Conceptual Descriptors**: The abstract descriptors from the M5.1.2 prompt (`skill_overlap_score`, `location_match`, `candidate_gpa`, etc.) were formally reconciled to their exact physical column names (`skill_overlap_ratio`, `location_distance_km`, `gpa_or_percentage`, etc.). Three unapproved conceptual placeholders (`sector_growth_score`, `internship_stipend`, `candidate_skills_count`) that do not exist in the preprocessor or canonical dataset were explicitly identified and excluded.
- **Zero Preprocessor Alterations**: The preprocessor source code and canonical feature schemas remain completely untouched.

### 12.2 Task 2: Canonical Split Integrity & Discrepancy Resolution
- **Physical Split Files Audited**:
  - `data/processed/canonical/splits/train_pairs.parquet` (24,545 rows, 771,614 bytes, SHA-256: `40b1faa7...`)
  - `data/processed/canonical/splits/val_pairs.parquet` (4,988 rows, 184,502 bytes, SHA-256: `d830c3b3...`)
  - `data/processed/canonical/splits/test_pairs.parquet` (5,332 rows, 194,121 bytes, SHA-256: `04db18a9...`)
  - **Sum of Rows**: $24,545 + 4,988 + 5,332 = \mathbf{34,865}$ (100% closure with `candidate_internship_pairs.parquet`).
  - **Candidate Disjointness**: Verified strictly 0 overlap across all pairwise intersections ($\text{Train} \cap \text{Val} = 0, \text{Train} \cap \text{Test} = 0, \text{Val} \cap \text{Test} = 0$).
  - **Pair-Key Uniqueness**: Both `pair_id` and composite `(candidate_id, internship_id)` are 100% unique across all three files.
- **Split Count Discrepancy Clarification**:
  The figures **24,545 / 4,988 / 5,332** are the genuine, physical canonical split counts. The figures 24,545 / 6,867 / 6,868 reported in M5.1.2 review documentation were an unverified theoretical calculation from a proposed 64/18/18 split of a hypothetical 38,280-row pool. No dataset or file with 6,867 or 6,868 rows exists anywhere in the repository.

### 12.3 Task 3: Publication of the Exact 11-Experiment Matrix
- **Canonical vs Operational Accounting**: Exactly **11 canonical experiment IDs** (`EXP-01` through `EXP-11`). `EXP-04` comprises **two operational directional ranking runs** (`EXP-04a` for candidate queries, `EXP-04b` for internship queries) to respect the within-query invariance theorem, producing **12 distinct trials**.
- **Pointwise Primary Mandate**: Pointwise regression models output continuous calibrated scores $\hat{y} \in [0, 100]$ and serve as the primary candidates for the single-score M3.2 Deferred Acceptance contract. LambdaMART models are strictly ranking benchmarks.
- **Dataset Immutability**: All provenance experiments (`EXP-06` to `EXP-09`) adjust sample gradient weights ($w_{\text{synth}}, w_{\text{llm}}$) without altering canonical datasets, splits, or labels.

---

## 13. M5.1.4 Final Experiment Specification Clarifications

Milestone M5.1.4 resolved all remaining technical and operational ambiguities prior to M5.2 training execution:

### 13.1 Required-Skill Coverage Terminology
The feature `skill_overlap_ratio` is mathematically:
$$\text{skill\_overlap\_ratio} = \frac{|\text{candidate\_skills} \cap \text{internship\_required\_skills}|}{\max(1, |\text{internship\_required\_skills}|)}$$
It measures **Required-Skill Coverage** (or recall/containment of mandatory prerequisites), **NOT symmetric Jaccard similarity** ($\frac{|A \cap B|}{|A \cup B|}$). Jaccard similarity divides by the union of candidate and listing skills, penalizing candidates with diverse, non-required capabilities. Required-skill coverage evaluates strictly what proportion of the listing's mandatory prerequisites the candidate fulfills. The physical feature name, values, and preprocessor implementation remain 100% immutable.

### 13.2 Exact Partition Construction for `EXP-10` and `EXP-11`
- **Permitted Pair Universe**: Formed exclusively from canonical `train_pairs.parquet` ($24,545$) and `val_pairs.parquet` ($4,988$), yielding exactly **29,533 pairs** (4,720 distinct candidates, 3,241 distinct internships). The canonical test set `test_pairs.parquet` ($5,332$ pairs) is **strictly quarantined and excluded**.
- **EXP-10 (Internship-Disjoint)**: Random seed 42. Grouped 80/20 split across 3,241 unique internships:
  - Train: 23,744 pairs (2,592 unique internships, 4,668 unique candidates).
  - Val: 5,789 pairs (649 unique internships, 3,033 unique candidates).
  - Verified: $|\text{Int}_{\text{Train}} \cap \text{Int}_{\text{Val}}| = \mathbf{0}$.
- **EXP-11 (Bipartite Block-Disjoint)**: Random seed 42. Disjoint candidate partition (80/20: 3,776 cands A, 944 cands B) and disjoint internship partition (80/20: 2,592 ints A, 649 ints B):
  - Train Block ($C_A \times I_A$): 19,050 pairs (3,734 active cands, 2,500 active ints).
  - Val Block ($C_B \times I_B$): 1,151 pairs (626 active cands, 453 active ints).
  - Off-diagonal cross pairs (9,332 pairs) are discarded.
  - Verified: $|\text{Cand}_{\text{Train}} \cap \text{Cand}_{\text{Val}}| = \mathbf{0}$ AND $|\text{Int}_{\text{Train}} \cap \text{Int}_{\text{Val}}| = \mathbf{0}$.
- **Generalization vs Stability**: Both experiments measure empirical out-of-distribution generalisation, not formal Gale–Shapley stability guarantees. Deferred Acceptance stability depends on choice-function assumptions (substitutability and law of aggregate demand). While M3.2 and M4 produced zero observed blocking pairs in evaluated PMIS benchmark markets, finite empirical testing does not establish universal mathematical stability across arbitrary hypothetical domains.
- **Validation Independence Limitation**: Because canonical validation data is pooled into the universe $\mathcal{U}_{\text{exp}}$, EXP-10 and EXP-11 validation results are not fully independent of earlier model selection. Evaluated models must be completely frozen beforehand, and results must not be used for retroactive tuning.

### 13.3 Unambiguous LambdaMART Specification (`EXP-04a` & `EXP-04b`)
- **Authoritative Library & Class**: Strictly **LightGBM's `lightgbm.LGBMRanker`** (`objective="lambdarank"`). Only this single implementation is evaluated per orientation, fixing the trial count at **12 operational trials** across the **11 canonical experiment IDs**.
- **Relevance Transformation**: $r = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right) \in \{0, 1, \dots, 10\}$.
- **Singleton Handling**: Queries with $|q| < 2$ are pruned from training data (zero gradient) and filtered in validation.
- **Tie Handling**: Tied relevance ($r_i = r_j$) produces $\lambda_{ij} = 0$. Evaluator tie-breaking uses `CRC32(candidate_id || internship_id)`.
- **Early Stopping**: Monitored on validation NDCG@5 (`eval_metric="ndcg"`, `eval_at=[5]`, `early_stopping_rounds=30`).

### 13.4 Exact `EXP-05` Selection Procedure
- The best regressor family $\mathcal{M}^* \in \{\text{EXP-01, EXP-02, EXP-03}\}$ is selected **strictly based on validation Candidate NDCG@5 on canonical `val_pairs.parquet`** (with secondary tie-breakers: Internship NDCG@5, Overall Val RMSE, inference latency).
- The frozen test set `test_pairs.parquet` is **strictly quarantined and NEVER used to choose model family or loss**.
- The winning family $\mathcal{M}^*$ is trained with Robust Huber Loss ($\delta = 3.0$) on canonical train data ($w=1.0, 1.0$) as **`EXP-05`** and compared directly against its squared-error parent.

### 13.5 Methodological Boundaries & Absence of Human Ground Truth
- **Synthetic RMSE**: Measures mathematical reconstruction of the deterministic synthetic generation formula.
- **LLM RMSE**: Measures empirical agreement with LLM heuristic pseudo-labels.
- **Ranking Metrics (NDCG@5, Precision@5)**: Measure alignment with rankings induced by available proxy labels.
- **No Proof of Real-World Suitability**: These metrics **do not independently establish** real-world workplace competence, intern retention, employer satisfaction, social fairness, or statutory policy compliance.
- **Absence of Human-Verified Ground Truth**: 0.0% human-verified ground-truth outcome labels exist in the dataset; all models are trained and benchmarked entirely on synthetic/heuristic pseudo-labels.

---

## 14. M5.1.5 Final Validation Independence, Stability-Claim Corrections & Implementation Checklist

Milestone M5.1.5 finalizes all evaluation independence guidelines, algorithmic stability language, and implementation assertions prior to Milestone M5.2:

### 14.1 EXP-10 and EXP-11 Validation Independence Clarification
- **Permitted Pair Universe ($\mathcal{U}_{\text{exp}}$)**: Combines canonical train ($24,545$) and validation ($4,988$) records ($N=29,533$).
- **Non-Independence of Earlier Selection**: Because canonical validation was already utilized to select the winning architecture family in `EXP-01` to `EXP-03`, select the Huber loss in `EXP-05`, and evaluate provenance weights in `EXP-08`/`EXP-09`, validation results in `EXP-10` and `EXP-11` **are not fully independent of earlier model selection decisions**.
- **Role as Supplementary Diagnostics**: `EXP-10` and `EXP-11` serve strictly as supplementary generalization diagnostics, not independent final performance estimates.
- **Pre-Freezing Mandate**: The selected model configuration must be completely frozen before evaluating these experiments.
- **Prohibition on Retroactive Modification**: Results from `EXP-10` and `EXP-11` **must never be used** to retroactively choose model families, alter sample weights, or tune hyperparameters.
- **Independent Generalization Estimation**: To obtain an independent generalization estimate across market partitions, nested cross-validation or a separately reserved development split would be required. The canonical test set `test_pairs.parquet` remains strictly quarantined for Milestone M5.4.

### 14.2 Precise Algorithmic Stability Language
- Deferred Acceptance stability strictly depends on the satisfaction of choice-function assumptions (substitutability and the law of aggregate demand).
- The M3.2 quota-aware mechanism produced **zero observed blocking pairs in the evaluated canonical scenarios**.
- Milestone M4 verified **zero observed blocking pairs across evaluated PMIS benchmark markets**.
- **Finite empirical testing does not establish universal substitutability or a general mathematical stability guarantee**.
- Any universal claim requires a formal mathematical proof of the relevant choice-function properties over the intended domain. Inaccurate compatibility predictions on unseen listings may alter relative candidate preferences, but evaluated stability within benchmark markets is documented strictly as observed results.

### 14.3 M5.2 LambdaMART Implementation-Verification Checklist
Prior to executing `EXP-04a` and `EXP-04b` in Milestone M5.2, the training harness must verify:
1. **Query Sorting**: Rows sorted contiguously by query ID (`candidate_id` for `EXP-04a`, `internship_id` for `EXP-04b`).
2. **Contiguous Group Sizes**: Group vectors $g_{\text{train}}$ and $g_{\text{val}}$ correspond exactly to contiguous query row counts.
3. **Identical Relevance Transformation**: Identical mapping $r = \text{clip}\left(\left\lfloor \frac{y}{10} \right\rfloor, 0, 10\right)$ applied to train and validation.
4. **Consistent Singleton Pruning**: All singleton query groups ($|q| < 2$) pruned from training; handled consistently in validation.
5. **Valid Validation Query Groups**: Validation NDCG@5 computed strictly over query groups with $\ge 2$ pairs.
6. **Orientation-Specific Early Stopping**: `EXP-04a` monitors candidate NDCG@5; `EXP-04b` monitors internship NDCG@5.
7. **Tied Relevance Gradient Isolation**: Pairs with identical relevance ($r_i = r_j$) contribute zero preference gradient ($\lambda_{ij} = 0$), while other unequal-relevance pairs in the same query remain eligible for pairwise loss calculation.

---

> [!IMPORTANT]
> **Milestone M5.1.5 Complete — Hard Stop**:
> All technical specifications, mathematical definitions, partition construction algorithms, and evaluation boundaries are formalized. No models have been trained or tuned. Canonical datasets, splits, and baseline models remain completely untouched.
> **We await user review and explicit approval to commence Milestone M5.2: Final Compatibility Model Development & Training.**
