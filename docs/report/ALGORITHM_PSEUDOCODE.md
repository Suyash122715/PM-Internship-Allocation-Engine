# PMIS — Verified Algorithm Pseudocode Specification

**Project:** SIH25033 — AI-Based Smart Internship Allocation Engine (PMIS)  
**Document Type:** Implementation-Verified Algorithm Pseudocode (`docs/report/ALGORITHM_PSEUDOCODE.md`)  
**Verification Standard:** Every algorithm, constant, branch, formula, and edge case is transcribed directly from inspected repository source code (no textbook substitutions).

---

## 1. Dataset Generation and Label Construction

- **Source Files & Functions:**
  - `scripts/generate_synthetic_pmis.py`: `generate_synthetic_candidates`, `generate_synthetic_internships`, `generate_stratified_pairs_and_labels`, `generate_preferences_and_vetoes`
  - `scripts/build_interim_pipeline.py`: `main` (ingests 8 `data/raw/role_radar/*.json` files, deduplicates jobs, reconciles Phase 2 vs Phase 3 LLM labels)
  - `scripts/build_canonical_dataset.py`: `assign_disjoint_split`, `main`
- **Inputs:** `configs/generation_config.yaml` (`MASTER_SEED = 20261013`), `data/interim/interim_{profiles,jobs,acquired_listings,pairs,labels_phase2,labels_phase3,reconciliation_audit}.parquet`.
- **Outputs:** 7 canonical Parquet tables (`candidates`, `internships`, `candidate_internship_pairs`, `compatibility_labels`, `allocation_preferences`, `company_exclusions_vetoes`, `allocation_scenarios`), `manifests/canonical_manifest.json`, and disjoint candidate splits `splits/{train,val,test}_pairs.parquet`.

```text
ALGORITHM Build_Synthetic_And_Canonical_Dataset():
  # Phase A: Synthetic Cohort & Stratified Rubric Labels (generate_synthetic_pmis.py)
  Initialize 5 independent PRNGs from MASTER_SEED (20261013 + 101..505)
  Generate num_candidates profiles (ages 21..24, log-normal income < 800,000, govt_job_family_member=False)
  Inject 100 edge-case candidates:
    j < 25: Graduate_Technical + M.Tech + 48m exp; j < 50: income 1,200,000;
    j < 75: govt_job_family_member=True; j >= 75: empty soft_skills, gpa=None
  Generate num_internships listings (cap = clamp(1 + Poisson(2.2), 1, 15))
    quotas = {SC: round(0.15*cap), ST: round(0.075*cap), OBC_NCL: round(0.27*cap), EWS: round(0.10*cap)}
    gen_q  = max(1, cap - (sc_q + st_q + obc_q + ews_q))

  Exclude edge_case_fixture candidates from pair sampling
  Sample num_pairs unique (candidate_id, internship_id) across strata shares (35% positive, 35% hard_negative, 15% borderline, 15% easy_negative):
    skill_ratio  = |cand.primary_skills ∩ req_skills| / max(1, |req_skills|)
    edu_delta    = tier_ord[cand.edu] - tier_ord[job.min_edu]
    dist_km      = 0.0 if same_district else (50.0 if same_state else 450.0)
    skill_score  = clamp(skill_ratio * 90 + 5 * |cand.primary_skills ∩ pref_skills|, 10, 100)
    edu_score    = max(0, 50 + 25*edu_delta) if edu_delta < 0 else (100 if 0 else (90 if 1 else 70))
    loc_score    = 100 if same_dist else ((80 if reloc else 40) if same_st else (60 if reloc else 15))
    dom_score    = 95 if (cand.role_family == job.role_family) else 25
    composite    = round(0.40*skill_score + 0.25*edu_score + 0.20*loc_score + 0.15*dom_score, 2)
    # ZERO protected attributes used; tagged provenance_class='synthetic_pmis', is_ground_truth=False

  # Phase B: Canonical Assembly & Disjoint-Candidate Split (build_canonical_dataset.py)
  Concat legacy profiles + synthetic candidates; concat legacy + acquired + synthetic internships
  For each deduplicated legacy pair:
    Select Phase 3 LLM label if present (else Phase 2); set provenance_class='llm_heuristic', is_ground_truth=False
  Concat legacy pairs/labels + synthetic pairs/labels (1:1 cardinality)
  For every pair row:
    crc = CRC32(candidate_id) % 100
    split_assignment = "train" if crc < 70 else ("validation" if crc < 85 else "test")
  Assert zero candidate_id intersection across train_pairs, val_pairs, test_pairs
```
- **Verified Edge Cases:** Zero-required-skills denominator guarded via `max(1, len(j_req_skills))`; strata inner loops cap attempts at `count * 20` if role-family/state buckets are sparse; cross-phase duplicate legacy pairs (`65`) deduplicated via `keep="first"`; unlabeled legacy pairs skipped.

---

## 2. Feature Engineering and Preprocessing

- **Source Files & Functions:**
  - Training / Offline Matrix: `src/preprocessing/preprocessor.py` (`PMISPreprocessor.fit`, `PMISPreprocessor.transform`)
  - Runtime Production Parity Extraction: `src/models/inference_service.py` (`CompatibilityScoringService.extract_features`)
