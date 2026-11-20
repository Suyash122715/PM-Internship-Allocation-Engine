# PMIS — Allocation Policy & Rule Provenance Audit
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-PROVENANCE-01`  
**Execution Date:** 2026-11-20  

---

## 1. Provenance Classification Framework

Every algorithmic rule, constraint, and objective parameter in the PMIS allocation engine is classified into one of five provenance categories:

1. `[STATUTORY_OFFICIAL]`: Directly verified in official Ministry of Corporate Affairs (MCA) Press Information Bureau (PIB) releases, Prime Minister's Internship Scheme portal guidelines (`pminternship.mca.gov.in`), or Lok Sabha / Rajya Sabha parliamentary records.
2. `[CONSTITUTIONAL_DOCTRINE]`: Grounded in authoritative Indian constitutional jurisprudence (e.g. Supreme Court precedent on affirmative action).
3. `[DATASET_CONVENTION]`: Derived from canonical scenario parameters or schemas in `data/processed/canonical/`.
4. `[ENGINEERING_DECISION]`: Algorithmic design choice made for mathematical tractability, operational efficiency, or system determinism.
5. `[SYNTHETIC_ASSUMPTION]`: Modeling heuristic introduced during development requiring policy confirmation from MCA.

---

## 2. Comprehensive Rule-by-Rule Provenance Matrix

| Rule / Constraint | Implemented Value / Mechanism | Provenance Classification | Authoritative Citation / Source | Governance & Legal Assessment |
|:---|:---|:---:|:---|:---|
| **RULE-01: Candidate Age** | 21 to 24 years as of application date | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 3, 2024); official portal eligibility | **Authoritative Statutory Invariant**. Hard filter enforced at preprocessing. |
| **RULE-02: Education Floor** | $\text{Tier}(c) \ge \text{Tier}(o_j)$ | `[STATUTORY_OFFICIAL]` | MCA Portal Guidelines: High School, ITI, Diploma, or Graduate | **Authoritative Statutory Invariant**. Prunes ineligible pairs before matching. |
| **RULE-03: Premier Institutions** | Exclude IIT, IIM, IISER, NIT, IIIT, NLU, NID | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): Premier institute graduates barred | **Authoritative Statutory Invariant**. Enforced as hard scheme veto. |
| **RULE-04: Higher Qualifications** | Exclude CA, CS, CMA, MBBS, BDS, MBA, Master's | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): Postgraduate degree holders barred | **Authoritative Statutory Invariant**. Enforced as hard scheme veto. |
| **RULE-05: Govt Family Member** | Ineligible if permanent govt employee in family | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): Family govt employee barred | **Authoritative Statutory Invariant**. Enforced as hard scheme veto. |
| **RULE-06: Annual Income Ceiling** | Annual family income $\le$ ₹8,00,000 | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): EWS family income threshold | **Authoritative Statutory Invariant**. Enforced as hard scheme filter. |
| **RULE-07: Prior Apprenticeship** | Exclude prior NATS / NAPS certifications | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): Active/prior skilling barred | **Authoritative Statutory Invariant**. Enforced as hard scheme filter. |
| **RULE-11: Choice Limit** | At most 5 ranked choices ($K \le 5$) | `[STATUTORY_OFFICIAL]` | PIB Delhi MCA Release (Oct 2024): Up to five choices on portal | **Authoritative Operational Limit**. Enforced in `PreferenceBuilder`. |
| **RULE-12: Single Allocation** | At most 1 allocation per candidate ($\sum X_{ij} \le 1$) | `[STATUTORY_OFFICIAL]` | Scheme Directive: Non-overlapping government internship subsidy | **Fundamental Matching Invariant**. Guaranteed by Deferred Acceptance. |
| **RULE-13: Vertical Quotas** | Open-Merit-First: `GEN`, `OBC_NCL`, `SC`, `ST`, `EWS` | `[CONSTITUTIONAL_DOCTRINE]` | Supreme Court of India (*Indra Sawhney v. UOI*, *R.K. Sabharwal*) | **Legally Sound**. Reserved candidates qualifying on merit take Open Merit seats. |
| **RULE-14: Private Sector Mandate** | Configurable via `enforce_social_reservations` | `[ENGINEERING_DECISION]` | Lok Sabha Q&A (Dec 2024): Reservations are centralized portal inclusion tools | **Configurable**. Private corporate partners do not have rigid constitutional plant quotas. |
| **RULE-15: Aspirational Boost** | $+100 \times w_{\text{dist}}$ additive priority points | `[SYNTHETIC_ASSUMPTION]` | PIB releases emphasize Aspirational District focus; exact formula is synthetic | **Design Heuristic**. Current weight ($+45$) overwhelms compatibility. Needs recalibration. |
| **Preference in Priority** | $+20 \times (6 - \text{Rank}) \times w_{\text{pref}}$ | `[DATASET_CONVENTION]` | Canonical `allocation_scenarios.parquet` objective weight | **Compromises Strategy-Proofness**. Should be removed or strictly capped. |
| **Case B: De-reservation** | Unfilled reserved seats convert to Open Merit | `[SYNTHETIC_ASSUMPTION]` | Engineering mechanism to prevent deadweight private vacancy loss | **Unverified Policy**. In public recruitment, de-reservation requires statutory sanction. |
| **Case C: Replacement Refill** | Localized waitlist refill without rematching | `[ENGINEERING_DECISION]` | Standard administrative matching practice to preserve notification finality | **Trade-off**. Guarantees operational stability, but creates potential justified envy. |

---

## 3. Policy Clarification Recommendations for MCA

The following three areas represent policy ambiguities where engineering assumptions currently operate in lieu of published administrative orders:

1. **De-reservation Authority & Mop-up Windows**:
   - *Current Engineering Rule*: If an ST/SC reserved seat is unfilled after all applicants are evaluated, it is automatically converted to an Open Merit seat in the same round.
   - *Policy Ambiguity*: Does the Government of India authorize immediate de-reservation in the pilot year, or must unfilled reserved seats be rolled over into a secondary national mop-up application window?
2. **Horizontal Representation Shortfall Spillovers**:
   - *Current Engineering Rule*: Compartmentalized horizontal reservation is evaluated within vertical categories.
   - *Policy Ambiguity*: If an internship cannot fill its 33% female target within the ST category, does that female obligation spill into the Open Merit pool, or does it lapse?
3. **Aspirational District Weighting Cap**:
   - *Current Engineering Rule*: Aspirational district youth receive up to $+45$ points on a 100-point composite priority scale.
   - *Policy Ambiguity*: Can affirmative geographic preference override fundamental technical qualification, or should it act strictly as a secondary priority filter among qualified applicants?
