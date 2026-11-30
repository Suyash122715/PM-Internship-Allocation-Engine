# PMIS M6 Stage 3.0 — API and Persistence Architecture Design Document

**Project:** AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)  
**Milestone:** M6 Stage 3.0 — API and Persistence Architecture Design  
**Parent Milestones:** M5.0–M5.4 (Model Lifecycle), M6 Stage 1–Stage 2.3 (Inference-to-Allocation Integration & Integrity Audits)  
**Document Status:** Approved Architecture Design Specification (Design-Only Stage)  
**Author:** AI Systems Architecture & Core Algorithms Team  
**Date:** November 24, 2026  

---

## 1. Executive Summary & Governance Compliance

Stage 3.0 defines the production API contracts, database persistence models, transaction boundaries, concurrency management, and provenance auditing required to wrap the verified PMIS matching engine into an enterprise-ready, auditable web service.

### Strict Governance Compliance
1. **Design-Only Stage:** No database tables, migrations, REST endpoints, backend daemons, or frontend interfaces are implemented in this stage.
2. **Model & Preprocessor Integrity:** The selected CatBoost compatibility model (`EXP-09-LLM-WEIGHT-025/model.cbm`, SHA-256: `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9`) and preprocessor (`preprocessor.joblib`, SHA-256: `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c`) remain locked and unmodified.
3. **Canonical Data Protection:** The frozen evaluation partition (`test_pairs.parquet`) and canonical datasets are strictly preserved and untouched.
4. **Algorithmic Preservation:** The core candidate-proposing Deferred Acceptance algorithm with Indra Sawhney Open-Merit-First choice function (`src/allocation/`) is preserved without modification.

---

## 2. Existing Architecture Assessment

An inspection of the repository codebase reveals the following baseline architecture:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           EXISTING PYTHON ENGINE                            │
├─────────────────────────────────────────────────────────────────────────────┤
│  1. Machine Learning Core (src/models/inference_service.py):                │
│     - Model: CatBoost Regressor (EXP-09, w_LLM = 0.25).                     │
│     - Preprocessor: Median GPA (75.0), frequency encoders, discrete distance│
│     - Features: Exactly 12 approved features in strict canonical order.     │
│     - Execution Context: Run-scoped ContextVar cache (_active_run_cache).    │
│     - Scoring Protocol: CompatibilityScoreProvider protocol implementation. │
├─────────────────────────────────────────────────────────────────────────────┤
│  2. Allocation Matching Engine (src/allocation/):                           │
│     - Preference Pruning: Option A pre-scoring + statutory eligibility.     │
│     - Priority Generation: Independent employer priorities (w_pref = 0).    │
│     - Tie-Breaking: Deterministic 32-bit CRC32 (Multiple Tie-Breaking).     │
│     - Matching Mechanism: Candidate-proposing Quota Deferred Acceptance.    │
│     - Affirmative Action: Open-Merit-First vertical reservation choice.     │
│     - Post-Matching: Case B de-reservation conversion (rematch / refill).   │
│     - Mathematical Validation: Invariant checks & quota blocking-pair audit.│
│     - Explainability: Counterfactual natural-language narratives.           │
├─────────────────────────────────────────────────────────────────────────────┤
│  3. Current Persistence & State Limitations:                                │
│     - Data Format: Static Apache Parquet files in data/processed/canonical/.│
│     - Database: Zero relational or stateful database persistence.           │
│     - API Layer: Zero HTTP routes or network service endpoints.             │
│     - Concurrency: Pure in-memory synchronous execution on the local thread.│
└─────────────────────────────────────────────────────────────────────────────┘
```

### Existing Domain Schemas (`src/allocation/schemas.py`)
- `CandidateProfile`: Frozen dataclass containing demographics, income, education tier, skills tuple, GPA, and location.
- `InternshipListing`: Frozen dataclass containing capacity, organization name, education tier floor, location, required skills tuple, and social category quotas dictionary.
- `CandidatePreference`: Frozen dataclass representing stated applicant preferences $(c, j, \text{rank})$.
- `MatchResult`: Mutable container storing final matches $\mu$, held lists, allocation records, vacant seats, and `active_internships` (effective converted quotas).
- `IntegratedAllocationResult`: Output of `AllocationService.run_allocation_pipeline()`, holding matches, validation reports, scored choices, timing metrics, and explanations.

---

## 3. Proposed System Architecture

To expose the allocation engine as a robust, secure, and auditable enterprise service, we propose a multi-tier decoupled architecture:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CLIENT TIER                                    │
│          Web Dashboard (React)  │  Admin CLI  │  Third-Party Portals        │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ HTTPS / JSON (JWT Bearer Token)
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                           API GATEWAY / REST API                            │
│                        FastAPI (Python 3.12 / Uvicorn)                       │
│  - Authentication & RBAC        - Request Validation (Pydantic v2)          │
│  - Idempotency & Rate Limiting  - Synchronous CRUD Endpoints                │
│  - Allocation Task Dispatch     - Run Status & Result Retrieval             │
└──────────────────┬──────────────────────────────────────────┬───────────────┘
                   │                                          │
       Task Enqueue│ (AMQP / Redis)               Query / Read│ (asyncpg)
┌──────────────────▼───────────────────┐  ┌───────────────────▼───────────────┐
│        ASYNCHRONOUS WORKER TIER      │  │        RELATIONAL DATABASE        │
│          Celery + Redis Broker       │  │           PostgreSQL 16           │
│  - Dedicated Worker Process          │  │  - Normalized Operational Tables  │
│  - Isolated ContextVar run_scope()   │  │  - Immutable Input Snapshots      │
│  - Option A Vectorized ML Inference  │  │  - Persisted Run Results & Scores │
│  - Quota Deferred Acceptance Matching│  │  - Mathematical Validation Reports│
│  - Atomic Multi-Table Result Commit  │  │  - Audit Logs & Provenance Digests│
└──────────────────────────────────────┘  └───────────────────────────────────┘
```

