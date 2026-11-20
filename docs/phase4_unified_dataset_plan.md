# Phase 4 Plan: Final Unified Dataset Architecture, Scale Targets & Validation Framework

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_unified_dataset_plan.md`  
> **Status**: Implementation-Ready Architectural Plan (Awaiting Approval)  
> **Version**: 1.0.0  
> **Author**: AI Architecture & Data Engineering Pair  

---

## 1. Executive Summary & Architectural Vision

The ultimate deliverable of the SIH25033 data engineering pipeline is **ONE final, unified hybrid dataset** that integrates three distinct data pillars:
1. **Real-world internship and job descriptions**: Sourced from audited historical scrapes ([`interim_jobs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_jobs.parquet)) and curated, permissively licensed open repository listings.
2. **Existing candidate–job matching datasets**: Sourced from the normalized, deduplicated, and referentially reconciled Role Radar dataset ([`interim_pairs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_pairs.parquet), [`interim_profiles.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_profiles.parquet)).
3. **Controlled synthetic PMIS candidates, internships, preferences, and allocation scenarios**: Sourced from the parametric generator specified in [`docs/phase4_synthetic_generation_spec.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_synthetic_generation_spec.md), embedding statutory affirmative action rules (SC/ST/OBC/EWS/PwD/Women), Top 500 CSR sectors, and realistic discrete candidate preference choices.

This document specifies the target canonical schemas, primary/foreign key hierarchies, co-existence mechanisms for real and synthetic data, provisional scale targets, measurable validation quality gates, and the step-by-step implementation roadmap for Phase 4.

```mermaid
graph TD
    subgraph Pillar1["Pillar 1: Real-World Postings"]
        R1[scraped_jobs: 2,471 unique]
        R2[Open Hub Curated: ~2,500 entries]
    end

    subgraph Pillar2["Pillar 2: Legacy Matching Store"]
        L1[synthetic_profiles: 640]
        L2[interim_pairs: 9,935 unique]
        L3[reconciliation_audit: 717]
    end

    subgraph Pillar3["Pillar 3: Controlled Synthetic PMIS"]
        S1[Synthetic Candidates: 7,500]
        S2[Synthetic Internships: 2,000]
        S3[Stratified Pairs: ~35,000]
        S4[Preferences & Scenarios]
    end

    Pillar1 --> Ingest[Canonical Entity Assembler & Validator]
    Pillar2 --> Ingest
    Pillar3 --> Ingest

    Ingest --> T1[(candidates)]
    Ingest --> T2[(internships)]
    Ingest --> T3[(candidate_internship_pairs)]
    Ingest --> T4[(compatibility_labels)]
    Ingest --> T5[(allocation_preferences)]
    Ingest --> T6[(company_exclusions_vetoes)]
    Ingest --> T7[(allocation_scenarios)]
```

---

## 2. Canonical Schema Mapping & Proposed Enhancements

In accordance with [`docs/data_dictionary.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_dictionary.md), the final unified dataset maps all entities into seven canonical tables. To preserve full auditability and adhere to [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md), we document minor proposed enhancements below. **No schema changes will be applied silently.**

### 2.1 Proposed Schema Additions & Rationale
We propose adding four non-breaking metadata fields across the canonical tables:

| Target Table | Proposed Field Name | Data Type | Role | Rationale for Addition |
|:---|:---|:---:|:---:|:---|
| `candidates` | `data_origin_category` | `VARCHAR(32)` | `METADATA` | Categorical marker: `'legacy_mined'`, `'synthetic_pmis_statutory'`, `'edge_case_fixture'`. Guarantees instantaneous separation of synthetic and real profiles. |
| `internships` | `source_url` | `VARCHAR(512)` | `METADATA` | Canonical URL or repository URI where the listing originated. Preserves external provenance. |
| `internships` | `license_declared` | `VARCHAR(64)` | `METADATA` | Formal license tag (e.g., `'Apache-2.0'`, `'GODL-India'`, `'ODC-By'`). Essential for legal compliance audits. |
| `compatibility_labels`| `legacy_score_variance`| `DECIMAL(5,2)` | `METADATA` | Numerical absolute difference between Phase 3 and Phase 2 composite scores ($|\text{Score}_{P3} - \text{Score}_{P2}|$) for cross-phase reconciled pairs. Preserves variance without losing audit lineage. |