- **Inputs:** Offline: `(pairs_df, candidates_df, internships_df, labels_df)`. Runtime: `(candidate, internship)` domain objects.
- **Outputs:** Ordered 12-feature float32 vector / DataFrame matching `APPROVED_FEATURE_NAMES` (and rejecting `BARRED_COLUMNS` / `PROHIBITED_FEATURE_NAMES`).

```text
ALGORITHM Preprocess_And_Extract_Features:
  # Offline PMISPreprocessor (fit strictly on train_pairs, never val/test):
  fit(pairs_df, candidates_df, internships_df):
    median_gpa = median(left_join(pairs_df, candidates_df).gpa_or_percentage)
    imputation_values["gpa_or_percentage"] = median_gpa if finite else 65.0  # Fitted artifact value = 75.0
  transform(pairs_df, candidates_df, internships_df, labels_df?):
    Join candidate {experience_months, gpa_or_percentage, willing_to_relocate} & internship {is_remote, total_openings}
    Fill missing gpa_or_percentage with imputation_values["gpa_or_percentage"]
    Cast 6 boolean flags + 6 numeric columns to float32 in exact APPROVED_FEATURE_COLUMNS order

  # Runtime CompatibilityScoringService.extract_features(candidate, internship):
  cand_skills = {lower(trim(s)) for s in candidate.primary_skills if non-empty}
  req_skills  = {lower(trim(s)) for s in internship.required_skills if non-empty}
  skill_overlap_ratio = 0.20 if empty(req_skills) else |cand_skills ∩ req_skills| / |req_skills|   # Required coverage, NOT Jaccard

  edu_delta = EDUCATION_TIER_ORDINAL.get(cand_edu, 1) - EDUCATION_TIER_ORDINAL.get(int_min_edu, 1)
  is_edu_eligible = 1.0 if edu_delta >= 0.0 else 0.0

  is_remote = 1.0 if bool(internship.is_remote) else 0.0
  is_same_district = 1.0 if (!is_remote AND cand.home_district == int.work_location_district [case-insensitive]) else 0.0
  is_same_state    = 1.0 if (!is_remote AND cand.home_state == int.work_location_state [case-insensitive]) else 0.0
  location_distance_km = 0.0 if (is_remote OR is_same_district == 1.0) else (50.0 if is_same_state == 1.0 else 450.0)

  is_rf_match = 1.0 if (c_rf == i_rf OR (c_rf in {"it","technology"} AND i_rf in TECHNOLOGY_ROLE_FAMILIES)) else 0.0
  experience_months = 0.0 if None/NaN else float(candidate.experience_months)   # Strictly unclipped (> 36m allowed)
  gpa_or_percentage = 75.0 if None/NaN else float(candidate.gpa_or_percentage)
  total_openings    = float(max(1, int(internship.total_openings)))
  Return 12-key dict
```
- **Verified Edge Cases & Discrepancies:** Empty `required_skills` falls back to `0.20` (matching legacy LLM pairs with null overlap). Missing GPA falls back to `75.0` at inference time, though `snapshot_builder.py:80` / `snapshot_validator.py:142` (`float(c_raw.get("gpa_or_percentage") or 65.0)`) substitute `65.0` for DB `None` / falsy `0.0` before scoring runs. Furthermore, `CandidateProfile`, `InternshipListing`, `StudentProfile`, `InternshipListingRecord`, and portal/snapshot schemas omit `role_family_preference` and `role_family`, so `is_role_family_match` evaluates to `0.0` in **all live worker/API runs** (`test_m6_inference_service.py` uses `object.__setattr__` in unit tests).

---

## 3. CatBoost EXP-09 Inference (and Training Provenance Contract)

- **Source Files & Functions:**
  - Training: `scripts/run_m5_experiments.py` (`run_exp09`)
  - Runtime Service: `src/models/inference_service.py` (`CompatibilityScoringService._load_artifacts`, `validate_features`, `score_batch`, `run_scope`, `get_compatibility_score`)
- **Inputs:** Startup: frozen `model.cbm` + `preprocessor.joblib` (`verify_hashes=True`). Runtime batch: `batch_items = [(candidate_id, internship_id, feat_dict, is_eligible, eligibility_reasons), ...]`.
- **Outputs:** Sparse map `(candidate_id, internship_id) -> ScoredPairResult` (`compatibility_score` clipped to `[0.0, 100.0]`, `raw_score`, preserved `is_eligible`, `model_version="EXP-09"`).