### Architectural Principles
1. **Asynchronous Run Execution:** Batch matching and ML inference are computationally heavy and exceed typical HTTP request timeouts ($> 5$ s for full cohorts). Allocation execution is dispatched asynchronously to a worker tier.
2. **Synchronous Fast Reads:** Candidate creation, listing lookups, status polling, and result queries are processed synchronously by FastAPI over PostgreSQL indexes.
3. **Pure-Python Engine Encapsulation:** The core allocation engine (`src/allocation/`) and inference service (`src/models/`) are treated as pure computational engines; they remain completely agnostic of HTTP and database layers.
4. **Worker Context Isolation:** Each Celery task executes within a fresh OS worker process or dedicated thread, guaranteeing that the Stage 2.2 `ContextVar` cache is completely isolated across allocation runs.

---

## 4. API Contract Design

All endpoints are versioned under `/api/v1` and strictly validate schemas via Pydantic v2.

### 4.1 Candidate Creation & Retrieval

#### `POST /api/v1/candidates`
- **Method:** `POST`
- **Path:** `/api/v1/candidates`
- **Execution Mode:** Synchronous (fast transactional write).
- **Authentication:** `APPLICANT` (self-service) or `SCHEME_ADMIN`.
- **Request Schema (`CandidateCreateRequest`):**
  ```json
  {
    "candidate_id": "CAND-2026-90412",
    "age": 22,
    "annual_family_income_inr": 240000.0,
    "govt_job_family_member": false,
    "highest_education_level": "Graduate_Technical",
    "institution_type": "Normal",
    "degree_name": "B.Tech Computer Science",
    "social_category": "OBC_NCL",
    "is_aspirational_district": false,
    "willing_to_relocate": true,
    "home_state": "Karnataka",
    "home_district": "Bengaluru Urban",
    "gender": "Female",
    "pwd_status": false,
    "primary_skills": ["Python", "Machine Learning", "SQL"],
    "experience_months": 6,
    "gpa_or_percentage": 84.5
  }
  ```
- **Validation Rules:**
  - `candidate_id`: Alphanumeric string, 3–64 characters.
  - `age`: Integer $18 \le \text{age} \le 35$ (Statutory PMIS warning logged if outside 21–24).
  - `annual_family_income_inr`: Non-negative float.
  - `highest_education_level`: Must match `EducationTier` enum values.
  - `social_category`: Must match `SocialCategory` enum values (`GEN`, `OBC_NCL`, `SC`, `ST`, `EWS`).
  - `gpa_or_percentage`: Float in $[0.0, 100.0]$.
- **Response Schema (`CandidateResponse`, 201 Created):**
  Returns complete profile with `created_at` and `updated_at`. If accessed by an employer, sensitive fields (`annual_family_income_inr`, `govt_job_family_member`) are masked (`null`).
- **Error Responses:**
  - `400 Bad Request`: Malformed payload.
  - `409 Conflict`: `candidate_id` already exists.
  - `422 Unprocessable Entity`: Field validation failure.

#### `GET /api/v1/candidates/{candidate_id}`
- **Method:** `GET`
- **Path:** `/api/v1/candidates/{candidate_id}`
- **Execution Mode:** Synchronous.
- **Authentication:** `APPLICANT` (can only access own profile), `SCHEME_ADMIN`, or `SYSTEM_AUDITOR`.
- **Response:** 200 OK with `CandidateResponse`.
- **Error Responses:** `401 Unauthorized`, `403 Forbidden`, `404 Not Found`.

---

### 4.2 Internship Creation & Retrieval

#### `POST /api/v1/internships`
- **Method:** `POST`
- **Path:** `/api/v1/internships`
- **Execution Mode:** Synchronous.
- **Authentication:** `EMPLOYER` or `SCHEME_ADMIN`.
- **Request Schema (`InternshipCreateRequest`):**
  ```json
  {
    "internship_id": "INT-2026-0814",
    "organization_name": "Bharat Data Infrastructure Corp",
    "min_education_tier": "Graduate_Technical",
    "total_openings": 4,
    "work_location_district": "Bengaluru Urban",
    "work_location_state": "Karnataka",
    "is_remote": false,
    "required_skills": ["Python", "SQL"],
    "social_category_quotas": {
      "GEN": 2,
      "OBC_NCL": 1,
      "SC": 1,
      "ST": 0,
      "EWS": 0
    },
    "women_reservation_pct": 33.0,
    "pwd_reservation_pct": 4.0,
    "monthly_stipend_inr": 8000.0
  }
  ```
- **Validation Rules:**
  - `total_openings`: Integer $\ge 1$.
  - `social_category_quotas`: Sum of category target seats must equal `total_openings`.
  - `min_education_tier`: Must match valid `EducationTier`.
- **Response Schema:** 201 Created with `InternshipResponse`.
- **Error Responses:** `400 Bad Request`, `409 Conflict`, `422 Unprocessable Entity`.

#### `GET /api/v1/internships/{internship_id}`
- **Method:** `GET`
- **Path:** `/api/v1/internships/{internship_id}`
- **Execution Mode:** Synchronous.
- **Authentication:** Any authenticated user.
- **Response:** 200 OK with `InternshipResponse`.

---

### 4.3 Allocation Run Submission

