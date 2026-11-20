# PMIS Matching Mechanism Benchmark: Technical Architecture & Design Specification
> **Document ID:** `PMIS-DOC-BM-DESIGN-01`  
> **Status:** Approved Architectural Specification (Milestone M4)  
> **Authors:** Lead Software Architect, Machine Learning Engineer, Backend Systems Engineer  
> **Date:** 2026-11-20  
> **Problem Statement:** SIH25033 — AI-Based Smart Allocation Engine for PM Internship Scheme  

---

## 1. Executive Summary & Audit of Existing Implementation

### 1.1 Context
Milestones M3, M3.1, and M3.2 established the foundational allocation engine for the PM Internship Scheme. Specifically:
- **M3**: Implemented Many-to-One Deferred Acceptance, Open-Merit-First vertical quotas, Case B de-reservation, Case C replacement, deterministic CRC32 tie-breaking, and validation engines.
- **M3.1**: Conducted an independent audit demonstrating that coupling candidate preference rank into employer priorities ($w_{\text{pref}} > 0$) broke strategy-proofness, that an additive aspirational bonus (+45 pts) inverted qualification rankings, and that localized refill post de-reservation caused justified envy.
- **M3.2**: Corrected these defects: decoupled employer priority from candidate preference rank ($w_{\text{pref}} = 0$, achieving $P(j) \perp P(c)$), removed unapproved additive bonuses, implemented Round-2 Rematching for Case B de-reservation guaranteeing **0 blocking pairs** under active converted quotas, and formalized Case C dual modes (`LOCAL_REFILL` vs `FULL_REMATCH`). All 31 unit tests and 5 scenario evaluations passed cleanly.

### 1.2 Purpose of Milestone M4
Milestone M4 establishes a rigorous, standardized, empirical benchmark suite comparing our **PMIS Allocation Engine** against three alternative mechanisms:
1. **First-Come-First-Served (FCFS)**: The naive baseline standard in early administrative portals.
2. **Global Greedy Compatibility Matching**: The unconstrained optimization baseline maximizing total compatibility fit without regard to two-sided preferences or stability.
3. **Vanilla Candidate-Proposing Deferred Acceptance (DA)**: The standard Gale–Shapley multi-seat algorithm without affirmative action quotas or de-reservation rules.
4. **PMIS Allocation Engine (M3.2)**: Candidate-proposing DA with Open-Merit-First vertical quotas and Round-2 de-reservation rematching.

---

## 2. Common Interface & Mechanism Specifications

To guarantee mathematical parity, all four mechanisms adhere to a common abstract contract:

```python
class MatchingMechanism(ABC):
    @abstractmethod
    def run_matching(
        self,
        candidate_preferences: Dict[str, List[str]],
        candidates: Dict[str, CandidateProfile],
        internships: Dict[str, InternshipListing],
        scenario: AllocationScenario,
    ) -> MatchResult:
        """Executes allocation on identical inputs and returns standardized MatchResult."""
        pass
```

### 2.1 Mechanism A: First-Come-First-Served (FCFS)
- **Concept**: Simulates sequential portal admissions.
- **Queue Ordering**: Candidates are ordered deterministically by candidate ID sequence ($\text{cand\_0001}, \text{cand\_0002}, \dots$), representing deterministic candidate-order allocation (since canonical datasets do not contain millisecond portal submission timestamps).
- **Allocation Rule**: When candidate $c_i$ is evaluated:
  1. Iterates through $c_i$'s preference list $o_{(1)}, o_{(2)}, \dots, o_{(k)}$ in order of stated choice.
  2. For the first opening $o_j$ where:
     - Statutory eligibility holds: $\text{check\_pair\_eligibility}(c_i, o_j) = \text{True}$.
     - Minimum cutoff is met: $S(c_i, o_j) \ge \text{min\_compatibility\_cutoff}$.
     - Available physical capacity remains: $|\text{allocated}(o_j)| < C_j$.
  3. Candidate $c_i$ is immediately and irrevocably assigned to $o_j$.
  4. If no preferred opening has available capacity, $c_i$ remains unallocated.
- **Properties**: Non-stable, highly sensitive to candidate order, ignores global merit and affirmative quotas.

### 2.2 Mechanism B: Global Greedy Compatibility Matching
- **Concept**: A pure one-sided optimization algorithm that seeks to maximize aggregate pairwise compatibility score $\sum S(c_i, o_j)$.
- **Candidate Pool**: Generates all eligible pairs $(c_i, o_j)$ where $o_j \in P(c_i)$ (pruned by statutory eligibility).
- **Ranking Rule**: All valid pairs are sorted in descending order:
  $$\text{Key}((c_i, o_j)) = \left(S(c_i, o_j), \tau(c_i, o_j)\right)$$
  where $\tau(c_i, o_j) = \text{CRC32}(c_i \parallel o_j \parallel \text{seed})$ is a deterministic 32-bit Cyclic Redundancy Check (non-cryptographic checksum/hash), resolving ties deterministically.
