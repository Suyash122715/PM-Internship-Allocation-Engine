# PMIS — Final Compatibility Model Evaluation Protocol
## Formal Mathematical Formulations, Ranking Semantics, Latency Harness, and Explainability Protocol

> **Document ID**: `docs/FINAL_MODEL_EVALUATION_PROTOCOL.md`  
> **Project**: AI-Based Smart Allocation Engine for PM Internship Scheme (PMIS)  
> **SIH Problem Statement**: SIH25033  
> **Milestone**: M5.1 (Model Design — Part 5)  
> **Date**: November 2026  
> **Status**: APPROVED EVALUATION PROTOCOL — PRODUCTION BINDING  

---

## 1. Overview & Protocol Objectives

This document establishes the binding evaluation methodology, mathematical formulations, ranking group definitions, deterministic tie-breaking rules, latency benchmarking harness, and explainability standards for Milestones M5.2 through M5.4.

### Protocol Principles:
1. **Mathematical Rigor**: All metrics must be computed from explicit mathematical formulas, eliminating ambiguities across libraries.
2. **Deterministic Unbiased Tie-Breaking**: Tied predictions must be broken using pseudo-random cryptographic hashes to prevent input row-order leakage.
3. **Dual-Sided Ranking Evaluation**: Metrics are evaluated from both the **candidate-centric** (opportunity choice) and **internship-centric** (applicant priority) perspectives.
4. **Mandatory Provenance Stratification**: All metrics must be reported separately for the pooled validation set, the synthetic cohort, and the LLM heuristic cohort.
5. **Strict Test Set Quarantine**: The canonical test partition (`test_pairs.parquet`) remains untouched until M5.4.

---

## 2. Mathematical Metric Formulations

### 2.1 Pointwise Continuous Regression Metrics

Let $N$ denote the number of evaluated pairs, $y_i$ denote the true composite score, and $\hat{y}_i$ denote the predicted score.

#### 1. Root Mean Squared Error (RMSE)
$$\text{RMSE} = \sqrt{\frac{1}{N} \sum_{i=1}^N (y_i - \hat{y}_i)^2}$$

#### 2. Mean Absolute Error (MAE)
$$\text{MAE} = \frac{1}{N} \sum_{i=1}^N |y_i - \hat{y}_i|$$

#### 3. Coefficient of Determination ($R^2$)
$$R^2 = 1 - \frac{\sum_{i=1}^N (y_i - \hat{y}_i)^2}{\sum_{i=1}^N (y_i - \bar{y})^2}, \quad \bar{y} = \frac{1}{N} \sum_{i=1}^N y_i$$

#### 4. Median Absolute Error & Max Error
$$\text{MedAE} = \text{median}(|y_1 - \hat{y}_1|, \dots, |y_N - \hat{y}_N|), \quad \text{MaxError} = \max_{i} |y_i - \hat{y}_i|$$

---

### 2.2 Candidate-Centric Ranking Metrics

Candidate-centric evaluation assesses how effectively the compatibility model orders internship opportunities for an individual candidate $c \in \mathcal{C}$.

#### Grouping Definition:
Pairs are grouped by `candidate_id`. Let $\mathcal{J}_c$ denote the set of internship pairs available for candidate $c$, with group size $n_c = |\mathcal{J}_c|$.
- **Eligibility Filter**: Candidates with $n_c < 2$ are excluded from ranking evaluation, as ordering a single item is mathematically trivial ($\text{NDCG} \equiv 1.0$).
- **Subgroup Filtering**: Metrics are computed across all candidates with $n_c \ge 2$, and separately for candidates with rich choice sets ($n_c \ge 5$, designated `gte5`).

#### 1. Discounted Cumulative Gain (DCG@K)
Within candidate $c$'s group, let the pairs be sorted in descending order of predicted score $\hat{y}$. Let $y_{(r)}$ denote the true composite score of the item placed at predicted rank $r \in \{1, \dots, K\}$.
$$\text{DCG@K}(c) = \sum_{r=1}^{\min(K, n_c)} \frac{y_{(r)}}{\log_2(r + 1)}$$