#### `POST /api/v1/allocations/runs`
- **Method:** `POST`
- **Path:** `/api/v1/allocations/runs`
- **Execution Mode:** **Asynchronous**.
  - *Justification:* Generating feature matrices, scoring thousands of pairs with CatBoost C++ backend, running multi-round Deferred Acceptance, Case B conversion, invariant checking, and counterfactual explanation generation requires several seconds of CPU time. Decoupling submission from execution guarantees HTTP gateway stability and eliminates socket timeouts.
- **Authentication:** `SCHEME_ADMIN` only.
- **Request Headers:**
  - `Idempotency-Key`: UUIDv4 string (optional but recommended).
- **Request Schema (`AllocationRunSubmitRequest`):**
  ```json
  {
    "scenario_id": "SCEN-NATIONAL-2026",
    "scenario_overrides": {
      "enforce_social_reservations": true,
      "min_compatibility_cutoff": 40.0,
      "objective_weight_compatibility": 0.5,
      "objective_weight_diversity": 0.3,
      "objective_weight_preference": 0.2
    },
    "dereservation_mode": "rematch",
    "generate_explanations": true,
    "validate_matching": true,
    "candidate_ids_filter": null,
    "internship_ids_filter": null,
    "master_seed": 42
  }
  ```
- **Validation Rules:**
  - `dereservation_mode`: Must be `"rematch"` or `"local_refill"`.
  - `min_compatibility_cutoff`: Float in $[0.0, 100.0]$.
  - Weights: Sum of objective weights must equal $1.0 \pm 10^{-4}$.
- **Response Schema (`AllocationRunSubmissionResponse`, 202 Accepted):**
  ```json
  {
    "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
    "status": "QUEUED",
    "submitted_at": "2026-11-24T12:00:00Z",
    "status_url": "/api/v1/allocations/runs/a93b7f12-4c28-4903-8874-4b5299da1023",
    "idempotency_key": "9f143a2b-7c42-4f1b-8512-421b92c48201"
  }
  ```
- **Error Responses:**
  - `400 Bad Request`: Invalid parameter bounds.
  - `401 Unauthorized`: Missing or invalid credentials.
  - `403 Forbidden`: Non-admin access attempt.
  - `409 Conflict`: An active allocation run is already in progress (`SCORING` or `MATCHING`).

---

### 4.4 Allocation Run Status & Progress Polling

#### `GET /api/v1/allocations/runs/{run_id}`
- **Method:** `GET`
- **Path:** `/api/v1/allocations/runs/{run_id}`
- **Execution Mode:** Synchronous (reads status table / Redis cache).
- **Authentication:** `SCHEME_ADMIN` or `SYSTEM_AUDITOR`.
- **Response Schema (`AllocationRunStatusResponse`, 200 OK):**
  ```json
  {
    "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
    "status": "VALIDATING",
    "progress_percent": 80,
    "submitted_at": "2026-11-24T12:00:00Z",
    "started_at": "2026-11-24T12:00:01Z",
    "completed_at": null,
    "phase_progress": {
      "scoring": {"total_pairs": 18450, "scored": 18450, "status": "COMPLETED"},
      "matching": {"rounds": 5, "proposals": 1420, "case_b_conversions": 14, "status": "COMPLETED"},
      "validation": {"status": "IN_PROGRESS"},
      "explanations": {"status": "PENDING"}
    },
    "timing_metrics": null,
    "error_message": null
  }
  ```

---

### 4.5 Allocation Result Retrieval

#### `GET /api/v1/allocations/runs/{run_id}/results`
- **Method:** `GET`
- **Path:** `/api/v1/allocations/runs/{run_id}/results`
- **Execution Mode:** Synchronous (paginated relational query).
- **Authentication:**
  - `SCHEME_ADMIN`, `SYSTEM_AUDITOR`: Unrestricted access across all assignments.
  - `EMPLOYER`: Scoped strictly to allocations where `internship_id` belongs to the authenticated employer.
  - `APPLICANT`: Forbidden on batch endpoint (must use `/candidates/{id}/explanation`).
- **Query Parameters:**
  - `page`: int (default 1).
  - `page_size`: int (default 50, max 200).
  - `internship_id`: Optional filter.
  - `status`: Optional filter (`MATCHED` or `UNMATCHED`).
  - `quota_compartment`: Optional filter (`GEN`, `SC`, `ST`, `OBC_NCL`, `EWS`, `DERESERVED_OPEN`).
- **Response Schema (`AllocationResultsResponse`, 200 OK):**
  ```json
  {
    "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
    "total_candidates": 5740,
    "matched_candidates": 3892,
    "unmatched_candidates": 1848,
    "total_openings": 4347,
    "vacant_seats": 455,
    "results": [
      {
        "candidate_id": "CAND-2026-0012",
        "internship_id": "INT-2026-0814",
        "preference_rank": 1,
        "priority_score": 87.4250,
        "compatibility_score": 87.4250,
        "quota_compartment": "GEN",
        "is_aspirational": false,
        "allocated_at": "2026-11-24T12:00:15Z"
      }
    ],
    "effective_internships": {
      "INT-2026-0814": {
        "original_quotas": {"GEN": 2, "SC": 1, "ST": 1},
        "converted_quotas": {"GEN": 3, "SC": 1, "ST": 0},
        "total_converted_to_open": 1
      }
    },
    "pagination": {
      "current_page": 1,
      "page_size": 50,
      "total_pages": 115,
      "total_records": 5740
    }
  }
  ```
- **Error Responses:** `400 Bad Request` (if run is still in progress), `403 Forbidden`, `404 Not Found`.

---

### 4.6 Candidate-Specific Allocation Explanation

#### `GET /api/v1/allocations/runs/{run_id}/candidates/{candidate_id}/explanation`
- **Method:** `GET`
- **Path:** `/api/v1/allocations/runs/{run_id}/candidates/{candidate_id}/explanation`
- **Execution Mode:** Synchronous (reads persisted candidate explanation).
- **Authentication:**
  - `APPLICANT`: Can only query their own `candidate_id` (`candidate_id == jwt.sub`).
  - `SCHEME_ADMIN`, `SYSTEM_AUDITOR`: Unrestricted.
