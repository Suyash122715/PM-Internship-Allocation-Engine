# PMIS — Data Flow Diagram (DFD Level 1: Seven-Process Architecture)

**Project:** SIH25033 — AI-Based Smart Internship Allocation Engine (PMIS)  
**Document Type:** Academic Report Technical Verification (`docs/report/DFD_LEVEL_1.md`)  
**Verification Basis:** Direct inspection of `src/api/`, `src/allocation/`, `src/models/`, `src/database/`, and `src/workers/`

---

## 1. Seven-Process Logical Architecture & Verification Status

The system decomposes **Process 0.0** into the **seven main documented processes**, bridged by durable PostgreSQL/SQLite persistence (`src/database/models.py`) and asynchronous background execution (`AllocationWorker` in `src/workers/allocation_worker.py`).

```mermaid
flowchart TB
    STU["Student (APPLICANT)"]
    EMP["Company / Employer (EMPLOYER)"]
    ADM["Admin (SCHEME_ADMIN)"]

    P1["1.0 Registration and Profile Management"]
    P2["2.0 Internship Management"]
    P3["3.0 Eligibility Verification"]
    P4["4.0 Compatibility Scoring (EXP-09)"]
    P5["5.0 Preference List Generation"]
    P6["6.0 Quota-Aware Deferred Acceptance (Worker)"]
    P7["7.0 Runtime Audit Narratives, Validation & Results (Offline SHAP M5.3 Only)"]

    D1[("D1: Student Profiles (student_profiles)")]
    D2[("D2: Internship Catalog (internship_listings)")]
    D3[("D3: Student Preferences (student_preferences)")]
    D4[("D4: Frozen Run & Snapshots (allocation_runs, allocation_snapshots, outbox_events)")]
    D5[("D5: Model & Artifact Store (EXP-09 model.cbm, preprocessor.joblib)")]
    D6[("D6: Compatibility Scores (compatibility_scores)")]
    D7[("D7: Committed Allocations & Offers (allocation_results, validation_reports, candidate_explanations, allocation_offers, offer_audit_events, offer_vacancies)")]

    STU -->|"PUT /students/me/profile"| P1
    P1 -->|"Upsert profile"| D1
    P1 -->|"Check statutory rules"| P3
    D1 -->|"Profile record"| P1

    EMP -->|"POST/PUT /companies/me/internships"| P2
    P2 -->|"Insert / update listing"| D2
    D2 -->|"Org listings"| P2

    STU -->|"GET /students/me/internships & /eligibility/{id}"| P3
    D1 -->|"Candidate attributes"| P3
    D2 -->|"Active listings"| P3
    P3 -->|"is_eligible + failure_reasons"| STU

    STU -->|"PUT /students/me/preferences (1..5)"| P5
    P5 -->|"Pair eligibility check"| P3
    P5 -->|"Snapshot lock check"| D4
    P5 -->|"Replace ranked choices"| D3

    ADM -->|"POST /allocations/runs"| P5
    D1 -->|"Eligible profiles"| P5
    D2 -->|"Active listings"| P5
    D3 -->|"Stated preferences"| P5
    P5 -->|"Build immutable SHA-256 snapshot (Option A market)"| D4

    D4 -->|"Claim & verify SHA-256"| P6
    P6 -->|"Sparse stated pairs"| P4
    D5 -->|"Load verified EXP-09"| P4
    P4 -->|"Clipped scores S_ij in [0,100]"| P6
    P4 -->|"Score records"| D6
    P6 -->|"PreferenceBuilder pruning + DA + Case B"| P7
    P7 -->|"Audit reports, narratives & wave-1 offers"| D7
    P7 -->|"Outcome & offer views"| STU
    P7 -->|"Org-scoped roster & offer summary"| EMP
    P7 -->|"Validation, global results & Case C vacancies"| ADM
```

---

## 2. Logical Data Stores vs. Physical Database Tables (`src/database/models.py`)

All persistence models inherit from SQLAlchemy 2.0 `Base` (`src/database/config.py`) across **14 physical RDBMS tables** (verified in Alembic migrations up to `c4d8e1a2b901`), plus static filesystem model/data artifacts.

