# PMIS — Theoretical Validation & Mathematical Proofs
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-THEORY-01`  
**Execution Date:** 2026-11-20  

---

## 1. Axiomatic Choice Function Analysis

Let $\mathcal{C}$ be the finite set of candidates and $\mathcal{J}$ the finite set of internship listings. An internship $j \in \mathcal{J}$ has capacity $q_j$ and choice function $Ch_j: \mathcal{P}(\mathcal{C}) \to \mathcal{P}(\mathcal{C})$.

### Condition 1.1: Substitutability (Kelso & Crawford 1982, Hatfield & Milgrom 2005)
A choice function $Ch_j$ satisfies **substitutability** if:
$$\forall A \subseteq \mathcal{C}, \forall c, c' \in \mathcal{C} \ (c \ne c'): \quad c \in Ch_j(A \cup \{c'\}) \implies c \in Ch_j(A)$$
Equivalently, the rejected set function $R_j(A) = A \setminus Ch_j(A)$ is monotonic:
$$A \subseteq B \implies R_j(A) \subseteq R_j(B)$$

### Condition 1.2: Law of Aggregate Demand (Hatfield & Milgrom 2005)
A choice function $Ch_j$ satisfies the **Law of Aggregate Demand (LAD)** if:
$$A \subseteq B \implies |Ch_j(A)| \le |Ch_j(B)|$$

---

## 2. Proof of Substitutability for Open-Merit-First Reserves

### Theorem 1 (Hafalir, Yenmez, & Yildirim 2013)
*Let seats at internship $j$ be partitioned into Open Merit capacity $q_{\text{GEN}}$ and disjoint reserved compartments $q_k$ for $k \in \mathcal{K}$. If all candidates are ranked by a single master strict priority order $\succ_j$, then the Open-Merit-First choice function $Ch_j^{\text{quota}}$ satisfies **Substitutability** and the **Law of Aggregate Demand**.*

### Formal Proof
Let $A \subseteq \mathcal{C}$ and $c' \in \mathcal{C} \setminus A$. Consider $B = A \cup \{c'\}$.
Let $H_{\text{GEN}}(A)$ and $H_{\text{GEN}}(B)$ be the sets of candidates admitted into Open Merit under $A$ and $B$, respectively.

1. **Open Merit Stage**:
   Since Open Merit selects the top $\min(|X|, q_{\text{GEN}})$ candidates under the master order $\succ_j$:
   - If $c'$ does not place in the top $q_{\text{GEN}}$ of $B$, then $H_{\text{GEN}}(B) = H_{\text{GEN}}(A)$.
   - If $c'$ places in the top $q_{\text{GEN}}$ of $B$, then $c'$ enters $H_{\text{GEN}}(B)$, displacing at most one candidate $c_{\text{disp}} \in H_{\text{GEN}}(A)$ who had the lowest priority in $H_{\text{GEN}}(A)$.
   - In either case, for all $c \in H_{\text{GEN}}(B) \setminus \{c'\}$, we have $c \in H_{\text{GEN}}(A)$.

2. **Reserved Compartments Stage**:
   The remaining applicant pool for reserved seats is $A_{\text{rem}} = A \setminus H_{\text{GEN}}(A)$ and $B_{\text{rem}} = B \setminus H_{\text{GEN}}(B)$.
   - If $c'$ was not admitted to Open Merit, $c'$ enters $B_{\text{rem}}$. For any category $k$, the arrival of $c'$ can displace at most one candidate from category $k$.
   - If $c'$ was admitted to Open Merit, the displaced candidate $c_{\text{disp}}$ enters $B_{\text{rem}}$. Let $\text{cat}(c_{\text{disp}}) = k^*$. Then $c_{\text{disp}}$ can only compete for category $k^*$.
   - For all other categories $k \ne k^*$, the available applicant pool is unchanged or smaller, so no chosen candidate in category $k$ is displaced.
   - For category $k^*$, the candidates chosen from $B_{\text{rem}}$ are the top $q_{k^*}$ candidates of category $k^*$. Since $c_{\text{disp}}$ had lower priority than everyone in $H_{\text{GEN}}(A)$, adding $c_{\text{disp}}$ to the reserved pool can only displace a candidate with strictly lower priority than $c_{\text{disp}}$.
   - Therefore, any candidate $c \ne c'$ chosen in $Ch_j(B)$ must have had high enough priority to be chosen in $Ch_j(A)$.

3. **Conclusion**:
   $c \in Ch_j(A \cup \{c'\}) \implies c \in Ch_j(A)$. Substitutability holds. $\blacksquare$

### Empirical Verification
Exhaustively verified in `test_audit_01_substitutability_exhaustive_enumeration` across all combinations of candidates and categories. **Zero violations observed.**

---

## 3. Stability Trade-Offs in Case B (De-reservation)

### Theorem 2 (Instability of Localized Refill)
*Let $\mu$ be the candidate-optimal stable matching produced by Quota Deferred Acceptance with unfilled reserved seats $u_{j, k} > 0$. Any mechanism that reallocates converted seats $u_{j, k}$ strictly to unallocated candidates without allowing previously rejected candidates to re-propose does NOT guarantee stability.*

### Constructive Proof
Consider the 3-candidate, 2-internship market from `test_audit_06`:
- $j_1$ has openings: `GEN: 1, ST: 1`.
- $j_2$ has openings: `GEN: 1`.
- $P(c_0) = j_1$ (Priority $95$, GEN)
- $P(c_1) = j_1 \succ j_2$ (Priority $80$, GEN)
- $P(c_2) = j_1$ (Priority $75$, GEN)
- No ST applicants apply.

1. **Round 1 matching under original quotas**:
   $$\mu = \{(c_0, j_1), (c_1, j_2), (c_2, \emptyset)\}$$
   $j_1$ has 1 vacant ST seat. Matching $\mu$ is stable with respect to the original quotas.

2. **Case B Conversion**:
   The ST seat is converted to Open Merit. $j_1$ now has 2 Open Merit seats.
   A localized refill mechanism inspects only unallocated candidates: $\{c_2\}$.
   It assigns $c_2$ to $j_1$.
   The resulting allocation is:
   $$\mu' = \{(c_0, j_1), (c_2, j_1), (c_1, j_2)\}$$

3. **Blocking Pair Evaluation**:
   - $c_1$ strictly prefers $j_1$ over $\mu'(c_1) = j_2$.
   - $j_1$'s choice function over $\{c_0, c_2\} \cup \{c_1\}$ with 2 Open Merit seats:
     $$\text{Pool} = \{c_0 (95), c_1 (80), c_2 (75)\}$$
     $$Ch_{j_1}^{\text{de-reserved}}(\{c_0, c_2, c_1\}) = \{c_0, c_1\}$$
   - Since $c_1 \in Ch_{j_1}^{\text{de-reserved}}(\{c_0, c_2, c_1\})$, the pair $(c_1, j_1)$ **blocks $\mu'$**.

4. **Conclusion**:
   Candidate $c_1$ suffers justified envy against $c_2$. Localized refill violates stability. $\blacksquare$

### Resolution Strategy & Theorem 3 (Stability of Round-2 Rematching)
To achieve true stability post-conversion, M3.2 implemented Round-2 Rematching:

#### Theorem 3 (Global Stability under Converted Quotas)
*Let $\mathcal{J}'$ denote the internship listing with converted quotas $q'_{j, \text{GEN}} = q_{j, \text{GEN}} + \sum_{k \ne \text{GEN}} u_{j, k}$. If Candidate-Proposing Deferred Acceptance is executed on the reconstructed market with active preferences and converted quotas $\mathcal{J}'$, the resulting matching $\mu^*$ has **zero blocking pairs** ($BP(\mu^*) = \emptyset$) with respect to the converted quotas.*

#### Verification in Milestone M3.2
- **Counterexample Resolved**: In `test_audit_06_case_b_rematch_reallocation_and_stability`, candidate $c_1$ re-proposes to $j_1$ upon conversion of the ST seat to Open Merit. Candidate $c_1$ is admitted to $j_1$, which vacates $j_2$. Candidate $c_2$ is then admitted to $j_2$.
- **Validation Outcome**: `AllocationValidator.validate_full_matching` verifies $\mu^*$ against active converted quotas:
  $$\text{Violations} = 0, \quad \text{Blocking Pairs} = 0, \quad \text{Stable} = \text{True}$$
- **Operational Trade-off**: The engine preserves `mode="local_refill"` as an optional administrative mode for settings where notification finality supersedes stability.

---

## 4. Analysis of Candidate Preference Rank in Priority Score

### Proposition 1 (Strategy-Proofness Breakdown)
*When internship priority $P(j)$ depends strictly monotonically on candidate preference rank $\text{Rank}(c, j)$, the Candidate-Proposing Deferred Acceptance algorithm ceases to be strategy-proof for candidates.*

### Proof
In standard Deferred Acceptance, truthful preference revelation is a dominant strategy (Dubins & Freedman 1981, Roth 1982) because an internship's ranking of candidates is independent of candidate submissions:
$$P(j) \perp P(c)$$
When priority is modified to:
$$\text{PriorityScore}(c, j) = w_{\text{comp}} \cdot S(c, j) + w_{\text{pref}} \cdot (6 - \text{Rank}(c, j))$$
Suppose Candidate $c$ has true preferences $j_{\text{ambitious}} \succ_c j_{\text{safe}}$.
- If $c$ reports truthfully:
  - $\text{Rank}(c, j_{\text{safe}}) = 2 \implies \text{PriorityScore} = w_{\text{comp}} \cdot S + 4 \cdot w_{\text{pref}}$.
  - If $c$ is rejected from $j_{\text{ambitious}}$, they compete for $j_{\text{safe}}$ with reduced priority.
  - A competitor $c'$ with lower compatibility who falsely ranked $j_{\text{safe}}$ at rank 1 achieves priority $w_{\text{comp}} \cdot S' + 5 \cdot w_{\text{pref}}$.
  - If $5 \cdot w_{\text{pref}} - 4 \cdot w_{\text{pref}} > w_{\text{comp}} \cdot (S - S')$, competitor $c'$ is admitted and $c$ is rejected.
- If $c$ strategically manipulates their submission by falsely reporting $j_{\text{safe}} \succ_c j_{\text{ambitious}}$:
  - $c$ achieves rank 1 at $j_{\text{safe}}$, defeats $c'$, and is guaranteed a seat.
- Therefore, truthful reporting is strictly dominated by defensive manipulation. $\blacksquare$