- **Response Schema (`CandidateExplanationResponse`, 200 OK):**
  ```json
  {
    "candidate_id": "CAND-2026-0012",
    "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
    "is_matched": true,
    "assigned_internship_id": "INT-2026-0814",
    "assigned_organization": "Bharat Data Infrastructure Corp",
    "assigned_preference_rank": 1,
    "quota_compartment": "GEN",
    "priority_score": 87.4250,
    "compatibility_score": 87.4250,
    "narrative": "You were matched to your 1st preference (INT-2026-0814: Bharat Data Infrastructure Corp) under Open Merit (GEN) with compatibility score 87.4250.",
    "rejection_details": []
  }
  ```
- **Error Responses:** `401 Unauthorized`, `403 Forbidden` (cross-candidate privacy violation), `404 Not Found`.

---

### 4.7 Allocation Audit & Validation Reports

#### `GET /api/v1/allocations/runs/{run_id}/validation`
- **Method:** `GET`
- **Path:** `/api/v1/allocations/runs/{run_id}/validation`
- **Execution Mode:** Synchronous.
- **Authentication:** `SCHEME_ADMIN` or `SYSTEM_AUDITOR`.
- **Response Schema (`AllocationValidationResponse`, 200 OK):**
  ```json
  {
    "run_id": "a93b7f12-4c28-4903-8874-4b5299da1023",
    "is_valid": true,
    "is_stable": true,
    "uniqueness_satisfied": true,
    "capacity_satisfied": true,
    "eligibility_satisfied": true,
    "rationality_satisfied": true,
    "blocking_pairs_count": 0,
    "violations": [],
    "blocking_pairs": []
  }
  ```

#### `GET /api/v1/allocations/runs/{run_id}/audit`
- **Method:** `GET`
- **Path:** `/api/v1/allocations/runs/{run_id}/audit`
- **Execution Mode:** Synchronous (paginated audit trail).
- **Authentication:** `SCHEME_ADMIN` or `SYSTEM_AUDITOR`.
- **Response Schema (`AllocationAuditLogResponse`, 200 OK):**
  Returns total rounds count, proposal counts, de-reservation conversion events list, and step-by-step audit entries.

---

## 5. Persistence Architecture & Data Modeling

### 5.1 Three-Tier Data Categorization
To satisfy both live operational requirements and strict historical auditability, database entities are organized into three tiers:

1. **Normalized Operational Tier (Mutable):** Live candidate profiles, active internship listings, and submitted candidate preferences. Subject to CRUD before an allocation run is initiated.
2. **Immutable Snapshot Tier (Frozen):** When an allocation run is initiated, the input market state is snapshotted into an immutable snapshot record. Changes to live candidate profiles or deleted postings can never alter historical matching outcomes.
3. **Derived Results Tier (Append-Only):** Compatibility scores, final matching records, validation reports, explanations, and audit events produced by the engine. Marked read-only once the run completes.

---

### 5.2 Entity Relationship Diagram (ERD)

```mermaid
erDiagram
    CANDIDATES ||--o{ CANDIDATE_PREFERENCES : submits
    INTERNSHIPS ||--o{ CANDIDATE_PREFERENCES : targets
    
    ALLOCATION_RUNS ||--|| ALLOCATION_RUN_SNAPSHOTS : freezes
    ALLOCATION_RUNS ||--|| ALLOCATION_RUN_POLICIES : configures
    ALLOCATION_RUNS ||--|| MODEL_PROVENANCE : records
    ALLOCATION_RUNS ||--o{ ALLOCATION_RESULTS : produces
    ALLOCATION_RUNS ||--o{ COMPATIBILITY_SCORES : computes
    ALLOCATION_RUNS ||--o{ CANDIDATE_EXPLANATIONS : explains
    ALLOCATION_RUNS ||--|| VALIDATION_REPORTS : verifies
    ALLOCATION_RUNS ||--o{ ALLOCATION_AUDIT_EVENTS : logs
    ALLOCATION_RUNS ||--o{ EFFECTIVE_INTERNSHIPS : converts

    ALLOCATION_RESULTS }o--|| CANDIDATES : assigns
    ALLOCATION_RESULTS }o--|| INTERNSHIPS : allocates
```

---

### 5.3 Detailed Database Table Specifications

#### 1. `candidates` (Normalized Operational)
- `candidate_id`: `VARCHAR(64) PRIMARY KEY`
- `age`: `SMALLINT NOT NULL`
- `annual_family_income_inr`: `NUMERIC(12, 2) NOT NULL`
- `govt_job_family_member`: `BOOLEAN NOT NULL`
- `highest_education_level`: `VARCHAR(32) NOT NULL` (`EducationTier`)
- `institution_type`: `VARCHAR(64) DEFAULT 'Normal'`
- `degree_name`: `VARCHAR(128)`
- `social_category`: `VARCHAR(16) NOT NULL` (`SocialCategory`)
- `is_aspirational_district`: `BOOLEAN NOT NULL DEFAULT FALSE`
- `willing_to_relocate`: `BOOLEAN NOT NULL DEFAULT TRUE`
- `home_state`: `VARCHAR(64) NOT NULL`
- `home_district`: `VARCHAR(64) NOT NULL`
- `gender`: `VARCHAR(16) DEFAULT 'Male'`
- `pwd_status`: `BOOLEAN NOT NULL DEFAULT FALSE`
- `pwd_type`: `VARCHAR(64)`
- `primary_skills`: `TEXT[] NOT NULL DEFAULT '{}'`
- `experience_months`: `SMALLINT NOT NULL DEFAULT 0`
- `gpa_or_percentage`: `NUMERIC(5, 2) NOT NULL`
- `created_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`
- `updated_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`

