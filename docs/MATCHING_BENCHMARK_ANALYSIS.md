# PMIS Matching Mechanism Benchmark: Comparative Analysis & Policy Implications
> **Document ID:** `PMIS-DOC-BM-ANALYSIS-01`  
> **Status:** Audited & Corrected Architectural & Policy Analysis Report (Milestone M4.1)  
> **Date:** 2026-11-20  
> **Authors:** Lead Software Architect, Machine Learning Engineer, Policy Compliance Lead  

---

## 1. Multi-Dimensional Trade-Off Framework

In mechanism design and computational economics (Roth 2002, Abdulkadiroğlu & Sönmez 2003), matching mechanisms cannot be evaluated on a single scalar metric. Public internship allocation involves distinct, competing normative and operational dimensions:

```mermaid
graph TD
    A[Matching Mechanism Evaluation] --> B[1. Quality of Fit: Compatibility Score]
    A --> C[2. Candidate Agency: Preference Satisfaction]
    A --> D[3. Fairness & Equity: Elimination of Justified Envy / Stability]
    A --> E[4. Social Justice: Constitutional Affirmative Action Floors]
    A --> F[5. Operational Feasibility: Runtime & Predictability]
```

Our Milestone M4 and M4.1 empirical audit compared four distinct mechanisms across these dimensions:
1. **Deterministic Candidate-Order Allocation (FCFS)**: Sequential allocation ordered by candidate ID (`cand_0001`, `cand_0002`, ...), representing arrival sequence without displacement.
2. **Global Greedy Compatibility Matching**: Score-maximizing pair matching with deterministic CRC32 tie-breaking.
3. **Vanilla Candidate-Proposing Deferred Acceptance (DA)**: Standard multi-seat Gale–Shapley DA without affirmative action quotas.
4. **PMIS Quota-Extended Allocation Engine (M3.2)**: Candidate-proposing DA with Open-Merit-First vertical compartments and Case B Round-2 Rematching (`mode="rematch"`).

---

## 2. In-Depth Mechanism Analysis & Empirical Deconstruction

### 2.1 The "First-Choice Illusion" of FCFS
At first glance, FCFS appears to deliver high candidate satisfaction:
- First-choice allocation percentage (among matched candidates): **63.05% pooled** (64.66% scenario macro-average).
- Mean preference rank of matched candidates: **1.58 pooled** (1.54 macro-average).
- Seat utilisation: **97.01% pooled** (95.67% macro-average).

However, this apparent success is an **optical illusion created by queue asymmetry and capacity preemption**:
1. **Candidate-Order Bias**: Early candidates in the queue (`cand_0001` through `cand_0100`) encounter pristine, unallocated capacity. They immediately take their #1 preference, regardless of whether their compatibility score is mediocre ($60.0$) or high ($95.0$).
2. **Preemption of High-Merit Applicants**: Once seats are locked by early applicants, later applicants who are far better qualified are completely rejected.
3. **Severe Justified Envy (1,085 Blocking Pairs)**: Across the 5 canonical scenarios, FCFS generated **1,085 blocking pairs**. In a public government scheme, every blocking pair is a legitimate grievance: an eligible, higher-scoring youth observing that someone with lower qualification took a seat they applied for simply because of application sequence.
4. **Depressed Aggregate Fit**: Because lower-scoring early applicants lock capacity, FCFS achieves a candidate-weighted mean compatibility of only **78.77 pts** (-7.0 pts below PMIS and -8.5 pts below Greedy).

### 2.2 The "Compatibility Fallacy" of Greedy Matching
Global Greedy Matching achieves the highest average compatibility score (**87.27 pts pooled**, 86.94 macro-average). However, it achieves this by **treating candidates as passive resources rather than autonomous participants**:
1. **Disregard of Stated Choice**: Greedy optimizes $\max \sum S_{ij}$ globally across all valid pairs. If Candidate A scores $92.0$ at preference #5 and $90.0$ at preference #1, Greedy assigns Candidate A to preference #5.
2. **Collapse of Candidate Welfare**: First-choice allocation among matched candidates drops to **29.36% pooled** (29.71% macro-average), less than half that of Deferred Acceptance. The mean matched preference rank degrades to **2.35**.
3. **Severe Instability (198 Blocking Pairs)**: Assigning pairs purely by compatibility score creates justified envy, generating **198 blocking pairs** across the canonical scenarios.
4. **Quota Incompatibility**: Greedy cannot enforce social category reservation floors without artificial penalty parameters that disrupt global optimization.

### 2.3 The Limitations of Vanilla Deferred Acceptance
Vanilla Candidate-Proposing DA establishes the theoretical ceiling for two-sided stability without reservations:
- **0 standard blocking pairs**: Stable under responsive preferences without quotas.
- **Strong candidate welfare**: 51.37% pooled first choices, mean matched rank of 1.79.
- **High compatibility**: 86.30 pooled mean score.

However, Vanilla DA is **quota-blind by design**:
- It cannot guarantee statutory representation for disadvantaged communities (SC, ST, OBC_NCL, EWS).
- In Scenario 3 (Quota Saturation), Vanilla DA allowed unconstrained merit allocations to displace eligible SC/ST applicants who held statutory rights to reserved seats, violating Indian constitutional reservation jurisprudence (*Indra Sawhney v. Union of India*).

