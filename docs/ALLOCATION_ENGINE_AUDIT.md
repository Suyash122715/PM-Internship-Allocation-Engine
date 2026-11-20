# PMIS — Independent Allocation Engine Correctness Audit
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-AUDIT-01`  
**Execution Date:** 2026-11-20  
**Audit Scope:** Two-Sided Preferences, Quota Choice Functions, Stability Validators, Case B/C Dynamics, and Policy Provenance  
**Target Codebase:** `src/allocation/` (`preference_builder.py`, `internship_priority.py`, `deferred_acceptance.py`, `quota_policy.py`, `replacement.py`, `validators.py`, `explanations.py`)  

---

## 1. Executive Summary & Audit Taxonomy

Following the completion of Milestone M3 (Deferred Acceptance Core), an independent mathematical, algorithmic, and policy audit was conducted. In accordance with audit standards, findings are categorized into three distinct classes:

```
[CONFIRMED DEFECT]      : Algorithmic or mathematical inconsistencies with proven counterexamples.
[THEORETICAL CONCERN]   : Axiomatic compromises (e.g. strategy-proofness or stability trade-offs).
[POLICY QUESTION]       : Statutory ambiguities requiring Ministry of Corporate Affairs (MCA) resolution.
```

### Summary of Audit Findings

| Audit Dimension | Finding Classification | Core Finding Summary | Impact on Allocation |
|:---|:---:|:---|:---|
| **1. Preference Coupling** | `[THEORETICAL CONCERN]` | Candidate preference rank is injected into internship priority score ($w_{\text{pref}} \cdot (6 - \text{Rank})$). | Violates two-sided preference independence; reintroduces "Boston-mechanism" strategic manipulation. |
| **2. Aspirational Bonus** | `[CONFIRMED DEFECT]` | In `pmis_scen_aspirational_stress`, aspirational bonus ($+45.0$ pts) exceeds maximum compatibility fit ($40.0$ pts). | A candidate with passing score (50.0) strictly defeats a top candidate (95.0), regardless of skill match. |
| **3. Choice Function** | `[VERIFIED SECURE]` | Open-Merit-First choice function strictly satisfies Substitutability and the Law of Aggregate Demand. | Proven via exhaustive permutation tests ($2^6$ and $2^8$ cohorts, 0 violations). |
| **4. Validator Quota Scope** | `[CONFIRMED DEFECT]` | `check_blocking_pairs_quota` evaluated post-conversion matches against *pre-conversion* quotas. | Masked blocking pairs created by Case B localized refills. |
| **5. Case B Localized Refill** | `[CONFIRMED DEFECT]` | Refilling converted seats from unallocated candidates creates justified envy (blocking pairs) against candidates settled in lower choices. | Mathematically proven counterexample; creates instability unless resolved via round-based rematching. |
| **6. Case C Localized Refill** | `[THEORETICAL CONCERN]` | Localized replacement trades off global stability for administrative finality. | Displaced candidates settled in lower choices cannot claim vacated higher choices without rematching. |
| **7. Policy Provenance** | `[POLICY QUESTION]` | Private corporate quota mandates and de-reservation timing lack authoritative statutory grounding. | Must remain configurable parameters rather than rigid statutory assumptions. |

---

## 2. Two-Sided Preference Audit

### 2.1 The Current Composite Priority Formula
In [`src/allocation/internship_priority.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/internship_priority.py), internship priority is computed as:
$$\text{PriorityScore}(c_i, o_j) = w_{\text{comp}} \cdot S(c_i, o_j) + w_{\text{pref}} \cdot (6 - \text{Rank}_{i, j}) \times 20 + w_{\text{dist}} \cdot \mathbf{1}_{\text{aspirational}}(c_i) \times 100$$

### 2.2 Investigation Questions & Findings

#### Q1: Why does internship-side priority depend on candidate-side preference rank?
*Provenance*: Derived from `objective_weight_preference` in canonical scenario table `allocation_scenarios.parquet`. The original dataset designers attempted to reward allocations where candidates received higher preference ranks by blending preference rank into the objective.