- **Allocation Rule**: Iterates down the sorted pair list:
  1. If candidate $c_i$ is not yet allocated AND internship $o_j$ has remaining capacity $|\text{allocated}(o_j)| < C_j$:
  2. Assign $c_i$ to $o_j$.
  3. Mark $c_i$ as allocated; decrement available capacity of $o_j$.
  4. Once $c_i$ is allocated, all remaining pairs involving $c_i$ are skipped (enforcing candidate uniqueness).
- **Properties**: High average compatibility, non-stable, creates severe justified envy, ignores candidate preference rank, ignores affirmative quotas.

### 2.3 Mechanism C: Vanilla Candidate-Proposing Deferred Acceptance (DA)
- **Concept**: Standard multi-seat Gale–Shapley Deferred Acceptance (Roth & Sotomayor, 1990).
- **Candidate Proposals**: Candidates propose to their most preferred acceptable opening that has not yet rejected them.
- **Internship Acceptance Rule**: Each internship $o_j$ with physical capacity $C_j$:
  1. Collects all proposing applicants and tentatively held candidates.
  2. Ranks them strictly by priority score: $\text{PriorityScore}(c_i, o_j) = \text{round}(S(c_i, o_j), 4)$ with deterministic CRC32 tie-breaker.
  3. Tentatively holds the top $\min(|\text{pool}|, C_j)$ candidates.
  4. Formally rejects all remaining candidates, who return to the pool to propose to their next choice.
- **Termination**: Terminates when no rejected candidate has remaining acceptable choices.
- **Properties**: Candidate-optimal, stable under standard definitions (zero standard blocking pairs), strategy-proof for candidates, but **does not enforce affirmative action quotas** (quota-blind by design).

### 2.4 Mechanism D: PMIS Allocation Engine (M3.2)
- **Concept**: Quota-Extended Deferred Acceptance with Open-Merit-First choice functions and Round-2 de-reservation rematching.
- **Stage 1 (Primary Matching)**: Executes Candidate-Proposing DA with `QuotaChoiceFunction`:
  1. Evaluates proposing and tentatively held applicants.
  2. Fills Open Merit seats ($q_{j, \text{GEN}}$) strictly by compatibility score and deterministic tie-breaker across all social categories.
  3. Fills reserved category compartments ($q_{j, \text{SC}}, q_{j, \text{ST}}, q_{j, \text{OBC}}, q_{j, \text{EWS}}$) from remaining category applicants.
  4. Rejects excess candidates, who continue proposing to subsequent choices.
- **Stage 2 (Case B De-reservation with Round-2 Rematching)**:
  1. If unfilled reserved seats $u_{j, k} > 0$ remain after category candidates are exhausted, converts them to Open Merit:
     $$q'_{j, \text{GEN}} = q_{j, \text{GEN}} + \sum_{k \ne \text{GEN}} u_{j, k}$$
  2. Reconstructs the active matching market with converted quotas and re-runs Deferred Acceptance (`mode="rematch"`).
  3. Allows previously rejected candidates who settled for lower preferences to advance to newly opened Open Merit capacity, freeing up downstream seats.
- **Properties**: Stable under active converted quotas (zero blocking pairs verified under the active `QuotaChoiceFunction`), candidate-optimal within policy constraints, strictly complies with constitutional reservation mandates (*Indra Sawhney*).

---

## 3. Benchmark Fairness & Protocol Guarantees

### 3.1 Input Parity Guarantees
To prevent bias or distortion, all mechanisms receive bit-for-bit identical inputs:
1. **Candidate Demographics & Features**: Identical candidate profiles from canonical parquet data.
2. **Internships & Capacities**: Identical physical openings $C_j$ and category quotas $q_{j, k}$.
3. **Statutory Eligibility Pruning**: Executed identically via `PreferenceBuilder` using `EligibilityEngine` before passing preferences to any mechanism.
4. **Compatibility Scores**: Computed identically via `MockCompatibilityProvider` with master seed 42.
5. **Tie-Breaking Determinism**: Deterministic CRC32 cryptographic hash computed using identical seed (42).

### 3.2 Canonical Benchmark Scenarios
Evaluated across the 5 canonical scenarios defined in `allocation_scenarios.parquet`:
1. `pmis_scen_national_pilot`: 500 candidates, 200 openings, balanced quotas.
2. `pmis_scen_aspirational_stress`: 500 candidates, 150 openings, high concentration of aspirational district applicants.
3. `pmis_scen_quota_saturation`: 600 candidates, 250 openings, saturated affirmative quotas.
4. `pmis_scen_location_plant_scope`: 400 candidates, 120 openings, plant-level localized matching.
5. `pmis_scen_edge_case_ineligibility`: 100 candidates, 50 openings, intentional statutory edge-case rejections.