### 2.4 Why PMIS Quota-Extended DA Is Superior for Public Policy
The PMIS Allocation Engine (M3.2) is the only evaluated mechanism that balances public equity with mathematical stability:
1. **Constitutional Compliance (*Indra Sawhney* doctrine)**: Implements Open-Merit-First vertical compartments. Disadvantaged candidates qualifying on merit take Open seats first, protecting reserved seats for additional community applicants.
2. **Zero Blocking Pairs under Converted Quotas**: Case B Round-2 Rematching (`mode="rematch"`) allows candidates who were rejected and settled for lower choices to re-propose when unfilled reserved seats are de-reserved, eliminating justified envy and achieving **0 blocking pairs**.
3. **Strategy-Proof Preference Revelation**: Because employer priority is strictly decoupled from candidate preference rank ($w_{\text{pref}} = 0$, $P(j) \perp P(c)$), youth can truthfully rank dream opportunities without fear of being penalized at safe choices.
4. **Minimal Efficiency Sacrifice**: PMIS achieves an average compatibility of **85.76 pts pooled** (within 1.51 pts of unconstrained Greedy and within 0.54 pts of Vanilla DA) while maintaining **50.35% first-choice matches** and **100% quota compliance**.

---

## 3. Why No Mechanism Is Universally Best on Every Metric

A fundamental theorem of computational mechanism design is that no single algorithm can simultaneously maximize every objective:

| Metric Dimension | Best Performer | Trade-off / Cost Paid |
|:---|:---:|:---|
| **Max Average Compatibility Score** | **Greedy** (87.27 pts) | Sacrifices candidate preferences (only 29.4% top-1) and causes 198 blocking pairs. |
| **Max First-Choice Matches (Matched)** | **FCFS** (63.05%) | Causes massive justified envy (1,085 blocking pairs) and lowest compatibility (78.77). |
| **Fastest Execution Time** | **FCFS** (0.083s) | Pure sequential scan without iterative displacement or quota checks. |
| **Unconstrained Two-Sided Stability** | **Vanilla DA** (0 BP) | Completely ignores statutory affirmative action quotas. |
| **Affirmative Quota Compliance + Stability** | **PMIS Engine** (0 BP, 100% Quotas) | Minor runtime overhead (0.569s vs 0.083s) and slight merit constraint (-1.51 pts vs Greedy). |

Declaring any single mechanism "universally best" is a methodological fallacy. **PMIS Quota-Extended DA is the optimal mechanism under the specific, multi-dimensional policy mandates of the Prime Minister's Internship Scheme**, where constitutional reservation, candidate truthfulness, and elimination of justified envy are non-negotiable legal requirements.

---

## 4. Methodological & Evaluation Qualifications

1. **Finite Empirical Testing vs. Theoretical Axioms**:
   - Zero blocking pairs across our canonical cohorts and synthetic sweeps ($N \le 2,000$) empirically confirms stability under the tested preference structures and active converted quotas.
   - However, empirical testing on finite cohorts does not replace formal axiomatic proof. The formal proof of Substitutability and the Law of Aggregate Demand for the Open-Merit-First choice function is established separately in `docs/ALLOCATION_THEORETICAL_VALIDATION.md`.
2. **Mock Compatibility Scores**:
   - Milestone M4 utilized `MockCompatibilityProvider` (fixed seed 42) to isolate matching mechanism mechanics from machine learning iterations.
   - When the trained XGBoost model is integrated, absolute score distributions will shift, but the comparative algorithmic properties and stability guarantees of the matching mechanisms will remain invariant.
3. **Algorithmic Complexity Qualification**:
   - The observed near-linear empirical execution time ($\approx 3.0$s at $N=2,000$) reflects the theoretical bound $\mathcal{O}(N \cdot K \cdot C_{\max} \log C_{\max})$ when opening capacity $C_{\max}$ and preference length $K$ are bounded constants. It should not be interpreted as an unconditional proof of linear complexity for arbitrary market structures.

---

## 5. Policy Recommendations for the Ministry of Corporate Affairs (MCA)

1. **Do Not Deploy First-Come-First-Served Portals**:
   - While administratively simple, FCFS guarantees intense public backlash, systemic unfairness to later applicants, and 1,085 points of justified envy. All applications submitted during the open registration window must be matched holistically in batch rounds.
2. **Do Not Deploy One-Sided Optimization (Greedy Matching)**:
   - Maximizing pure employer compatibility treats young applicants as passive widgets, ignoring their geographical and personal career preferences (over 70% placed in lower choices).
3. **Adopt Quota-Extended Deferred Acceptance (PMIS Engine)**:
   - Delivers the exact balance required by public policy: strong employer fit (85.8 pts), high applicant satisfaction (50.4% top choice), zero justified envy (0 blocking pairs), and 100% compliance with constitutional reservation mandates.
4. **Mandate Round-2 De-reservation Rematching**:
   - If specialized openings leave reserved seats unfilled, converting them to Open Merit and re-running Deferred Acceptance ensures that settled candidates can advance to dream roles without creating justified envy among waiting candidates.
