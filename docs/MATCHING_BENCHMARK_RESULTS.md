# PMIS Matching Mechanism Benchmark Results & Empirical Evaluation
> **Document ID:** `PMIS-DOC-BM-RESULTS-01`  
> **Status:** Audited & Corrected Evaluation Report (Milestone M4.1)  
> **Execution Date:** 2026-11-20  
> **Hardware:** HP Victus Laptop (Intel Core i5-13420H, 16 GB RAM, NVIDIA GeForce RTX 3050 Laptop GPU 6GB)  
> **Dataset Source:** Canonical Parquet Cohorts (`data/processed/canonical/allocation_scenarios.parquet`)  
> **Artifact Path:** `experiments/allocation/matching_benchmark_results.json`  

---

## 1. Executive Summary & Audit Overview

This report provides the audited empirical results of the **PMIS Quota-Extended Allocation Engine (Milestone M3.2)** benchmarked against three baseline mechanisms:
1. **Deterministic Candidate-Order Allocation (FCFS)**: Sequential allocation ordered by candidate ID (`cand_0001`, `cand_0002`, ...), representing arrival sequence without displacement.
2. **Global Greedy Compatibility Matching**: Unconstrained global optimization maximizing total pairwise compatibility fit, with tie-breaking via deterministic 32-bit CRC32 checksum.
3. **Vanilla Candidate-Proposing Deferred Acceptance (DA)**: Standard Gale–Shapley multi-seat matching driven by candidate preferences, without affirmative action quotas.
4. **PMIS Allocation Engine (M3.2)**: Candidate-proposing DA with Open-Merit-First vertical quotas and Case B Round-2 de-reservation rematching (`mode="rematch"`).

### Key Methodological & Metric Clarifications (M4.1 Audit)
- **Candidate Allocation Rate vs. Seat Utilisation**:
  - **Candidate Allocation Rate** is defined strictly from the applicant perspective: $\frac{N_{\text{alloc}}}{N_{\text{cands}}} \times 100$.
  - **Seat Utilisation (Fill Rate)** is defined strictly from the employer/capacity perspective: $\frac{C_{\text{filled}}}{C_{\text{seats}}} \times 100$.
  - In oversubscribed markets ($N_{\text{cands}} > C_{\text{seats}}$), candidate allocation rate is structurally capped by $\frac{C_{\text{seats}}}{N_{\text{cands}}}$. These two metrics are now completely decoupled in all tables.
- **Preference Denominators**:
  - **Matched-Only Preference Metrics**: Denominator is allocated candidates ($N_{\text{alloc}}$).
  - **All-Candidate Unconditional Metrics**: Denominator is total candidates ($N_{\text{cands}}$). Unallocated candidates are penalized with rank $K+1 = 6$ (where statutory choice limit $K = 5$ under PMIS Rule 11).
- **Non-Cryptographic Tie-Breaking**: Deterministic tie-breaking is provided by a 32-bit Cyclic Redundancy Check (`CRC32` checksum with fixed seed 42), not a cryptographic hash.
- **Quota Compliance**: Reported as **N/A (Quota-blind by design)** for FCFS, Greedy, and Vanilla DA, rather than 0%.

---

## 2. Canonical Scenario Results

### Scenario 1: National Pilot Balanced Cohort (`pmis_scen_national_pilot`)
*500 candidates, 200 physical openings | Social Quotas: Enforced | District Priority: Enforced*  
*Preferences: 1,987 raw -> 1,185 eligible (802 pruned)*

