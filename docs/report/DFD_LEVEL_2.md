# PMIS — Data Flow Diagram (DFD Level 2: Process 6.0 Quota-Aware Deferred Acceptance Decomposition)

**Project:** SIH25033 — AI-Based Smart Internship Allocation Engine (PMIS)  
**Document Type:** Academic Report Technical Verification (`docs/report/DFD_LEVEL_2.md`)  
**Verification Basis:** Direct line-by-line inspection of `src/workers/allocation_worker.py`, `src/workers/snapshot_validator.py`, `src/allocation/service.py`, `src/allocation/quota_policy.py`, `src/allocation/internship_priority.py`, `src/allocation/replacement.py`, `src/allocation/validators.py`, `src/allocation/explanations.py`, and `src/database/repository.py`

---

## 1. Detailed Level 2 Data Flow Diagram (Sub-Processes 6.1 – 6.10)

When `scenario.enforce_social_reservations == True` (the worker default from `deserialize_snapshot`), **Process 6.0** runs inside `AllocationWorker.execute_run()` using `AllocationService.run_allocation_pipeline()`, `QuotaDeferredAcceptanceEngine`, `QuotaChoiceFunction`, `DeReservationManager`, `AllocationValidator`, and `AllocationRepository`.

```mermaid
flowchart TB
    D4[("D4: Frozen Snapshot & Run (allocation_snapshots, allocation_runs)")]
    D6[("D6: Scored Stated Choices (_active_run_cache -> compatibility_scores)")]
    D7[("D7: Committed Outcome Tables (allocation_results, allocation_offers, validation_reports, candidate_explanations, outbox_events, offer_audit_events)")]

    P61["6.1 Initialize Allocation (verify SHA-256, score Option A, prune preferences, precompute priority_cache & unmatched_queue)"]
    P62["6.2 Select Unmatched Candidate Cohort (drain unmatched_queue for current DA round)"]
    P63["6.3 Identify Next Eligible Preference (target_int = prefs[next_pref_idx[c]])"]
    P64["6.4 Submit Proposal & Cutoff Check (proposals_by_internship, filter score < min_compatibility_cutoff)"]
    P65["6.5 Apply Open-Merit-First Quota Choice (QuotaChoiceFunction.select_cohort: GEN first, then reserved compartments)"]
    P66["6.6 Reject / Displace Candidates Exceeding Capacity or Quota (re-enqueue if remaining preferences)"]
    P67{"6.7 Check Termination (Is unmatched_queue empty?)"}
    P68["6.8 Case B Vacancy Conversion & Rematching (DeReservationManager: shortfall -> GEN, Round-2 DA rematch)"]
    P69["6.9 Validate Final Allocation (AllocationValidator: invariants + blocking pairs against effective_internships)"]
    P610["6.10 Persist Allocation Results (AllocationRepository.commit_allocation_results: fenced multi-table atomic commit + Wave-1 offers)"]

    D4 -->|"Load snapshot + fencing lease + LeaseWatchdog"| P61
    P61 -->|"CompatibilityScoringService score_batch"| D6
    D6 -->|"O(1) cached S_ij"| P61
    P61 -->|"unmatched_queue, held={}, priority_cache"| P62
    P62 -->|"proposing_this_round"| P63
    P63 -->|"Proposal list + PROPOSAL AuditLogEntry"| P64
    P64 -->|"current_pool = held[j] U cutoff-passing proposals"| P65
    P65 -->|"selected_candidates & rejected_candidates"| P66
    P66 -->|"Updated held[j], re-enqueued rejected/displaced"| P67
    P67 -->|"No (unmatched_queue non-empty)"| P62
    P67 -->|"Yes (primary MatchResult)"| P68
    P68 -->|"Updated MatchResult + active_internships (Round-2 DA if shortfall > 0)"| P69
    P69 -->|"AllocationValidationReport + ExplanationGenerator"| P610
    P610 -->|"Single fenced DB transaction"| D7
```

---