#### Q2 & Q3: Are candidate preferences and internship priorities conceptually independent? Does the formula create unintended correlation?
*Finding*: **No, they are not independent.**
In two-sided matching theory (Roth & Sotomayor, 1990), $P(c)$ represents candidate welfare, while $P(j)$ represents employer merit. Blending $P(c)$ into $P(j)$ creates a **feedback loop**:
1. Candidate $c_1$ ranks Internship $j_1$ as Choice #1 $\implies$ receives $+20$ points at $j_1$.
2. Candidate $c_2$ ranks Internship $j_1$ as Choice #2 $\implies$ receives $+16$ points at $j_1$.
3. **Loss of Strategy-Proofness**: Candidate $c_2$ with superior qualification ($S = 85$) can be leapfrogged by Candidate $c_1$ with inferior qualification ($S = 75$) purely because $c_1$ ranked $j_1$ first (proven in `test_audit_03_preference_rank_feedback_distortion`).
4. **Vulnerability to Manipulation**: Candidates are incentivized to engage in "defensive ranking" (avoiding an ambitious dream internship at #1 because dropping an internship to #2 costs priority points). This converts Deferred Acceptance into a hybrid Boston Mechanism!

#### Q4: Can the aspirational district bonus overwhelm compatibility scores?
*Finding*: **Yes, completely.**
In `pmis_scen_aspirational_stress` ($w_{\text{comp}} = 0.40, w_{\text{dist}} = 0.45, w_{\text{pref}} = 0.15$):
- Candidate $c_{\text{asp}}$ ($S = 50.0$, Aspirational): $\text{Score} = (0.40 \times 50) + (0.15 \times 100) + (0.45 \times 100) = 20 + 15 + 45 = \mathbf{80.0}$.
- Candidate $c_{\text{merit}}$ ($S = 95.0$, Non-Aspirational): $\text{Score} = (0.40 \times 95) + (0.15 \times 100) + (0.45 \times 0) = 38 + 15 + 0 = \mathbf{53.0}$.
- **Result**: $c_{\text{asp}}$ defeats $c_{\text{merit}}$ by **27.0 points** despite $c_{\text{merit}}$ having nearly double the technical compatibility (proven in `test_audit_04_aspirational_bonus_overwhelming_compatibility`). The bonus ($45.0$) exceeds the *entire maximum possible compatibility contribution* ($0.40 \times 100 = 40.0$).

---

## 3. Quota Choice-Function & Axiomatic Stability Audit

### 3.1 Verification of Open-Merit-First Choice Function
In [`src/allocation/quota_policy.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/quota_policy.py), seats are partitioned into:
$$C_j = q_{j, \text{GEN}} + \sum_{k \in \mathcal{K}} q_{j, k}$$
where $\mathcal{K} = \{\text{OBC\_NCL}, \text{SC}, \text{ST}, \text{EWS}\}$.

### 3.2 Formal Axiomatic Properties
1. **Substitutability (Kelso & Crawford 1982)**:
   $$c \in Ch_j(A \cup \{c'\}) \implies c \in Ch_j(A) \quad (\forall c \ne c')$$
   *Verification*: Exhaustively evaluated across all $2^6 = 64$ and $2^8 = 256$ subsets of candidates with mixed social categories. **0 violations detected** (`test_audit_01_substitutability_exhaustive_enumeration`).
2. **Law of Aggregate Demand (Hatfield & Milgrom 2005)**:
   $$|A| \le |B| \implies |Ch_j(A)| \le |Ch_j(B)|$$
   *Verification*: Exhaustively evaluated across all subsets. **0 violations detected** (`test_audit_02_law_of_aggregate_demand_exhaustive`).
3. **Disjoint Compartments**:
   Verified that a candidate selected under Open Merit is strictly excluded from reserved quota competition, and no candidate is ever recorded in multiple compartments (`test_audit_09_candidate_disjoint_seat_compartments`).

> [!NOTE]
> **Applicability of Hafalir et al. (2013) Theorem**:
> The theoretical stability guarantee holds in our implementation because internships use a **single consistent priority ranking across both Open Merit and Reserved Compartments**. If affirmative action bonuses were applied differentially inside reserved compartments, substitutability would break.

---

## 4. Stability Validator Audit & Inconsistency Discovery

### 4.1 The Discovery
During the audit of `check_blocking_pairs_quota` in [`src/allocation/validators.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/validators.py), an inconsistency was uncovered:
- When checking whether a pair $(c, j)$ blocks matching $\mu$, the validator evaluated:
  $$c \in Ch_j\left(\mu(j) \cup \{c\}\right)$$
  using the **original un-converted internship listing** (`social_category_quotas`), even if Case B de-reservation had converted an unfilled reserved seat into an Open Merit seat!
- *Consequence*: Because the validator evaluated $Ch_j$ against the pre-conversion quotas (where the seat was still locked to ST/SC), neither the displaced General applicant nor the newly matched General applicant appeared selectable by $Ch_j$. This caused the validator to report **0 blocking pairs** when blocking pairs actually existed!

### 4.2 Adversarial Validation Verification
In `test_audit_05_adversarial_quota_blocking_pair_detection`, an adversarial allocation was injected (assigning an SC seat to an inferior SC applicant $S=65$ over a superior SC applicant $S=85$). The validator correctly identified the blocking pair, proving that the blocking pair detection logic itself is functional once supplied with the correct operational quotas.

---

## 5. Case B De-reservation: Stability Counterexample

### 5.1 Mathematical Proof of Justified Envy under Localized Refill
In [`src/allocation/replacement.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/replacement.py), `DeReservationManager` converts unfilled reserved seats to Open Merit and offers them strictly to **unallocated candidates** on the waitlist.

**Theorem (Localized Refill Instability)**:
*Refilling a de-reserved seat strictly from unallocated candidates violates global stability whenever a higher-priority candidate was rejected from that seat during primary rounds and matched to a lower preference.*

#### Proof by Concrete Counterexample (`test_audit_06`):
1. **Market Setup**:
   - $j_1$ has Capacity $= 2$ (Quotas: `GEN: 1, ST: 1`).
   - $j_2$ has Capacity $= 1$ (Quotas: `GEN: 1`).
   - Candidate $c_0$ (General, Priority $95$): Preferences $j_1$.
   - Candidate $c_1$ (General, Priority $80$): Preferences $j_1 \succ j_2$.
   - Candidate $c_2$ (General, Priority $75$): Preferences $j_1$.
   - No ST candidates apply.
2. **Primary Deferred Acceptance Matching**:
   - Round 1: $c_0, c_1, c_2$ propose to $j_1$.
   - $j_1$ has 1 GEN seat and 1 ST seat. $c_0$ takes the GEN seat.
   - $c_1$ and $c_2$ are rejected from $j_1$ because the second seat is reserved for ST!
   - Round 2: $c_1$ proposes to $j_2$ and is tentatively matched. $c_2$ has no more choices and becomes unmatched.
   - Primary matching ends: $\mu(c_0) = j_1, \mu(c_1) = j_2, \mu(c_2) = \emptyset$.
3. **Case B Localized Refill**:
   - The ST seat at $j_1$ is converted to Open Merit (`GEN: 2, ST: 0`).
   - `DeReservationManager` scans for *unallocated* candidates: $c_1$ is skipped because $c_1$ is matched to $j_2$.
   - Seat is allocated to unallocated candidate $c_2$!
   - Final matching: $\mu(c_0) = j_1, \mu(c_2) = j_1, \mu(c_1) = j_2$.
4. **Stability Evaluation**:
   - Does $c_1$ strictly prefer $j_1$ to $\mu(c_1) = j_2$? **YES ($j_1 \succ_{c_1} j_2$)**.
   - Does $j_1$ prefer $c_1$ over one of its allocated candidates?
     At $j_1$, both seats are now Open Merit. Candidates held are $c_0 (95)$ and $c_2 (75)$.
     Candidate $c_1$ has Priority $80 > 75$ ($c_2$)!
   - **Conclusion**: Pair $(c_1, j_1)$ forms a **STRICT BLOCKING PAIR**. Candidate $c_1$ suffers justified envy against $c_2$. $\blacksquare$

---

## 6. Case C Replacement Dynamics

### 6.1 Localized Refill vs Full Rematching
When a candidate withdraws or fails physical document verification:
- **Localized Refill (`ReplacementManager`)**: Refills the vacancy from unallocated applicants on the waitlist.
  - *Advantage*: Zero disruption to candidates already matched and issued offer letters.
  - *Theoretical Cost*: Does not guarantee global stability; a candidate settled in a lower choice who would have preferred this newly opened seat cannot claim it.
- **Full Rematching**: Reopening Deferred Acceptance proposals from the point of cancellation.
  - *Advantage*: Mathematically restores global stability.
  - *Operational Cost*: Triggers cascading reallocations ("domino effect") where candidates already notified of placements have their matches altered.

---

## 7. Policy Provenance Matrix

Every rule in the allocation engine has been audited against authoritative government publications, dataset conventions, and architectural decisions:

| Rule / Mechanism | Implemented Formulation | Authoritative Provenance Source | Classification | Operational Recommendation |
|:---|:---|:---|:---:|:---|
| **Age Eligibility** | 21 to 24 years | PIB Delhi MCA Release (Oct 3, 2024) | `verified` | Maintain hard filter. |
| **Education Floor** | Candidate Tier $\ge$ Minimum Required Tier | Official Scheme Portal Guidelines | `verified` | Maintain hard filter. |
| **Premier Inst Bar** | Exclude IIT/IIM/IISER/NIT/IIIT/NLU/NID | PIB Delhi MCA Release (Oct 2024) | `verified` | Maintain hard scheme veto. |
| **Higher Qual Bar** | Exclude CA/CS/MBBS/MBA/Post-Grad | PIB Delhi MCA Release (Oct 2024) | `verified` | Maintain hard scheme veto. |
| **Govt Family Bar** | Exclude permanent regular govt family | PIB Delhi MCA Release (Oct 2024) | `verified` | Maintain hard scheme veto. |
| **Income Ceiling** | Annual family income $\le$ ₹8,00,000 | PIB Delhi MCA Release (Oct 2024) | `verified` | Maintain hard filter. |
| **Prior Skilling** | Exclude prior NATS/NAPS certification | PIB Delhi MCA Release (Oct 2024) | `verified` | Maintain hard filter. |
| **Choice Cap** | Up to 5 ranked choices ($K \le 5$) | Official Scheme Portal Guidelines | `verified` | Maintain choice limit. |
| **Aspirational Boost** | $+100 \times w_{\text{dist}}$ additive bonus | Policy intent verified (NITI Aayog); formula synthetic | `synthetic` | **Re-scale bonus** so it does not exceed 15-20% of compatibility score. |
| **Preference in Priority** | $+20 \times (6 - \text{Rank}) \times w_{\text{pref}}$ | Canonical Parquet objective weight | `engineering` | **Decouple**: Remove candidate rank from employer priority to preserve strategy-proofness. |
| **Vertical Quotas** | Open-Merit-First (GEN, OBC, SC, ST, EWS) | Supreme Court (*Indra Sawhney* precedent) | `verified` | Maintain Open-Merit-First choice function. |
| **De-reservation** | Unfilled reserved seats convert to GEN | Engineering operational assumption | `unverified` | Keep parameterized via scenario flag; document stability trade-off. |
| **Replacement Refill** | Localized waitlist refill | Engineering operational decision | `engineering` | Maintain for operational finality; document justified envy caveat. |

---

## 8. Summary of Action Items & Roadmap Impact

1. **Preference Decoupling**: Implement an option in `InternshipPriorityEngine` to decouple candidate preference rank from priority score, restoring true strategy-proofness.
2. **Aspirational Bonus Re-scaling**: Normalize the affirmative geographic boost so it acts as an equitable tie-breaker rather than overwhelming core technical qualifications.
3. **Validator Quota Synchronization**: Ensure `validators.py` evaluates stability against the *active operational quotas* (post-conversion) when auditing Case B outcomes.
4. **Documentation**: Persist formal proofs in [`docs/ALLOCATION_THEORETICAL_VALIDATION.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_THEORETICAL_VALIDATION.md) and provenance in [`docs/ALLOCATION_POLICY_PROVENANCE.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_POLICY_PROVENANCE.md).