---

### 2.2 Table-by-Table Canonical Specifications

#### Table 1: `candidates`
* **Primary Key**: `candidate_id` (`VARCHAR(64)`, pattern `pmis_cand_<hex12>`).
* **Foreign Keys**: None (root entity).
* **Source Identifiers**: `legacy_profile_id` (`INTEGER`, nullable), `source_dataset` (`VARCHAR(32)`).
* **Provenance & Origin Fields**: `data_origin_category`, `created_at`, `is_quarantined`.
* **Constraint & Demographic Fields**: `age` (21–24), `date_of_birth`, `gender`, `social_category` (`GEN`, `SC`, `ST`, `OBC_NCL`, `EWS`), `pwd_status` (boolean), `pwd_type`, `annual_family_income_inr` ($\le 8,00,000$), `govt_job_family_member` (boolean), `home_state`, `home_district`, `is_aspirational_district`, `willing_to_relocate`, `rural_background`.
* **Feature Fields**: `highest_education_level`, `degree_name`, `institution_type`, `graduation_year`, `gpa_or_percentage`, `primary_skills` (`ARRAY<VARCHAR>`), `soft_skills` (`ARRAY<VARCHAR>`), `role_family_preference`, `experience_months`, `preferred_locations`, `languages_known`.

#### Table 2: `internships`
* **Primary Key**: `internship_id` (`VARCHAR(64)`, pattern `pmis_int_<hex12>`).
* **Foreign Keys**: None (root entity).
* **Source Identifiers**: `legacy_job_id` (`VARCHAR(64)`, nullable), `source_dataset` (`VARCHAR(32)`), `source_url`, `license_declared`.
* **Administrative & Capacity Constraints**: `total_openings` ($C_j \in [1, 15]$), `social_category_quotas` (`JSON`), `women_reservation_pct` ($\ge 33\%$), `pwd_reservation_pct` ($\ge 4\%$), `monthly_stipend_inr` (₹5,000.00), `one_time_grant_inr` (₹6,000.00), `duration_months` (12), `work_location_district`, `work_location_state`, `is_remote`, `min_education_tier`, `eligible_degrees`, `required_languages`.
* **Feature Fields**: `title`, `organization_name`, `industry_sector`, `role_family`, `domain`, `description_clean`, `required_skills`, `preferred_skills`.
* **Metadata Fields**: `description_raw`, `dedup_status` (`'unique'`, `'primary_retained'`, `'duplicate_suppressed'`), `created_at`.

#### Table 3: `candidate_internship_pairs`
* **Primary Key**: `pair_id` (`VARCHAR(128)`, pattern `pmis_pair_<hex16>`).
* **Foreign Keys**:
  * `candidate_id` $\rightarrow$ `candidates.candidate_id` (ON DELETE CASCADE)
  * `internship_id` $\rightarrow$ `internships.internship_id` (ON DELETE CASCADE)
* **Source Lineage**: `legacy_pair_id` (`VARCHAR(128)`, nullable), `source_phase` (`'phase2_mined'`, `'phase3_mined'`, `'cross_phase_shared'`, `'synthetic_pmis_v1'`).
* **Stratification Marker**: `pair_type` (`'positive'`, `'hard_negative'`, `'borderline'`, `'easy_negative'`).
* **Calculated Interaction Features**: `skill_overlap_ratio` (Jaccard similarity), `education_tier_delta` ($\text{Tier}_{cand} - \text{Tier}_{req}$), `is_education_eligible` (boolean), `location_distance_km` (Haversine), `is_same_district` (boolean), `is_same_state` (boolean), `is_role_family_match` (boolean), `language_compatibility` (boolean).
* **Modeling Metadata**: `sampling_weight` (inverse propensity weight), `split_assignment` (`'train'`, `'validation'`, `'test'`).