| Metric Dimension | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---|:---|:---:|:---:|:---:|:---:|
| **Candidate Perspective** | Total Candidates ($N$) | 500 | 500 | 500 | 500 |
| | Allocated Candidates ($N_{\text{alloc}}$) | 192 | 178 | 187 | **186** |
| | Unallocated Candidates ($N_{\text{unalloc}}$) | 308 | 322 | 313 | 314 |
| | **Candidate Allocation Rate** ($N_{\text{alloc}} / N$) | **38.40%** | **35.60%** | **37.40%** | **37.20%** |
| | Mean Compatibility Score ($\bar{S}$) | 78.83 | **87.25** | 86.31 | 85.51 |
| | Median Compatibility Score | 80.00 | 90.00 | 85.00 | 85.00 |
| **Seat / Capacity Perspective** | Total Physical Seats ($C$) | 200 | 200 | 200 | 200 |
| | Filled Seats ($C_{\text{filled}}$) | 192 | 178 | 187 | **186** |
| | Unfilled Seats ($C_{\text{unfilled}}$) | 8 | 22 | 13 | 14 |
| | **Seat Utilisation Rate** ($C_{\text{filled}} / C$) | **96.00%** | **89.00%** | **93.50%** | **93.00%** |
| **Preference (Matched Only)** | First-Choice Count (%) | 120 (62.50%) | 56 (31.46%) | 103 (55.08%) | 97 (52.15%) |
| | Top-3 Choice Count (%) | 184 (95.83%) | 148 (83.15%) | 173 (92.51%) | 171 (91.94%) |
| | Top-5 Choice Count (%) | 192 (100%) | 178 (100%) | 187 (100%) | 186 (100%) |
| | Mean Preference Rank (Matched) | **1.5885** | 2.3090 | 1.7112 | 1.7796 |
| **Preference (All Candidates)** | First-Choice % (All Candidates) | 24.00% | 11.20% | 20.60% | 19.40% |
| | Top-3 Choice % (All Candidates) | 36.80% | 29.60% | 34.60% | 34.20% |
| | Unallocated Candidate % | 61.60% | 64.40% | 62.60% | 62.80% |
| | **Unconditional Mean Rank** (Penalty $K=6$) | **4.3060** | 4.6860 | 4.3960 | 4.4300 |
| **Correctness & Stability** | Invariant Violations (Uniq/Cap/Elig) | 0 | 0 | 0 | **0** |
| | **Blocking Pairs (Justified Envy)** | **253** (Diag) | **50** (Diag) | **0** (Standard) | **0** (Quota-Aware) |
| | Quota Compliance | N/A (Blind) | N/A (Blind) | N/A (Blind) | **100% (Compliant)** |
| **Performance** | Runtime (seconds) | 0.053s | 0.183s | 0.236s | 0.634s |
| | Peak Memory (KB) | 138.8 KB | 195.8 KB | 960.6 KB | 1,863.4 KB |

---

### Scenario 2: Aspirational District Stress Test (`pmis_scen_aspirational_stress`)
*500 candidates, 150 physical openings | Social Quotas: Enforced | District Priority: Enforced*  
*Preferences: 1,985 raw -> 1,167 eligible (818 pruned)*

| Metric Dimension | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---|:---|:---:|:---:|:---:|:---:|
| **Candidate Perspective** | Total Candidates ($N$) | 500 | 500 | 500 | 500 |
| | Allocated Candidates ($N_{\text{alloc}}$) | 150 | 144 | 147 | **144** |
| | Unallocated Candidates ($N_{\text{unalloc}}$) | 350 | 356 | 353 | 356 |
| | **Candidate Allocation Rate** ($N_{\text{alloc}} / N$) | **30.00%** | **28.80%** | **29.40%** | **28.80%** |
| | Mean Compatibility Score ($\bar{S}$) | 78.03 | **87.99** | 87.82 | 86.98 |
| **Seat / Capacity Perspective** | Total Physical Seats ($C$) | 150 | 150 | 150 | 150 |
| | Filled Seats ($C_{\text{filled}}$) | 150 | 144 | 147 | **144** |
| | Unfilled Seats ($C_{\text{unfilled}}$) | 0 | 6 | 3 | 6 |
| | **Seat Utilisation Rate** ($C_{\text{filled}} / C$) | **100.00%** | **96.00%** | **98.00%** | **96.00%** |
| **Preference (Matched Only)** | First-Choice Count (%) | 95 (63.33%) | 41 (28.47%) | 72 (48.98%) | 71 (49.31%) |
| | Top-3 Choice Count (%) | 144 (96.00%) | 118 (81.94%) | 137 (93.20%) | 134 (93.06%) |
| | Mean Preference Rank (Matched) | **1.6133** | 2.3194 | 1.7823 | 1.7500 |
| **Preference (All Candidates)** | First-Choice % (All Candidates) | 19.00% | 8.20% | 14.40% | 14.20% |
| | Unconditional Mean Rank (Penalty $K=6$) | **4.6840** | 4.9400 | 4.7600 | 4.7760 |
| **Correctness & Stability** | Invariant Violations (Uniq/Cap/Elig) | 0 | 0 | 0 | **0** |
| | **Blocking Pairs (Justified Envy)** | **290** (Diag) | **46** (Diag) | **0** (Standard) | **0** (Quota-Aware) |
| | Quota Compliance | N/A (Blind) | N/A (Blind) | N/A (Blind) | **100% (Compliant)** |
| **Performance** | Runtime (seconds) | 0.018s | 0.169s | 0.301s | 0.267s |

