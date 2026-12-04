# ADR-ALLOC-11: Resolution of Case C Replacement Policy (`LOCAL_REFILL` vs `FULL_REMATCH`)

**Document ID:** `PMIS-ADR-ALLOC-11`  
**Supersedes / Resolves Conflict Between:** `ADR-ALLOC-07` and `ADR-ALLOC-10` in [ALLOCATION_DECISIONS.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_DECISIONS.md), and §5.2 of [ALLOCATION_POLICY.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ALLOCATION_POLICY.md)  
**Baseline Commit:** `1461b129dc33752456e619dfb1b993b067839c61`  
**Date:** 2026-12-04  
**Approval Status:** `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` *(Authorized for student project implementation only; does NOT represent official MCA/PMIS government policy approval)*

---

## 1. Context & Problem Statement

In Milestone M3.2, `src/allocation/replacement.py` (`ReplacementManager`) implemented two competing Case C strategies:
- `ReplacementMode.LOCAL_REFILL` (Mode A)
- `ReplacementMode.FULL_REMATCH` (Mode B)

Existing documentation contradicts itself:
1. `docs/ALLOCATION_DECISIONS.md` (`ADR-ALLOC-07`) recommends **"Localized Vacancy Refill with fallback to Cohort Rematching"**.
2. `docs/ALLOCATION_DECISIONS.md` (`ADR-ALLOC-10`), `docs/ALLOCATION_POLICY.md` §5.2, and `src/allocation/replacement.py` (line 336) set **`FULL_REMATCH` as the default**.

Furthermore, Batch 8 introduced persistent offer lifecycles (`AllocationOffer`: `OFFERED`, `ACCEPTED`, `DECLINED`, `EXPIRED`, `REPLACED`) and PostgreSQL 16 concurrency controls. Under live post-allocation workflows:
- `FULL_REMATCH` re-runs Deferred Acceptance over all non-departing candidates without freezing `ACCEPTED` offers, creating risk of **displacing already-accepted students**.
- `LOCAL_REFILL` ignores vertical reservation compartments (recording `quota_compartment="LOCAL_REFILL"`), reads pre-Case-B capacities (`internships[int_id]`), skips `AllocationValidator`, and has no concurrency/vacancy ledger.

---

## 2. Decision

Adopt **Option C1: Constrained Quota-Aware Replacement (`CONSTRAINED_QUOTA_REFILL`)** as the sole authorized replacement architecture for live offer lifecycles, resolving the `LOCAL_REFILL` vs `FULL_REMATCH` conflict as follows:

1. **Retire `FULL_REMATCH` for live post-offer runs:** Full-market DA rematching is prohibited once candidate offers (`OFFERED` / `ACCEPTED`) have been published for a `run_id`. (`FULL_REMATCH` remains strictly confined to pre-publication hypothetical simulation / M3.2 offline benchmarks.)
2. **Replace legacy `LOCAL_REFILL` with Constrained Quota-Aware Refill (`CONSTRAINED_QUOTA_REFILL`):**
   - **Permanently Freeze `ACCEPTED` Offers:** Neither `ACCEPTED` assignments nor `OFFERED` pending holds are displaced (`Option C1` baseline; optional `Option C2` upgrade of unaccepted `OFFERED` holds gated behind `POL-C-01`).
   - **Strict Vertical Compartment Preservation:** Replacements for `GEN` seats draw across all eligible unmatched waitlist candidates by `(priority_score, tie_breaker)`. Replacements for reserved compartments (`OBC_NCL`, `SC`, `ST`, `EWS`) draw **exclusively** from eligible unmatched waitlist candidates belonging to that exact social category.
   - **Unchanged Scoring & Tie-Breaking:** Priority scores are read directly from the run's pinned EXP-09 `compatibility_scores` (`w_pref = 0`) with deterministic `CRC32` tie-breaking against the immutable `AllocationSnapshot`.
   - **Transactional Atomicity & No-Case-B-Without-Approval:** Unfillable reserved-category vacancies remain vacant (`VACANCY_EXHAUSTED`) unless explicit policy flag `POL-C-02` authorizes post-offer Case B conversion.

---

## 3. Alternatives Considered

| Alternative | Why Rejected / Constrained |
| :--- | :--- |
| **Keep `FULL_REMATCH` as production default** | Rejected for live offer lifecycles: violates `ACCEPTED` finality (`409 OFFER_ALREADY_ACCEPTED` contract), causes domino displacement of notified students, and creates irresolvable race conditions between `POST /offer/accept` and market-wide rematching. |
| **Enable existing `LOCAL_REFILL` directly** | Rejected: violates *Indra Sawhney* vertical quota compartments (`quota_compartment="LOCAL_REFILL"`), skips Case B active quotas, lacks vacancy idempotency, and creates double-offer race conditions across concurrent declines. |
| **Option C2 (Rematch unaccepted `OFFERED` + Unmatched while freezing `ACCEPTED`)** | Deferred as a Phase 2 configurable policy option (`POL-C-01`): eliminates blocking pairs among unaccepted offers, but requires student-facing UX tolerance for `409 OFFER_SUPERSEDED` when an active `OFFERED` offer is upgraded mid-window. |

---

## 4. Consequences & Operational Guardrails

- **Positive:** Zero risk of revoking an `ACCEPTED` offer; 100% deterministic quota compliance; clean transactional execution under PostgreSQL 16 row locks (`uq_allocation_offers_run_cand`); full auditability (`OfferAuditEvent` + `OutboxEvent` + vacancy ledger).
- **Trade-Off:** Under `Option C1`, an unmatched candidate placed in Wave 2 will not outrank/displace an already-`OFFERED` (unaccepted) candidate who settled for a lower choice in Wave 1. This is an intentional administrative finality trade-off matching Indian public-allocation norms until/unless `POL-C-01` authorizes `Option C2`.
- **Activation Gate:** Authorized under `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` (Batch 10). Automated Case C execution remains opt-in per allocation run (`replacement_mode = "DISABLED"` default until verified). Any production deployment outside student project scope requires separate official statutory/MCA clearance.

---

## 5. Sign-Off Record

| Role | Decision Scope | Status | Date / Reviewer |
| :--- | :--- | :---: | :--- |
| **Student Project Owner (PMIS Project)** | Approved `CONSTRAINED_QUOTA_REFILL` (C1 unmatched-only, `POL-C-01`..`POL-C-05`, deterministic constrained submarket batch matching) | `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` | 2026-12-04 (Student Project Owner) |
| **Architecture & Compliance Review** | Confirmed alignment with EXP-09 hash immutability & Batch 8 `OfferRepository` | `RECOMMENDED` | 2026-12-04 |