#### 2. `internships` (Normalized Operational)
- `internship_id`: `VARCHAR(64) PRIMARY KEY`
- `organization_name`: `VARCHAR(256) NOT NULL`
- `min_education_tier`: `VARCHAR(32) NOT NULL` (`EducationTier`)
- `total_openings`: `INTEGER NOT NULL CHECK (total_openings > 0)`
- `work_location_district`: `VARCHAR(64) NOT NULL`
- `work_location_state`: `VARCHAR(64) NOT NULL`
- `is_remote`: `BOOLEAN NOT NULL DEFAULT FALSE`
- `required_skills`: `TEXT[] NOT NULL DEFAULT '{}'`
- `social_category_quotas`: `JSONB NOT NULL DEFAULT '{}'`
- `women_reservation_pct`: `NUMERIC(5, 2) NOT NULL DEFAULT 33.0`
- `pwd_reservation_pct`: `NUMERIC(5, 2) NOT NULL DEFAULT 4.0`
- `monthly_stipend_inr`: `NUMERIC(10, 2) NOT NULL DEFAULT 5000.0`
- `created_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`

#### 3. `candidate_preferences` (Normalized Operational)
- `candidate_id`: `VARCHAR(64) NOT NULL REFERENCES candidates(candidate_id) ON DELETE CASCADE`
- `internship_id`: `VARCHAR(64) NOT NULL REFERENCES internships(internship_id) ON DELETE CASCADE`
- `preference_rank`: `SMALLINT NOT NULL CHECK (preference_rank BETWEEN 1 AND 5)`
- `submitted_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`
- **Primary Key:** `(candidate_id, internship_id)`
- **Unique Constraint:** `(candidate_id, preference_rank)`

#### 4. `allocation_runs` (Master Run Control)
- `run_id`: `UUID PRIMARY KEY DEFAULT gen_random_uuid()`
- `idempotency_key`: `VARCHAR(128) UNIQUE`
- `status`: `VARCHAR(24) NOT NULL` (`QUEUED`, `SCORING`, `MATCHING`, `VALIDATING`, `EXPLAINING`, `COMPLETED`, `FAILED`, `ABORTED`)
- `dereservation_mode`: `VARCHAR(24) NOT NULL DEFAULT 'rematch'`
- `master_seed`: `INTEGER NOT NULL DEFAULT 42`
- `total_candidates`: `INTEGER`
- `total_internships`: `INTEGER`
- `matched_candidates`: `INTEGER`
- `vacant_seats`: `INTEGER`
- `runtime_seconds`: `NUMERIC(8, 4)`
- `timing_metrics`: `JSONB`
- `error_message`: `TEXT`
- `submitted_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`
- `started_at`: `TIMESTAMPTZ`
- `completed_at`: `TIMESTAMPTZ`

#### 5. `allocation_run_snapshots` (Immutable Input Freeze)
- `run_id`: `UUID PRIMARY KEY REFERENCES allocation_runs(run_id) ON DELETE RESTRICT`
- `input_manifest_hash`: `VARCHAR(64) NOT NULL` (SHA-256 digest over canonical JSON of all inputs)
- `candidates_snapshot`: `JSONB NOT NULL` (compressed map of candidate records in scope)
- `internships_snapshot`: `JSONB NOT NULL` (compressed map of internship listings in scope)
- `preferences_snapshot`: `JSONB NOT NULL` (compressed list of stated preference choices)
- `created_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`

#### 6. `allocation_run_policies` (Policy Parameter Snapshot)
- `run_id`: `UUID PRIMARY KEY REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `scenario_id`: `VARCHAR(64) NOT NULL`
- `enforce_social_reservations`: `BOOLEAN NOT NULL`
- `enforce_gender_reservations`: `BOOLEAN NOT NULL DEFAULT FALSE`
- `min_compatibility_cutoff`: `NUMERIC(5, 2) NOT NULL`
- `weight_compatibility`: `NUMERIC(4, 3) NOT NULL`
- `weight_diversity`: `NUMERIC(4, 3) NOT NULL`
- `weight_preference`: `NUMERIC(4, 3) NOT NULL`

#### 7. `model_provenance` (Cryptographic Model Lock)
- `run_id`: `UUID PRIMARY KEY REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `model_version`: `VARCHAR(64) NOT NULL DEFAULT 'EXP-09'`
- `model_sha256`: `VARCHAR(64) NOT NULL` (`f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9`)
- `preprocessor_sha256`: `VARCHAR(64) NOT NULL` (`00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c`)
- `feature_schema_hash`: `VARCHAR(64) NOT NULL` (digest of exact 12 approved features)
- `tie_breaker_algorithm`: `VARCHAR(32) NOT NULL DEFAULT 'CRC32_MTB'`

#### 8. `compatibility_scores` (Option A Derived Scores)
- `run_id`: `UUID NOT NULL REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `candidate_id`: `VARCHAR(64) NOT NULL`
- `internship_id`: `VARCHAR(64) NOT NULL`
- `compatibility_score`: `NUMERIC(6, 4) NOT NULL`
- `raw_score`: `NUMERIC(8, 4) NOT NULL`
- `is_eligible`: `BOOLEAN NOT NULL`
- `eligibility_reasons`: `TEXT[] DEFAULT '{}'`
- `feature_values`: `JSONB NOT NULL` (exact 12 model features)
- **Primary Key:** `(run_id, candidate_id, internship_id)`

#### 9. `allocation_results` (Final Matches)
- `run_id`: `UUID NOT NULL REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `candidate_id`: `VARCHAR(64) NOT NULL`
- `internship_id`: `VARCHAR(64) REFERENCES internships(internship_id)` (NULL if unmatched)
- `preference_rank`: `SMALLINT`
- `priority_score`: `NUMERIC(8, 4)`
- `compatibility_score`: `NUMERIC(6, 4)`
- `quota_compartment`: `VARCHAR(32)` (`GEN`, `SC`, `ST`, `OBC_NCL`, `EWS`, `DERESERVED_OPEN`)
- `is_aspirational`: `BOOLEAN NOT NULL DEFAULT FALSE`
- `allocated_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`
- **Primary Key:** `(run_id, candidate_id)`

