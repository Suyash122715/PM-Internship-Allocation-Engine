# Quota-Aware Allocation Engine: Algorithmic Specification
> **Document**: `ALLOCATION_ENGINE.md`  
> **Status**: Mathematical Specification & Design Architecture  
> **Core Algorithm**: Quota-Extended Many-to-One Deferred Acceptance (Gale–Shapley)  
> **Central Technical Contribution of SIH25033**

---

## 1. Problem Formulation

The allocation problem matches a set of candidates $\mathcal{C} = \{c_1, c_2, \dots, c_N\}$ to a set of internship opportunities $\mathcal{O} = \{o_1, o_2, \dots, o_M\}$.

### 1.1 Invariants & Fundamental Constraints
1. **Many-to-One Assignment**: Each candidate receives **at most one** internship allocation ($\sum_j X_{ij} \le 1$). Each internship $o_j$ can accept up to its physical seat capacity $C_j$:
   $$\sum_{i=1}^N X_{ij} \le C_j \quad \forall j \in \{1, \dots, M\}$$
2. **Statutory Eligibility (Hard Filter)**: A candidate $c_i$ is eligible for $o_j$ only if:
   - Age $\in [21, 24]$.
   - Annual family income $\le$ ₹8,00,000.
   - No immediate family member in regular government service.
   - Candidate holds no degree from excluded premier institutions (IIT/IIM/IISER/NIT/IIIT/NLU) and holds no post-graduate qualification.
   - Candidate education tier meets the opening's minimum education tier floor ($\text{Tier}(c_i) \ge \text{Tier}(o_j)$).
   If any statutory condition fails, $(c_i, o_j)$ is **strictly unacceptable** ($X_{ij} = 0$).

---

## 2. Preference Construction

### 2.1 Candidate Preferences ($\succ_{c_i}$)
Each candidate $c_i$ specifies a strictly ranked preference list over up to 5 acceptable internships:
$$o_{j_1} \succ_{c_i} o_{j_2} \succ_{c_i} o_{j_3} \succ_{c_i} o_{j_4} \succ_{c_i} o_{j_5} \succ_{c_i} \emptyset$$
* Extracted directly from `allocation_preferences.parquet` (ranks $1 \dots 5$).
* Only internships meeting statutory eligibility are retained in the candidate's active choice list.

### 2.2 Internship Preferences ($\succ_{o_j}$)
Following the Milestone M3.1 audit and M3.2 corrective implementation, internship priority is strictly decoupled from candidate preference rank ($P(o_j) \perp P(c_i)$):
$$\text{PriorityScore}(c_i, o_j) = \text{round}(\hat{S}_{ij}, 4)$$
where:
- $\hat{S}_{ij} \in [0, 100]$ is the pairwise compatibility score from the evaluated compatibility provider.
- **Preference Rank Decoupling ($w_{\text{pref}} = 0$)**: Candidate preference ordering operates exclusively through the proposal sequence of Candidate-Proposing Deferred Acceptance. Eliminating rank-based bonus points protects strict strategy-proofness, preventing defensive manipulation (e.g., gaming top choices).
- **Aspirational District Attribution**: Resident status in a NITI Aayog Aspirational District is tracked as metadata for downstream affirmative reporting rather than distorting core merit ranking.

### Deterministic Tie-Breaking ($\tau(c_i, o_j)$)
When two candidates $c_a, c_b$ have identical priority scores for $o_j$, ties are broken deterministically using a cryptographic hash:
$$\tau(c_i, o_j) = \text{CRC32}(\text{candidate\_id} \parallel \text{internship\_id} \parallel \text{seed})$$
This ensures 100% reproducible, manipulation-proof rankings.

---

## 3. Affirmative Action & Quota Representation