#### Table 4: `compatibility_labels`
* **Primary Key**: `label_id` (`VARCHAR(128)`, pattern `pmis_lbl_<hex16>`).
* **Foreign Keys**:
  * `pair_id` $\rightarrow$ `candidate_internship_pairs.pair_id` (ON DELETE CASCADE, UNIQUE)
* **Provenance & Governance**:
  * `provenance_class`: Strictly one of: `'human_verified'`, `'llm_heuristic'`, `'algorithmic_heuristic'`, `'synthetic_pmis'`, `'unverified_legacy'`.
  * `is_ground_truth`: Boolean (`True` **ONLY** if `provenance_class == 'human_verified'`; `False` for all others).
  * `raw_label_source`: Verbatim tag from source (`'gemini-2.5-flash-lite+static'`, `'calibrated_pmis_rubric_v1'`).
  * `review_status`: `'approved'`, `'pending'`, `'unverified'`, `'quarantined'`.
  * `reconciliation_method`: `'single_observation'`, `'phase3_override'`, `'adjudicated_consensus'`.
  * `legacy_score_variance`: Score divergence between Phase 3 and Phase 2 runs.
* **Supervisory Targets**: `skills_score`, `seniority_score`, `domain_score`, `location_score`, `composite_score` ($S_{ij} \in [0.0, 100.0]$), `overqualified_flag` (boolean).
* **Explanatory Diagnostics**: `rationale_text`, `matches_list`, `gaps_list`.

#### Table 5: `allocation_scenarios`
* **Primary Key**: `scenario_id` (`VARCHAR(64)`, pattern `pmis_scen_<hex8>`).
* **Configuration Parameters**: `scenario_name`, `cohort_size_candidates` ($N$), `total_vacancies` ($\sum C_j$), `enforce_social_reservations` (boolean), `enforce_gender_reservations` (boolean), `enforce_district_priority` (boolean), `max_allocations_per_candidate` (strictly 1), `min_compatibility_cutoff` (e.g., 55.0).
* **Multi-Objective Optimization Weights**:
  * $\alpha$ (`objective_weight_compatibility`): Weight on total candidate-role suitability.
  * $\beta$ (`objective_weight_diversity`): Weight on affirmative action / district representation.
  * $\gamma$ (`objective_weight_preference`): Weight on candidate choice satisfaction rank ($1 \dots 5$).

#### Table 6: `allocation_preferences`
* **Primary Key**: `preference_id` (`VARCHAR(64)`, pattern `pmis_pref_<hex12>`).
* **Foreign Keys**:
  * `scenario_id` $\rightarrow$ `allocation_scenarios.scenario_id`
  * `candidate_id` $\rightarrow$ `candidates.candidate_id`
  * `internship_id` $\rightarrow$ `internships.internship_id`
* **Ranking**: `preference_rank` ($\in \{1, 2, 3, 4, 5\}$).
* **Audit Metadata**: `submitted_at`, `expressed_interest_statement`.

#### Table 7: `company_exclusions_vetoes`
* **Primary Key**: `veto_id` (`VARCHAR(64)`, pattern `pmis_veto_<hex12>`).
* **Foreign Keys**:
  * `internship_id` $\rightarrow$ `internships.internship_id` (nullable if company-wide policy)
* **Rule Definitions**: `organization_name`, `rule_type` (`'education_tier_hard_floor'`, `'premier_institute_statutory_exclusion'`, `'govt_employee_family_exclusion'`, `'mandatory_local_language'`, `'annual_income_ceiling'`), `rule_parameters` (`JSON`), `is_hard_veto` (boolean), `legal_justification`.