#### 10. `effective_internships` (Post-Case-B Converted Quotas)
- `run_id`: `UUID NOT NULL REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `internship_id`: `VARCHAR(64) NOT NULL`
- `original_quotas`: `JSONB NOT NULL`
- `converted_quotas`: `JSONB NOT NULL`
- `total_converted_seats`: `SMALLINT NOT NULL DEFAULT 0`
- **Primary Key:** `(run_id, internship_id)`

#### 11. `validation_reports` (Mathematical Invariants & Stability)
- `run_id`: `UUID PRIMARY KEY REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `is_valid`: `BOOLEAN NOT NULL`
- `is_stable`: `BOOLEAN NOT NULL`
- `uniqueness_satisfied`: `BOOLEAN NOT NULL`
- `capacity_satisfied`: `BOOLEAN NOT NULL`
- `eligibility_satisfied`: `BOOLEAN NOT NULL`
- `rationality_satisfied`: `BOOLEAN NOT NULL`
- `blocking_pairs_count`: `INTEGER NOT NULL DEFAULT 0`
- `blocking_pairs`: `JSONB NOT NULL DEFAULT '[]'`
- `violations`: `JSONB NOT NULL DEFAULT '[]'`
- `validated_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`

#### 12. `candidate_explanations` (Counterfactual Audit Narratives)
- `run_id`: `UUID NOT NULL REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `candidate_id`: `VARCHAR(64) NOT NULL`
- `assigned_internship_id`: `VARCHAR(64)`
- `assigned_organization`: `VARCHAR(256)`
- `assigned_preference_rank`: `SMALLINT`
- `quota_compartment`: `VARCHAR(32)`
- `narrative`: `TEXT NOT NULL`
- `rejection_details`: `JSONB NOT NULL DEFAULT '[]'`
- **Primary Key:** `(run_id, candidate_id)`

#### 13. `allocation_audit_events` (Step-by-Step DA & Case B Log)
- `run_id`: `UUID NOT NULL REFERENCES allocation_runs(run_id) ON DELETE CASCADE`
- `step`: `INTEGER NOT NULL`
- `round_num`: `INTEGER NOT NULL`
- `event_type`: `VARCHAR(32) NOT NULL` (`PROPOSAL`, `TENTATIVE_HOLD`, `REJECTION`, `DISPLACEMENT`, `DE_RESERVATION`, `REPLACEMENT`)
- `candidate_id`: `VARCHAR(64) NOT NULL`
- `internship_id`: `VARCHAR(64)`
- `details`: `TEXT NOT NULL`
- `created_at`: `TIMESTAMPTZ NOT NULL DEFAULT NOW()`
- **Primary Key:** `(run_id, step)`

---

## 6. Transaction and Concurrency Design

### 6.1 Allocation Run Lifecycle State Machine

```
              ┌───────────────┐
              │  POST /runs   │
              └───────┬───────┘
                      │ (Snapshot Taken)
                      v
                [ PENDING ]
                      │ (Task Enqueued)
                      v
                [  QUEUED  ]
                      │ (Worker picks up)
                      v
                [ SCORING  ] ── (Error) ──┐
                      │                   │
                      v                   │
                [ MATCHING ] ── (Error) ──┤
                      │                   │
                      v                   │
               [ VALIDATING ] ── (Error) ─┤
                      │                   │
                      v                   │
               [ EXPLAINING ] ── (Error) ─┤
                      │                   │
                      v                   v
               [ COMPLETED ]         [ FAILED ]