#### 2. Ideal Discounted Cumulative Gain (IDCG@K)
IDCG is computed by sorting candidate $c$'s true composite scores in descending order ($y^*_{(1)} \ge y^*_{(2)} \ge \dots$):
$$\text{IDCG@K}(c) = \sum_{r=1}^{\min(K, n_c)} \frac{y^*_{(r)}}{\log_2(r + 1)}$$

#### 3. Normalized Discounted Cumulative Gain (NDCG@K)
$$\text{NDCG@K}(c) = \begin{cases} 1.0 & \text{if } \text{IDCG@K}(c) \le 0 \\ \frac{\text{DCG@K}(c)}{\text{IDCG@K}(c)} & \text{otherwise} \end{cases}$$
Cohort-wide NDCG@K is the unweighted macro-average:
$$\overline{\text{NDCG@K}} = \frac{1}{|\mathcal{C}_{\text{eval}}|} \sum_{c \in \mathcal{C}_{\text{eval}}} \text{NDCG@K}(c)$$

#### 4. Precision@K and Recall@K (Binary Relevance at $y \ge 50.0$)
Binary relevance is defined by the statutory compatibility threshold:
$$\text{rel}(y) = \mathbb{I}[y \ge 50.0]$$
- **Precision@K**: Fraction of top-$K$ predicted internships that meet the compatibility threshold:
  $$\text{Precision@K}(c) = \frac{1}{\min(K, n_c)} \sum_{r=1}^{\min(K, n_c)} \text{rel}(y_{(r)})$$
- **Recall@K**: Fraction of candidate $c$'s total relevant internships captured in top-$K$:
  $$\text{Recall@K}(c) = \begin{cases} 1.0 & \text{if } \sum_{j \in \mathcal{J}_c} \text{rel}(y_j) = 0 \\ \frac{\sum_{r=1}^{\min(K, n_c)} \text{rel}(y_{(r)})}{\sum_{j \in \mathcal{J}_c} \text{rel}(y_j)} & \text{otherwise} \end{cases}$$

#### 5. Intra-Candidate Spearman Rank Correlation ($\rho$)
$$\rho_c = 1 - \frac{6 \sum_{j \in \mathcal{J}_c} (R_{\text{pred}}(j) - R_{\text{true}}(j))^2}{n_c (n_c^2 - 1)}$$

---

### 2.3 Internship-Centric Ranking Metrics

Internship-centric evaluation assesses how effectively the compatibility score orders candidate applicants $c \in \mathcal{C}_j$ for employer listing $j \in \mathcal{J}$.

#### Grouping Definition:
Pairs are grouped by `internship_id`. Let $\mathcal{C}_j$ denote the applicant pool for internship $j$, with size $m_j = |\mathcal{C}_j|$.
- **Eligibility Filter**: Internships with $m_j < 2$ applicants are excluded from ranking evaluation.
- Metrics ($\text{NDCG@K}_{\text{int}}$, $\text{Precision@K}_{\text{int}}$, $\text{Spearman}_{\text{int}}$) are computed analogously by sorting applicants in descending order of predicted score $\hat{y}$ within each internship group.

---

### 2.4 Deterministic Pseudo-Random Tie-Breaking Protocol

When a baseline or regularized model produces identical predicted scores for multiple pairs within a group (e.g. Dummy model predicting 60.25 for all pairs), a standard Python `sort` retains the input row order. This causes **row-order leakage**, artificially inflating ranking metrics if the dataset is ordered by true score.

To eliminate this artifact, all sorting operations must apply a **deterministic pseudo-random tie-breaker** based on CRC32 hashing:

```python
import zlib

def compute_tie_breaker(pair_id: str, seed: int = 42) -> float:
    key = f"{pair_id}_tie_{seed}".encode("utf-8")
    return float(zlib.crc32(key)) / (2**32)

# Multi-key sort: Primary = predicted_score DESC, Secondary = tie_breaker ASC
sorted_df = group.sort_values(
    by=["predicted_score", "_tie_breaker"], 
    ascending=[False, True]
)
```
- **Proof of Neutrality**: Because `pair_id` is an arbitrary hash key independent of candidate traits or labels, the tie-breaker acts as a true uniform random draw $\mathcal{U}[0, 1)$ that is 100% reproducible across machines.

---

## 3. Mandatory Provenance-Stratified Reporting Matrix

To prevent synthetic formula memorization from masking qualitative assessment failures, every evaluation in M5.2 and M5.3 must generate metrics for **three distinct evaluation populations**:

```
Evaluation Reporting Taxonomy:
├── 1. Pooled Validation Set (4,988 records)       <-- Macro system performance
├── 2. Synthetic PMIS Cohort (3,538 records, 71%)   <-- Core rule & eligibility precision
└── 3. LLM Heuristic Cohort (1,450 records, 29%)    <-- Qualitative robustness diagnostic
```

| Reporting Section | Required Metrics | Passing Standard (M5.3 Gate) |
|:---|:---|:---:|
| **Pooled Validation** | RMSE, MAE, $R^2$, Cand NDCG@5, Int NDCG@5, Cand Precision@5 | Overall candidate ranking $\ge 0.9900$ |
| **Synthetic Subset** | RMSE, MAE, $R^2$, Cand NDCG@5, Int NDCG@5 | Synthetic $\text{RMSE} \le 1.5000$ |
| **LLM Heuristic Subset** | RMSE, MAE, $R^2$, Cand NDCG@5, Int NDCG@5 | LLM $\text{RMSE} \le 6.7000$ |

---

## 4. Latency Benchmarking Protocol & Measurement Harness

### 4.1 Operational Measurement Profiles

Inference latency will be comprehensively measured across five distinct operational profiles. Crucially, **no rigid Go/No-Go latency cutoffs are imposed prior to empirical measurement**. Instead, realistic deployment targets are defined separately from experimental observations:

| Benchmark Profile | Input Batch Size ($B$) | Target Operational Context | Primary Metric Units | Experimental Target (Observation) | Production Deployment SLA |
|:---|:---:|:---|:---|:---:|:---|
| **Profile 1: Single Pair** | $B = 1$ | Real-time candidate profile editing preview | Microseconds ($\mu s$) / pair | Diagnostic baseline | $\le 50\text{ms}$ total end-to-end |
| **Profile 2: Batch Pair** | $B = 1024$ | Bulk pair evaluation & pre-matching caching | Milliseconds (ms) & Throughput | Diagnostic efficiency | $\ge 10,000$ pairs / sec |
| **Profile 3: Candidate Top-50** | $B = 50$ | Real-time candidate opportunity feed (ranking 50 jobs) | Milliseconds (ms) / candidate | Target $\le 5.0\text{ms}$ inference | $\le 150\text{ms}$ UI response |
| **Profile 4: Internship Top-500** | $B = 500$ | Employer applicant review dashboard (ranking 500 cands) | Milliseconds (ms) / listing | Target $\le 20.0\text{ms}$ inference | $\le 500\text{ms}$ UI response |
| **Profile 5: Full Market Round** | $N = 50,000$ | Complete batch scoring of market prior to M3.2 DA run | Seconds (s) / full market | Target $\le 5.0\text{s}$ total | $\le 60\text{s}$ offline batch window |

### 4.2 Decoupling Pipeline Latency Components