---

## 3. Coexistence of Real and Synthetic Data Without Misrepresentation

A critical vulnerability in hybrid datasets is the risk that synthetic profiles, simulated preferences, or heuristic labels are conflated with real-world outcomes.

```mermaid
graph TD
    UnifiedDB[(Final Unified Hybrid Dataset)] --> RealCohort[Real-World Listings Cohort]
    UnifiedDB --> LegacyCohort[Legacy Role Radar Cohort]
    UnifiedDB --> SyntheticCohort[Controlled Synthetic PMIS Cohort]

    RealCohort --> Tag1["source_dataset = 'role_radar_scraped' / 'open_hub'<br/>data_origin_category = 'real_world'<br/>is_ground_truth = False"]
    LegacyCohort --> Tag2["source_dataset = 'role_radar_legacy'<br/>provenance_class = 'llm_heuristic'<br/>is_ground_truth = False"]
    SyntheticCohort --> Tag3["source_dataset = 'pmis_synthetic_v1'<br/>provenance_class = 'synthetic_pmis'<br/>is_ground_truth = False"]

    Tag1 --> Guard[Immutable Data Governance Firewall]
    Tag2 --> Guard
    Tag3 --> Guard
    Guard --> CleanEval[Leakage-Free & Misrepresentation-Proof Pipeline]
```

### 3.1 Strict Separation Safeguards
To guarantee complete transparency and prevent false claims:
1. **Explicit Origin Tagging**: Every record in every table possesses `source_dataset` and `provenance_class`. Filter queries can isolate real from synthetic records with 100% precision:
   ```sql
   SELECT * FROM internships WHERE source_dataset = 'role_radar_scraped';
   SELECT * FROM candidates WHERE data_origin_category = 'synthetic_pmis_statutory';
   ```
2. **Ground Truth Firewall**: The boolean flag `is_ground_truth` is strictly **`False`** for all synthetic, algorithmic, and LLM-derived rows. It is `True` exclusively for human-adjudicated pairs.
3. **Partition Segregation**:
   * Machine learning models for **text compatibility** are trained on real listings and audited legacy pairs, and evaluated against **human-verified gold pairs**.
   * Constrained optimization models for **allocation and quota enforcement** are tested on **synthetic PMIS scenarios** to evaluate combinatorial feasibility under known constraint ceilings.
4. **No Hallucinated Outomes**: No synthetic record will ever simulate real individual identities, real Aadhaar numbers, or real candidate hiring decisions.

---

## 4. Provisional Scale Targets & Sampling Trade-Offs

The target scale parameters are engineering targets designed to provide sufficient statistical power for GBDT training and optimization benchmarking, while avoiding combinatorial explosion.