```

### 6.2 Transaction Boundaries & Atomic Result Publication
To eliminate race conditions and partial reads (where external clients observe an allocation run midway through inserting results):

1. **Transaction 1 (Submission & Snapshotting):**
   - Initiated by FastAPI request handler.
   - Generates `run_id`.
   - Inserts `allocation_runs` row with `status = 'PENDING'`.
   - Freezes inputs into `allocation_run_snapshots`.
   - Commits transaction atomically.
   - Enqueues Celery task with `run_id`.
2. **Computation Phase (In-Memory Worker):**
   - The worker executes purely in memory. Zero database writes occur during scoring or DA rounds.
3. **Transaction 2 (Atomic Result Publication):**
   - Worker opens a single database transaction.
   - Inserts all `compatibility_scores` via bulk `COPY` or batched multi-row inserts.
   - Inserts all `allocation_results`.
   - Inserts `effective_internships`.
   - Inserts `validation_reports`.
   - Inserts `candidate_explanations`.
   - Inserts `allocation_audit_events`.
   - Updates `allocation_runs` with `status = 'COMPLETED'`, `completed_at = NOW()`, and `timing_metrics`.
   - Commits transaction atomically.
   - If an unhandled exception occurs at any point before commit, Transaction 2 rolls back completely, and a separate minimal transaction updates `status = 'FAILED'` with `error_message`.

---

### 6.3 Idempotency & Concurrency Isolation
- **Idempotency Key:** Clients provide an `Idempotency-Key` header. If a duplicate submission occurs while the original run is active or completed, the API immediately returns `200 OK` or `202 Accepted` with the existing `run_id` without creating duplicate tasks.
- **Distributed Exclusion Lock:** Allocation runs must be strictly isolated. An active run on the national scheme cannot execute concurrently with another run competing for the same internship seats. A distributed lock is acquired in Redis:
  ```
  SET lock:pmis_allocation_engine <run_id> NX EX 3600
  ```
  Or via PostgreSQL advisory lock:
  ```sql
  SELECT pg_try_advisory_lock(hashtext('PMIS_ALLOCATION_RUN'));
  ```
  If lock acquisition fails, the API returns `409 Conflict: An allocation run is currently active`.

---

### 6.4 Cache Lifecycle Across Persisted Runs
The Stage 2.2 corrective fix introduced a run-scoped ContextVar cache (`_active_run_cache`) for $O(1)$ score lookup during Deferred Acceptance. In Audit 2.3, it was discovered that Python's `asyncio.create_task` shallow-copies the context, causing concurrent coroutines to share mutable dictionary references.

**Concurrency Rule for Worker Execution:**
- **Zero Asyncio Inside Workers:** The Celery worker task runs in a dedicated pre-forked worker process or dedicated thread. It invokes the synchronous pipeline directly:
  ```python
  @celery_app.task(bind=True, name="tasks.run_allocation_pipeline")
  def execute_allocation_run_task(self, run_id: str):
      with scoring_service.run_scope():
          result = allocation_service.run_allocation_pipeline(...)
          persist_allocation_results(run_id, result)
  ```
- Because the worker execution is synchronous, no child coroutines are spawned.
- When `run_scope()` exits, the `finally` block purges the dictionary and resets the ContextVar token.
- Every persisted run receives a completely isolated, unshared cache lifecycle.

---

## 7. Model and Policy Provenance Design

Every allocation outcome affecting candidate career placements must be mathematically and legally defensible.

### 7.1 Cryptographic Provenance Manifest
For every completed allocation run, `model_provenance` records:
1. **Model Digest:** `f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9` (EXP-09 CatBoost).
2. **Preprocessor Digest:** `00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c` (Approved preprocessor).
3. **Feature Contract Digest:** SHA-256 hash of the 12 approved feature definitions in exact canonical order.
4. **Input Snapshot Digest:** SHA-256 over the canonical, deterministic JSON serialization of sorted candidate profiles, sorted internship listings, and sorted preferences.
5. **Algorithmic Parameters:** Random seed (e.g. 42), Multiple Tie-Breaking CRC32, and Indra Sawhney choice function version.

### 7.2 Independent Auditor Reconstruction Protocol
An external oversight auditor can independently verify any historical allocation run using the following deterministic protocol:

```
[Auditor Verification Protocol]
1. Query GET /api/v1/allocations/runs/{run_id}/audit and /validation.
2. Retrieve input snapshot from allocation_run_snapshots where run_id = {run_id}.
3. Verify that SHA-256(snapshot_data) == input_manifest_hash.
4. Verify that local model.cbm SHA-256 == model_provenance.model_sha256.
5. Verify that local preprocessor.joblib SHA-256 == model_provenance.preprocessor_sha256.
6. Instantiate AllocationService with recorded master_seed and policies.
7. Execute run_allocation_pipeline(snapshot.candidates, snapshot.internships, snapshot.preferences).
8. Assert bitwise identity:
   Recomputed Allocations == Persisted allocation_results
   Recomputed Scores      == Persisted compatibility_scores