In accordance with [`docs/phase4_rule_verification.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_rule_verification.md) (Rule 13), affirmative action goals are modeled as **configurable policy parameters** rather than rigid constitutional plant-level mandates.

### 3.1 Vertical Quota Categories
For each internship $o_j$ with capacity $C_j$, seats are partitioned into category compartments:
$$C_j = q_{j, \text{GEN}} + q_{j, \text{OBC}} + q_{j, \text{SC}} + q_{j, \text{ST}} + q_{j, \text{EWS}}$$
* `GEN` (General / Open Seats): Open to all candidates strictly on merit/score, regardless of social category.
* `OBC`, `SC`, `ST`, `EWS` (Reserved Seats): Reserved for candidates possessing the respective category credential.

### 3.2 Horizontal Quotas (Women & PwD)
- **Women Reservation**: Target 33% representation.
- **PwD Reservation**: Target 4% representation.
Enforced using **compartmentalized horizontal reservation**: evaluated first within each vertical category to determine if minimum thresholds are satisfied without displacing higher-priority vertical allocations.

---

## 4. Quota-Extended Deferred Acceptance Algorithm

We implement a **Candidate-Proposing Deferred Acceptance (DA)** mechanism with structured choice functions:

```mermaid
flowchart TD
    Init[Initialize: All Candidates Unmatched; All Internships Empty] --> RoundStart[Begin Application Round]
    RoundStart --> Propose[Each Unmatched Candidate Proposes to their Most Preferred Acceptable Internship]
    Propose --> CheckVeto{Hard Veto or Statutory Ineligible?}
    CheckVeto -->|Yes| RejectImmediate[Candidate Immediately Rejected]
    CheckVeto -->|No| ProcessSeats[Internship Evaluates Proposing + Tentatively Held Candidates]
    ProcessSeats --> StepOpen[Step 1: Fill Open / General Seats strictly by Priority Score]
    StepOpen --> StepCat[Step 2: Fill Reserved Seats by Category Priority Score]
    StepCat --> StepHoriz[Step 3: Evaluate Horizontal Quotas Women / PwD]
    StepHoriz --> HoldReject[Hold Top Candidates up to Capacity C_j; Reject Excess Candidates]
    HoldReject --> AnyProposals{Were any candidates rejected who have remaining preferences?}
    AnyProposals -->|Yes| RoundStart
    AnyProposals -->|No| CaseBCheck{Unfilled Reserved Seats exist AND Case B enabled?}
    CaseBCheck -->|Yes| VacancyConversion[Execute Case B: De-reservation / Vacancy Conversion]
    VacancyConversion --> Reallocate[Fill Converted Seats from Remaining Unmatched Pool]
    CaseBCheck -->|No| Finalize[Finalize Allocations & Generate Decision Audit Logs]
    Reallocate --> Finalize
```

---

## 5. Critical Algorithmic Cases

### 5.1 Case B: Vacancy-Based Conversion (De-reservation)
* **Problem**: In localized or specialized postings, reserved category quotas ($q_{j, k}$) may exceed the number of qualified applicants from category $k$. Leaving these seats vacant creates artificial deadweight loss.
* **Conversion Policy**:
  1. Once all candidates in category $k$ have been considered, if $u_{j, k} > 0$ reserved seats remain unfilled:
  2. The algorithm checks scenario policy flag `enforce_social_reservations`.
  3. If conversion is authorized by policy, the $u_{j, k}$ seats are converted to **Open (General) Seats**:
     $$q'_{j, \text{GEN}} = q_{j, \text{GEN}} + \sum_{k \ne \text{GEN}} u_{j, k}$$
  4. An audited de-reservation event is logged with timestamp, opening ID, original category, and conversion rationale.
  5. **Execution Modes**:
     - **Mode B (`mode="rematch"`, Default)**: Reconstructs the active market with updated converted quotas ($q'_{j, \text{GEN}}$) and re-runs Deferred Acceptance from the beginning. This allows candidates who were rejected from $j$ in Round 1 and settled for lower choices to propose to the newly opened Open Merit capacity, unblocking cascades and guaranteeing **0 blocking pairs** (full stability under active converted quotas).
     - **Mode A (`mode="local_refill"`, Administrative Mode)**: Fills newly converted seats strictly from currently unallocated candidates, preserving previously issued tentative match notifications without chain displacements. Global stability is not guaranteed under this mode.

### 5.2 Case C: Replacement Logic & Candidate Withdrawal
* **Problem**: Following matching, an allocated candidate may withdraw, decline the offer, or fail physical verification at the corporate plant.
* **Operational Modes (`ReplacementMode`)**:
  - **Mode B (`FULL_REMATCH`, Default)**: Reconstructs the active matching market excluding the departing candidate and re-runs Deferred Acceptance. Candidates displaced to lower preferences are given the opportunity to move up into the newly vacated seat, unblocking downstream vacancies and guaranteeing global stability (`stability_guaranteed = True`).
  - **Mode A (`LOCAL_REFILL`, Administrative Mode)**: Refills the single vacated opening strictly from eligible unallocated candidates on the waitlist, freezing all other existing allocations. Guarantees notification finality for all other candidates at the expense of global stability (`stability_guaranteed = False`).

---

## 6. Stability Definition for Quota-Constrained Matching

In standard Gale-Shapley without quotas, a matching $\mu$ is stable if there is no blocking pair $(c, o)$. Under quota constraints, stability must be redefined relative to the **internship's choice function** $Ch_j$:

### Quota-Aware Blocking Pair Definition
A pair $(c_i, o_j)$ blocks matching $\mu$ if and only if:
1. Candidate $c_i$ strictly prefers $o_j$ to their assigned match $\mu(c_i)$:
   $$o_j \succ_{c_i} \mu(c_i)$$
2. Candidate $c_i$ is statutorily eligible for $o_j$.
3. Candidate $c_i$ would be selected by $o_j$'s choice function if added to $o_j$'s tentatively held cohort:
   $$c_i \in Ch_j\left(\mu(o_j) \cup \{c_i\}\right)$$

If no such pair $(c_i, o_j)$ exists across the entire market, the matching is **Quota-Stable**.

---

## 7. Benchmarking Suite & Baselines

To prove the superiority and stability of our allocation engine, we benchmark against three alternative allocation mechanisms:

| Mechanism | Description | Strengths | Known Flaws |
|:---|:---|:---|:---|
| **1. First-Come-First-Served (FCFS)** | Allocates candidates in order of application timestamp until capacity is exhausted. | Simple, mimics naive portals. | High blocking pairs, unfair to qualified late applicants, poor quota distribution. |
| **2. Greedy Compatibility Matching** | Iteratively allocates the highest compatibility pair $(c, o)$ globally. | High average compatibility. | Unstable; violates candidate preference order; creates envy. |
| **3. Vanilla Gale–Shapley DA** | Multi-seat candidate-proposing DA without quota compartments. | Candidate-optimal, stable. | Fails affirmative action / category representation. |
| **4. Proposed Quota-Extended DA** | Candidate-proposing DA with category compartments, Case B conversion, and Case C replacement. | **Quota-compliant, candidate-optimal within policy, stable, auditable.** | Computational overhead of multi-round displacement. |

---

## 8. Evaluation Metrics

1. **Match Quality**:
   - Total candidates allocated ($\sum X_{ij}$).
   - Allocation Rate ($\frac{\text{Allocated}}{\text{Eligible Candidates}}$).
   - Mean / Median Candidate Preference Rank (1.0 = ideal).
   - Mean Compatibility Score of matched pairs ($\bar{S}$).
2. **Affirmative Action Performance**:
   - Category-wise quota fill rate (SC, ST, OBC, EWS, PwD, Women).
   - Unfilled reserved seat rate before and after Case B conversion.
3. **Stability & Correctness**:
   - Blocking pair count (Target: 0).
   - Duplicate allocation count (Strict invariant: 0).
   - Capacity violation count (Strict invariant: 0).
4. **Computational Efficiency**:
   - Total runtime (seconds).
   - Number of proposal iterations.