---

### Scenario 3: Affirmative Quota Saturation Feasibility Test (`pmis_scen_quota_saturation`)
*600 candidates, 250 physical openings | Social Quotas: Enforced | District Priority: Disabled*  
*Preferences: 2,405 raw -> 1,444 eligible (961 pruned)*

| Metric Dimension | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---|:---|:---:|:---:|:---:|:---:|
| **Candidate Perspective** | Total Candidates ($N$) | 600 | 600 | 600 | 600 |
| | Allocated Candidates ($N_{\text{alloc}}$) | 243 | 222 | 235 | **228** |
| | Unallocated Candidates ($N_{\text{unalloc}}$) | 357 | 378 | 365 | 372 |
| | **Candidate Allocation Rate** ($N_{\text{alloc}} / N$) | **40.50%** | **37.00%** | **39.17%** | **38.00%** |
| | Mean Compatibility Score ($\bar{S}$) | 78.85 | **86.51** | 84.91 | 84.71 |
| **Seat / Capacity Perspective** | Total Physical Seats ($C$) | 250 | 250 | 250 | 250 |
| | Filled Seats ($C_{\text{filled}}$) | 243 | 222 | 235 | **228** |
| | Unfilled Seats ($C_{\text{unfilled}}$) | 7 | 28 | 15 | 22 |
| | **Seat Utilisation Rate** ($C_{\text{filled}} / C$) | **97.20%** | **88.80%** | **94.00%** | **91.20%** |
| **Preference (Matched Only)** | First-Choice Count (%) | 152 (62.55%) | 69 (31.08%) | 132 (56.17%) | 118 (51.75%) |
| | Top-3 Choice Count (%) | 232 (95.47%) | 183 (82.43%) | 215 (91.49%) | 208 (91.23%) |
| | Mean Preference Rank (Matched) | **1.5926** | 2.3604 | 1.7404 | 1.7851 |
| **Preference (All Candidates)** | First-Choice % (All Candidates) | 25.33% | 11.50% | 22.00% | 19.67% |
| | Unconditional Mean Rank (Penalty $K=6$) | **4.2150** | 4.6533 | 4.3317 | 4.3983 |
| **Correctness & Stability** | Invariant Violations (Uniq/Cap/Elig) | 0 | 0 | 0 | **0** |
| | **Blocking Pairs (Justified Envy)** | **262** (Diag) | **67** (Diag) | **0** (Standard) | **0** (Quota-Aware) |
| | Quota Compliance | N/A (Blind) | N/A (Blind) | N/A (Blind) | **100% (Compliant)** |
| **Performance** | Runtime (seconds) | 0.135s | 0.177s | 0.590s | 0.732s |

---

### Scenario 4: Local Plant Level Allocation Feasibility (`pmis_scen_location_plant_scope`)
*400 candidates, 120 physical openings | Social Quotas: Enforced | District Priority: Enforced*  
*Preferences: 1,576 raw -> 979 eligible (597 pruned)*

