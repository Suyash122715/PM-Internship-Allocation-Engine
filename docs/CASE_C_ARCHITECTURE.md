# PMIS — Authoritative Case C Replacement Engine Architecture & Transactional Specification

**Document ID:** `PMIS-DOC-CASE-C-ARCHITECTURE-01`  
**Baseline Commit:** `1461b129dc33752456e619dfb1b993b067839c61`  
**Policy Reference:** [CASE_C_POLICY_REVIEW.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/CASE_C_POLICY_REVIEW.md) & [ADR_ALLOC_11_CASE_C_REPLACEMENT.md](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/ADR_ALLOC_11_CASE_C_REPLACEMENT.md)  
**Activation Status:** `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` *(Authorized for implementation; per-run `replacement_mode` remains `DISABLED` by default until full verification passes)*

---

## 1. Architectural Guarantees & Non-Negotiable Constraints

When enabled post-approval, the Case C replacement engine MUST enforce every invariant below:

1. **Frozen Commitments (`ACCEPTED` Permanence):** Zero `ACCEPTED` offer row in `allocation_offers` may ever be modified, revoked, displaced, or overwritten by automated replacement.
2. **At-Most-One Active Offer per Candidate per Run:** Preserved structurally by `uq_allocation_offers_run_cand` on `(run_id, candidate_id)`. No replacement worker may create a second offer row for a candidate who already holds `OFFERED`, `ACCEPTED`, `DECLINED`, or `EXPIRED` in that `run_id` (under approved baseline **Option C1**).
3. **Capacity & Compartment Conservation:** At every instant for any `(run_id, internship_id)` and compartment $c \in \{\text{GEN}, \text{OBC\_NCL}, \text{SC}, \text{ST}, \text{EWS}\}$:
   $$\left|\{\text{offers with } \text{status} \in \{\text{OFFERED}, \text{ACCEPTED}\} \text{ and } \text{allocated\_category}=c\}\right| \le q'_{j, c}$$
   where $q'_{j, c}$ is the effective compartment quota (from `AllocationSnapshot` after any committed Case B conversion in that run).
4. **Immutable Algorithmic Core & Protected Assets:** Uses frozen `AllocationSnapshot`, immutable `compatibility_scores` (`EXP-09`), `EligibilityEngine`, and `InternshipPriorityEngine.compute_tie_breaker` (`CRC32`). No feature extraction, model weights, or initial DA code is altered.
5. **Atomic Auditability & Rollback:** Every vacancy creation, candidate selection, exhaustion, and offer issuance commits or rolls back atomically alongside `OfferAuditEvent` and `OutboxEvent`.

---

## 2. Deterministic Replacement Rules (Specification)

### 2.1 Trigger States & Non-Trigger States
- **Trigger States:** Only transitions into `DECLINED` (from `OFFERED`) or `EXPIRED` (from `OFFERED`) create a candidate vacancy eligible for Case C backfill.
- **Excluded / Guarded States:**
  - `ACCEPTED`: Terminal committed seat; never triggers automated Case C backfill.
  - `REPLACED`: Terminal superseded state (`409 OFFER_SUPERSEDED`); cannot be declined/expired again.
  - Idempotent retries (`POST /offer/decline` when already `DECLINED`, repeated expiry sweeps on already `EXPIRED` offers): **MUST NOT** emit a second vacancy record.

### 2.2 Released Seat Identification
Each vacancy is keyed uniquely by `(run_id, vacated_offer_id)` (`OfferVacancy` ledger record) capturing:
- `internship_id`: released internship identifier (`offer.internship_id`)
- `allocated_category`: exact compartment vacated (`offer.allocated_category` $\in \{\text{GEN}, \text{OBC\_NCL}, \text{SC}, \text{ST}, \text{EWS}\}$ — **never** `"LOCAL_REFILL"`)
- `release_reason`: `DECLINED` or `EXPIRED`
- `wave_number`: `vacated_offer.wave_number + 1` (initial worker offers have `wave_number = 1`)

