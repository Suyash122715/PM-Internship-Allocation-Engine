# PMIS — Data Flow Diagram (DFD Level 0: Context Diagram)

**Project:** SIH25033 — AI-Based Smart Internship Allocation Engine (PMIS)  
**Document Type:** Academic Report Technical Verification (`docs/report/DFD_LEVEL_0.md`)  
**Verification Basis:** Direct inspection of `src/`, `frontend/src/`, and `alembic/` source files (no source code modified)

---

## 1. Context Diagram Overview

At **DFD Level 0 (Context Level)**, the central **PMIS Smart Internship Allocation System (Process 0.0)** interacts with **three active primary external entities** (`Student`, `Company / Employer`, `Administrator`) and **one implemented read-only oversight entity** (`System Auditor`) via authenticated REST APIs (`/api/v1/*`) and the React/Vite Single-Page Application (`frontend/src/App.tsx`).

### Implementation Status Summary at System Boundary

| Classification | Boundary Scope Verified in Repository |
| :--- | :--- |
| **Implemented** | Authenticated Student portal (`/api/v1/students/me/*`), org-scoped Company portal (`/api/v1/companies/me/*`), Admin allocation submission & offer/replacement endpoints (`/api/v1/allocations/*`), read-only `SYSTEM_AUDITOR` queries, HS256 JWT + constant-time `X-API-Key` RBAC, PostgreSQL/SQLite persistence + async worker pipeline. |
| **Partially Implemented** | Post-allocation offer lifecycle & Case C refill (`CONSTRAINED_QUOTA_REFILL` works behind default `DISABLED`, no automatic expiry daemon, no `OutboxRelay` transport handlers); run telemetry UI (`AuditLogsView` uses placeholder data; `ModelInfoView` shows static M5.3 figures). |
| **Deferred / Not Implemented** | Self-service signup (`StudentRegistrationView` & `CompanyRegistrationView` are UI-only previews; no `POST /api/v1/students/register` or employer signup endpoint); external SMTP/SMS dispatch; accepted-offer revocation; Option C2 (`REPLACED` / `superseded_by_offer_id`); `RULE-07` (NATS/NAPS); horizontal Women (33%) & PwD (4%) quotas. |

```mermaid
flowchart LR
    EXT_STU["External Entity: Student (APPLICANT)"]
    EXT_EMP["External Entity: Company / Employer (EMPLOYER)"]
    EXT_ADM["External Entity: Administrator (SCHEME_ADMIN)"]
    EXT_AUD["External Entity: System Auditor (SYSTEM_AUDITOR - Read Only)"]

    SYS["Process 0.0: Central PMIS Allocation Engine & Portal System (FastAPI API + Background Worker + PostgreSQL / EXP-09)"]

    EXT_STU -->|"Bearer JWT + Profile / Skills / Up to 5 Ranked Preferences + Offer Accept/Decline"| SYS
    SYS -->|"Profile & Statutory Eligibility Status + Filtered Internship Catalog + Allocation Outcome / Explanations / Offer Status"| EXT_STU

    EXT_EMP -->|"Bearer JWT + Internship Listing Spec (Title, Tier, Openings, Vertical Category Quotas, Skills, Location)"| SYS
    SYS -->|"Organization-Scoped Internship Listings + Authorized Candidate Allocation Roster & Offer Summaries"| EXT_EMP

    EXT_ADM -->|"X-API-Key / Bearer JWT + Issue Scoped JWT + Allocation Run Request + Policy Params + Case C / Expiry Triggers"| SYS
    SYS -->|"Issued Scoped JWT + Run Status / Health & Readiness + Global Results, Validation Report, Vacancies & Audit Summary"| EXT_ADM

    EXT_AUD -->|"Bearer JWT + Read Queries (Results, Validation, Explanations, Offers, Vacancies)"| SYS
    SYS -->|"Read-Only Allocation Results, Blocking-Pair / Invariant Report, Explanations & Offer Audit Trails"| EXT_AUD
```

---

## 2. External Entities & Verified Interface Boundaries