## 2. Sub-Process Verification Matrix (6.1 – 6.10)

| Sub-Process | Exact Implementing Functions & Locations | Exact Inputs & State Structures | Exact Outputs & Behavioral Guarantees |
| :--- | :--- | :--- | :--- |
| **6.1 Initialize allocation** | `AllocationWorker.execute_run()` (`src/workers/allocation_worker.py:169–215`), `verify_snapshot_integrity()` & `deserialize_snapshot()` (`src/workers/snapshot_validator.py:37–196`), `AllocationService.score_and_filter_stated_choices()` (`src/allocation/service.py:154–259`), `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:163–190`) | `AllocationRun`, `AllocationSnapshot` JSON (`candidates`, `internships`, `preferences`, `scenario`). Starts `LeaseWatchdog` thread if `enable_watchdog=True`. Calls `EXP-09` batch scoring inside `run_scope()` and prunes ineligible choices into `candidate_preferences`. | Precomputed `priority_cache[(int_id, cand_id)] -> ApplicantPriority`, `held = {j: {}}`, `assigned_compartments = {j: {}}`, `next_pref_idx = {c: 0}`, FIFO `unmatched_queue` containing candidates with `len(candidate_preferences[c]) > 0`. **Verified Properties & Limitations:** `deserialize_snapshot()` enforces `dereservation_mode == "rematch"` (`POL-B-01`) and propagates `enable_case_b_dereservation` (`POL-B-02`); missing/falsy `gpa_or_percentage` becomes `65.0` before model imputation; omitted `role_family*` makes `is_role_family_match == 0.0`. |
| **6.2 Select unmatched candidate** | `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:191–196`) | `unmatched_queue` (`collections.deque`) | Synchronous **round-based cohort batching**: increments `round_counter`, drains all currently queued unmatched candidates into `proposing_this_round` for parallel round evaluation (not one candidate at a time). |
| **6.3 Identify next eligible preference** | `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:198–204`) | `cand_id` in `proposing_this_round`, `next_pref_idx[cand_id]`, `candidate_preferences[cand_id]` (already eligibility-pruned in 6.1) | If `idx < len(prefs)`: selects `target_int = prefs[idx]`, increments `next_pref_idx[cand_id] += 1`, increments `total_proposals`. |
| **6.4 Submit proposal** | `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:205–249`) | `proposals_by_internship[int_id]`, `held[int_id]`, `priority_cache`, `scenario.min_compatibility_cutoff` | Records `"PROPOSAL"` `AuditLogEntry`. Rejects proposals whose `(int_id, c)` is missing from `priority_cache` or where `p.compatibility_score < min_compatibility_cutoff` (re-enqueuing `c` if remaining prefs exist). Builds `current_pool = dict(held[int_id])` union passing proposals. |
| **6.5 Apply Open-Merit-First quota choice** | `QuotaChoiceFunction.extract_quotas()` & `QuotaChoiceFunction.select_cohort()` (`src/allocation/quota_policy.py:50–141`) | `current_pool`, `candidates`, `listing` (`total_openings`, `social_category_quotas`) | When `enforce_social_reservations=True`: sorts `current_pool` descending by `(priority_score, tie_breaker)`; admits top `open_merit` candidates to `GEN` regardless of category; fills each reserved compartment (`target_seats > 0`) from remaining pool matching normalized `social_category`. (If `enforce_social_reservations=False`, falls back to top `total_openings` in `GEN`.) |
| **6.6 Reject candidates exceeding capacity or quota** | `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:268–302`) | `choice_res.selected_candidates`, `choice_res.rejected_candidates`, prior `held[int_id]` | Updates `held[int_id] = new_held` and `assigned_compartments[int_id][c] = comp`. Logs `"TENTATIVE_HOLD"` for newly held proposers. For each candidate in `rejected_candidates`, logs `"DISPLACEMENT"` if previously in `held[int_id]` else `"REJECTION"`, and re-appends `c` to `unmatched_queue` if `next_pref_idx[c] < len(candidate_preferences[c])`. |
| **6.7 Check termination** | `QuotaDeferredAcceptanceEngine.run_matching()` (`src/allocation/quota_policy.py:191, 304–346`) | `unmatched_queue` | Terminates when `unmatched_queue` is empty (guaranteed finite in $\le \sum \|P(c)\|$ proposals). Finalizes `allocations`, `internship_allocations`, `allocation_records`, `unmatched_candidates`, `vacant_seats`, and `category_counts`. |
| **6.8 Case B vacancy conversion and rematching** | `DeReservationManager.execute_dereservation()` (`src/allocation/replacement.py:67–330`), invoked at `src/allocation/service.py:356–374` | `primary_result`, `candidate_preferences`, `candidates`, `internships`, `scenario`, `mode="rematch"` (or direct test override) | Runs immediately after Round-1 DA when `enforce_social_reservations and enable_case_b_dereservation` (`POL-B-02`); skipped if `enable_case_b_dereservation=False`. Computes `shortfall = target_seats - held_in_cat` from actual `AllocationRecord.quota_compartment` (`!= "GEN"`) on listings with `vacant_count > 0` (`POL-B-04`), adds shortfalls to `GEN` in `active_internships`, and re-runs `QuotaDeferredAcceptanceEngine` over `active_internships` in `"rematch"`. |
| **6.9 Validate final allocation** | `AllocationValidator.validate_full_matching()` (`src/allocation/validators.py:302–338`), `ExplanationGenerator` (`src/allocation/explanations.py:36–204`) | `match_result`, `candidate_preferences`, `candidates`, `effective_internships`, `scenario`, `is_quota_mode` | Verifies 4 invariants (`uniqueness`, `capacity`, `eligibility`, `rationality`) and checks blocking pairs (`check_blocking_pairs_quota` when `is_quota_mode=True` by simulating `QuotaChoiceFunction.select_cohort(mu(j) U {c})`). Generates executive report and rule/DA audit narratives (**zero runtime SHAP**; retains a legacy `if record.is_aspirational:` narrative clause at `explanations.py:116–117`). |
| **6.10 Persist allocation results** | `AllocationWorker.execute_run()` (`src/workers/allocation_worker.py:299–368`) & `AllocationRepository.commit_allocation_results()` (`src/database/repository.py:257–459`) | `run_id`, `fencing_token`, formatted rows, `validation_data`, `explanations_data`, `timing_metrics`, `summary_statistics` | Checks `watchdog.last_error`; executes fenced `UPDATE allocation_runs SET status='COMPLETED' WHERE run_id=:rid AND fencing_token=:tok AND status='RUNNING' AND leased_until > clock_timestamp()/now`. On `rowcount != 1` rolls back and raises `StaleWorkerFencingError`; otherwise atomically inserts `allocation_results`, Wave-1 `allocation_offers`, `offer_audit_events`, `compatibility_scores`, `validation_reports`, `candidate_explanations`, and `outbox_events` (`OFFER_ISSUED`, `ALLOCATION_COMPLETED`). |

---

## 3. Post-6.10 Lifecycle Boundary Note

- **Offer Acceptance / Decline / Expiry (`OfferRepository`):** Occurs post-`COMPLETED` in response to student actions or Admin sweep (`POST /runs/{run_id}/offers/expire`); lazy expiry (`sync_expiry_if_overdue`) also runs during read/decision API calls because `src/workers/main.py` has no scheduled expiry timer.
- **Case C Replacement (`CaseCReplacementRepository`):** Only opens `OfferVacancy` rows (`PENDING`/`EXHAUSTED`) when `replacement_mode="CONSTRAINED_QUOTA_REFILL"` (`DISABLED` by default) and processes vacancies via `AllocationWorker.process_case_c_vacancies()` or `POST /runs/{run_id}/replacement/process`. Emits new `AllocationResult(is_reassigned=True)` + `AllocationOffer` rows without mutating prior offers to `REPLACED`. `OutboxRelay` is not wired in `src/workers/main.py`.