```text
ALGORITHM EXP09_Inference:
  # Startup Integrity Gate (_load_artifacts)
  Verify model.cbm & preprocessor.joblib exist
  If verify_hashes:
    Assert SHA256(model.cbm) == EXP09_MODEL_APPROVED_SHA256
    Assert SHA256(preprocessor.joblib) == EXP09_PREPROCESSOR_APPROVED_SHA256
  Load preprocessor; assert abs(imputation_values["gpa_or_percentage"] - 75.0) <= 1e-4
  Load CatBoostRegressor from model.cbm
  # Training provenance note (run_exp09): fitted with depth=5, lr=0.07, l2=4.0, seed=42,
  # iterations=300, early_stopping=15, raw weights (synthetic=1.0, llm=0.25) normalized to N_train=24,545

  # Sparse Vectorized Batch Scoring (score_batch)
  If batch_items empty: return {}
  Allocate X_matrix[n_items, 12] of float32; seen_pairs = {}
  For idx, (c_id, i_id, feat_dict, is_elig, reasons) in enumerate(batch_items):
    If (c_id, i_id) in seen_pairs: raise FeatureValidationError
    Add (c_id, i_id) to seen_pairs
    # validate_features(feat_dict):
      For key in PROHIBITED_FEATURE_NAMES (16 keys): if key in feat_dict -> raise DemographicAttributeViolationError
      If any missing or extra keys outside APPROVED_FEATURE_NAMES (12 keys): raise FeatureValidationError
      For col = 0..11: val = feat_dict[APPROVED_FEATURE_NAMES[col]]; if None/NaN/Inf -> raise FeatureValidationError
      X_matrix[idx, col] = float32(val)
  raw_preds      = self.model.predict(X_matrix)
  clipped_scores = clip(raw_preds, 0.0, 100.0)
  active_cache   = _active_run_cache.get()
  For each row idx:
    score_rounded = round(float(clipped_scores[idx]), 4)
    If active_cache is not None: active_cache[(c_id, i_id)] = score_rounded
    Store ScoredPairResult(c_id, i_id, score_rounded, round(raw_preds[idx], 4), is_elig, reasons)
  Return results dict
```
- **Verified Edge Cases:** Duplicate `(c_id, i_id)` in a batch raises `FeatureValidationError`; empty batch returns `{}` safely without calling CatBoost; `run_scope()` ContextVar isolates caches per OS thread and guarantees cleanup in `finally`; ineligible pairs ARE still scored cleanly with `is_eligible=False` preserved untouched (`Option A`).

---

## 4. Eligibility Filtering

- **Source File & Functions:** `src/allocation/eligibility.py` (`EligibilityEngine.check_candidate_statutory_eligibility`, `EligibilityEngine.check_pair_eligibility`) + `src/allocation/schemas.py` (`EducationTier.satisfies_floor`)
- **Inputs:** `CandidateProfile`, `InternshipListing`, `self.vetoes` (optional `Sequence[CompanyVeto]`; defaults to `[]` in API/worker).
- **Outputs:** `EligibilityResult(is_eligible: bool, failure_reasons: Tuple[str, ...])`.

```text
ALGORITHM Check_Pair_Eligibility(candidate, internship, vetoes):
  reasons = []
  # 1. Scheme-level statutory checks (check_candidate_statutory_eligibility)
  If NOT (21 <= candidate.age <= 24): append RULE-01 reason
  If candidate.annual_family_income_inr > 800000.0: append RULE-06 reason
  If candidate.govt_job_family_member == True: append RULE-05 reason
  If candidate.institution_type non-empty AND any token in PREMIER_INSTITUTIONS is substring of upper(trim(institution_type)):
    append RULE-03 reason
  If candidate.degree_name non-empty AND any regex in EXCLUDED_DEGREE_KEYWORDS matches upper(trim(degree_name)):
    append RULE-04 reason

  # 2. Pair education tier floor (RULE-02)
  # tier_rank: 10th_Pass=1, 12th_Pass=2, ITI=3, Polytechnic_Diploma=4, Graduate_General=5, Graduate_Technical=6, unknown=0
  If tier_rank(candidate.highest_education_level) < tier_rank(internship.min_education_tier):
    append RULE-02 reason

  # 3. Hard company vetoes (active only if vetoes injected; default [] in live API/worker)
  For each veto in vetoes:
    If NOT veto.is_hard_veto: continue
    If veto.internship_id is not None AND veto.internship_id != internship.internship_id: continue
    Re-evaluate supported veto.rule_type in {education_tier_hard_floor, premier_institute_statutory_exclusion,
                                          govt_employee_family_exclusion, annual_income_ceiling}

  Return EligibilityResult(is_eligible = (len(reasons) == 0), failure_reasons = tuple(reasons))
```
- **Verified Edge Cases & Gaps:** Unknown education tier returns `0`; thus if candidate has unknown tier (`0`) and internship also had unknown tier (`0`), `0 >= 0` would be `True` at engine level, though API validation (`snapshot_builder.py` / Pydantic schemas) rejects tier rank `0`. **`RULE-07` (prior NATS/NAPS check) documented in `ALLOCATION_POLICY.md` is NOT implemented here.**

---

## 5. Candidate Preference Construction

- **Source Files & Functions:**
  - Portal persistence: `src/api/services/portal_service.py` (`PortalApiService.save_student_preferences`), `src/api/schemas/portal.py` (`StudentPreferencesPutRequest`)
  - Snapshot builder: `src/api/services/snapshot_builder.py` (`_load_database_market`)
  - Pipeline/Core: `src/allocation/service.py` (`AllocationService.score_and_filter_stated_choices`) and `src/allocation/preference_builder.py` (`PreferenceBuilder.build_preferences`)
- **Inputs:** `raw_preferences: Sequence[CandidatePreference]`, `candidates`, `internships`, `max_choices = 5`.
- **Outputs:** `PreferenceBuildResult(candidate_preferences: Dict[str, List[str]], pruned_records, totals)`.