### 2.3 Replacement Eligibility & Waitlist Construction (Option C1 Baseline)
Waitlists are computed deterministically inside the locked replacement transaction from **authoritative run state**, never from stale precomputed lists:
For a vacancy $v = (\text{run\_id}, j, k, \text{wave})$:
1. Read `snapshot` (`AllocationSnapshot`) for `run_id` (`candidates`, `preferences`, `internships`, `scenario`).
2. Candidate $c$ is in `EligibleWaitlist(run_id, j, k)` **if and only if**:
   - $j$ appears in $c$'s snapshot preferences `candidate_preferences[c]`,
   - `EligibilityEngine.check_pair_eligibility(cand, listing).is_eligible == True` (strict statutory firewall),
   - `compatibility_scores` row for `(run_id, c, j)` has `is_eligible == True` and `compatibility_score >= scenario.min_compatibility_cutoff`,
   - Candidate $c$ has **no row** in `allocation_offers` for `run_id` (`status IS NULL`, i.e., $c$ finished initial DA unmatched and has not already been offered/declined/expired in any prior wave of `run_id`),
   - **Compartment filter (`k`)**:
     - If $k == \text{"GEN"}$: any social category passes.
     - If $k \neq \text{"GEN"}$ (`OBC_NCL`, `SC`, `ST`, `EWS`): `SocialCategory.normalize(cand.social_category) == k`.
   - **Waitlist Exclusion for Current Batch:** $c$ has not already been awarded a tentative seat earlier within the *same* replacement batch transaction.

### 2.4 Candidate Priority Ordering
Sort `EligibleWaitlist(run_id, j, k)` strictly in descending order of:
1. `priority_score = round(compatibility_score, 4)` descending (`w_pref = 0`),
2. `tie_breaker = CRC32(f"{candidate_id}:{internship_id}:{master_seed}")` descending (`InternshipPriorityEngine.compute_tie_breaker`).

Select index `0` (`best_candidate`). Note that ranking is 100% deterministic and permutation-invariant.