---

## 4. Benchmark Metrics Framework

For each mechanism and scenario, the benchmark computes metrics across five distinct dimensions:

### 4.1 Allocation Outcomes
- Total candidates ($N$).
- Allocated candidates ($N_{\text{alloc}}$).
- Unallocated candidates ($N_{\text{unalloc}} = N - N_{\text{alloc}}$).
- Allocation Rate ($\frac{N_{\text{alloc}}}{N}$).
- Mean Compatibility Score ($\bar{S} = \frac{1}{N_{\text{alloc}}} \sum S(c_i, \mu(c_i))$).
- Median Compatibility Score of allocated pairs.

### 4.2 Candidate Preference Satisfaction
- **First-Choice Allocation %**: $\frac{|\{c : \text{Rank}(c, \mu(c)) = 1\}|}{N_{\text{alloc}}} \times 100$.
- **Top-3 Preference Allocation %**: $\frac{|\{c : \text{Rank}(c, \mu(c)) \le 3\}|}{N_{\text{alloc}}} \times 100$.
- **Top-5 Preference Allocation %**: $\frac{|\{c : \text{Rank}(c, \mu(c)) \le 5\}|}{N_{\text{alloc}}} \times 100$.
- **Mean Preference Rank (Matched Candidates)**: $\frac{1}{N_{\text{alloc}}} \sum_{c \in \text{Matched}} \text{Rank}(c, \mu(c))$.
- **Mean Preference Rank (Unconditional / Penalized)**: Assigns unallocated candidates a penalty rank of $K + 1 = 6$ (where max preference length $K = 5$), computing:
  $$\bar{R}_{\text{unconditional}} = \frac{1}{N} \left[ \sum_{c \in \text{Matched}} \text{Rank}(c, \mu(c)) + 6 \cdot N_{\text{unalloc}} \right]$$
  *(Note: Reporting both avoids obscuring unallocated candidates while providing clean comparisons.)*

### 4.3 Internship Utilisation
- Total physical seats ($C_{\text{total}} = \sum C_j$).
- Filled seats ($C_{\text{filled}}$).
- Unfilled seats ($C_{\text{unfilled}} = C_{\text{total}} - C_{\text{filled}}$).
- Capacity Utilisation Rate ($\frac{C_{\text{filled}}}{C_{\text{total}}} \times 100$).
- Reserved Seat Fill Rate ($\frac{\text{Filled Reserved Seats}}{\text{Total Reserved Seats}} \times 100$).
- Open Merit Fill Rate ($\frac{\text{Filled Open Merit Seats}}{\text{Total Open Merit Seats}} \times 100$).

### 4.4 Correctness & Stability Diagnostics
- **Candidate Uniqueness Violations**: Counts candidates assigned to $>1$ opening (Strict Invariant: 0).
- **Capacity Overflow Violations**: Counts internships assigned $> C_j$ candidates (Strict Invariant: 0).
- **Statutory Eligibility Violations**: Counts assigned pairs failing age/income/tier/veto rules (Strict Invariant: 0).
- **Rationality Violations**: Counts candidates assigned to openings not in their preference list (Strict Invariant: 0).
- **Standard Blocking Pairs**: Count of pairs $(c, j)$ where $j \succ_c \mu(c)$ and $j$ prefers $c$ over its lowest held candidate.
- **Quota-Aware Blocking Pairs**: Count of pairs $(c, j)$ where $j \succ_c \mu(c)$ and $c \in Ch_j(\mu(j) \cup \{c\})$.
- **Demographic Representation**: Category-wise fill rates (GEN, OBC_NCL, SC, ST, EWS), Gender (Women %), PwD %, and Aspirational District representation.

### 4.5 Performance & Computational Scalability
- **Runtime (seconds)**: High-resolution wall-clock execution time via `time.perf_counter()`.
- **Peak Memory (KB/MB)**: Peak memory allocation tracked via `tracemalloc`.
- **Scalability**: Evaluated across market cohorts of varying scale ($N \in [100, 2000]$).

---

## 5. Directory Structure & Implementation Roadmap

```
src/allocation/benchmarks/
├── __init__.py               # Package exports
├── base.py                   # MatchingMechanism abstract base class & data containers
├── fcfs.py                   # First-Come-First-Served engine
├── greedy.py                 # Global Greedy Compatibility engine
├── vanilla_da.py             # Vanilla Candidate-Proposing DA engine
├── pmis_engine.py            # Quota-Extended PMIS DA + Rematching engine
├── metrics.py                # Metric calculator & evaluation reporter
└── runner.py                 # Multi-mechanism benchmark harness

scripts/
└── run_matching_benchmarks.py  # End-to-end execution script saving JSON & Markdown

tests/unit/
└── test_matching_benchmarks.py # Automated test suite for all benchmark components
```