```text
ALGORITHM Construct_Candidate_Preferences(raw_preferences, candidates, internships, max_choices=5):
  # Portal layer: StudentPreferencesPutRequest validates <= 5 items & contiguous ranks 1..N;
  # save_student_preferences rejects locked snapshots (409 PREFERENCES_LOCKED) & ineligible pairs (422).
  # Snapshot layer (_load_database_market): filters out inactive listings & ineligible students,
  # and re-numbers remaining ranks contiguously 1..K per student.

  # Engine / Option A Construction (score_and_filter_stated_choices):
  Group raw_preferences by candidate_id -> cand_raw
  For cand_id, prefs in cand_raw:
    If cand_id not in candidates:
      For p in prefs: record PrunedPreferenceRecord("Candidate profile not registered in database"); continue
    Sort prefs by preference_rank ascending and truncate [:max_choices]
    seen = set()
    For p in sorted_prefs:
      If p.internship_id not in internships:
        record PrunedPreferenceRecord("Internship listing not found or inactive"); continue
      If p.internship_id in seen: continue  # silent deduplication in AllocationService / PreferenceBuilder
      Add p.internship_id to seen
      elig = EligibilityEngine.check_pair_eligibility(candidates[cand_id], internships[p.internship_id])
      feat = ScoringService.extract_features(...)
      Append to sparse Option A EXP-09 batch_items and valid_stated_pairs
  Run EXP-09 ScoringService.score_batch(batch_items) BEFORE dropping ineligible pairs
  Initialize candidate_preferences = {c: [] for c in candidates}
  For (cand_id, int_id, pref_rank, is_elig, reasons) in valid_stated_pairs:
    If is_elig: append int_id to candidate_preferences[cand_id]
    Else: record PrunedPreferenceRecord(cand_id, int_id, pref_rank, reasons)
  Return (scored_choices, PreferenceBuildResult)
```
- **Verified Edge Cases:** Candidates with zero submitted preferences receive `[]`; candidates truncated beyond `max_choices=5` never enter scoring; duplicate `internship_id` in same candidate's list is silently skipped after first occurrence.

---

## 6. Employer Priority Construction & CRC32 Tie-Breaking

- **Source File & Functions:** `src/allocation/internship_priority.py` (`InternshipPriorityEngine.compute_tie_breaker`, `compute_priority_score`, `rank_applicants`)
- **Inputs:** `(candidate, internship, preference_rank, scenario)`, `master_seed = 42`.
- **Outputs:** `ApplicantPriority(candidate_id, priority_score, compatibility_score, preference_rank, is_aspirational, tie_breaker)`.

```text
ALGORITHM Compute_Employer_Priority(candidate, internship, preference_rank, scenario, master_seed=42):
  comp_score = CompatibilityScoreProvider.get_compatibility_score(candidate, internship)   # S_ij in [0.0, 100.0]
  # M3.2 Truthfulness Doctrine: w_pref = 0 and aspirational bonus = 0 (priority independent of cand pref rank & district)
  priority_score = float(comp_score)
  raw_bytes = encode_utf8(f"{candidate.candidate_id}:{internship.internship_id}:{master_seed}")
  tie_breaker = int(zlib.crc32(raw_bytes))   # Unsigned 32-bit CRC32 Multiple Tie-Breaking (MTB)
  Return ApplicantPriority(
      candidate_id = candidate.candidate_id,
      priority_score = round(priority_score, 4),
      compatibility_score = round(comp_score, 4),
      preference_rank = int(preference_rank),
      is_aspirational = candidate.is_aspirational_district,
      tie_breaker = tie_breaker
  )
  # Composite sort key (descending): (priority_score, tie_breaker)
```
- **Verified Edge Cases:** `rank_applicants()` drops applicants where `compatibility_score < scenario.min_compatibility_cutoff`. CRC32 uses independent per-internship MTB seeds (`cid:jid:seed`), is non-cryptographic (32-bit birthday bound ~65,536 pairs), and ties are resolved purely deterministically (`sorted(..., reverse=True)`).

---

## 7. Candidate-Proposing Deferred Acceptance (Standard & Quota-Extended)

- **Source Files & Functions:**
  - Quota-Extended (Active Production Path when `enforce_social_reservations=True`): `src/allocation/quota_policy.py` (`QuotaDeferredAcceptanceEngine.run_matching`)
  - Standard Non-Quota Fallback: `src/allocation/deferred_acceptance.py` (`DeferredAcceptanceEngine.run_matching`)
- **Inputs:** Pruned `candidate_preferences`, `candidates`, `internships`, `scenario`.
- **Outputs:** `MatchResult(allocations, internship_allocations, allocation_records, unmatched_candidates, vacant_seats, audit_log, ...)`.