To ensure precise bottleneck identification, the latency benchmarking harness explicitly separates:
1. **$T_{\text{preprocess}}$**: Data assembly, candidate-internship merging, missing value imputation, and feature extraction from raw dicts/DataFrames to float32 matrix $X$.
2. **$T_{\text{inference}}$**: Pure model booster forward pass ($y_{\text{raw}} = \text{Model.predict}(X)$).
3. **$T_{\text{postprocess}}$**: Clamping scores to $[0.0, 100.0]$, applying tie-breakers, and sorting/ranking.
4. **$T_{\text{total}}$**: $T_{\text{total}} = T_{\text{preprocess}} + T_{\text{inference}} + T_{\text{postprocess}}$.

### 4.3 Standardized Benchmarking Environment & Harness

#### Software & Hardware Specification:
- **Operating System**: Windows (Host).
- **Execution Environment**: Python 3.12.6, PyTorch 2.6.0+cu124, XGBoost 3.4.1, LightGBM, CatBoost.
- **Hardware Profile**: Evaluated on host CPU (multi-threaded, reported clock speed) and host NVIDIA GPU (CUDA 12.4).
- **Measurement Protocol**: 10 warm-up runs (to prime CPU caches, thread pools, and CUDA contexts), followed by 50 timed iterations using `time.perf_counter()`.

```python
import time
import numpy as np

def benchmark_inference_latency(model, X_sample, n_warmup=10, n_iter=50):
    """
    Standardized latency benchmarking harness with warm-up and multi-percentile tracking.
    """
    # Step 1: Warm-up phase (primes CPU caches, thread pools, and JIT/CUDA kernels)
    for _ in range(n_warmup):
        _ = model.predict(X_sample)
    
    # Step 2: Timed execution phase
    timings = []
    for _ in range(n_iter):
        t0 = time.perf_counter()
        _ = model.predict(X_sample)
        t1 = time.perf_counter()
        timings.append((t1 - t0) * 1000.0)  # Convert to milliseconds
    
    timings = np.array(timings)
    batch_size = len(X_sample)
    mean_ms = float(np.mean(timings))
    
    return {
        "batch_size": batch_size,
        "mean_ms": mean_ms,
        "std_ms": float(np.std(timings)),
        "p50_ms": float(np.percentile(timings, 50)),
        "p90_ms": float(np.percentile(timings, 90)),
        "p95_ms": float(np.percentile(timings, 95)),
        "p99_ms": float(np.percentile(timings, 99)),
        "per_pair_us": float((mean_ms / batch_size) * 1000.0),
        "throughput_pairs_per_sec": float(batch_size / (mean_ms / 1000.0))
    }
```

---

## 5. Explainability & Multi-Method Feature Dependence Protocol

### 5.1 Global TreeSHAP Attribution Analysis
- **Tool**: `shap.TreeExplainer(model)` on the validation feature matrix ($X_{\text{val}}$).
- **Outputs**:
  1. **Global Summary Beeswarm Plot**: Illustrates feature contribution directionality across all 4,988 pairs.
  2. **Mean Absolute SHAP Bar Chart**: Ranks features by average marginal impact:
     $$\overline{|\phi_j|} = \frac{1}{N} \sum_{i=1}^N |\phi_{ij}|$$
  3. **Directionality Verification**: Confirm that `location_distance_km` has negative attribution for high distances, and `skill_overlap_ratio` has strictly positive attribution for high overlaps.

### 5.2 Local Candidate–Internship Attribution Narrative
For any pair $(c_i, j_k)$, TreeSHAP decomposes the predicted score into additive contributions:
$$S(c_i, j_k) = \phi_0 + \sum_{f=1}^{12} \phi_{f}(c_i, j_k)$$
where $\phi_0$ is the base expected value, and $\phi_f$ is feature $f$'s Shapley value.
- **Narrative Template**:
  The system outputs an automated explanation detailing:
  - Top 3 positive contributors (e.g. "+14.2 pts from High Skill Overlap (85%)").
  - Top 2 negative detractors (e.g. "-8.5 pts from Inter-District Commute (450km)").