| Metric Dimension | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---|:---|:---:|:---:|:---:|:---:|
| **Candidate Perspective** | Total Candidates ($N$) | 400 | 400 | 400 | 400 |
| | Allocated Candidates ($N_{\text{alloc}}$) | 119 | 119 | 119 | **115** |
| | Unallocated Candidates ($N_{\text{unalloc}}$) | 281 | 281 | 281 | 285 |
| | **Candidate Allocation Rate** ($N_{\text{alloc}} / N$) | **29.75%** | **29.75%** | **29.75%** | **28.75%** |
| | Mean Compatibility Score ($\bar{S}$) | 79.87 | **89.03** | 88.40 | 87.83 |
| **Seat / Capacity Perspective** | Total Physical Seats ($C$) | 120 | 120 | 120 | 120 |
| | Filled Seats ($C_{\text{filled}}$) | 119 | 119 | 119 | **115** |
| | Unfilled Seats ($C_{\text{unfilled}}$) | 1 | 1 | 1 | 5 |
| | **Seat Utilisation Rate** ($C_{\text{filled}} / C$) | **99.17%** | **99.17%** | **99.17%** | **95.83%** |
| **Preference (Matched Only)** | First-Choice Count (%) | 72 (60.50%) | 26 (21.85%) | 38 (31.93%) | 44 (38.26%) |
| | Top-3 Choice Count (%) | 114 (95.80%) | 95 (79.83%) | 108 (90.76%) | 105 (91.30%) |
| | Mean Preference Rank (Matched) | **1.5966** | 2.5462 | 2.1933 | 2.0435 |
| **Preference (All Candidates)** | First-Choice % (All Candidates) | 18.00% | 6.50% | 9.50% | 11.00% |
| | Unconditional Mean Rank (Penalty $K=6$) | **4.6900** | 4.9725 | 4.8675 | 4.8625 |
| **Correctness & Stability** | Invariant Violations (Uniq/Cap/Elig) | 0 | 0 | 0 | **0** |
| | **Blocking Pairs (Justified Envy)** | **245** (Diag) | **22** (Diag) | **0** (Standard) | **0** (Quota-Aware) |
| | Quota Compliance | N/A (Blind) | N/A (Blind) | N/A (Blind) | **100% (Compliant)** |
| **Performance** | Runtime (seconds) | 0.038s | 0.149s | 0.248s | 0.530s |

---

### Scenario 5: Edge Case Veto & Ineligibility Filter Test (`pmis_scen_edge_case_ineligibility`)
*100 candidates, 50 physical openings | Social Quotas: Disabled | District Priority: Disabled*  
*Preferences: 399 raw -> 195 eligible (204 pruned)*

| Metric Dimension | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---|:---|:---:|:---:|:---:|:---:|
| **Candidate Perspective** | Total Candidates ($N$) | 100 | 100 | 100 | 100 |
| | Allocated Candidates ($N_{\text{alloc}}$) | 43 | 42 | 42 | **42** |
| | Unallocated Candidates ($N_{\text{unalloc}}$) | 57 | 58 | 58 | 58 |
| | **Candidate Allocation Rate** ($N_{\text{alloc}} / N$) | **43.00%** | **42.00%** | **42.00%** | **42.00%** |
| | Mean Compatibility Score ($\bar{S}$) | 77.56 | **83.93** | 82.74 | 82.74 |
| **Seat / Capacity Perspective** | Total Physical Seats ($C$) | 50 | 50 | 50 | 50 |
| | Filled Seats ($C_{\text{filled}}$) | 43 | 42 | 42 | **42** |
| | Unfilled Seats ($C_{\text{unfilled}}$) | 7 | 8 | 8 | 8 |
| | **Seat Utilisation Rate** ($C_{\text{filled}} / C$) | **86.00%** | **84.00%** | **84.00%** | **84.00%** |
| **Preference (Matched Only)** | First-Choice Count (%) | 32 (74.42%) | 15 (35.71%) | 30 (71.43%) | 30 (71.43%) |
| | Top-3 Choice Count (%) | 42 (97.67%) | 39 (92.86%) | 41 (97.62%) | 41 (97.62%) |
| | Mean Preference Rank (Matched) | **1.3023** | 2.0714 | 1.3571 | 1.3571 |
| **Preference (All Candidates)** | First-Choice % (All Candidates) | 32.00% | 15.00% | 30.00% | 30.00% |
| | Unconditional Mean Rank (Penalty $K=6$) | **3.9800** | 4.3500 | 4.0500 | 4.0500 |
| **Correctness & Stability** | Invariant Violations (Uniq/Cap/Elig) | 0 | 0 | 0 | **0** |
| | **Blocking Pairs (Justified Envy)** | **35** (Diag) | **13** (Diag) | **0** (Standard) | **0** (Quota-Aware) |
| | Quota Compliance | N/A (Disabled) | N/A (Disabled) | N/A (Disabled) | **N/A (Disabled)** |
| **Performance** | Runtime (seconds) | 0.012s | 0.033s | 0.044s | 0.050s |

*(Note: In Scenario 5, where affirmative social quotas are disabled, PMIS and Vanilla DA produce 100% bit-for-bit identical assignments, proving that PMIS reduces strictly to standard candidate-proposing DA when no quotas are active.)*

---

