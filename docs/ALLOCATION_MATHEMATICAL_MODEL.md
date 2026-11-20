# PMIS — Allocation Mathematical Model & Stability Formulation
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-MATH-01`  
**Status:** Mathematical Foundations & Theorem Specification  

---

## 1. Market Definition

A two-sided many-to-one matching market is defined by the 6-tuple:
$$\mathcal{M} = \left(\mathcal{C}, \mathcal{J}, \mathbf{q}, \mathcal{P}_{\mathcal{C}}, \mathcal{P}_{\mathcal{J}}, \mathcal{E}\right)$$

where:
1. $\mathcal{C} = \{c_1, c_2, \dots, c_N\}$: Finite set of candidates.
2. $\mathcal{J} = \{j_1, j_2, \dots, j_M\}$: Finite set of internship openings.
3. $\mathbf{q} = (q_1, q_2, \dots, q_M) \in \mathbb{N}^M$: Capacity vector, where $q_j$ denotes the maximum number of candidates internship $j$ can admit.
4. $\mathcal{P}_{\mathcal{C}} = \{P(c) : c \in \mathcal{C}\}$: Profile of candidate strict preference orders over $\mathcal{J} \cup \{\emptyset\}$.
5. $\mathcal{P}_{\mathcal{J}} = \{P(j) : j \in \mathcal{J}\}$: Profile of internship strict priority orders over $\mathcal{C} \cup \{\emptyset\}$.
6. $\mathcal{E} \subseteq \mathcal{C} \times \mathcal{J}$: Statutory eligibility relation, where $(c, j) \in \mathcal{E}$ indicates candidate $c$ is legally and operationally eligible for internship $j$.

---

## 2. Invariants & Definitions

### Definition 1 (Matching)
A matching is a function $\mu: \mathcal{C} \cup \mathcal{J} \to \mathcal{P}(\mathcal{C}) \cup \mathcal{J} \cup \{\emptyset\}$ such that:
1. For every candidate $c \in \mathcal{C}$, $\mu(c) \in \mathcal{J} \cup \{\emptyset\}$.
2. For every internship $j \in \mathcal{J}$, $\mu(j) \subseteq \mathcal{C}$ and $|\mu(j)| \le q_j$.
3. Candidate-Internship Duality: $\mu(c) = j \iff c \in \mu(j)$.

### Definition 2 (Individual Rationality & Acceptability)
A matching $\mu$ is **individually rational** if:
1. For every $c \in \mathcal{C}$, $\mu(c) \succ_c \emptyset$ whenever $\mu(c) \ne \emptyset$.
2. For every $c \in \mathcal{C}$ and $j = \mu(c)$, $(c, j) \in \mathcal{E}$ (statutory eligibility).
3. For every $j \in \mathcal{J}$ and $c \in \mu(j)$, $c \succ_j \emptyset$ (no vetoed or unacceptable candidates).

---

## 3. Candidate-Proposing Deferred Acceptance (Standard Many-to-One)

### Algorithm Formulation (Gale-Shapley Many-to-One)
Let each internship $j$ have a capacity $q_j$ and a responsive preference order over sets of candidates induced by priority ranking $P(j)$.

1. **Initialization (Step 0)**:
   - All candidates are unmatched: $\mu_0(c) = \emptyset, \forall c \in \mathcal{C}$.
   - All internships hold empty cohorts: $H_j = \emptyset, \forall j \in \mathcal{J}$.
   - Each candidate's proposal list contains their acceptable internships in order of $P(c)$.
2. **Iteration (Step $t \ge 1$)**:
   - Each unmatched candidate $c$ with an unproposed acceptable internship in their list proposes to their highest-ranked remaining internship $j$.
   - Each internship $j$ receives a set of new proposals $A_j^t$.
   - Internship $j$ considers all candidates in $H_j^{t-1} \cup A_j^t$.
   - Internship $j$ tentatively holds the top $\min(|H_j^{t-1} \cup A_j^t|, q_j)$ candidates according to priority ranking $P(j)$, denoted $H_j^t = Ch_j(H_j^{t-1} \cup A_j^t)$.
   - All other candidates in $(H_j^{t-1} \cup A_j^t) \setminus H_j^t$ are **rejected**.
   - Rejected candidates remove $j$ from their preference list.
3. **Termination**:
   - The algorithm terminates when no unmatched candidate has an unproposed acceptable internship remaining.
   - The final matching is $\mu(j) = H_j^{\text{final}}$ for all $j \in \mathcal{J}$, and $\mu(c) = j$ if $c \in H_j^{\text{final}}$, else $\mu(c) = \emptyset$.

---

## 4. Stability Theory for Standard Deferred Acceptance

### Definition 3 (Blocking Pair)
Under standard many-to-one matching with responsive preferences, a pair $(c, j) \in \mathcal{C} \times \mathcal{J}$ **blocks** matching $\mu$ if:
1. $(c, j) \in \mathcal{E}$ (pair is statutorily eligible).
2. $j \succ_c \mu(c)$ (candidate strictly prefers $j$ to their assigned match).
3. Either:
   - $|\mu(j)| < q_j$ (internship $j$ has an unfilled seat), OR
   - $\exists c' \in \mu(j)$ such that $c \succ_j c'$ (internship $j$ strictly prefers $c$ over at least one of its currently matched candidates).

### Theorem 1 (Existence and Candidate-Optimality, Roth & Sotomayor, 1990)
*The Candidate-Proposing Deferred Acceptance algorithm terminates in finite time (at most $|\mathcal{C}| \cdot \max_{c} |P(c)|$ proposal steps) and produces a matching $\mu^*$ that is:*
1. **Stable**: No blocking pair $(c, j)$ exists.
2. **Candidate-Optimal**: For every candidate $c \in \mathcal{C}$, $\mu^*(c) \succeq_c \mu(c)$ for any other stable matching $\mu$.
3. **Strategy-Proof**: Truthful reporting of preferences $P(c)$ is a dominant strategy for all candidates.

---

## 5. Quota-Constrained Choice Functions & Stability

When internships have vertical category quotas, standard responsive preferences no longer apply. Instead, matching must be defined via **Choice Functions** $Ch_j: \mathcal{P}(\mathcal{C}) \to \mathcal{P}(\mathcal{C})$.

### 5.1 Vertical Quota Structure
Internship $j$ has capacity $q_j$ partitioned into disjoint category quotas:
$$q_j = q_{j, \text{GEN}} + \sum_{k \in \mathcal{K}} q_{j, k}$$
where $\mathcal{K} = \{\text{OBC}, \text{SC}, \text{ST}, \text{EWS}\}$. Each candidate $c$ belongs to exactly one category $\text{cat}(c) \in \{\text{GEN}\} \cup \mathcal{K}$.

### 5.2 Choice Function with Reserve Compartments ($Ch_j^{\text{quota}}(A)$)
Given an applicant set $A \subseteq \mathcal{C}$:
1. **Stage 1 (Open Merit / General Category)**:
   - All applicants $A$ compete together strictly by priority score $P(j)$.
   - The top $\min(|A|, q_{j, \text{GEN}})$ candidates are selected into $H_{\text{GEN}}$.
2. **Stage 2 (Reserved Categories)**:
   - For each category $k \in \mathcal{K}$, let $A_k = \{c \in A \setminus H_{\text{GEN}} : \text{cat}(c) = k\}$.
   - The top $\min(|A_k|, q_{j, k})$ candidates in $A_k$ according to $P(j)$ are selected into $H_k$.
3. **Output**:
   $$Ch_j^{\text{quota}}(A) = H_{\text{GEN}} \cup \bigcup_{k \in \mathcal{K}} H_k$$

### 5.3 Axiomatic Analysis of $Ch_j^{\text{quota}}$

#### Condition 1: Substitutability (Kelso & Crawford, 1982; Hatfield & Milgrom, 2005)
A choice function $Ch_j$ satisfies **substitutability** if for all $A \subseteq \mathcal{C}$ and $c, c' \in \mathcal{C}$ ($c \ne c'$):
$$c \in Ch_j(A \cup \{c'\}) \implies c \in Ch_j(A)$$
*(Adding a candidate $c'$ never causes an already chosen candidate $c$ to be retained if they would otherwise be rejected.)*

#### Theorem 2 (Substitutability of Open-Merit-First Reserves, Hafalir et al., 2013)
*When open-merit seats are filled first strictly by merit, and reserved seats are subsequently filled by category merit, the resulting choice function $Ch_j^{\text{quota}}$ satisfies **Substitutability** and the **Law of Aggregate Demand** ($|A| \le |B| \implies |Ch_j(A)| \le |Ch_j(B)|$).*

#### Corollary 1 (Stability Guarantee for Quota-DA)
*Because $Ch_j^{\text{quota}}$ satisfies Substitutability, Candidate-Proposing Deferred Acceptance using $Ch_j^{\text{quota}}$ is guaranteed to terminate at a matching $\mu_{\text{quota}}$ that is **Quota-Stable**: no candidate-internship pair $(c, j)$ blocks $\mu_{\text{quota}}$ under the choice function:*
$$\nexists (c, j) \text{ such that } j \succ_c \mu(c) \text{ and } c \in Ch_j^{\text{quota}}\left(\mu(j) \cup \{c\}\right)$$

---

## 6. Formal Verification of Invariants

Every executed allocation $\mu$ must satisfy the following 4 formal assertions:

$$\forall c \in \mathcal{C}: |\mu(c)| \le 1 \quad \text{[Uniqueness]}$$
$$\forall j \in \mathcal{J}: |\mu(j)| \le q_j \quad \text{[Capacity Bound]}$$
$$\forall (c, j) \text{ where } \mu(c) = j: (c, j) \in \mathcal{E} \quad \text{[Statutory Eligibility]}$$
$$\forall (c, j) \text{ where } \mu(c) = j: j \in P(c) \quad \text{[Individual Rationality]}$$