### 5.3 Multi-Method Feature Dependence Protocol

To execute the diagnostic audit defined in `docs/FINAL_MODEL_SELECTION_CRITERIA.md`:
1. **Permutation Feature Importance on Validation Set**:
   For each feature $f \in \{1, \dots, 12\}$, shuffle column $f$ across validation rows 10 times with seed 42 and compute the average increase in validation RMSE:
   $$\text{PFI}(f) = \frac{1}{10} \sum_{k=1}^{10} \left[ \text{RMSE}(X_{\text{perm}(f, k)}, y) - \text{RMSE}(X, y) \right]$$
   Features with $\text{PFI}(f) \le 0$ are non-informative or redundant.
2. **Ablation Degradation Analysis**:
   Train benchmark models with `location_distance_km` removed and with `is_education_eligible` removed, reporting:
   $$\Delta \text{NDCG@5} = \text{NDCG@5}_{\text{ablated}} - \text{NDCG@5}_{\text{full}}$$
   $$\Delta \text{RMSE} = \text{RMSE}_{\text{ablated}} - \text{RMSE}_{\text{full}}$$
3. **Automated Suspicious Dependence Warning**:
   Flag any model where a non-merit feature accounts for $> 30\%$ of total permutation importance or where ablation of distance drops candidate NDCG@5 by $> 0.05$.

---

## 6. Test Set Quarantine Protocol

1. **Physical Isolation**: `data/processed/canonical/splits/test_pairs.parquet` must remain strictly quarantined during M5.1, M5.2, and M5.3.
2. **Access Prohibition**: Any script in `experiments/` or `src/` that accesses `test_pairs.parquet` prior to Milestone M5.4 will be flagged as an immediate integrity violation.
3. **M5.4 Single-Pass Execution**: In M5.4, the final frozen model selected in M5.3 will be evaluated **exactly once** on the test set to produce the official unvarnished benchmark metrics.

---

## 7. Evaluation Interpretation Limitations & Absence of Ground Truth

All evaluators and reviewers must interpret benchmark metrics under the following foundational constraints:

1. **Synthetic Cohort RMSE**:
   Measures pure numerical reconstruction accuracy of the deterministic 4-component synthetic label generator ($0.40 \times \text{skill} + 0.25 \times \text{education} + 0.20 \times \text{location} + 0.15 \times \text{domain}$). A low RMSE on this cohort indicates faithful recovery of simulated linear and piecewise rules, not necessarily real-world human judgment.
2. **LLM Cohort RMSE**:
   Measures empirical statistical agreement with qualitative LLM heuristic pseudo-labels. Because the LLM cohort exhibits degenerate constant features (7 out of 12 features collapsed to single values), lower LLM error reflects alignment with text-prompted heuristics under extreme covariate restriction.
3. **Ranking Metrics (NDCG@5, Precision@5)**:
   Measure ranking consistency relative to the ordering induced by the available labels (synthetic + LLM). The available labels act as empirical training proxies.
4. **No Real-World Suitability or Compliance Proof**:
   High validation NDCG@5 or low RMSE **does not independently establish**:
   - Real-world candidate workplace competence, job retention, or internship success.
   - Employer satisfaction with allocated candidates.
   - Constitutional social fairness or statutory policy compliance.
5. **Absolute Absence of Human Ground Truth**:
   The PMIS canonical dataset contains **0.0% human-verified ground-truth internship outcome labels**. All models developed and evaluated across Milestones M5.0 through M5.4 operate entirely on synthetic and LLM-assisted pseudo-labels. Policy and affirmative action governance reside exclusively in the Level 1 statutory eligibility rules and the Level 3 Gale-Shapley Deferred Acceptance quota engine.

---

> [!IMPORTANT]
> **Evaluation Protocol Approved**:
> This document establishes the binding mathematical definitions, ranking groups, latency harness, and explainability standards for all subsequent M5 milestones.