| Logical DFD Store | Physical Storage Mapping | Primary Key / Unique Constraints | Purpose in Pipeline |
| :--- | :--- | :--- | :--- |
| **D1: Student Profiles** | `student_profiles` (`StudentProfile`) | PK: `student_id` | Stores live applicant demographics, income/govt-family flags, education tier, skills, GPA, experience. |
| **D2: Internship Catalog** | `internship_listings` (`InternshipListingRecord`) | PK: `internship_id`; Index `(organization_id, is_active)` | Stores employer-owned internships, `total_openings`, `social_category_quotas`, `min_education_tier`, skills, `is_active`. |
| **D3: Student Preferences** | `student_preferences` (`StudentPreferenceRecord`) | PK: `preference_id`; Unique `(student_id, internship_id)` & `(student_id, preference_rank)` | Stores student's contiguous ranked choices (`1..5`); locked from mutation once included in a non-`FAILED` database snapshot. |
| **D4: Run Lifecycle & Snapshots** | `allocation_runs` (`AllocationRun`), `allocation_snapshots` (`AllocationSnapshot`), `outbox_events` (`OutboxEvent`), `dead_letter_events` (`DeadLetterEvent`) | `allocation_runs.run_id` PK; `allocation_snapshots.run_id` FK Unique + `before_update`/`before_delete` DB immutability triggers (`e4f891a2b3c4`) | Tracks worker leases/fencing tokens (`allocation_fencing_seq`), frozen JSON market snapshot + SHA-256 digest, transactional outbox, and dead letters *(note: `OutboxRelay` is not wired in worker/API entrypoints, so outbox rows remain in DB)*. |
| **D5: ML & Dataset Artifacts** | **Filesystem Artifacts (not DB):** `experiments/final_models/EXP-09-LLM-WEIGHT-025/{model.cbm,preprocessor.joblib}`, offline `experiments/explainability/M5_3/*` (TreeSHAP), offline `data/processed/canonical/*.parquet` | Immutable SHA-256 digests checked at startup (`CompatibilityScoringService`) | Stores trained CatBoost regressor (`EXP-09`) and fitted `PMISPreprocessor`; static SHAP CSVs power `ModelInfoView` offline display only. |
| **D6: Compatibility Scores** | `compatibility_scores` (`CompatibilityScoreRecord`) | PK: `score_id`; Index `(run_id, candidate_id, internship_id)` | Stores `compatibility_score`, `raw_score`, `is_eligible`, and `eligibility_reasons` per stated pair for the run. |
| **D7: Results, Validation, Explanations & Offers** | `allocation_results` (`AllocationResult`), `validation_reports` (`ValidationReportRecord`), `candidate_explanations` (`CandidateExplanationRecord`), `allocation_offers` (`AllocationOffer`), `offer_audit_events` (`OfferAuditEvent`), `offer_vacancies` (`OfferVacancy`) | `validation_reports.run_id` Unique; `uq_allocation_offers_run_cand` (`run_id`, `candidate_id`); `offer_vacancies.source_offer_id` Unique | Persists matching records $\mu(c)$, blocking-pair/invariant audits, deterministic narrative text, Wave-1/Wave-2+ offer lifecycles *(Case C appends new `AllocationResult(is_reassigned=True)` + `AllocationOffer`; `REPLACED`/`superseded_by_offer_id` unused)*, append-only offer audits, and Case C vacancy ledger. |

---

## 3. Process-by-Process Verification & Implementation Status Matrix