```text
ALGORITHM Candidate_Proposing_DA(candidate_preferences, candidates, internships, scenario):
  Precompute priority_cache[(int_id, cand_id)] via compute_priority_score for every pair in candidate_preferences
  Initialize held[j] = {}, assigned_compartments[j] = {} for j in internships
  Initialize next_pref_idx[c] = 0 for c in candidates
  unmatched_queue = deque([c for c in candidate_preferences if len(candidate_preferences[c]) > 0])

  While unmatched_queue not empty:
    round_counter += 1
    proposing_this_round = drain_all(unmatched_queue)
    proposals_by_internship = {}
    For cand_id in proposing_this_round:
      idx = next_pref_idx[cand_id]
      If idx < len(candidate_preferences[cand_id]):
        target_int = candidate_preferences[cand_id][idx]
        next_pref_idx[cand_id] += 1
        total_proposals += 1
        Append cand_id to proposals_by_internship[target_int]
        Append AuditLogEntry("PROPOSAL", cand_id, target_int)

    For int_id, new_proposers in proposals_by_internship:
      If int_id not in internships: re-enqueue proposers with remaining prefs; continue
      current_pool = copy(held[int_id])
      For c in new_proposers:
        p = priority_cache.get((int_id, c))
        If p is None: continue
        If p.compatibility_score < scenario.min_compatibility_cutoff:
          Log "REJECTION"; re-enqueue c if next_pref_idx[c] < len(candidate_preferences[c])
        Else:
          current_pool[c] = p

      If using QuotaDeferredAcceptanceEngine AND scenario.enforce_social_reservations:
        choice_res = QuotaChoiceFunction.select_cohort(current_pool, candidates, internships[int_id])
      Else:
        Sort current_pool descending by (priority_score, tie_breaker)
        Keep top cap = internships[int_id].total_openings under compartment GEN / OPEN_MERIT; reject remainder

      Update held[int_id] = {c: current_pool[c] for c in choice_res.selected_candidates}
      Record assigned_compartments[int_id][c] = comp; log "TENTATIVE_HOLD" for new proposers kept
      For c in choice_res.rejected_candidates:
        Log "DISPLACEMENT" if (c in prior held[int_id]) else "REJECTION"
        If next_pref_idx[c] < len(candidate_preferences[c]): append c to unmatched_queue

  Build final allocations, vacant_seats, category_counts, MatchResult; return MatchResult
```
- **Verified Edge Cases:** If `candidate_preferences[c]` references a missing internship ID, `QuotaDeferredAcceptanceEngine` re-enqueues `c` (and in `score_batch` path invalid IDs are already pruned). Note: In `QuotaDeferredAcceptanceEngine`, if a previously held candidate is selected again under a different compartment in a later round, `assigned_compartments[int_id]` overwrites cleanly without spurious hold audit duplication (only `c in new_proposers` emits `TENTATIVE_HOLD`).

---

## 8. Open-Merit-First Quota Selection

- **Source File & Functions:** `src/allocation/quota_policy.py` (`QuotaChoiceFunction.extract_quotas`, `QuotaChoiceFunction.select_cohort`)
- **Inputs:** `candidate_pool: Dict[str, ApplicantPriority]`, `candidates`, `internship`.
- **Outputs:** `ChoiceFunctionResult(selected_candidates: Dict[cand_id, compartment], rejected_candidates, unfilled_reserved_seats)`.

```text
ALGORITHM Open_Merit_First_Choice(candidate_pool, candidates, internship):
  # Step 1: extract_quotas(internship)
  Normalize keys of internship.social_category_quotas using SocialCategory.normalize -> {GEN, OBC_NCL, SC, ST, EWS}
  total_cap = internship.total_openings
  gen_seats = normalized.get("GEN", 0)
  reserved_sum = sum(v for k, v in normalized if k != "GEN")
  If gen_seats + reserved_sum < total_cap:
    gen_seats = total_cap - reserved_sum; normalized["GEN"] = gen_seats
  Elif gen_seats + reserved_sum > total_cap:
    scale = total_cap / float(gen_seats + reserved_sum)
    Floor-scale every compartment int(count * scale)
    gen_seats = max(0, total_cap - sum(reserved compartments))
    normalized["GEN"] = gen_seats

  # Step 2: select_cohort
  sorted_pool = sort(candidate_pool.values(), key=(priority_score, tie_breaker), descending=True)
  selected = {}
  # Stage 1 — Open Merit (GEN) across ALL categories
  For p in sorted_pool[:open_merit]:
    selected[p.candidate_id] = "GEN"
  pool_remaining = sorted_pool[open_merit:]

  # Stage 2 — Vertical Reserved Compartments
  unfilled_reserved = {}
  For cat, target_seats in category_quotas (excluding GEN):
    If target_seats <= 0: continue
    cat_cands = [p in pool_remaining where SocialCategory.normalize(candidates[p.candidate_id].social_category) == cat]
    admitted_cat = cat_cands[:target_seats]
    For p in admitted_cat:
      selected[p.candidate_id] = cat
      remove p from pool_remaining
    If target_seats - len(admitted_cat) > 0:
      unfilled_reserved[cat] = target_seats - len(admitted_cat)

  rejected = [p.candidate_id for p in pool_remaining]
  Return ChoiceFunctionResult(selected, rejected, unfilled_reserved)
```
- **Verified Edge Cases & Constraints:** Zero-seat categories skipped (`<= 0`); overflow quota maps scaled down proportionally with residual assigned to `GEN`; horizontal Women/PwD quotas are **not** evaluated here (vertical compartments only).

---

## 9. Case B Vacancy Conversion and Rematching

