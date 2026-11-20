# System Architecture & Component Interactions
> **Document**: `ARCHITECTURE.md`  
> **Status**: Approved System Architecture  
> **Target Platform**: PMIS Explainable Smart Allocation Platform

---

## 1. High-Level Architecture Overview

The PMIS allocation platform is architected around a strict separation of concerns across three core engines and a full-stack administrative application:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            FRONTEND DASHBOARD                               │
│       React 18 + TypeScript + Tailwind CSS + Recharts + Lucide Icons       │
│  - Candidate Portal  - Internship Management  - Live Allocation Runner     │
│  - SHAP Explainability Views  - Affirmative Action & Diversity Analytics    │
└──────────────────────────────────────┬──────────────────────────────────────┘
                                       │ REST / JSON (OpenAPI)
┌──────────────────────────────────────▼──────────────────────────────────────┐
│                             BACKEND REST API                                │
│                   FastAPI + Uvicorn + Pydantic v2                           │
│  - /api/candidates       - /api/internships       - /api/preferences        │
│  - /api/scenarios        - /api/allocation/run    - /api/explainability     │
└──────────────────┬──────────────────────────────────────────┬───────────────┘
                   │                                          │
┌──────────────────▼───────────────────┐  ┌───────────────────▼───────────────┐
│          DATABASE TIER               │  │       COMPUTATION & ML ENGINES    │
│    PostgreSQL 15 + SQLAlchemy 2.0    │  │  - Tier 1: XGBoost Scorer + SHAP  │
│  - Relational Models & Constraints   │  │  - Tier 2: Preference Builder     │
│  - Allocation Snapshots & Audit Logs │  │  - Tier 3: Quota Deferred Accept. │
└──────────────────────────────────────┘  └───────────────────────────────────┘
```

---

## 2. Component Breakdown & Responsibilities

### 2.1 Preprocessing & Feature Engineering Module (`src/preprocessing/`)
- Ingests canonical Parquet tables (`candidates`, `internships`, `candidate_internship_pairs`).
- Generates interaction features: skill overlap ratios, education tier differentials, geodesic proximity proxies, and role family matching.
- **Fairness Boundary**: Ensures zero demographic attributes enter the feature matrix.
- Provides identical transformations for batch model training and live API inference.

### 2.2 Machine Learning Compatibility Module (`src/models/` & `src/explainability/`)
- Fits and validates the XGBoost compatibility model on candidate-disjoint splits.
- Computes calibrated compatibility estimates $\hat{S}_{ij} \in [0, 100]$.
- Runs TreeSHAP to produce local feature contribution attributions for every scored pair.

### 2.3 Preference Construction Module (`src/preferences/`)
- Ingests candidate top-5 choices from `allocation_preferences.parquet`.
- Evaluates hard statutory eligibility filters (age, income, premier institute exclusions, education floor).
- Inverts candidate submissions into internship preference orderings weighted by predicted compatibility, preference ranks, and aspirational district bonuses.
- Applies deterministic tie-breaking.

### 2.4 Quota-Aware Allocation Engine (`src/allocation/`)
- Executes candidate-proposing Deferred Acceptance.
- Manages multi-seat capacities ($C_j$) and category quotas ($q_{j, k}$).
- Implements **Case B** (audited vacancy de-reservation).
- Implements **Case C** (deterministic replacement and displacement).
- Computes matching stability and verifies blocking pair counts.

### 2.5 Backend API Layer (`src/api/`)
- Built using **FastAPI** with asynchronous request handlers.
- Endpoints for managing applicants, postings, scenarios, allocation execution, and SHAP explainability.
- Strict Pydantic v2 schema validation for inputs and responses.

### 2.6 Database Persistence (`src/database/`)
- **PostgreSQL 15** for structured relational storage and snapshot auditing.
- SQLAlchemy 2.0 ORM models and Alembic migrations.
- Stores historical allocation runs, candidate matches, de-reservation events, and decision logs.

### 2.7 Frontend Administrative Dashboard (`frontend/`)
- Interactive web application built with **React 18**, **TypeScript**, and **Tailwind CSS**.
- Real-time visualization of quota fulfillment, geographic distribution, and capacity utilization using **Recharts**.
- Interactive SHAP waterfall plots and candidate-specific allocation reason explanations.

---

## 3. End-to-End Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Admin as Allocation Officer
    participant UI as React Frontend
    participant API as FastAPI Backend
    participant DB as PostgreSQL
    participant ML as XGBoost + SHAP
    participant Engine as Quota Gale-Shapley

    Admin->>UI: Select Scenario & Configure Quota Policy
    UI->>API: POST /api/allocation/run (scenario_id, params)
    API->>DB: Fetch Eligible Candidates, Internships, Preferences
    API->>ML: Predict Compatibility Scores & Compute SHAP Explanations
    ML-->>API: Matrix of Scores S_ij and SHAP Values
    API->>Engine: Run Quota-Extended Deferred Acceptance
    Engine->>Engine: Process Rounds (Open Seats -> Reserved Seats -> Case B / C)
    Engine-->>API: Final Allocation Match & Decision Logs
    API->>DB: Persist Run Results, Allocation Records, Audit Events
    API-->>UI: Allocation Summary, Quota Metrics, Match Roster
    Admin->>UI: Inspect Candidate Allocation & Explainability
    UI->>API: GET /api/explainability/{cand_id}/{int_id}
    API-->>UI: SHAP Feature Attributions + Allocation Decision Narrative
```

---

## 4. Directory Structure Organization

```
pmis/
├── configs/                       # External YAML configurations
│   └── generation_config.yaml
├── data/                          # Immutable data stores
│   ├── raw/                       # Immutable source files
│   ├── interim/                   # Interim artifacts & quarantined records
│   └── processed/
│       └── canonical/             # 7 canonical Parquet tables & manifests
├── docs/                          # Architectural reports & statutory audits
├── src/                           # Core Python application source
│   ├── preprocessing/             # Feature pipelines & transformations
│   ├── models/                    # XGBoost training & inference
│   ├── explainability/            # SHAP & decision explainer
│   ├── preferences/               # Preference list generators & tie-breakers
│   ├── allocation/                # Quota Gale-Shapley engine, Case B/C, baselines
│   ├── api/                       # FastAPI routes, schemas & middleware
│   └── database/                  # SQLAlchemy models, sessions & migrations
├── frontend/                      # React + TypeScript dashboard application
├── tests/                         # Unit, integration, and property test suites
│   ├── unit/                      # Algorithmic tests for eligibility & quotas
│   ├── integration/               # API & DB pipeline tests
│   └── benchmarks/                # FCFS vs Quota-DA stability benchmarks
├── models/                        # Serialized ML checkpoints & metadata
│   └── checkpoints/
├── scripts/                       # Dataset pipelines & validation scripts
├── README.md                      # Project overview & quickstart
├── MODELS.md                      # ML problem formulation & experiments
├── ALLOCATION_ENGINE.md           # Quota Gale-Shapley mathematical spec
├── ARCHITECTURE.md                # System architecture & data flow
├── ROADMAP.md                     # Development roadmap & milestones
├── DECISIONS.md                   # Architectural Decision Records (ADRs)
└── LIMITATIONS.md                 # Research boundaries & ethical constraints
```
