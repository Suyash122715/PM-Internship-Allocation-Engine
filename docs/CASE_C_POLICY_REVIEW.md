# PMIS — Case C Policy Review & Conflict Resolution Analysis

**Document ID:** `PMIS-DOC-CASE-C-POLICY-REVIEW-01`  
**Baseline Commit:** `1461b129dc33752456e619dfb1b993b067839c61`  
**Status:** `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` *(Authorized by student project owner for implementation; NOT official MCA/PMIS government policy approval)*  
**Sources Reviewed:**
- [ALLOCATION_POLICY.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_POLICY.md) (`PMIS-DOC-ALLOC-POLICY-01`)
- [ALLOCATION_DECISIONS.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_DECISIONS.md) (`PMIS-DOC-ALLOC-DECISIONS-01`)
- [replacement.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/replacement.py) (`DeReservationManager`, `ReplacementManager`)
- [quota_policy.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/quota_policy.py) (`QuotaChoiceFunction`, `QuotaDeferredAcceptanceEngine`)
- [validators.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/validators.py) (`AllocationValidator`)
- [internship_priority.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/internship_priority.py) (`InternshipPriorityEngine`)
- [schemas.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/schemas.py) (`ReplacementMode`, `AllocationScenario`, `MatchResult`)
- [service.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/allocation/service.py) (`AllocationService`)
- [models.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/models.py) (`AllocationOffer`, `OfferAuditEvent`, `AllocationSnapshot`, `OutboxEvent`)
- [offer_repository.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/src/database/offer_repository.py) (`OfferRepository`)
- [test_offer_lifecycle.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/tests/unit/test_offer_lifecycle.py) & [test_pg_offer_lifecycle.py](file:///c:/Users/suyas/OneDrive/Desktop/pmis/tests/integration/test_pg_offer_lifecycle.py)

---

## 1. Executive Summary

Batch 8 established atomic offer issuance (`OFFERED`), candidate decision transitions (`ACCEPTED`, `DECLINED`), deadline enforcement (`EXPIRED`), append-only audit trails (`OfferAuditEvent`), transactional outbox publishing (`OutboxEvent`), and PostgreSQL 16 row-locking concurrency guarantees (`AllocationOffer` locked in `offer_id ASC FOR UPDATE` order).

Automated **Case C Replacement** (`REPLACED` / post-decline or post-expiry vacancy backfill) remains intentionally disabled because Phase 1 inspection identified **four direct document contradictions**, **five implementation defects** in `src/allocation/replacement.py`, and **seven unresolved operational/policy questions** that directly affect allocation correctness, vertical quota compliance, and `ACCEPTED` offer finality.

---

## 2. Inventory of Existing Conflicts & Incomplete Rules

### 2.1 Conflicting Policy Specifications Across Existing Docs and Code

| Area | Source A | Source B | Conflict / Ambiguity |
| :--- | :--- | :--- | :--- |
| **1. Default Mode (`LOCAL_REFILL` vs `FULL_REMATCH`)** | `ALLOCATION_POLICY.md` §5.2 & `ALLOCATION_DECISIONS.md` (`ADR-ALLOC-10`) & `replacement.py:336` state `FULL_REMATCH` is the **Default**. | `ALLOCATION_DECISIONS.md` (`ADR-ALLOC-07`) defines the Case C decision as **"Localized Vacancy Refill with fallback to Cohort Rematching"**. | Two ADRs in the same decision document specify opposite defaults. |
| **2. Accepted Offer Protection** | Batch 8 (`OfferRepository.decline_offer`, `AllocationOffer`) treats `ACCEPTED` as a legally binding commitment (`409 OFFER_ALREADY_ACCEPTED`). | `ReplacementManager.process_cancellation_and_refill` (`FULL_REMATCH`, `replacement.py:450–459`) reruns DA across all remaining candidates with no frozen set. | Running `FULL_REMATCH` after offers are issued can **displace an already-`ACCEPTED` student** via downstream cascading rejections. |
| **3. Vertical Quota Compliance** | `ALLOCATION_POLICY.md` §4.1 mandates Open-Merit-First vertical compartments (`GEN`, `OBC_NCL`, `SC`, `ST`, `EWS`). | `ReplacementManager` (`LOCAL_REFILL`, `replacement.py:370–415`) picks the highest score across *all* unmatched candidates and assigns `quota_compartment="LOCAL_REFILL"`. | `LOCAL_REFILL` ignores which compartment (`GEN` vs reserved category $k$) was vacated, breaking affirmative-action compartment guarantees. |
| **4. Validation Bypass in Replacement** | `AllocationService.run_allocation_pipeline` enforces `AllocationValidator.validate_full_matching`. | `ReplacementManager.process_cancellation_and_refill` never calls `AllocationValidator` and marks `LOCAL_REFILL` as `stability_guaranteed=False`. | Neither mode validates post-replacement quota compliance, eligibility against active internships, or invariants. |
| **5. Stale Internship Quota Lookup** | `DeReservationManager` produces `active_internships` reflecting converted Case B seats. | `LOCAL_REFILL` (`replacement.py:347, 418`) reads original `internships[int_id]` rather than `current_result.active_internships or internships`. | Inconsistent capacity/quota state after Case B conversion (`409` or mismatched `vacant_seats` accounting). |
| **6. Trigger Scope (`DECLINED` / `EXPIRED` vs Verification Failure)** | `ALLOCATION_POLICY.md` §5.2 cites withdrawal, offer decline, and corporate plant verification failure (`reason`: `WITHDRAWAL`, `VERIFICATION_FAILURE`, `INELIGIBILITY`). | `AllocationOffer` lifecycle adds `EXPIRED` deadlines (`EXPIRY`), concurrent `decline` + `expire`, and `uq_allocation_offers_run_cand` unique constraint. | Replacement triggers for `DECLINED` vs `EXPIRED`, administrative revocation, and `superseded_by_offer_id` semantics are unspecified. |
| **7. Round Bounds, Waitlist Scope, and Case B Sequencing** | `ALLOCATION_POLICY.md` §6 leaves Case B timing and documentary grace period unresolved. | `src/database/offer_repository.py` has no wave counter, replacement cutoff, or Case B re-conversion hook. | No deterministic rule bounds replacement waves, waitlist candidate pools, or reserved-compartment vacancy conversion when no eligible reserved candidate remains. |

---

## 3. Detailed Investigation of the 10 Policy Dimensions

### 3.1 `LOCAL_REFILL` versus `FULL_REMATCH`
- **`FULL_REMATCH` (`replacement.py:447–525`)** reruns `QuotaDeferredAcceptanceEngine` (or `DeferredAcceptanceEngine`) on the entire remaining market (`candidates - {departing}`). In an offline pre-publication stage, this achieves zero blocking pairs. Once individual offers (`OFFERED` / `ACCEPTED`) have been published, however, re-running unconstrained DA is unacceptable because:
  1. A student who already clicked `ACCEPTED` for Internship B could be displaced by cascade from a declined seat at Internship A.
  2. Even unaccepted `OFFERED` students mid-decision would have active offers invalidated (`REPLACED`) unpredictably across the whole market whenever any unrelated candidate declines anywhere.
- **`LOCAL_REFILL` (`replacement.py:345–445`)** never displaces existing holders, preserving finality, **but** its current M3.2 code is defective for live production because it does not check quota compartments (`GEN` vs `OBC_NCL`/`SC`/`ST`/`EWS`), uses non-existent compartment label `"LOCAL_REFILL"`, and never triggers Case B or waitlist constraints.

### 3.2 Protection of `ACCEPTED` Offers
- Under Batch 8 (`AllocationOffer`), once a candidate accepts an offer (`status == "ACCEPTED"`), transitioning back (`decline`, re-allocation, or silent displacement) is blocked (`409 OFFER_ALREADY_ACCEPTED`).
- Any replacement mechanism MUST treat `ACCEPTED` rows as **permanently frozen commitments**: both the `(candidate_id, internship_id)` assignment and the physical seat consumed remain fixed, except under explicit statutory revocation / verification failure triggered by authorized governance (out of scope for automated Case C offer backfill).

### 3.3 Treatment of `DECLINED` and `EXPIRED` Offers
- **Eligibility to trigger replacement:** Both `DECLINED` and `EXPIRED` release the candidate's previously held tentative offer on `(run_id, internship_id)` and create an open replacement demand slot **if and only if** the run's replacement window is open and wave limits have not been exhausted.
- **Candidate re-entry:** A candidate whose offer in `run_id` is `DECLINED` or `EXPIRED` has exited the active market for `run_id` and **must NOT** re-enter the replacement candidate pool for the same run (even for lower-ranked preferences), preventing gaming / strategic decline-and-fish behavior.

### 3.4 Candidate Waitlist Ordering
- Must strictly reuse `InternshipPriorityEngine`:
  - Primary sort: `priority_score` descending (already precomputed in `compatibility_scores` during the initial worker execution using frozen snapshot inputs + pinned EXP-09 artifacts, where $w_{\text{pref}} = 0$).
  - Secondary tie-breaker: deterministic 32-bit `CRC32(f"{candidate_id}:{internship_id}:{master_seed}")` descending (`compute_tie_breaker`).
  - Gate filters: `EligibilityEngine.check_pair_eligibility(cand, listing).is_eligible == True` AND `compatibility_score >= scenario.min_compatibility_cutoff` AND `internship_id in candidate_preferences[cand_id]`.
- Waitlists MUST NOT be persisted as ad-hoc mutable arrays without re-verifying against current `(run_id)` offer states, because candidates in a shared waitlist across multiple internships can accept/be offered at most 1 internship per run.

### 3.5 Vertical Quota Preservation
- Open-Merit-First rules (*Indra Sawhney*, `QuotaChoiceFunction`) divide seats into `GEN` and reserved compartments (`OBC_NCL`, `SC`, `ST`, `EWS`).
- **Critical defect in current `LOCAL_REFILL`:** If an `SC` seat is declined, filling it purely by highest `(priority_score, tie_breaker)` across all categories silently converts an `SC` reserved seat into an `GEN` / `OBC_NCL` seat without Case B exhaustion checks or approval.
- **Required rule:**
  - If vacated `allocated_category == "GEN"`: any eligible waitlist candidate (regardless of category) may fill it strictly by `(priority_score, tie_breaker)`.
  - If vacated `allocated_category == k` ($k \in \{\text{OBC\_NCL}, \text{SC}, \text{ST}, \text{EWS}\}$): ONLY eligible waitlist candidates whose verified normalized `SocialCategory` equals $k$ may fill compartment $k$ directly.

### 3.6 Case B De-reservation Interaction
- If a reserved compartment $k$ vacancy opens via Case C and **zero eligible waitlist candidates of category $k$** exist:
  - Case B conversion (`k -> GEN`) MUST NOT happen silently during unapproved single-offer backfill unless explicitly authorized by `AllocationScenario.enforce_social_reservations` + Project-Owner policy flag (`allow_case_c_dereservation`).
  - Furthermore, Case B de-reservation after initial offers MUST NEVER unseat or rematch already `ACCEPTED` (or `OFFERED`, under Option C1) holders.
  - Thus, absent explicit approval of post-offer Case B conversion, an unfillable category-$k$ replacement seat stays **unfilled / vacant** (`replacement_candidate_id = None`) until mop-up / next national round.

### 3.7 Replacement Deadlines & Maximum Replacement Waves
- Initial worker offers default to `PMIS_DEFAULT_OFFER_TTL_HOURS=168` (`repository.py:328`).
- Unbounded cascading waves could run indefinitely past internship onboarding start dates.
- Replacement requires explicit configurable bounds:
  - `replacement_ttl_hours` (acceptance window for a replacement offer, e.g., shorter 48–72h window, requires PO approval).
  - `max_replacement_waves` per run (e.g., 2 or 3 waves) and a hard run-level `replacement_cutoff_at` timestamp after which declines/expiries transition cleanly to terminal states without issuing new offers.

### 3.8 Duplicate Replacement Prevention
- `allocation_offers` already enforces `UniqueConstraint("run_id", "candidate_id", name="uq_allocation_offers_run_cand")`.
- Any replacement architecture must ALSO prevent:
  - Multiple replacement offers triggered by the *same* vacated offer (`source_vacated_offer_id` / vacancy token unique constraint or monotonic status transition guard on the vacated offer / vacancy ledger).
  - Issuing two concurrent replacement offers for the *same* physical seat (e.g., an internship with 1 accepted seat + 1 declined seat of total 2 openings must never issue 2 simultaneous pending replacement offers).
  - Double-offering the *same* unmatched candidate for two different vacated internships in the same wave.

### 3.9 Concurrent Replacement Requests
- Two students declining two seats in the same internship (or the last 2 candidates expiring simultaneously in an expiry sweep) create concurrent vacancy demands.
- Under PostgreSQL 16, row-level locking on `(run_id, internship_id)` in deterministic `offer_id ASC` order (`OfferRepository._lock_internship_offers_for_candidate`), combined with deterministic lock ordering across `(run_id)` vacancy processing (`ORDER BY priority_score DESC, tie_breaker DESC, internship_id ASC`) or serialized advisory/worker lease locking per `run_id`, prevents lost updates, double-allocation of one waitlist candidate across two internships, and deadlocks.

### 3.10 Audit and Outbox Requirements
- Batch 8 (`OfferRepository._record_transition_events`) writes `OfferAuditEvent` + `OutboxEvent` inside the **same DB transaction** for every transition.
- Case C must preserve strict transaction atomicity across:
  1. Vacancy event recording (`VACANCY_OPENED`),
  2. Candidate selection decision or exhaustion (`REPLACEMENT_ISSUED`, `REPLACEMENT_EXHAUSTED`, or `OFFER_SUPERSEDED` if C2),
  3. New `AllocationOffer` creation (`OFFERED`, `allocation_round / replacement_wave >= 2`),
  4. Corresponding `OfferAuditEvent` and `OutboxEvent` entries, with full rollback on any failure.

---

## 4. Three-Way Strategy Evaluation Matrix

| Criterion | **Option A: Current `LOCAL_REFILL`** (`replacement.py` Mode A) | **Option B: `FULL_REMATCH`** (`replacement.py` Mode B) | **Option C: Constrained Quota-Aware Replacement** (Recommended) |
| :--- | :--- | :--- | :--- |
| **Stability Implications** | Low/Medium (`stability_guaranteed=False`): skips matched candidates; never checks blocking pairs against lower choices. | Highest globally (0 blocking pairs), **only** if all prior holds are mutable (pre-publication). Destroys offer stability post-publication. | **Option C1 (Unmatched-Only):** Preserves 100% finality for `ACCEPTED` and `OFFERED` holders; zero blocking pairs within `[Unmatched × Vacated]` constrained submarket.<br>**Option C2 (Unaccepted `OFFERED` + Unmatched):** Zero blocking pairs among all non-`ACCEPTED` candidates. |
| **Vertical Reservation Compliance** | **FAILS** as coded (`quota_compartment="LOCAL_REFILL"`, ignores `SC`/`ST`/`OBC_NCL`/`EWS` compartments). | Passes (`QuotaDeferredAcceptanceEngine`), at the cost of breaking `ACCEPTED` offers. | **COMPLIANT:** Enforces `QuotaChoiceFunction` / compartment matching (`GEN` open merit vs strict category-$k$ match) using original snapshot quotas + Case B active quotas. |
| **`ACCEPTED` Offer Protection** | Preserved. | **VIOLATED** (`ACCEPTED` candidates can be displaced or reshuffled). | **100% PROTECTED:** `ACCEPTED` offers are strictly frozen constraints in all variants (C1 & C2). |
| **Candidate Priority Preservation** | Uses `priority_score` + `CRC32` tie-breaker, but ignores held/other-preference fairness and quotas. | Fully preserves `P(o_j)` and `w_pref = 0`. | **100% PRESERVED:** Reads pinned EXP-09 `compatibility_scores` (`w_pref = 0`) + deterministic `CRC32(cid:jid:seed)` tie-breaker. |
| **Implementation Complexity** | Low, but unsafe in production without schema/quota fixes. | High DB churn (rewrites many `allocation_results` / `allocation_offers`, heavy locking across entire run). | **C1:** Moderate — single-run deterministic lock + quota-matched waitlist query; clean extension of `OfferRepository`.<br>**C2:** High — multi-step constrained DA wave + `REPLACED` offer cascade. |
| **Transactional Safety (PG 16)** | Unsafe as written (no row locks, no vacancy ledger, race across two vacancies picking same waitlist student). | Poor under live HTTP student actions (`accept` races with market-wide rematch). | **HIGH (especially C1):** Per-run vacancy processing queue (`SKIP LOCKED` / advisory run lock) + deterministic `offer_id ASC FOR UPDATE` avoids races & double-offers cleanly. |
| **Auditability** | Minimal (`AuditLogEntry` only; not wired to `OfferAuditEvent` or `OutboxEvent`). | Heavy audit churn (re-emits entire DA log for unaffected matches). | **EXCELLENT:** Explicit vacancy ledger + `OfferAuditEvent` + `OutboxEvent` lineage (`replaced_offer_id` / `superseded_by_offer_id`, `wave_number`). |

---

## 5. Recommendation & Items Requiring Project-Owner Approval

### 5.1 Recommended Baseline Strategy: **Option C1 — Constrained Quota-Aware Refill (Unmatched-Only Waitlist)**
We recommend **Option C1** (`CONSTRAINED_QUOTA_REFILL`) as the authoritative production Case C policy for PMIS:
1. Permanently freezes **all `ACCEPTED` offers** and leaves **existing `OFFERED` offers untouched** (no mid-decision pull-backs / 409 surprises for active students).
2. Reconstructs eligible waitlist strictly from **unmatched eligible candidates** in the immutable `AllocationSnapshot` (`allocated_internship_id IS NULL` in initial run and no prior offer in `run_id`), reusing pinned EXP-09 `compatibility_scores` and `CRC32` tie-breaking.
3. Enforces **compartment fidelity**: `GEN` vacancies open to all categories by priority; reserved-category $k$ vacancies (`OBC_NCL`, `SC`, `ST`, `EWS`) open strictly to category-$k$ waitlist candidates.
4. Prevents cross-internship waitlist conflicts via serialized per-run wave execution inside PostgreSQL transactions, complete with `OfferAuditEvent` + `OutboxEvent` records.

*(If stakeholders explicitly require reducing justified envy for candidates holding lower-ranked unaccepted `OFFERED` offers, Option C2 can be enabled later behind an approved `AllocationScenario` policy flag—strictly after explicit sign-off on mid-window `OFFER_SUPERSEDED` invalidations.)*

### 5.2 Approved Policy Decisions (`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`)

The following policy decisions were explicitly authorized on `2026-12-04` for this student project scope (not official MCA/PMIS government policy):

| Policy ID | Approved Decision (`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`) | Implementation Rule | Status |
| :--- | :--- | :--- | :---: |
| **POL-C-01** | **Approve `C1` (Unmatched candidates only).** | Strictly consider unmatched eligible candidates with no prior offer in `run_id`; never upgrade/supersede existing unaccepted `OFFERED` offers. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
| **POL-C-02** | **Mark unfillable reserved vacancy `EXHAUSTED`.** | When zero eligible candidates remain in the original vacated vertical compartment, mark `OfferVacancy.status = "EXHAUSTED"`; never auto-invoke Case B during Case C. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
| **POL-C-03** | **Max replacement waves `2`; TTL `72` hours; explicit run cutoff required.** | Enforce `next_wave <= max_replacement_waves (2)`, `replacement_ttl_hours = 72`, mandatory `replacement_cutoff_at`, and zero issuance beyond cutoff. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
| **POL-C-04** | **Preserve original quota compartments.** | Never rebalance or modify existing `OFFERED` or `ACCEPTED` offers or their compartments. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
| **POL-C-05** | **Frozen `AllocationSnapshot` authoritative; optional onboarding guard.** | Determine eligibility strictly from frozen `AllocationSnapshot`; optional onboarding re-validation may reject without mutating `AllocationSnapshot`. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
| **POL-C-BATCH** | **Deterministic constrained submarket batch matching.** | Evaluate simultaneous pending vacancies in the same batch together via constrained Quota DA submarket matching, not sequentially by UUID order. | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` |