- **Source File & Functions:** `src/allocation/replacement.py` (`DeReservationManager.execute_dereservation`), called in `src/allocation/service.py:356–374` when `scenario.enforce_social_reservations == True` and `scenario.enable_case_b_dereservation == True`.
- **Governance Resolution (`ADR-ALLOC-12`, Batch 12A):** Under `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE` (`POL-B-01..04`): `"rematch"` is the sole permitted production Case B mode (`"local_refill"` / `"full_rematch"` rejected `422` at API boundary); `enable_case_b_dereservation` (`default=True`) propagates API -> Snapshot -> Worker -> `AllocationService`; shortfall accounting is per-internship (`POL-B-03`) and counts assigned `AllocationRecord.quota_compartment` (`POL-B-04`).
- **Inputs:** `current_result`, `candidate_preferences`, `candidates`, `internships`, `scenario`, `mode="rematch"`.
- **Outputs:** `(updated MatchResult with active_internships, List[DeReservationEvent])`.

```text
ALGORITHM Case_B_Dereservation(current_result, candidate_preferences, candidates, internships, scenario, mode="rematch"):
  If NOT scenario.enforce_social_reservations OR NOT scenario.enable_case_b_dereservation:
    return (current_result, [])

  # Pre-aggregate actual assigned seats per (internship_id, quota_compartment) from AllocationRecord (POL-B-04)
  compartment_counts_by_int = count(rec by (rec.internship_id, normalize(rec.quota_compartment)) in current_result.allocation_records)
  events = []; active_internships = copy(internships); conversions_occurred = False

  For int_id, vacant_count in current_result.vacant_seats:
    If vacant_count <= 0: continue
    quota_info = QuotaChoiceFunction.extract_quotas(internships[int_id])
    current_held = set(current_result.internship_allocations.get(int_id, []))
    updated_quotas = copy(quota_info.category_quotas); total_converted = 0

    If len(current_held) > 0 AND count(rec in allocation_records for int_id) != len(current_held):
      Raise ValueError("Missing or mismatched AllocationRecord count")

    For cat, target_seats in quota_info.category_quotas:
      cat_norm = SocialCategory.normalize(cat)
      If cat_norm == "GEN" OR target_seats <= 0: continue
      # Merit GEN holders occupy quota_compartment="GEN" and never consume reserved compartments:
      held_in_cat = compartment_counts_by_int[int_id].get(cat_norm, 0) if len(current_held) > 0 else 0
      shortfall = target_seats - held_in_cat
      If shortfall > 0:
        updated_quotas[cat] = max(0, target_seats - shortfall)
        total_converted += shortfall; conversions_occurred = True
        Append DeReservationEvent(int_id, cat, shortfall)
    If total_converted > 0:
      updated_quotas["GEN"] = quota_info.open_merit + total_converted
      active_internships[int_id] = copy(internships[int_id], social_category_quotas=updated_quotas)

  If NOT conversions_occurred: return (current_result, [])

  If mode == "rematch":   # Only permitted production Case B mode (POL-B-01)
    rematch_res = QuotaDeferredAcceptanceEngine(priority_engine).run_matching(
                      candidate_preferences, candidates, active_internships, scenario)
    Merge audit_log + DE_RESERVATION events + Round-2 audit_log; set active_internships on MatchResult
    Return (final_result, events)
  Else:   # "local_refill" (API rejects 422; retained strictly for internal unit/offline audit benchmarks)
    Keep current allocations fixed; build unmatched waitlist preferring int_id with score >= min_compatibility_cutoff
    Sort descending by (priority_score, tie_breaker); award up to converted_seats with quota_compartment="DERESERVED_OPEN"
    Return (refill_result, events)
```
- **Verified Edge Cases & Invariants:**
  1. Reserved-category candidates admitted on Open Merit (`AllocationRecord.quota_compartment == "GEN"`) leave reserved compartment `cat` unconsumed (`held_in_cat` unchanged), ensuring unfilled reserved seats are accurately detected across `OBC_NCL`, `SC`, `ST`, and `EWS`.
  2. When `enable_case_b_dereservation=False`, Round-1 DA quotas and vacancies remain unchanged and are recorded in `summary_statistics["effective_quotas"]`.
  3. During live post-offer **Case C replacement** (`CaseCReplacementRepository`), Case B is never invoked (`POL-C-02`).

---

## 10. SHAP Generation (Offline Audit Pipeline Only)

- **Source File & Function:** `scripts/run_m5_3_explainability.py` (`main`)
- **Critical Runtime Fact:** **SHAP is NOT computed at runtime** inside `AllocationWorker`, `AllocationService`, `ExplanationGenerator`, or FastAPI endpoints. Runtime explanations (`src/allocation/explanations.py`) emit rule/DA audit narratives only. SHAP runs strictly offline on the validation split (`N = 4,988`).
- **Inputs:** Frozen `EXP-09` (`model.cbm`, `preprocessor.joblib`), reference `EXP-03`, canonical `val_pairs.parquet` (`test_pairs.parquet` quarantined with zero reads).
- **Outputs:** `experiments/explainability/M5_3/{shap_values.parquet, shap_global_importance.csv, feature_interactions.csv, provenance_shap_comparison.csv, model_comparison.json, individual_explanations.json, feature_governance_audit.md, plots/*.png}`.