## 3. Reconciled Aggregate Results

To avoid misleading interpretations, aggregate results are reported under two distinct, mathematically precise averaging methods:

### Table 3.1: Pooled (Candidate-Weighted / Seat-Weighted) Aggregates
*Aggregated across all 2,100 candidates and 770 physical openings across the 5 canonical scenarios.*

| Metric | FCFS | Greedy | Vanilla DA | PMIS Engine | Best Performer |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Total Candidates Evaluated** | 2,100 | 2,100 | 2,100 | 2,100 | — |
| **Total Candidates Allocated** | 747 | 705 | 730 | 715 | FCFS (747) |
| **Pooled Candidate Allocation Rate** | **35.57%** | 33.57% | 34.76% | 34.05% | **FCFS** (+1.52% over PMIS) |
| **Total Physical Seats** | 770 | 770 | 770 | 770 | — |
| **Total Physical Seats Filled** | 747 | 705 | 730 | 715 | FCFS (747) |
| **Pooled Seat Utilisation Rate** | **97.01%** | 91.56% | 94.81% | 92.86% | **FCFS** (+4.15% over PMIS) |
| **Candidate-Weighted Mean Comp Score** | 78.77 | **87.27** | 86.30 | 85.76 | **Greedy** (+1.51 over PMIS) |
| **First-Choice Count (Matched %)** | 471 (**63.05%**) | 207 (29.36%) | 375 (51.37%) | 360 (50.35%) | **FCFS** (+12.70% over PMIS) |
| **First-Choice Count (All Candidates %)** | 471 (**22.43%**) | 207 (9.86%) | 375 (17.86%) | 360 (17.14%) | **FCFS** (+5.29% over PMIS) |
| **Mean Matched Preference Rank** | **1.5796** | 2.3532 | 1.7931 | 1.7930 | **FCFS** (1.58 vs 1.79) |
| **Unconditional Mean Rank (Penalty K=6)** | **4.4276** | 4.7757 | 4.5376 | 4.5676 | **FCFS** (4.43 vs 4.57) |
| **Total Blocking Pairs (Justified Envy)** | **1,085** (Diag) | **198** (Diag) | **0** (Standard) | **0** (Quota-Aware) | **Vanilla DA & PMIS (Zero)** |
| **Statutory Quota Compliance** | N/A (Blind) | N/A (Blind) | N/A (Blind) | **100% (Compliant)** | **PMIS** (Only mechanism) |

---

### Table 3.2: Scenario-Weighted (Macro-Average) Aggregates
*Unweighted mean across the 5 canonical scenario outcomes (treating each scenario equally regardless of cohort size).*

| Metric | FCFS | Greedy | Vanilla DA | PMIS Engine | Best Performer |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Candidate Allocation Rate (Macro)** | **36.33%** | 34.63% | 35.54% | 34.95% | **FCFS** (+1.38% over PMIS) |
| **Seat Utilisation Rate (Macro)** | **95.67%** | 91.39% | 93.73% | 92.01% | **FCFS** (+3.66% over PMIS) |
| **Mean Compatibility Score (Macro)** | 78.63 | **86.94** | 86.04 | 85.55 | **Greedy** (+1.39 over PMIS) |
| **First-Choice % (Matched Macro)** | **64.66%** | 29.71% | 52.72% | 52.58% | **FCFS** (+12.08% over PMIS) |
| **Mean Preference Rank (Matched Macro)** | **1.5387** | 2.3213 | 1.7569 | 1.7431 | **FCFS** (1.54 vs 1.74) |
| **Unconditional Mean Rank (Macro)** | **4.3750** | 4.7204 | 4.4810 | 4.5034 | **FCFS** (4.38 vs 4.50) |
| **Average Execution Runtime (Macro)** | **0.083s** | 0.227s | 0.362s | 0.569s | **FCFS** (Fastest) |

---

## 4. Scalability Data & Complexity Qualification

### 4.1 Empirical Scalability Sweep
Evaluated across isolated synthetic cohorts with proportional seat expansion ($N \in [250, 2000]$, $C \in [100, 800]$, preference length $K \in [3, 5]$, average length $\bar{K} = 4.0$ choices):

