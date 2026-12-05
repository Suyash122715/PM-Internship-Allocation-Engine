# PMIS — Allocation Engine Architecture Decisions & Trade-Offs
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-DECISIONS-01`  
**Execution Date:** 2026-11-20  

---

## 1. Architectural Decisions Summary

| Decision ID | Topic | Decision | Alternatives Considered | Rationale |
|:---|:---|:---|:---|:---|
| **ADR-ALLOC-01** | Matching Algorithm Paradigm | **Candidate-Proposing Deferred Acceptance (Gale–Shapley Many-to-One)** | Boston Mechanism (Immediate Acceptance), Top Trading Cycles (TTC), Global Linear Programming (ILP) | Candidate-proposing DA is strategy-proof for applicants, eliminates manipulation, guarantees elimination of justified envy (stability), and produces candidate-optimal outcomes. |
| **ADR-ALLOC-02** | Decoupling Compatibility from Matching | **Strict interface abstraction (`CompatibilityScoreProvider` / `MockCompatibilityProvider`)** | Hardcoding XGBoost predictions inside Gale-Shapley loops | Allows testing the matching engine independently from ML iterations. Enables seamless swapping with `OPT-01-BEST-TUNED` without modifying matching code. |
| **ADR-ALLOC-03** | Priority Function Formula | **Composite linear ranking**: $w_{\text{comp}} \cdot S_{ij} + w_{\text{pref}} \cdot (6 - \text{Rank}) + w_{\text{dist}} \cdot \mathbf{1}_{\text{asp}}$ | Pure compatibility score, Pure candidate preference | Balances merit/suitability with candidate desire and affirmative outreach to NITI Aayog Aspirational Districts. *(See ADR-ALLOC-08 for audit caveat)* |
| **ADR-ALLOC-04** | Tie-Breaking Mechanism | **Deterministic Cryptographic Hash**: $\text{CRC32}(c \parallel j \parallel \text{seed})$ | Arbitrary index/insertion order, Random lottery at runtime | Completely reproducible across platforms and runs; eliminates arbitrary insertion order artifacts. |
| **ADR-ALLOC-05** | Quota Model Representation | **Choice Functions with Open-Merit-First Compartments** | Running separate DA per category, Soft penalty in objective function | Mathematically proven to satisfy Substitutability (Hafalir et al., 2013), guaranteeing stability and compliance with Supreme Court of India precedent. |
| **ADR-ALLOC-06** | Case B: De-reservation | **Controlled Two-Stage Conversion** | Automatic instant conversion, Rigid zero-conversion | Prevents premature conversion of reserved seats while avoiding deadweight vacancy loss when eligible category applicants are exhausted. |
| **ADR-ALLOC-07** | Case C: Replacement Strategy | **Localized Vacancy Refill with fallback to Cohort Rematching** | Full national rematch on any single drop, Leaving seats permanently empty | Refilling locally protects already-notified candidates from domino displacements while preserving category requirements. |
| **ADR-ALLOC-08** | Preference Rank Decoupling | **Implemented Decoupled Priority Mode**: Employer priority independent of candidate preference rank ($w_{\text{pref}} = 0$) | Keeping $w_{\text{pref}} \cdot (6 - \text{Rank})$ inside priority formula | Eliminates defensive gaming. Restores strict strategy-proofness ($P(j) \perp P(c)$) so candidates can rank dream internships without risk of losing priority. |
| **ADR-ALLOC-09** | Aspirational Bonus Bounding | **Core Priority Score based purely on Compatibility**: Affirmative status tracked via reporting metadata rather than score bonus | Unbounded additive $+45$ pt boost | Prevents candidates with marginal passing scores (50/100) from mathematically leapfrogging candidates with stellar qualification (95/100). |
| **ADR-ALLOC-10** | De-reservation & Replacement Stability Modes | **Dual-Mode Architecture**: Mode B Round-2 Rematching (Default, globally stable with 0 blocking pairs) & Mode A Localized Refill (Administrative) | Single fixed approach | Gives policymakers explicit control: Mode B guarantees elimination of justified envy, while Mode A preserves notification finality. *(Superseded for live Case C post-offer workflows by `ADR-ALLOC-11` upon approval.)* |
| **ADR-ALLOC-11** *(`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`)* | Live Post-Offer Case C Resolution | **Constrained Quota-Aware Replacement (`CONSTRAINED_QUOTA_REFILL`)** — Student project approved (`POL-C-01`..`POL-C-05`, deterministic batch submarket matching; NOT official MCA policy) | Unconstrained `FULL_REMATCH`, Quota-blind `LOCAL_REFILL` | Freezes `ACCEPTED` & live `OFFERED` offers (`C1`), marks exhausted reserved slots `EXHAUSTED` without Case B auto-conversion, enforces `max_waves=2` & `72h` TTL + cutoff, and prevents duplicate/concurrent offers. See [ADR_ALLOC_11_CASE_C_REPLACEMENT.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ADR_ALLOC_11_CASE_C_REPLACEMENT.md). |
| **ADR-ALLOC-12** *(`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`)* | Batch 12A Case B Configuration & Shortfall Accounting | **`rematch`-only production mode (`POL-B-01`), `enable_case_b_dereservation: bool = True` (`POL-B-02`), per-internship shortfall trigger (`POL-B-03`), `quota_compartment` accounting (`POL-B-04`)** | Dual-mode API (`local_refill` / `full_rematch`), implicit unconditional Case B, candidate `social_category` counting | Eliminates blocking pairs (`0` blocking pairs under converted quotas), rejects `local_refill`/`full_rematch` with HTTP `422` at `/api/v1/allocations/runs`, preserves backward compatibility via `enable_case_b_dereservation=True` default, and prevents merit `GEN` holders from masking unfilled reserved compartments (*Indra Sawhney* compliance). See [CASE_B_POLICY_REVIEW.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/CASE_B_POLICY_REVIEW.md). |

---

## 2. Detailed Rationale for Key Decisions

### ADR-ALLOC-01: Why Candidate-Proposing Deferred Acceptance?
In centralized allocation schemes like PMIS, the "Boston Mechanism" (where candidates lose their priority if not accepted in round 1) forces vulnerable youth to strategize defensively by avoiding top internships. Deferred Acceptance guarantees that an applicant who proposes to their dream internship is not penalized if rejected; their proposal to their second or third choice is evaluated with full priority. This protects equitable access.

### ADR-ALLOC-05: Why Open-Merit-First Quotas?
In Indian jurisprudence (*Indra Sawhney v. Union of India*, *R.K. Sabharwal v. State of Punjab*), reservation is an affirmative floor, not a ceiling. Candidates belonging to SC, ST, OBC, or EWS who score high enough to qualify on open merit must be admitted against Open/General seats, preserving reserved seats for additional candidates from those communities. Filling Open seats first guarantees compliance with this constitutional mandate while preserving mathematical substitutability.

### ADR-ALLOC-08: The Strategy-Proofness Dilemma (Implemented in M3.2)
During the M3.1 audit, mathematical inspection showed that when $w_{\text{pref}} \cdot (6 - \text{Rank})$ is added to an internship's priority score, Candidate A who ranks an internship #1 gets $+20$ points over Candidate B who ranks it #2. This reintroduces the exact flaw of the Boston Mechanism: Candidate B with higher merit ($S = 85$) is rejected in favor of Candidate A ($S = 75$). In Milestone M3.2, we implemented the decoupled priority model: $w_{\text{pref}} = 0$ in the core matching priority formula, allowing candidate preference to operate strictly through the proposal sequence of Candidate-Proposing Deferred Acceptance, restoring strict strategy-proofness ($P(j) \perp P(c)$).

### ADR-ALLOC-10: De-reservation & Replacement Stability Modes (Implemented in M3.2)
In Milestone M3.2, we implemented dual-mode operation for Case B (De-reservation) and Case C (Replacement):
- **Mode B (`FULL_REMATCH` / `mode="rematch"`, Default)**: Reconstructs the active matching market with active candidates and converted quotas, re-running Deferred Acceptance. Candidates settled for lower preferences advance to the newly converted Open Merit capacity, freeing up their downstream seats and guaranteeing 0 blocking pairs under active converted quotas.
- **Mode A (`LOCAL_REFILL`, Administrative Mode)**: Fills vacancies strictly from unallocated candidates, preserving previously notified placements for administrative finality.

### ADR-ALLOC-12: Batch 12A Case B Governance & Shortfall Accounting (`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`)
Authorized on `2026-12-05` under student-project scope (not official MCA/PMIS policy):
- **`POL-B-01`**: `"rematch"` is the sole permitted production Case B mode; `"local_refill"` and `"full_rematch"` are rejected with HTTP `422` at `/api/v1/allocations/runs` and removed from frontend `CreateRunView`. Internal utilities remain solely for offline benchmarks/existing unit tests.
- **`POL-B-02`**: Immediate post-Round-1 DA Case B conversion is approved when enabled, controlled by explicit `enable_case_b_dereservation: bool = True` propagated end-to-end across API request -> `AllocationSnapshot` -> `deserialize_snapshot` -> `AllocationScenario` -> `AllocationWorker` -> `AllocationService` -> `DeReservationManager` (defaulting legacy snapshots to `rematch` / `True`).
- **`POL-B-03`**: Shortfall detection remains per-internship post-Round-1 DA (`vacant_seats[j] > 0`); scheme-wide global category exhaustion gating is not implemented under student-project scope.
- **`POL-B-04`**: `DeReservationManager` counts actual assigned `AllocationRecord.quota_compartment` seats rather than candidate `social_category`, guaranteeing merit `GEN` holders from reserved categories never mask unfilled reserved compartments (`OBC_NCL`, `SC`, `ST`, `EWS`).

---

## 3. Unresolved Decisions & Open Policy Questions

The following issues cannot be unilaterally decided by software engineers and are logged for Ministry of Corporate Affairs (MCA) policy clarification:

1. **Horizontal Reservation Interaction**: When an internship must satisfy both vertical (SC/ST/OBC/EWS) and horizontal (Women 33%, PwD 4%) targets, in what exact sequence are horizontal shortfalls rectified? We have implemented compartmentalized horizontal adjustment within categories as the baseline.
2. **National vs Enterprise Quota Pooling**: Can a corporate group with multiple regional plant postings balance quotas across factories, or must each individual listing strictly satisfy the quota? We support listing-level configuration by default.
3. **De-reservation Timing & Mop-up Windows**: Does de-reservation execute immediately upon completion of the primary allocation run, or must it await a mop-up application window? We currently parameterize this via scenario flags.