| Entity / Target Area | Baseline Observed (Phase 3) | Phase 4 Target Volume | Rationale & Trade-Off Analysis |
|:---|:---:|:---:|:---|
| **Real-World Listings** | 2,471 unique postings | **4,500 – 5,000** unique listings | 2,471 existing LinkedIn postings + ~2,000–2,500 multi-sector postings from open hubs (Hugging Face / OGD). Balances tech skew across core PMIS sectors. |
| **Synthetic PMIS Candidates** | 640 legacy profiles | **7,500 – 10,000** synthetic candidates | Sufficient cohort size to stress-test 28 states, 112 Aspirational Districts, and multi-tier educational qualifications without excessive memory footprint. |
| **Synthetic PMIS Internships** | 0 PMIS listings | **2,000 – 2,500** synthetic listings | Represents ~500 participating CSR corporate entities averaging 4–5 role offerings each, yielding ~6,000–8,000 total internship vacancies ($\sum C_j$). |
| **Candidate–Internship Pairs** | 9,935 legacy pairs | **35,000 – 45,000** total active pairs | 9,935 reconciled legacy pairs + ~25,000–35,000 stratified synthetic pairs. Avoids full Cartesian explosion ($10^4 \times 2.5 \cdot 10^3 = 2.5 \cdot 10^7$) while sampling all critical boundary strata. |
| **Human-Reviewed Gold Pairs** | 0 verified (108 unverified/pending) | **200 – 300** adjudicated pairs | Minimum viable sample size for statistically robust benchmark evaluation (Cohen's $\kappa \ge 0.75$, confidence intervals $\pm 5\%$). |
| **Optimization Scenarios** | 0 scenarios | **6 – 8** standardized scenario fixtures | Covers balanced pilot matching, quota stress tests, regional migration restrictions, and edge-case failure modes. |

---

## 5. Comprehensive Measurable Validation Checks (Quality Gates)

Before the Phase 4 pipeline can promote interim data to final canonical tables, it must satisfy **eight mandatory Quality Gates**. Any failure immediately halts the pipeline.

```mermaid
flowchart TD
    Build[Phase 4 Execution] --> QG1{QG-1: PK & UUID Uniqueness}
    QG1 -->|Pass| QG2{QG-2: 100% Referential Integrity}
    QG2 -->|Pass| QG3{QG-3: Exact Dedup Invariant}
    QG3 -->|Pass| QG4{QG-4: Statutory Constraint Bounds}
    QG4 -->|Pass| QG5{QG-5: Quota & Capacity Feasibility}
    QG5 -->|Pass| QG6{QG-6: Provenance & Ground Truth Firewall}
    QG6 -->|Pass| QG7{QG-7: Zero Split Leakage}
    QG7 -->|Pass| QG8{QG-8: Deterministic Reproducibility}
    QG8 -->|All Pass| CanonicalStore[(data/processed/canonical/)]
```

### Detailed Quality Gate Specifications:

1. **QG-1: Primary Key Uniqueness & ID Formatting**:
   * Assertion: Number of distinct primary keys equals row count for all 7 tables.
   * RegEx Checks: `candidate_id` matches `^pmis_cand_[a-f0-9]{12}$`, `internship_id` matches `^pmis_int_[a-f0-9]{12}$`, `pair_id` matches `^pmis_pair_[a-f0-9]{16}$`.
   * Permissible Duplicate Tolerance: **0.0%**.

2. **QG-2: Referential Integrity (Foreign Key Closure)**:
   * Assertion: Every `candidate_id` in `candidate_internship_pairs` and `allocation_preferences` exists in `candidates`.
   * Assertion: Every `internship_id` in `candidate_internship_pairs`, `allocation_preferences`, and `company_exclusions_vetoes` exists in `internships`.
   * Assertion: Every `pair_id` in `compatibility_labels` exists in `candidate_internship_pairs`.
   * Permissible Orphan Tolerance: **0 rows**.

3. **QG-3: Duplicate Suppression & Deduplication Invariants**:
   * Assertion: Zero exact duplicate rows in `internships` or `candidates`.
   * Assertion: The 29 raw duplicate LinkedIn postings remain suppressed (`dedup_status = 'duplicate_suppressed'`), yielding exactly 2,471 active legacy listings.

4. **QG-4: Statutory Eligibility Bounds**:
   * Assertion: In the active synthetic PMIS candidate cohort:
     * $21 \le \text{age} \le 24$ for 100% of candidates.
     * $\text{annual\_family\_income\_inr} \le 8,00,000$ for 100% of candidates.
     * $\text{govt\_job\_family\_member} == \text{False}$ for 100% of candidates.
   * Assertion: In the `internships` table:
     * $\text{monthly\_stipend\_inr} == 5000.00$ for all statutory PMIS listings.
     * $\text{duration\_months} == 12$ for all statutory PMIS listings.

5. **QG-5: Quota Accounting & Capacity Sanity**:
   * Assertion: For every internship $j$, $\sum (\text{social\_category\_quotas}) \le C_j$.
   * Assertion: Total capacity $C_j \ge 1$ for all active internships.
   * Assertion: Preference ranks per candidate in `allocation_preferences` are distinct integers strictly in $\{1, 2, 3, 4, 5\}$.

6. **QG-6: Provenance Governance & Ground Truth Firewall**:
   * Assertion: 100% of rows in `compatibility_labels` have a valid `provenance_class`.
   * Assertion: Rows where `provenance_class != 'human_verified'` must have `is_ground_truth == False`.
   * Assertion: Population B gold labels (60 records) must have `review_status == 'pending'` and `is_ground_truth == False`.

7. **QG-7: Zero Train / Validation / Test Leakage**:
   * Partitioning rule: Candidate-level disjoint grouping:
     $$\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Val}) = \emptyset$$
     $$\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Test}) = \emptyset$$
     $$\text{Candidates}(\text{Val}) \cap \text{Candidates}(\text{Test}) = \emptyset$$
   * Assertion: Zero pair overlap across splits.