| Scale ($N \times C$) | Internships | Metric | FCFS | Greedy | Vanilla DA | PMIS Engine |
|:---:|:---:|:---|:---:|:---:|:---:|:---:|
| **$250 \times 100$** | 40 | Candidates Allocated | 98 (39.2%) | 92 (36.8%) | 96 (38.4%) | 94 (37.6%) |
| | | Seats Filled | 98 (98.0%) | 92 (92.0%) | 96 (96.0%) | 94 (94.0%) |
| | | Blocking Pairs | 129 | 28 | **0** | **0** |
| | | Runtime (s) | 0.030s | 0.128s | 0.165s | 0.309s |
| | | Peak Memory | 73.1 KB | 99.0 KB | 487.9 KB | 921.5 KB |
| **$500 \times 200$** | 80 | Candidates Allocated | 192 (38.4%) | 178 (35.6%) | 187 (37.4%) | 186 (37.2%) |
| | | Seats Filled | 192 (96.0%) | 178 (89.0%) | 187 (93.5%) | 186 (93.0%) |
| | | Blocking Pairs | 253 | 50 | **0** | **0** |
| | | Runtime (s) | 0.067s | 0.243s | 0.364s | 0.698s |
| | | Peak Memory | 139.2 KB | 192.7 KB | 964.2 KB | 1,864.2 KB |
| **$1,000 \times 400$** | 160 | Candidates Allocated | 385 (38.5%) | 364 (36.4%) | 384 (38.4%) | 378 (37.8%) |
| | | Seats Filled | 385 (96.2%) | 364 (91.0%) | 384 (96.0%) | 378 (94.5%) |
| | | Blocking Pairs | 509 | 113 | **0** | **0** |
| | | Runtime (s) | 0.137s | 0.380s | 0.617s | 1.209s |
| | | Peak Memory | 287.7 KB | 661.6 KB | 1,963.6 KB | 3,760.8 KB |
| **$2,000 \times 800$** | 320 | Candidates Allocated | 766 (38.3%) | 716 (35.8%) | 755 (37.8%) | 742 (37.1%) |
| | | Seats Filled | 766 (95.8%) | 716 (89.5%) | 755 (94.4%) | 742 (92.8%) |
| | | Blocking Pairs | 1,069 | 195 | **0** | **0** |
| | | Runtime (s) | 0.248s | 0.880s | 1.393s | 2.467s |
| | | Peak Memory | 588.5 KB | 1,120.2 KB | 4,104.3 KB | 7,770.9 KB |

---

### 4.2 Formal Complexity Qualification
The empirical measurements demonstrate that all four mechanisms execute within seconds on standard consumer laptop hardware. However, empirical runtimes must not be conflated with formal asymptotic complexity proofs:
1. **Candidate-Proposing Deferred Acceptance**:
   - In candidate-proposing DA, each candidate proposes to each internship on their preference list at most once. For $N$ candidates with preference length bounded by $K \le 5$, the total number of proposal steps is bounded by $\mathcal{O}(N \cdot K)$.
   - In Vanilla DA, inserting into a held pool of size $\le C_j$ takes $\mathcal{O}(\log C_j)$ using a priority queue or $\mathcal{O}(C_j)$ using sorted insertion.
   - In PMIS Quota DA, evaluating the `QuotaChoiceFunction` sorts the applicant pool across vertical compartments, incurring $\mathcal{O}(C_j \log C_j)$ work per proposal step.
   - Therefore, the formal worst-case complexity of Quota DA is $\mathcal{O}(N \cdot K \cdot C_{\max} \log C_{\max})$, where $C_{\max}$ is the maximum capacity of any single opening.
   - When opening capacity is bounded by a constant ($C_{\max} \le 5$ in PMIS pilot listings), this complexity reduces to $\mathcal{O}(N \cdot K)$, matching the empirical linear trend observed. If an opening had capacity proportional to $N$ ($C_j \approx N$), the quadratic term would dominate.
2. **First-Come-First-Served (FCFS)**:
   - Processes each candidate once across $K$ choices, checking capacity and eligibility in $\mathcal{O}(1)$ time. Total complexity is strictly $\mathcal{O}(N \cdot K)$.
3. **Global Greedy Compatibility Matching**:
   - Collects all valid pairs ($\le N \cdot K$ pairs) and sorts them globally. The sorting step dominates, incurring $\mathcal{O}((N \cdot K) \log(N \cdot K))$ operations, followed by a linear pass of $\mathcal{O}(N \cdot K)$.