```text
ALGORITHM Offline_M53_TreeSHAP_Pipeline():
  Record SHA-256 of protected models, preprocessors & val_pairs.parquet
  Load val_pairs (N=4,988), candidates, internships, labels (NEVER open test_pairs.parquet)
  Transform X_val_09 via frozen EXP-09 preprocessor.transform(...) -> matrix (N x 12)
  pool09 = catboost.Pool(X_val_09)

  shap_raw_09 = model09.get_feature_importance(data=pool09, type="ShapValues")   # shape (N, 13)
  base_val_09 = shap_raw_09[0, -1]
  feature_shaps_09 = shap_raw_09[:, :-1]                                          # shape (N, 12)
  preds_09 = model09.predict(pool09)
  Assert max(|preds_09 - (row_sum(feature_shaps_09) + base_val_09)|) < 1e-4       # Additivity invariant

  mean_abs_09 = mean(|feature_shaps_09|, axis=0); compute shares, pos/neg means, rank, PredictionValuesChange
  shap_interactions = model09.get_feature_importance(data=pool09, type="ShapInteractionValues")  # (N, 13, 13)
  Compute pairwise mean |interaction[i,j] + interaction[j,i]| across 66 feature pairs
  Segment SHAP attributions by provenance_class ('synthetic_pmis' vs 'llm_heuristic') and compare vs EXP-03
  Select 5 diagnostic archetypes -> serialize individual attributions & 7 matplotlib plots
  Verify protected SHA-256 digests unchanged post-run
```
- **Verified Edge Cases:** Fails immediately (`AssertionError`) if additivity error $\ge 10^{-4}$ or if any protected hash changes; strictly avoids `test_pairs.parquet` leakage.

---

## 11. Allocation Validation

- **Source File & Functions:** `src/allocation/validators.py` (`AllocationValidator.validate_invariants`, `check_blocking_pairs_standard`, `check_blocking_pairs_quota`, `validate_full_matching`)
- **Inputs:** `result: MatchResult`, `candidate_preferences`, `candidates`, `internships`, `scenario`, `is_quota_mode: bool`.
- **Outputs:** `AllocationValidationReport(is_valid, uniqueness_satisfied, capacity_satisfied, eligibility_satisfied, rationality_satisfied, is_stable, violations, blocking_pairs)`.

```text
ALGORITHM Validate_Allocation(result, candidate_preferences, candidates, internships, scenario, is_quota_mode):
  effective_internships = result.active_internships if result.active_internships else internships
  Initialize uniq=True, cap=True, elig=True, rat=True, violations=[]

  # 1. validate_invariants
  Check Uniqueness: no candidate assigned >1 time in result.allocations; no duplicates in internship_allocations[j]
  Check Capacity: for each j, len(internship_allocations[j]) <= effective_internships[j].total_openings
  Check Eligibility & Individual Rationality: for each matched (c, j):
    Assert c in candidates & j in effective_internships
    Assert EligibilityEngine.check_pair_eligibility(candidates[c], effective_internships[j]).is_eligible
    Assert j in candidate_preferences.get(c, [])

  # 2. Blocking-Pair Stability Check
  blocking_pairs = []
  For c, assigned_j in result.allocations:
    preferred_ints = prefs(c) if assigned_j is None else (prefs(c)[:index(prefs(c), assigned_j)] if assigned_j in prefs(c) else [])
    For j in preferred_ints:
      If NOT pair_eligible(c, j) OR comp_score(c, j) < scenario.min_compatibility_cutoff: continue
      If is_quota_mode:   # check_blocking_pairs_quota
        test_pool = {c: priority(c, j)} union {h: priority(h, j) for h in internship_allocations[j]}
        choice = QuotaChoiceFunction.select_cohort(test_pool, candidates, effective_internships[j])
        If c in choice.selected_candidates: append BlockingPair(c, j); break
      Else:               # check_blocking_pairs_standard
        If len(held[j]) < cap[j]: append BlockingPair(c, j); break
        If priority_tuple(c, j) > min(priority_tuple(h, j) for h in held[j]): append BlockingPair(c, j); break

  is_valid  = uniq AND cap AND elig AND rat AND (len(violations) == 0)
  is_stable = (len(blocking_pairs) == 0)
  Return AllocationValidationReport(...)
```
- **Verified Edge Cases:** Evaluates against `result.active_internships` (post-Case-B converted quotas) when non-empty; breaks on the highest blocking pair per candidate (`break`); handles zero-capacity internships cleanly (when `cap == 0` in `check_blocking_pairs_standard`, `not held_priorities.get(int_id)` avoids IndexError and skips safely). Note: `AllocationValidator` runs during primary execution and is **not** re-run after post-allocation Case C replacements.

---

## 12. Post-Allocation Case C Constrained Quota-Aware Replacement (`CONSTRAINED_QUOTA_REFILL`)

- **Source Files & Functions:**
  - Production Batch Submarket Refill *(Disabled by Default; `PROJECT-OWNER APPROVED — STUDENT PROJECT SCOPE`)*: `src/database/offer_repository.py` (`OfferRepository._emit_vacancy_if_case_c`), `src/database/replacement_repository.py` (`CaseCReplacementRepository.process_pending_vacancies`), `src/workers/allocation_worker.py` (`AllocationWorker.process_case_c_vacancies`)
  - Legacy Offline Prototype *(Policy-Retired by `ADR-ALLOC-11` for post-offer workflows)*: `src/allocation/replacement.py` (`ReplacementManager.process_cancellation_and_refill`)