```

---

## 8. Security, Privacy & Access Control (RBAC)

### 8.1 Role-Based Access Control (RBAC) Matrix

| Endpoint Group | `APPLICANT` | `EMPLOYER` | `SCHEME_ADMIN` | `SYSTEM_AUDITOR` |
|:---|:---:|:---:|:---:|:---:|
| `POST /candidates` (Registration) | **Yes** (Self) | No | **Yes** | No |
| `GET /candidates/{id}` | **Yes** (Own ID) | Masked (Assigned) | **Yes** (Full) | **Yes** (Full) |
| `POST /internships` | No | **Yes** (Own Company) | **Yes** | No |
| `GET /internships/{id}` | **Yes** | **Yes** | **Yes** | **Yes** |
| `POST /allocations/runs` | No | No | **Yes** | No |
| `GET /allocations/runs/{id}` | No | No | **Yes** | **Yes** |
| `GET /allocations/runs/{id}/results` | No | Scoped (Own Seats) | **Yes** (All) | **Yes** (All) |
| `GET /allocations/runs/{id}/candidates/{id}/explanation` | **Yes** (Own ID) | No | **Yes** | **Yes** |
| `GET /allocations/runs/{id}/validation` | No | No | **Yes** | **Yes** |
| `GET /allocations/runs/{id}/audit` | No | No | **Yes** | **Yes** |

### 8.2 Sensitive Personal Data Protection
- **Data Minimization:** Candidate income (`annual_family_income_inr`) and family government employment status (`govt_job_family_member`) are statutory eligibility criteria only; they are strictly excluded from employer views and public API serialization.
- **Demographic Attribute Firewall:** In accordance with Phase 4 Quality Gate QG-06, gender, social category, and PwD status are strictly firewalled from the EXP-09 ML compatibility feature vector.
- **Tamper Protection:** Database-level `BEFORE UPDATE OR DELETE` triggers enforce that once an `allocation_runs` row transitions to `COMPLETED`, no updates or deletions are permitted on child tables (`allocation_results`, `validation_reports`, `model_provenance`).

---

## 9. Technology Selection & Trade-Off Analysis

### 9.1 Recommended Technology Stack

| Layer | Selected Technology | Alternative Evaluated | Justification & Trade-Off |
|:---|:---|:---|:---|
| **API Framework** | **FastAPI (Python 3.12)** | Django REST Framework, Flask | FastAPI delivers native asynchronous request handling, automated OpenAPI documentation, high JSON serialization throughput, and direct integration with existing Pydantic models. DRF was rejected due to heavy synchronous ORM coupling. |
| **Relational Database** | **PostgreSQL 16** | MySQL, MongoDB | PostgreSQL provides rock-solid ACID transactions, native JSONB support for immutable snapshots, array datatypes for candidate skills, and robust partial indexing. Document stores were rejected due to lack of multi-table transactional integrity across matching stages. |
| **ORM & Migrations** | **SQLAlchemy 2.0 + Alembic** | Tortoise-ORM, Django ORM | SQLAlchemy 2.0 provides unified support for both asynchronous API queries (`asyncpg`) and high-throughput synchronous worker batch processing (`psycopg3`). |
| **Task Queue / Broker** | **Celery + Redis 7** | ARQ, RabbitMQ | Celery provides production-proven pre-fork worker process isolation, distributed retry mechanics, and task monitoring. Redis acts dual-purpose as a high-speed broker and distributed lock manager (`SET NX EX`). |

---

## 10. Known Limitations to Preserve

In strict accordance with Stage 3.0 governance, the following known limitations are explicitly documented and preserved; they are **not** to be silently altered during architecture design:

1. **Horizontal Reservations Unimplemented:** The matching engine enforces vertical social category reservations (Open Merit, SC, ST, OBC-NCL, EWS) via the Indra Sawhney choice function. Horizontal reservations (women 33%, PwD 4%) are recorded in schemas but are **not yet operationalized** in the matching choice function.
2. **Conditional Strategyproofness:** Candidate strategyproofness (truth-telling as a dominant strategy) holds conditionally because candidate preference rank is excluded from employer priorities ($w_{\text{pref}} = 0$). Stability guarantees remain subject to standard two-sided matching assumptions.
3. **Proxy Compatibility Labels:** EXP-09 was trained on calibrated synthetic and LLM-assisted compatibility proxies, not on human-verified post-internship corporate performance evaluations.
4. **Explanation Generation Latency:** Natural-language explanation generation is CPU-bound and represents a known latency bottleneck for large cohorts.
5. **Truthiness vs Identity Fallback Semantics:** In `validators.py` and `service.py`, effective internship resolution currently evaluates `if result.active_internships:` (truthiness). In Stage 3.1 implementation, this should be formalized to explicit `if result.active_internships is not None:` to prevent conflating unpopulated defaults with intentionally empty markets.
6. **Stateless DeReservationManager:** In `replacement.py`, `DeReservationManager` retains `self.last_active_internships` as an instance attribute. In Stage 3.1, this should be refactored to be completely stateless, relying exclusively on `MatchResult.active_internships`.

---

## 11. Migration and Implementation Roadmap

```
Stage 3.0 (Current) ──────> Stage 3.1 ────────────> Stage 3.2 ────────────> Stage 3.3 ────────────> Stage 3.4
[Architecture Design]    [Pydantic v2 Schemas]   [SQLAlchemy & Alembic]  [FastAPI REST Endpoints] [Celery Worker & E2E]
 - API Contracts         - Request/Response DTOs - PostgreSQL Models     - 7 REST Endpoints       - Distributed Matching
 - Persistence Model     - Validation Rules      - Migration Scripts     - JWT Authentication     - Staging Transactions
 - Provenance Protocol   - Enum Serializers      - Snapshot Tables       - RBAC Middleware        - Docker Compose Suite
```

- **Stage 3.1: API Schemas & DTO Implementation:** Implement Pydantic v2 request and response schemas, enum serializers, and validation constraints without database coupling.
- **Stage 3.2: Persistence Models & Database Migrations:** Implement SQLAlchemy 2.0 declarative tables, Alembic migration scripts, and snapshot serialization utilities.
- **Stage 3.3: REST Endpoints & Authentication Middleware:** Implement FastAPI routers for candidates, internships, runs, results, and explanations with JWT RBAC.
- **Stage 3.4: Worker Orchestration & Integration Testing:** Implement Celery background worker, atomic staging transactions, and end-to-end integration tests verifying API-to-matching parity.

---

## 12. Risks, Assumptions, and Unresolved Decisions

### 12.1 Technical Assumptions
1. **Host Environment:** Target production deployment assumes Docker containerization on Linux x86_64 with PostgreSQL 16 and Redis 7.
2. **Batch Cohort Sizing:** Current engine performance is dimensioned for cohorts of $\le 10,000$ candidates and $\le 5,000$ internships per national allocation run.
3. **CatBoost Portability:** CatBoost C++ model evaluation (`model.predict()`) is assumed to execute in a multi-threaded CPU environment without GPU acceleration requirements.

### 12.2 Identified Architectural Risks
1. **Snapshot Storage Scaling:** Storing full JSONB snapshots of 10,000 candidates and 25,000 preferences per run requires $\approx 5$ MB per run. For hundreds of runs, compressed cold storage (Parquet blobs in S3/MinIO referenced by hash) will be required.
2. **Worker Memory Footprint:** When scoring 25,000 stated choices, feature matrices require temporary NumPy arrays of $\approx 50$ MB. Pre-forked Celery workers must have adequate memory ceilings (recommended 2 GB RAM per worker).

---

## 13. Strict Stop Condition Enforced

**Stage 3.0 is a design-only milestone.**  
- No source code in `src/` has been modified.
- No database tables or migrations have been created.
- No REST endpoints have been implemented.
- No dependencies have been installed.
- Execution is immediately halted. Awaiting formal user review and authorization for Stage 3.1.