### 2.5 Simultaneous Declines & Expiries (Global Batch Tie-Break Order)
Suppose multiple vacancies $\{v_1, v_2, \dots, v_m\}$ are pending in the same run (e.g., an admin expiry sweep marks 4 offers `EXPIRED` at once, and one unmatched candidate listed two of those vacated internships #1 and #2). Processing $v_1, \dots, v_m$ sequentially requires a deterministic total order so outcome never depends on DB row scan order or thread timing:
1. Order pending vacancies within a `run_id` deterministically by:
   `(wave_number ASC, opened_at ASC, source_offer_id ASC)`.
2. Furthermore, whenever an unmatched candidate appears in multiple open vacancies during a single reconciliation pass and **POL-C-06 (optional batch welfare rule)** vs **FIFO-source ordering** is evaluated, the recommended deterministic order is:
   - Lock all open `offer_vacancies` and candidate-internship pools for `run_id` inside one PostgreSQL serialized/locked replacement transaction;
   - Re-evaluate **for each candidate** if they can claim multiple open slots, or process vacancies cleanly in deterministic `source_offer_id ASC` order? **Correction for candidate preference welfare:** if `source_offer_id` alone decides when 2 vacancies open in one expiry sweep, a single waitlist candidate eligible for both their Choice #1 and Choice #2 could receive Choice #2 if Choice #2's `source_offer_id` sorts earlier!
   - **Deterministic Solution:** Inside a single reconciliation wave across $m$ simultaneous open vacancies for `run_id`, run **Quota-Constrained Matching over the submarket `{UnmatchedCandidates} × {OpenVacancyCapacities(j, k)}`** using `QuotaDeferredAcceptanceEngine` on the frozen capacities `{q_open(j, k)}` (with all `ACCEPTED` + `OFFERED` holders fixed outside the market!).
     - If $m = 1$ (single decline), Constrained Submarket DA simplifies **identically** to picking the highest `(priority_score, tie_breaker)` candidate in `EligibleWaitlist(run_id, j, k)`!
     - If $m > 1$ (simultaneous expiry sweep), Constrained Submarket DA guarantees **every newly matched candidate receives their highest preferred vacated seat**, zero duplicate offers, 100% compartment compliance, and total invariance to row UUID sorting!

### 2.6 Termination & Exhaustion Rules
A vacancy transitions to terminal **`EXHAUSTED`** (and stops replacement processing) if any of the following hold:
1. `replacement_wave > max_replacement_waves` (`POL-C-03`),
2. `current_time >= run.replacement_cutoff_at` (`POL-C-03`),
3. `EligibleWaitlist(run_id, j, k)` is empty (`0` eligible candidates in compartment $k$).

### 2.7 Case B Interaction & Exhausted Reserved Seats
When a reserved-compartment vacancy ($k \neq \text{"GEN"}$) has empty `EligibleWaitlist(run_id, j, k)`:
- **Approved `POL-C-02` Rule (`PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`):** Vacancy transitions immediately to terminal `EXHAUSTED` (`exhaustion_reason = "NO_ELIGIBLE_CANDIDATE"`). Automated Case B de-reservation MUST NEVER be invoked during Case C replacement.
- **Initial-Run Case B Preservation:** Any Case B de-reservation committed during initial primary allocation (`DeReservationManager` before Wave 1 offers were issued) adjusts the run's persisted `effective_quotas` (`GEN` vs remaining reserved seats) and is preserved cleanly by Case C without touching existing offers.

---

## 3. Proposed Data Model & Migration Changes (Additive Only)

No existing Batch 8 column constraints or status semantics break. Additive schema changes planned for Batch 10 (after PO approval):

1. **New Table: `offer_vacancies` (Idempotent Vacancy Ledger):**
   - `vacancy_id` (`String(36)`, PK)
   - `run_id` (`String(36)`, FK `allocation_runs.run_id`, indexed)
   - `source_offer_id` (`String(36)`, FK `allocation_offers.offer_id`, **`UNIQUE`** — structurally prevents duplicate vacancy records from the same declined/expired offer)
   - `internship_id` (`String(64)`, indexed)
   - `allocated_category` (`String(32)`, exact compartment freed)
   - `trigger_event` (`String(24)`: `OFFER_DECLINED` | `OFFER_EXPIRED`)
   - `wave_number` (`Integer`, $\ge 2$)
   - `status` (`String(24)`: `PENDING` | `FILLED` | `EXHAUSTED` | `CANCELLED`)
   - `replacement_offer_id` (`String(36)`, nullable, FK `allocation_offers.offer_id`)
   - `exhaustion_reason` (`String(64)`, nullable)
   - `opened_at`, `resolved_at` (`AwareDateTime`)
   - Index: `ix_offer_vacancies_run_status` (`run_id`, `status`, `opened_at`).

2. **Additive Columns on `allocation_offers`:**
   - `wave_number` (`Integer`, default `1`, nullable=False)
   - `replaced_from_offer_id` (`String(36)`, nullable, FK `allocation_offers.offer_id`) — reverse pointer linking a replacement offer back to the vacated offer it refilled. *(Note: `superseded_by_offer_id` on `allocation_offers` already exists from Batch 8 migration `a9c2e4b7d108` for Option C2 if ever authorized.)*

3. **Additive Columns on `allocation_runs`:**
   - `replacement_mode` (`String(32)`, nullable, default `NULL` / `"DISABLED"` until enabled)
   - `max_replacement_waves` (`Integer`, default `2`)
   - `replacement_ttl_hours` (`Integer`, default `72`)
   - `replacement_cutoff_at` (`AwareDateTime`, nullable)

---

## 4. Transactional Workflow Diagram & Locking Protocol

```
[1. Student POST /offer/decline OR System/Admin /offers/expire]
        |
        | Transaction T1 (OfferRepository — existing Batch 8 PG FOR UPDATE order: offer_id ASC)
        v
   Transition OFFERED -> DECLINED | EXPIRED
   Write OfferAuditEvent(OFFER_DECLINED | OFFER_EXPIRED)
   Write OutboxEvent(OFFER_DECLINED | OFFER_EXPIRED)
   [If Case C enabled on run AND wave_number + 1 <= max_waves AND now < cutoff:]
       INSERT INTO offer_vacancies(source_offer_id, status='PENDING', ...)
           ON CONFLICT (source_offer_id) DO NOTHING
       Write OutboxEvent(event_type='CASE_C_VACANCY_OPENED')
   COMMIT T1

[2. Replacement Worker claims Case C work for run_id]
        |
        | Transaction T2 (PostgreSQL Concurrency Control)
        v
   Acquire per-run advisory/row lock:
       SELECT * FROM allocation_runs WHERE run_id = :rid FOR UPDATE
       SELECT * FROM offer_vacancies WHERE run_id = :rid AND status = 'PENDING'
           ORDER BY wave_number ASC, opened_at ASC, source_offer_id ASC FOR UPDATE
       SELECT * FROM allocation_offers WHERE run_id = :rid
           ORDER BY offer_id ASC FOR UPDATE
   Re-verify invariants:
       - Held seats per (internship_id, compartment) from OFFERED + ACCEPTED
       - Available slots == count of PENDING vacancies; never > snapshot capacity
   Run deterministic Constrained Submarket Quota Selection:
       - Input: snapshot + compatibility_scores + frozen OFFERED/ACCEPTED counts + PENDING vacancies
       - Output: 0..m matched (candidate_id, internship_id, compartment, vacancy_id)
   For each matched replacement:
       - Assert candidate_id has NO existing row in allocation_offers for run_id
       - Assert held[internship_id, compartment] + 1 <= effective_quota[internship_id, compartment]
       - INSERT AllocationOffer(status='OFFERED', wave_number=v.wave_number,
                                replaced_from_offer_id=v.source_offer_id,
                                expires_at=min(now + replacement_ttl_hours, run.replacement_cutoff_at))
       - UPDATE offer_vacancies SET status='FILLED', replacement_offer_id=new_offer.offer_id
       - INSERT OfferAuditEvent(event_type='REPLACEMENT_OFFER_ISSUED', ...)
       - INSERT OutboxEvent(event_type='OFFER_ISSUED', payload={..., "is_replacement": True})
   For each unmatched vacancy:
       - Optionally trigger Case B conversion ONLY IF allow_case_c_dereservation=True & PO approved
       - Else UPDATE offer_vacancies SET status='EXHAUSTED', exhaustion_reason='NO_ELIGIBLE_CANDIDATE'
       - INSERT OutboxEvent(event_type='REPLACEMENT_EXHAUSTED', ...)
   COMMIT T2 (Any failure or constraint violation rolls back T2 cleanly with zero partial offers)
```

### Why Locking `allocation_runs` (per `run_id`) in Transaction T2 Eliminates All Concurrency Races
1. Two concurrent replacement workers cannot pick the same unmatched candidate for two different internships in the same `run_id`, because both serialize cleanly on the single `allocation_runs` row lock (`run_id`) while other runs proceed completely independently in parallel.
2. Transaction T1 (`accept_offer` / `decline_offer` / `expire_overdue_offers`) **never** locks `allocation_runs` first or at all—Wait: check lock direction between T1 and T2!
   - If T1 locks `allocation_offers` (`offer_id ASC FOR UPDATE`) and does **not** lock `allocation_runs`, while T2 locks `allocation_runs` first and `allocation_offers` (`offer_id ASC FOR UPDATE`) second, then T1 and T2 form a **strict DAG (`allocation_runs -> offer_vacancies -> allocation_offers (offer_id ASC)`)**!
   - Because T1 only locks `allocation_offers (offer_id ASC)` and inserts into `offer_vacancies`, there is **no lock-order cycle** and **zero deadlock possibility** between student accept/decline HTTP requests and the replacement worker!
   - Subtlety check: what if a student calls `accept_offer` or `decline_offer` *while* T2 holds `allocation_offers` lock for `run_id`? T1 simply waits milliseconds for T2 to commit cleanly; T2 never touches `ACCEPTED` offers, and if T1 ran first and committed a new `DECLINED`, the new `PENDING` vacancy waits safely for the next T2 pass without invalidating anything.

---

## 5. Proposed API Additions (Post-Approval)

Existing Batch 8 endpoints remain unchanged (`GET/POST .../offer[/accept|/decline]`, `GET .../audit`, `POST .../offers/expire`). Proposed additive endpoints gated behind PO approval:
- `GET /api/v1/allocations/runs/{run_id}/vacancies` (`SCHEME_ADMIN` — lists `OfferVacancy` ledger with wave, compartment, status, and linked `replacement_offer_id`).
- `POST /api/v1/allocations/runs/{run_id}/replacement/process` (`SCHEME_ADMIN` — explicit idempotent trigger to run Transaction T2 for `PENDING` vacancies when async workers are paused, returning wave summary).
- Existing `AllocationOfferResponse` gains optional `wave_number: int = 1` and `replaced_from_offer_id: Optional[str] = None`, surfacing replacement lineage cleanly in Student and Admin portals without breaking Batch 8 clients.