- **Inputs:** Completed `AllocationRun` (`replacement_mode`, `max_replacement_waves=2`, `replacement_ttl_hours=72`, `replacement_cutoff_at`), immutable `AllocationSnapshot`, pinned `CompatibilityScoreRecord` rows, `OfferVacancy` rows (`PENDING`).
- **Outputs:** `ReplacementBatchSummary`, filled `OfferVacancy` -> `AllocationResult(is_reassigned=True)` + Wave-2+ `AllocationOffer` rows + `OfferAuditEvent` / `OutboxEvent`, or `EXHAUSTED` vacancies.

```text
ALGORITHM Process_Case_C_Replacements(run_id, enable_onboarding_recheck=False, now=utc_now()):
  # Transaction T1 (OfferRepository.decline_offer / expire_overdue_offers -> _emit_vacancy_if_case_c):
  #   If run.replacement_mode != "CONSTRAINED_QUOTA_REFILL": no vacancy emitted.
  #   next_wave = offer.wave_number + 1
  #   Create OfferVacancy(source_offer_id=offer.offer_id): PENDING if (cutoff exists AND now < cutoff AND next_wave <= max_waves), else EXHAUSTED.

  # Transaction T2 (CaseCReplacementRepository.process_pending_vacancies):
  Lock AllocationRun row (FOR UPDATE on PostgreSQL; single-run T2 lock root)
  If run.replacement_mode != "CONSTRAINED_QUOTA_REFILL":
    return empty summary (or raise 409 CASE_C_DISABLED if raise_if_disabled=True)

  Lock all AllocationOffer rows (order by offer_id ASC) and all OfferVacancy rows with status == "PENDING"
  If pending_vacancies empty: return empty summary

  # POL-C-03 Cutoff & Wave-Limit Guard:
  If cutoff is None OR now >= cutoff:
    Mark all pending_vacancies EXHAUSTED ("MISSING_CUTOFF" or "CUTOFF_ELAPSED"); commit; return
  Filter out any vacancy with vac.wave_number > max_waves as EXHAUSTED ("MAX_WAVES_REACHED")

  Verify snapshot SHA-256 and deserialize (candidates, internships, preferences, scenario)
  Load pinned CompatibilityScoreRecord scores for run_id and initial-run effective_quotas
  Freeze held counts for OFFERED / ACCEPTED offers; collect offered_or_decided_cands = {all offer.candidate_id}

  # POL-C-04 Capacity & Compartment Guard per PENDING vacancy:
  Group actionable vacancies by (internship_id, normalized allocated_category) up to effective_quotas & total_openings
  Mark excess vacancies EXHAUSTED ("QUOTA_CAPACITY_REACHED")

  # Construct constrained submarket over exact open (internship_id, compartment) slots:
  Build sub_internships[j] with total_openings = sum(open_slots[j]) and social_category_quotas = exact open_slots[j]
  # POL-C-01 Strictly Unmatched Waitlist + POL-C-05 Frozen Snapshot (plus optional onboarding check):
  For p in preferences:
    If p.candidate_id in offered_or_decided_cands: continue   # Never upgrade/supersede existing OFFERED/ACCEPTED/decided holders
    Keep p.internship_id iff p.internship_id in sub_internships, pair is statutorily eligible,
      pinned compatibility_score >= scenario.min_compatibility_cutoff,
      and (if enable_onboarding_recheck: live student profile passes statutory+pair rules)

  sub_result = QuotaDeferredAcceptanceEngine(PinnedScoreProvider).run_matching(sub_prefs, sub_candidates, sub_internships, sub_scenario)
  ttl_expiry = min(now + replacement_ttl_hours, cutoff_at)

  For (int_id, comp_norm), matched_recs paired with open_vacancies_by_slot:
    Insert AllocationResult(run_id, rec.candidate_id, int_id, allocated_category=comp_norm, is_reassigned=True)
    Insert AllocationOffer(status="OFFERED", expires_at=ttl_expiry, wave_number=vac.wave_number, replaced_from_offer_id=vac.source_offer_id)
    Update vac.status = "FILLED", vac.replacement_offer_id = new_offer_id, vac.resolved_at = now
    Append OfferAuditEvent("REPLACEMENT_OFFER_ISSUED") + OutboxEvent("OFFER_ISSUED")
    # Note: source_offer remains DECLINED or EXPIRED (REPLACED / superseded_by_offer_id unused under POL-C-01)

  # POL-C-02: Unfilled reserved compartment slots are NEVER auto-converted via Case B:
  For remaining unpaired vacancies in open_vacancies_by_slot:
    Mark vac EXHAUSTED ("NO_ELIGIBLE_CANDIDATE") + OutboxEvent("REPLACEMENT_EXHAUSTED")
  Commit atomically
```
- **Verified Edge Cases & Gaps:** Accepted offers cannot be displaced (`offered_or_decided_cands` freeze + `OFFERED`/`ACCEPTED` seat reservations); **Option C2 (`REPLACED` / `superseded_by_offer_id`)**, **accepted-offer revocation**, **automatic periodic expiry timer in `src/workers/main.py`**, and **OutboxRelay email/SMS handlers** remain unimplemented.