| External Entity | Code Role (`src/api/security.py`) | Authentication Mechanism | UI Workspace (`frontend/src/App.tsx`) | Verified Inbound Flows (Entity -> System) | Verified Outbound Flows (System -> Entity) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Student** | `Role.APPLICANT` | HS256 Bearer JWT (`user_id` scoped) | `StudentWorkspace` (`student-workspace`, `validation` tab restricted to own explanation) | Profile upsert (`age`, `annual_family_income_inr`, `govt_job_family_member`, `highest_education_level`, `institution_type`, `degree_name`, `social_category`, `primary_skills`, location, `experience_months`, `gpa_or_percentage`), ranked preferences (`1..5`), offer `accept` / `decline` | Statutory & pair eligibility status (`is_eligible`, `failure_reasons`), paginated active internship catalog, preference lock status (`locked_by_run_id`), allocation outcome (`narrative`, `rejection_reasons`), `AllocationOffer` status & deadline |
| **Company / Employer** | `Role.EMPLOYER` | HS256 Bearer JWT (`user_id` + mandatory `organization_id`) | `CompanyWorkspace`, `OverviewView`, `ResultsView` | Create / update internship listings (`internship_id`, `organization_name`, `title`, `min_education_tier`, `total_openings`, `social_category_quotas`, `required_skills`, stipend, location, `is_active`) | Org-owned internship listing catalog, org-scoped `AllocationResult` roster + `offer_summary` (`OFFERED`, `ACCEPTED`, `DECLINED`, `EXPIRED`, `REPLACED`), `/health` & `/ready` |
| **Administrator** | `Role.SCHEME_ADMIN` | `X-API-Key` (`secrets.compare_digest`) or HS256 Bearer JWT | `CreateRunView`, `OverviewView`, `ResultsView`, `ValidationAndExplanationsView`, `ModelInfoView` (static), `AuditLogsView` (static) | Scoped JWT token minting, allocation run submission (`scenario_id`, `data_source`, `min_compatibility_cutoff`, `replacement_mode`, `replacement_cutoff_at`, `Idempotency-Key`), overdue offer expiry sweep, manual Case C replacement processing | Signed JWT, `202 Accepted` run ID + polling status, global results, `ValidationReportRecord`, candidate explanations, `OfferVacancy` ledger, replacement summaries |
| **System Auditor** *(Implemented Read-Only Oversight)* | `Role.SYSTEM_AUDITOR` | HS256 Bearer JWT | `OverviewView`, `ResultsView`, `ValidationAndExplanationsView`, `ModelInfoView` (static), `AuditLogsView` (static) | Read queries on runs, results, validation reports, candidate explanations, offers, offer audit trails, and vacancies | Read-only system telemetry, full allocation results, invariant/blocking-pair reports, explanations, offer audit events (all write/mutation operations rejected with `403`) |

---

## 3. System Boundary Assumptions & Non-Implemented External Flows

1. **Email / SMS Notification Dispatchers (Deferred / Unwired Boundary):** `OutboxEvent` records (`ALLOCATION_REQUESTED`, `ALLOCATION_COMPLETED`, `OFFER_ISSUED`, `OFFER_ACCEPTED`, `OFFER_DECLINED`, `OFFER_EXPIRED`, `CASE_C_VACANCY_OPENED`, `REPLACEMENT_EXHAUSTED`) are written transactionally to `outbox_events`, and `OutboxRelay` (`src/workers/outbox_relay.py`) implements polling/dead-letter routing. However, **zero external SMTP/SMS/webhook transport handlers are registered** in `src/`, and neither `src/workers/main.py` nor `src/api/main.py` instantiates or runs `OutboxRelay`.
2. **Self-Service Identity Provider & Audit Log Query API (UI Preview / Placeholder Boundaries):** Public user self-registration (`StudentRegistrationView`, `CompanyRegistrationView`) is UI-only; token issuance is strictly delegated to `SCHEME_ADMIN` (`POST /api/v1/auth/token`). Similarly, `AuditLogsView` displays static demo telemetry (`DEMO-SAMPLE-T1..T4`) because no `GET /api/v1/audit/logs` endpoint exists, and `ModelInfoView` renders static M5.3 TreeSHAP figures.
3. **Read-Only `SYSTEM_AUDITOR` Enforcement & Run Status Access:** `SYSTEM_AUDITOR` holds strict read-only permissions across the system (`403 Forbidden` on `POST /auth/token`, `POST /allocations/runs`, `POST /offers/expire`, `POST /replacement/process`, and all `/students/*` and `/companies/*` routes; frontend hides `create`, `student-workspace`, and `company-workspace` tabs). Note that `GET /api/v1/allocations/runs/{run_id}` requires authentication (`authenticate_user`) and exposes high-level run status metadata (`status`, `progress_percent`, `timing_metrics`) to any authenticated role, while detailed outcome scoping applies on `/results`, `/candidates/{id}/explanation`, `/students/me/*`, and `/companies/me/*`.
