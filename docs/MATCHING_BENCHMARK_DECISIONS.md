# PMIS Matching Mechanism Benchmark Architecture Decisions
> **Document ID:** `PMIS-DOC-BM-DECISIONS-01`  
> **Status:** Approved Architectural Decision Records (ADRs)  
> **Milestone:** M4 (Matching Benchmarks)  
> **Execution Date:** 2026-11-20  

---

## 1. Architectural Decisions Summary

| Decision ID | Topic | Decision | Alternatives Considered | Rationale |
|:---|:---|:---|:---|:---|
| **ADR-BM-01** | Common Benchmark Mechanism Interface | Unified abstract interface `MatchingMechanism.run_matching` returning standardized `MatchResult` | Running disparate scripts with ad-hoc schema conversions | Guarantees exact input parity, enables identical validation, and prevents subtle protocol drift across comparators. |
| **ADR-BM-02** | Baseline Queue Ordering & Deterministic Tie-Breaking | Deterministic arrival ordering (sorted candidate IDs) for FCFS; cryptographic CRC32 tie-breaker for Greedy, Vanilla DA, and PMIS | Unseeded random permutations, hash of memory addresses | Ensures 100% bit-for-bit reproducibility across independent hardware platforms and OS environments. |
| **ADR-BM-03** | Preference Penalty Rank for Unallocated Candidates | Dual reporting: Mean matched preference rank $\bar{R}_{\text{matched}}$ alongside unconditional penalized rank $\bar{R}_{\text{unconditional}}$ with penalty $K+1 = 6$ | Silently excluding unallocated candidates, assigning arbitrary large penalty (e.g. 100) | Excluded candidates bias the metric favorably toward mechanisms that match very few candidates at choice 1; penalty $K+1$ rigorously accounts for non-allocation. |
| **ADR-BM-04** | Stability Evaluation Scope | Blocking pairs for FCFS and Greedy are evaluated and reported as **diagnostics**; Vanilla DA evaluated under standard stability; PMIS evaluated under active converted quotas | Suppressing blocking pairs for FCFS/Greedy, or testing Vanilla DA under quota rules | Prevents false equivalence; accurately clarifies that FCFS and Greedy make no theoretical stability claim. |
| **ADR-BM-05** | Multi-Dimensional Evaluation Framework | Explicit separation of Allocation Efficiency, Preference Satisfaction, Capacity Utilisation, Affirmative Action, and Stability | Collapsing all metrics into a single arbitrary scalar score | A higher average compatibility score does not imply a superior mechanism if it causes severe justified envy or violates affirmative action. |

---

## 2. Detailed Decision Records

### ADR-BM-01: Common Benchmark Interface
All mechanisms implement:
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
        pass
```
This guarantees that:
1. Every mechanism receives the exact same candidate dictionary, internship dictionary, pruned preference dictionary, and scenario configuration.
2. Invariant validators (`AllocationValidator`) and metric extractors (`BenchmarkMetricsCalculator`) operate seamlessly across all four outputs.

### ADR-BM-02: FCFS Queue Ordering & Tie-Breaking
In public sector portals, candidates register over an application window. FCFS processes candidates sequentially in registration order. In our benchmark, default ordering is sorted `candidate_id` (`cand_0001`, `cand_0002`, ...), which represents sequential arrival.
For tie-breaking among pairs with identical compatibility scores in Greedy, Vanilla DA, and PMIS:
$$\tau(c_i, o_j) = \text{CRC32}(c_i \parallel o_j \parallel 42)$$
This guarantees reproducible, unbiased resolution.

### ADR-BM-03: Preference Metrics for Unallocated Candidates
If Mechanism X allocates only 1 candidate to their 1st choice and leaves 499 candidates unmatched, its matched average preference rank is an apparently stellar $1.0$. Conversely, Mechanism Y that allocates 190 candidates across ranks 1 to 3 might have an average matched rank of $1.5$.
To prevent this distortion, we report:
1. **$\bar{R}_{\text{matched}}$**: Mean preference rank of matched candidates ($1.0 \dots 5.0$).
2. **$\bar{R}_{\text{unconditional}}$**: Every unallocated candidate is assigned penalty rank $K+1 = 6$ (since $K=5$ is statutory maximum under Rule 11).
This cleanly reflects both preference depth and coverage.

### ADR-BM-04: Stability Diagnostics
- **FCFS & Greedy**: Blocking pairs are measured strictly as diagnostics. Neither mechanism is designed to be stable. Reporting their blocking pair counts illustrates the severity of justified envy caused by naive portal processing.
- **Vanilla DA**: Standard Gale–Shapley DA is proven to achieve zero standard blocking pairs under candidate responsiveness without quotas. Evaluated using standard validator.
- **PMIS Engine**: Evaluated under its active choice function with converted quotas, verifying zero quota-aware blocking pairs.

### ADR-BM-05: Multi-Dimensional Evaluation
We reject a single "overall score" because matching involves irreconcilable normative trade-offs:
- Greedy maximizes raw compatibility score but violates candidate preferences and stability.
- Vanilla DA maximizes candidate welfare and achieves standard stability but fails social category reservation floors.
- PMIS achieves affirmative action compliance and stability under converted quotas with minimal preference penalty.
Separating these dimensions enables policymakers to evaluate the exact costs and benefits of each mechanism.