| Process ID & Name | Status Classification | Implemented Modules / Functions | Key Behavioral Reality Verified in Code |
| :--- | :--- | :--- | :--- |
| **1.0 Registration and Profile Management** | **Partially Implemented** *(self-signup preview only; profile fields incomplete)* | `students.py`: `get_my_profile`, `upsert_my_profile`; `portal_service.py`: `PortalApiService.upsert_student_profile`; `portal_repository.py`: `StudentRepository.upsert_profile` | Profile upsert works for pre-authenticated `APPLICANT` JWTs (`student_id = principal.user_id`). **Deferred/Missing:** `StudentRegistrationView` is UI-preview only; `StudentProfile` omits `gender`, `pwd_status`, `is_aspirational_district`, and `role_family_preference`. |
| **2.0 Internship Management** | **Partially Implemented** *(employer signup preview only; missing `role_family`)* | `companies.py`: `list_company_internships`, `create_company_internship`, `update_company_internship`; `portal_service.py`; `InternshipRepository` | Strictly tenant-scoped to `principal.organization_id` and enforces `sum(social_category_quotas) <= total_openings`. **Deferred/Missing:** `CompanyRegistrationView` is UI-preview only; `InternshipListingRecord` & API schemas omit `role_family`. |
| **3.0 Eligibility Verification** | **Partially Implemented** *(missing `RULE-07`)* | `src/allocation/eligibility.py`: `EligibilityEngine.check_candidate_statutory_eligibility`, `check_pair_eligibility` | Evaluates `RULE-01` (age `21..24`), `RULE-02` (6-tier education floor), `RULE-03` (premier institute substring bar), `RULE-04` (regex degree exclusions), `RULE-05` (`govt_job_family_member`), `RULE-06` (`income <= 800000`), and `CompanyVeto`. **Gap:** `RULE-07` (prior NATS/NAPS check) is documented in `ALLOCATION_POLICY.md` but **unimplemented**; live portal/worker passes default `vetoes=[]`. |
| **4.0 Compatibility Scoring** | **Implemented with Limitation** *(`is_role_family_match=0.0` live; GPA `65.0` vs `75.0`)* | `src/models/inference_service.py`: `CompatibilityScoringService.{extract_features, validate_features, score_batch, run_scope}`; `AllocationService.score_and_filter_stated_choices` | Executes before pruning under Option A on sparse stated pairs only, checking 12 approved features and demographic exclusions via SHA-256 verified `EXP-09`. **Limitation:** Because `CandidateProfile`, `InternshipListing`, and portal/snapshot schemas omit `role_family_preference`/`role_family`, `is_role_family_match` evaluates to `0.0` in all live runs; `snapshot_builder`/`snapshot_validator` also map missing/falsy GPA to `65.0` before model-level `75.0` imputation. |
| **5.0 Preference List Generation** | **Implemented** | API: `PortalApiService.save_student_preferences` + `snapshot_builder._load_database_market`; Engine: `AllocationService.score_and_filter_stated_choices` & `PreferenceBuilder.build_preferences` | API rejects ineligible or snapshot-locked choices (`422`, `409`) up to `<= 5`. Snapshot builder filters inactive listings and renumbers remaining ranks contiguously `1..K`; engine prunes ineligible pairs and deduplicates. |
| **6.0 Quota-Aware Deferred Acceptance** | **Partially Implemented / Policy Inconsistency** | `QuotaDeferredAcceptanceEngine`, `QuotaChoiceFunction`, `InternshipPriorityEngine`, `DeReservationManager`, `AllocationWorker`, `CaseCReplacementRepository` | Open-Merit-First vertical DA and deterministic `EXP-09` priority (`w_pref=0`, `CRC32` MTB) are implemented. **Gaps/Inconsistencies:** (1) `deserialize_snapshot` ignores API `dereservation_mode` so worker always runs `"rematch"`; (2) `AllocationService` runs Case B immediately whenever `enforce_social_reservations=True` despite ADR unresolved timing; (3) Case B checks candidate `social_category` rather than `quota_compartment` on `vacant_count > 0`; (4) Case C defaults `"DISABLED"`, lacks auto-expiry/OutboxRelay/revocation/Option C2; (5) Horizontal Women 33% & PwD 4% are **deferred**. |
| **7.0 Explainability, Validation & Result Generation** | **Partially Implemented** *(no runtime SHAP; static/demo UI views)* | `AllocationValidator.validate_full_matching`, `ExplanationGenerator.{explain_candidate, generate_market_report}`, `AllocationRepository.commit_allocation_results`, `scripts/run_m5_3_explainability.py` | Runtime validates uniqueness, capacity, eligibility, rationality, and blocking pairs, persisting rule/DA audit text *(still containing a legacy `is_aspirational` text check at `explanations.py:116–117`)* and Wave-1 offers. **Critical Limitation:** **TreeSHAP M5.3 (`ShapValues`) is offline-only** — zero SHAP values are computed or stored at runtime, and `ModelInfoView` / `AuditLogsView` display static/placeholder UI data. |
