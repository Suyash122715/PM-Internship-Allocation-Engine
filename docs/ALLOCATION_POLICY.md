# PMIS — Allocation Policy & Governance Specification
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-POLICY-01`  
**Status:** Approved Algorithmic Policy  
**Effective Date:** 2026-11-20  

---

## 1. Statutory Context & Core Principles

The Prime Minister's Internship Scheme (PMIS) is a landmark initiative designed to provide 1 crore (10 million) youth with 12-month internship opportunities across India's top 500 companies.

Unlike pure commercial job matching, public internship allocation must balance four competing objectives:
1. **Candidate Welfare (Truthfulness & Choice)**: Candidates should receive their highest preferred internship possible. The mechanism should be strategy-proof (dominant-strategy incentive compatible) so candidates do not have to game the system.
2. **Company Operational Fit**: Companies must receive candidates who satisfy minimum technical and education requirements.
3. **Affirmative Action & Social Inclusion**: The scheme mandates equitable representation across social categories (SC, ST, OBC, EWS), gender (target 33% women), persons with disabilities (target 4% PwD), and youth from NITI Aayog Aspirational Districts.
4. **Transparency & Auditability**: Every allocation, tentative holding, rejection, and displacement must be mathematically determinable, reproducible, and explainable to candidates and auditors.

---

## 2. Statutory Eligibility Rules (Hard Constraints)

A candidate-internship pair $(c_i, o_j)$ is **statutorily acceptable** if and only if all verified government criteria are met. Any failure acts as a strict disqualification:

| Rule Code | Description | Threshold / Criterion | Government Reference | Enforcement Mechanism |
|:---|:---|:---|:---|:---|
| **RULE-01** | Candidate Age | 21 to 24 years as of application date | PIB MCA Oct 2024 | Hard Pre-filter |
| **RULE-02** | Education Floor | Candidate Tier $\ge$ Minimum Required Tier | Portal Guidelines | Hard Pair Filter |
| **RULE-03** | Premier Institute Bar | Graduation from IIT/IIM/IISER/NIT/IIIT/NLU barred | PIB MCA Oct 2024 | Hard Scheme Veto |
| **RULE-04** | Higher Qualification Bar | CA/CMA/CS/MBBS/BDS/MBA/Masters barred | PIB MCA Oct 2024 | Hard Scheme Veto |
| **RULE-05** | Govt Family Member Bar | Permanent regular govt employee in family barred | PIB MCA Oct 2024 | Hard Scheme Veto |
| **RULE-06** | Income Ceiling | Annual family income $\le$ ₹8,00,000 | PIB MCA Oct 2024 | Hard Pre-filter |
| **RULE-07** | Prior Apprenticeship | No prior NATS/NAPS certification | PIB MCA Oct 2024 | Hard Pre-filter |
| **RULE-11** | Application Preference Limit | Maximum 5 internship choices ($K \le 5$) | Portal Guidelines | Hard Choice Limit |
| **RULE-12** | Max Allocations | Maximum 1 allocated internship per candidate | Scheme Directive | Many-to-One Invariant |

---

## 3. Preference & Priority Generation Policy

### 3.1 Candidate Preferences ($P(c_i)$)
- Each candidate $c_i$ submits a strict ranking over up to 5 opportunities: $o_{(1)} \succ_{c_i} o_{(2)} \succ_{c_i} \dots \succ_{c_i} o_{(k)} \succ_{c_i} \emptyset$.
- An internship is pruned from $P(c_i)$ if $(c_i, o_j)$ fails statutory eligibility or triggers a hard company veto.
- Candidates express their genuine preferences without penalty; Deferred Acceptance ensures proposing to a dream opportunity does not jeopardize being considered for safety choices.

### 3.2 Internship Priority Function ($P(o_j)$)
Internships do not express arbitrary subjective preferences. Under the corrected M3.2 implementation, priority is strictly decoupled from candidate preference rank ($P(o_j) \perp P(c_i)$):

$$\text{PriorityScore}(c_i, o_j) = \text{round}(S(c_i, o_j), 4)$$

- $S(c_i, o_j) \in [0, 100]$: Pairwise compatibility score (predicted fit or audited score).
- **Preference Decoupling**: Candidate preference ranking is intentionally excluded from the priority score ($w_{\text{pref}} = 0$). Candidate preference operates exclusively through the proposal sequence of Candidate-Proposing Deferred Acceptance. This ensures true strategy-proofness so applicants can list dream opportunities without defensive gaming.
- **Affirmative Tracking**: Aspirational district residency and social credentials are tracked for affirmative action reporting and quota eligibility, avoiding arbitrary additive score inflations.

### 3.3 Deterministic Tie-Breaking ($\tau(c_i, o_j)$)
When two candidates achieve identical priority scores for an internship, ties are resolved deterministically using a cryptographic hash:
$$\tau(c_i, o_j) = \text{CRC32}\left(\text{candidate\_id} \parallel \text{internship\_id} \parallel \text{seed}\right)$$
This eliminates discretionary bias, prevents arbitrary insertion-order artifacts, and ensures identical matchings across independent runs.

---

## 4. Affirmative Action & Quota Policy

### 4.1 Vertical Reservation Compartments
For an internship with seat capacity $C_j$, seats are divided into vertical compartments:
$$C_j = q_{j, \text{GEN}} + q_{j, \text{OBC}} + q_{j, \text{SC}} + q_{j, \text{ST}} + q_{j, \text{EWS}}$$

#### Order of Seat Allocation (Supreme Court of India Precedent: *Indra Sawhney*, *R.K. Sabharwal*)
1. **Open Merit (GEN) Compartment First**:
   - Open merit seats ($q_{j, \text{GEN}}$) are filled strictly in order of descending $\text{PriorityScore}$, **without regard to social category**.
   - A reserved-category candidate (SC/ST/OBC/EWS) who qualifies on their own merit into the top $q_{j, \text{GEN}}$ positions is assigned to an **Open Merit seat**. They do **not** consume their community's reserved quota.
2. **Category Reserved Compartments Second**:
   - Once all open merit seats are filled, remaining candidates belonging to category $k \in \{\text{OBC}, \text{SC}, \text{ST}, \text{EWS}\}$ compete for reserved seats $q_{j, k}$ based on their priority score within that category.

### 4.2 Horizontal Reservation (Women & PwD)
- Target: 33% Women, 4% Persons with Disabilities.
- Policy: Implemented as **compartmentalized horizontal reservation**. Evaluated within each vertical compartment: if the minimum threshold is met naturally, no adjustments are made. If deficient, the lowest-ranked male/non-PwD candidate in that compartment is replaced by the highest-scoring qualifying female/PwD candidate of the **same social category**.

---

## 5. Algorithmic Extension Cases

### 5.1 Case B: De-reservation / Vacancy Conversion
- **Circumstance**: In specialized roles or localized postings, eligible applicants from a reserved category $k$ may be fewer than the reserved seats ($|\mathcal{C}_k \cap \text{Eligible}| < q_{j, k}$), leaving unfilled reserved vacancies $u_{j, k} > 0$.
- **Policy Conditions**:
  1. Conversion is only enabled if the scenario policy flag `enforce_social_reservations = True` explicitly permits de-reservation after primary matching rounds.
  2. All eligible applicants in category $k$ across the scheme market must have been exhausted.
  3. Unfilled seats $u_{j, k}$ are converted to Open Merit (`GEN`) seats:
     $$q'_{j, \text{GEN}} = q_{j, \text{GEN}} + \sum_{k \ne \text{GEN}} u_{j, k}$$
  4. Every conversion event is logged with opening ID, original category, seat count, and audit justification.
  5. **Rematching Protocol**:
     - **Mode B (`mode="rematch"`, Default)**: Re-runs Deferred Acceptance under converted quotas so candidates previously rejected from $j$ who settled for lower preferences can advance to the newly opened Open Merit capacity. Eliminates justified envy and achieves **0 blocking pairs**.
     - **Mode A (`mode="local_refill"`, Administrative Mode)**: Fills converted seats strictly from unallocated applicants, preserving previously notified placements at the expense of global stability.

### 5.2 Case C: Replacement & Verification Failure
- **Circumstance**: Following matching, an allocated candidate may withdraw, decline the offer, or fail physical document verification at the corporate plant.
- **Replacement Policy Modes**:
  - **Full Rematching (`ReplacementMode.FULL_REMATCH`, Default)**: In centralized round-based batching, the vacancy is released, and Deferred Acceptance is re-run for all active non-departing candidates. Guarantees global stability (`stability_guaranteed = True`).
  - **Local Vacancy Refill (`ReplacementMode.LOCAL_REFILL`, Administrative Mode)**: To avoid disrupting the entire national market, an internship with a newly opened vacancy re-offers the seat strictly to the next highest-priority eligible candidate from the unallocated waitlist (`stability_guaranteed = False`).

---

## 6. Documented Policy Assumptions & Unresolved Questions

| Policy Dimension | Current Working Assumption | Authoritative Status | Unresolved Policy Decision |
|:---|:---|:---:|:---|
| **Private Sector Quota Mandate** | Configurable at portal level; not a rigid legal corporate plant quota | PIB / Lok Sabha Q&A verified | Does an individual private corporate partner have legal authority to opt out of category quotas? |
| **De-reservation Timing** | Executed in a distinct post-matching reconciliation phase | Scheme Operational Assumption | Must de-reservation wait for a second national application round, or execute immediately at pilot cutoff? |
| **Horizontal Quota Priority** | Women evaluated within vertical categories | Supreme Court Precedent (*Rajesh Kumar Daria*) | If horizontal quota cannot be filled within a category, does it spill across categories? |
| **Document Verification Rejection** | Localized vacancy refill to avoid domino destabilization | Standard Matching Best Practice | Is a displaced candidate given a grace period to cure documentary discrepancies? |