8. **QG-8: Deterministic PRNG Reproducibility**:
   * Assertion: Running the generator with `seed = 20261013` on two separate runs produces bitwise-identical SHA-256 hashes for all generated parquet tables.

---

## 6. Target Storage Layout & Partitioning Architecture

The finalized dataset will be stored in Apache Parquet format (using `snappy` compression) with accompanying JSON-LD schema headers.

```
data/
├── interim/                                    # Audited Intermediate Artifacts
│   ├── interim_jobs.parquet                    # 2,471 unique real listings (deduped)
│   ├── interim_profiles.parquet                # 640 legacy profiles
│   ├── interim_pairs.parquet                   # 9,935 reconciled legacy pairs
│   ├── interim_labels_phase2.parquet           # 4,945 Phase 2 labels
│   ├── interim_labels_phase3.parquet           # 22,465 Phase 3 labels
│   ├── reconciliation_audit.parquet            # 717 cross-phase diff records
│   ├── quarantine_phase3_orphans.parquet       # 16,828 quarantined orphan labels
│   ├── interim_gold_labels.parquet             # 108 triaged gold records
│   ├── source_manifest.json                    # Cryptographic SHA-256 manifest
│   └── pipeline_metrics.json                   # Machine-readable validation logs
│
└── processed/                                  # Canonical Production Tier (Phase 4)
    └── canonical/
        ├── candidates.parquet                  # Unified Candidate Store
        ├── internships.parquet                 # Unified Internship Store
        ├── candidate_internship_pairs.parquet  # Unified Pair Interaction Store
        ├── compatibility_labels.parquet        # Unified Reconciled Label Store
        ├── allocation_preferences.parquet      # Ranked Applicant Choices
        ├── company_exclusions_vetoes.parquet   # Enterprise Hard/Soft Vetoes
        ├── allocation_scenarios.parquet        # Standardized Problem Instances
        │
        ├── splits/                             # Leakage-Free ML Partitions
        │   ├── train_pairs.parquet             # 70% Disjoint Candidates
        │   ├── val_pairs.parquet               # 15% Disjoint Candidates
        │   └── test_pairs.parquet              # 15% Disjoint Candidates (Gold Bench)
        │
        └── manifests/
            ├── canonical_manifest.json         # SHA-256 Hashes of Production Tables
            └── quality_gates_report.json       # Formal Sign-Off Audit
```

---

## 7. Step-by-Step Phase 4 Implementation Roadmap

Phase 4 implementation will proceed in four sequential, test-driven stages upon approval:

```mermaid
gantt
    title Phase 4 Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Stage 1: Pipeline Scripts
    Script Architecture & Engine Design        :done, s1, 2026-10-14, 1d
    Declarative Config & Parameter Setup       :done, s2, 2026-10-14, 1d
    section Stage 2: Acquisition & Synthesis
    Open Listings Download & Ingestion         :active, s3, 2026-10-15, 2d
    Controlled Synthetic PMIS Data Engine      :active, s4, 2026-10-15, 2d
    section Stage 3: Reconciliation & Assembly
    Cross-Phase Reconciled Pair Assembler      :s5, 2026-10-17, 2d
    Quality Gates Automation Suite             :s6, 2026-10-18, 1d
    section Stage 4: Publication & Audit
    Partitioning & Manifest Generation         :s7, 2026-10-19, 1d
    Phase 4 Completion Report Publication      :s8, 2026-10-20, 1d
```

### Detailed Stages:
1. **Stage 4.1: Script Architecture & Declarative Config Setup**:
   * Create `scripts/generate_synthetic_pmis.py`, `scripts/acquire_external_listings.py`, and `scripts/build_canonical_dataset.py`.
   * Create `configs/generation_config.yaml` specifying all parameters, seeds, and quota allocations.
2. **Stage 4.2: Data Acquisition & Parametric Synthesis Execution**:
   * Download and sanitize 2,500 open multi-sector listings from Hugging Face / OGD Hub into `data/interim/interim_acquired_listings.parquet`.
   * Execute synthetic generator with seed `20261013` to create 7,500 synthetic candidates, 2,000 synthetic internships, and 35,000 stratified pairs.
3. **Stage 4.3: Canonical Assembly & Label Reconciliation**:
   * Merge real and synthetic records into canonical schemas with immutable origin tags.
   * Apply Phase 3 override reconciliation for cross-phase pairs with complete variance tracking.
   * Integrate 6 standardized allocation scenarios and preference rankings.
4. **Stage 4.4: Quality Gates Verification & Splitting**:
   * Run automated validation suite asserting QG-1 through QG-8.
   * Generate disjoint-candidate Train (70%), Validation (15%), and Test (15%) partitions.
   * Publish `docs/phase4_completion_report.md` and updated cryptographic manifest.

---

## 8. Summary of Verified Facts, Proposed Designs, and Unresolved Decisions

### 8.1 Verified Facts
* Workspace contains 2,471 unique real-world job postings, 640 candidate profiles, and 9,935 distinct pairs.
* Phase 2 and Phase 3 label sets have 717 dual-labeled pairs with skill score variance up to 37 points.
* Gold labels (108 records) have zero confirmed human ground-truth records (48 unverified, 60 pending).
* 16,828 Phase 3 orphan labels are quarantined in `data/interim/quarantine_phase3_orphans.parquet`.
* The official PMIS portal (`pminternship.mca.gov.in`) has no public open API and prohibits automated web scraping.

### 8.2 Proposed Designs
* Build a unified 7-table canonical dataset with full backward compatibility to `docs/data_dictionary.md`.
* Add 4 non-breaking metadata fields (`data_origin_category`, `source_url`, `license_declared`, `legacy_score_variance`).
* Acquire ~2,500 open multi-sector listings to balance the IT domain skew.
* Generate ~7,500 synthetic candidates and ~2,000 synthetic internships matching PMIS statutory rules and Census 2011 demographics.
* Enforce 8 strict, automated Quality Gates before production release.

### 8.3 Explicit Assumptions
* Multi-sector job descriptions from verified open repositories (Hugging Face / OGD) serve as valid proxies for corporate CSR internship roles.
* Relocation willingness rate for the entry-level target demographic is modeled at 35%.
* Vacancy capacities per posting follow a discrete Poisson distribution ($1 + \text{Poisson}(\lambda=2.2)$).

### 8.4 Unresolved Decisions Requiring Confirmation
1. *Gold Label Adjudication Session*: When will human subject-matter experts review a 200-pair sample to produce the first certified ground-truth evaluation benchmark?
2. *Missing Upstream Profile Batch*: Will the dataset creator provide profiles 311–510 to unlock the 798 quarantined Phase 3 orphan labels that reference them?
3. *Quota Enforcement Level*: Should corporate affirmative action quotas be evaluated nationally per enterprise or locally per physical plant location?
