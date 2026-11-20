# Canonical Data Dictionary — PMIS Smart Allocation Engine

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Status**: Proposed Canonical Schema Design (Phase 2)  
> **Document Version**: 1.0.0  
> **Audience**: Data Engineers, ML Engineers, Optimization Researchers, Domain Specialists  

---

## 1. Architectural Overview & Entity-Relationship Model

The PMIS allocation system operates as a **two-tier architecture**:
1. **Tier 1 — Pairwise Compatibility Engine (ML Matching)**: Computes candidate–internship suitability scores based on skill match, educational qualification, domain alignment, experience level, and geographic proximity.
2. **Tier 2 — Constrained Allocation Engine (OR / Combinatorial Optimization)**: Solves a multi-objective, constrained assignment problem (e.g., Integer Linear Programming / Maximum Weight Bipartite Matching) to allocate candidates to available internship vacancies subject to capacity caps, reservation/affirmative action quotas, affirmative district representation, and candidate/employer preference vetoes.

To support both tiers, the canonical dataset consists of six interconnected entities:

```mermaid
erDiagram
    CANDIDATES ||--o{ CANDIDATE_INTERNSHIP_PAIRS : "evaluated in"
    INTERNSHIPS ||--o{ CANDIDATE_INTERNSHIP_PAIRS : "evaluated in"
    CANDIDATE_INTERNSHIP_PAIRS ||--o| COMPATIBILITY_LABELS : "labeled by"
    CANDIDATES ||--o{ ALLOCATION_PREFERENCES : "submits"
    INTERNSHIPS ||--o{ ALLOCATION_PREFERENCES : "ranked in"
    INTERNSHIPS ||--o{ COMPANY_EXCLUSIONS_VETOES : "enforces"
    ALLOCATION_SCENARIOS ||--o{ ALLOCATION_PREFERENCES : "evaluated under"
    ALLOCATION_SCENARIOS ||--o{ CANDIDATES : "cohort subset"
    ALLOCATION_SCENARIOS ||--o{ INTERNSHIPS : "quota subset"
```

### Entity Classification Schema
Every field in this dictionary is rigorously typed and classified into one of five roles:
* **Identifier (`ID`)**: Unique primary key, foreign key, or legacy tracing token.
* **Input Feature (`FEATURE`)**: Consumed directly by scoring models (GBDT, XGBoost, embedding towers).
* **Constraint (`CONSTRAINT`)**: Hard or soft boundary consumed by the Tier-2 allocation optimizer (capacities, quotas, eligibility rules).
* **Label (`LABEL`)**: Supervised target variable (continuous score or categorical classification).
* **Metadata (`METADATA`)**: Audit trail, lineage, timestamps, administrative markers, and quarantine flags.

---

## 2. Table: `candidates`

Represents an applicant registered on the PM Internship Scheme portal. Merges real-world candidate characteristics from legacy benchmarks/profiles with PMIS statutory eligibility fields.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `candidate_id` | `VARCHAR(64)` | Yes | Proposed Canonical | `ID` | Canonical UUID (`pmis_cand_<hex12>`). Stable primary key. |
| `legacy_profile_id` | `INTEGER` | No | Observed (`synthetic_profiles.json: id`) | `ID` | Original profile ID (1–200) from legacy Role Radar dataset if mapped; `NULL` for newly generated PMIS candidates. |
| `source_dataset` | `VARCHAR(32)` | Yes | Proposed Provenance | `METADATA` | Origin marker: `'role_radar_legacy'`, `'pmis_synthetic_v1'`, `'seed_benchmarks'`. |
| `full_name` | `VARCHAR(128)` | Yes | Synthesized / Anonymized | `METADATA` | Anonymized applicant name for display/reporting. |
| `age` | `INTEGER` | Yes | Proposed PMIS | `CONSTRAINT` | Applicant age in years. Statutory PMIS eligibility window: **21 to 24 years**. |
| `date_of_birth` | `DATE` | Yes | Proposed PMIS | `METADATA` | Date of birth for verification and seniority resolution. |
| `gender` | `VARCHAR(16)` | Yes | Proposed PMIS | `CONSTRAINT` | Gender identity: `'Male'`, `'Female'`, `'Transgender'`, `'Non-binary'`. Used for diversity constraints. |
| `social_category` | `VARCHAR(16)` | Yes | Proposed PMIS | `CONSTRAINT` | Statutory quota category: `'GEN'`, `'SC'`, `'ST'`, `'OBC_NCL'`, `'EWS'`. Primary reservation constraint. |
| `pwd_status` | `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | Persons with Benchmark Disabilities flag. True indicates reservation quota eligibility under PwD. |
| `pwd_type` | `VARCHAR(32)` | No | Proposed PMIS | `CONSTRAINT` | Specific category of disability (e.g., `'Locomotor'`, `'Visual'`, `'Hearing'`) if `pwd_status` is true. |
| `annual_family_income_inr`| `DECIMAL(10,2)`| Yes | Proposed PMIS | `CONSTRAINT` | Total family income. PMIS statutory exclusion ceiling: family income must be ≤ ₹8,00,000/year (EWS ceiling). |
| `govt_job_family_member` | `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | PMIS exclusion criterion: True if any immediate family member is a permanent government employee. |
| `highest_education_level` | `VARCHAR(32)` | Yes | Observed/Proposed | `FEATURE` | Standardized tier: `'10th_Pass'`, `'12th_Pass'`, `'ITI'`, `'Polytechnic_Diploma'`, `'Graduate_General'`, `'Graduate_Technical'`. |
| `degree_name` | `VARCHAR(128)` | No | Observed (`synthetic_profiles.json: education[].degree`) | `FEATURE` | Degree title (e.g., `'B.Tech Computer Science'`, `'B.Com Accounting'`, `'Diploma in Mechanical Engineering'`). |
| `institution_type` | `VARCHAR(32)` | No | Proposed PMIS | `FEATURE` | `'Government'`, `'Aided'`, `'Private_Tier1'`, `'Private_Tier2'`, `'Rural_College'`. |
| `graduation_year` | `INTEGER` | Yes | Proposed PMIS | `FEATURE` | Year of passing. High relevance for freshers/recent graduates. |
| `gpa_or_percentage` | `DECIMAL(4,2)` | No | Observed/Proposed | `FEATURE` | Academic percentage (0.0–100.0) or CGPA scaled to 10.0. |
| `primary_skills` | `ARRAY<VARCHAR>`| Yes | Observed (`synthetic_profiles.json: skills`) | `FEATURE` | Array of verified or declared technical and operational skills (e.g., `["Python", "SQL", "Excel"]`). |
| `soft_skills` | `ARRAY<VARCHAR>`| No | Proposed PMIS | `FEATURE` | Communication, teamwork, problem solving, customer handling. |
| `role_family_preference` | `VARCHAR(32)` | Yes | Observed (`synthetic_profiles.json: role_family`) | `FEATURE` | Preferred operational cluster: `'backend'`, `'frontend'`, `'data'`, `'sales'`, `'operations'`, `'hr'`, `'finance'`. |
| `experience_months` | `INTEGER` | Yes | Derived (`synthetic_profiles.json: experience_years * 12`) | `FEATURE` | Total prior formal work/internship duration in months (PMIS prioritizes candidates without formal full-time employment). |
| `home_state` | `VARCHAR(64)` | Yes | Proposed PMIS | `CONSTRAINT` | State / Union Territory of domicile. |
| `home_district` | `VARCHAR(64)` | Yes | Proposed PMIS | `CONSTRAINT` | District of domicile. Used to match local opportunities. |
| `is_aspirational_district`| `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | Flag indicating whether applicant belongs to a NITI Aayog Aspirational District (priority affirmative action). |
| `willing_to_relocate` | `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | Whether applicant will accept allocations outside their home district/state. |
| `preferred_locations` | `ARRAY<VARCHAR>`| Yes | Observed/Proposed | `CONSTRAINT` | List of target districts/cities or `'PAN_INDIA'` if flexible. |
| `languages_known` | `ARRAY<VARCHAR>`| Yes | Proposed PMIS | `FEATURE` | Spoken and written languages (e.g., `["Hindi", "English", "Marathi"]`). |
| `rural_background` | `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | Flag indicating rural domicile for inclusive allocation indexing. |
| `created_at` | `TIMESTAMP` | Yes | System | `METADATA` | Record creation timestamp. |
| `is_quarantined` | `BOOLEAN` | Yes | System | `METADATA` | Flag indicating record is held in quarantine due to validation errors. |

---

## 3. Table: `internships`

Represents an approved internship opening hosted by a partner corporate/organization under the PM Internship Scheme. Built from real-world scraped jobs (`scraped_jobs.json`) merged with PMIS structural attributes.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `internship_id` | `VARCHAR(64)` | Yes | Proposed Canonical | `ID` | Canonical UUID (`pmis_int_<hex12>`). Stable primary key. |
| `legacy_job_id` | `VARCHAR(64)` | No | Observed (`scraped_jobs.json: id`) | `ID` | Original scraping ID (e.g., `'linkedin_4398366094'`); `NULL` for newly generated PMIS listings. |
| `source_dataset` | `VARCHAR(32)` | Yes | Proposed Provenance | `METADATA` | Origin: `'role_radar_scraped'`, `'pmis_partner_corporate'`, `'synthetic_pmis_v1'`. |
| `title` | `VARCHAR(128)` | Yes | Observed (`scraped_jobs.json: title`) | `FEATURE` | Position title (e.g., `'Operations Trainee'`, `'Data Intern'`, `'Store Associate'`). |
| `organization_name`| `VARCHAR(128)` | Yes | Observed (`scraped_jobs.json: company`) | `FEATURE` | Employer / Corporate partner name (e.g., `'Godrej'`, `'TCS'`, `'Tata Motors'`). |
| `industry_sector` | `VARCHAR(64)` | Yes | Observed (`scraped_jobs.json: industry`) | `FEATURE` | Ministry/Industry classification: `'BFSI'`, `'Manufacturing'`, `'IT_ITeS'`, `'Retail'`, `'Automotive'`, `'Healthcare'`. |
| `role_family` | `VARCHAR(32)` | Yes | Observed/Derived (`role_family_hint`) | `FEATURE` | Standardized job family: `'data'`, `'backend'`, `'frontend'`, `'sales'`, `'operations'`, `'finance'`, `'hr'`, `'customer_success'`. |
| `domain` | `VARCHAR(64)` | No | Observed (`domain_hint`) / Extracted | `FEATURE` | Sub-domain focus (e.g., `'supply_chain'`, `'web_development'`, `'credit_appraisal'`). |
| `description_clean`| `TEXT` | Yes | Derived from raw `description` | `FEATURE` | Standardized, sanitized, markdown/HTML-stripped text of duties and prerequisites. |
| `description_raw` | `TEXT` | Yes | Observed (`scraped_jobs.json: description`) | `METADATA` | Verbatim text as scraped/submitted. |
| `min_education_tier` | `VARCHAR(32)`| Yes | Extracted / Proposed PMIS | `CONSTRAINT` | Minimum qualification floor: `'10th_Pass'`, `'12th_Pass'`, `'ITI'`, `'Polytechnic_Diploma'`, `'Graduate_General'`, `'Graduate_Technical'`. |
| `eligible_degrees` | `ARRAY<VARCHAR>`| No | Extracted / Proposed PMIS | `CONSTRAINT` | Whitelist of acceptable degrees (e.g., `["B.Com", "BBA"]`); empty indicates any degree meeting tier floor. |
| `required_skills` | `ARRAY<VARCHAR>`| Yes | Extracted / Curated | `FEATURE` | Non-negotiable prerequisite skills extracted from description. |
| `preferred_skills` | `ARRAY<VARCHAR>`| No | Extracted / Curated | `FEATURE` | Good-to-have secondary skills. |
| `work_location_district`| `VARCHAR(64)`| Yes | Standardized from `location` | `CONSTRAINT` | District where physical work occurs. |
| `work_location_state` | `VARCHAR(64)` | Yes | Standardized from `location` | `CONSTRAINT` | State / UT where work occurs. |
| `is_remote` | `BOOLEAN` | Yes | Observed (`remote_hint`) | `CONSTRAINT` | Whether internship permits remote execution. |
| `monthly_stipend_inr` | `DECIMAL(8,2)`| Yes | Standardized / Statutory | `METADATA` | Monthly allowance. Statutory PMIS standard: **₹5,000** (₹4,500 Govt DBT + ₹500 Company CSR). |
| `one_time_grant_inr` | `DECIMAL(8,2)`| Yes | Statutory PMIS | `METADATA` | Incidentals grant: **₹6,000** provided by Central Government. |
| `duration_months` | `INTEGER` | Yes | Statutory PMIS | `CONSTRAINT` | Fixed standard duration: **12 months**. |
| `total_openings` | `INTEGER` | Yes | Proposed PMIS | `CONSTRAINT` | Vacancy capacity limit ($C_j$). Strict upper bound for allocation. |
| `social_category_quotas`| `JSON` | No | Proposed PMIS | `CONSTRAINT` | Quota mapping `{ "SC": N, "ST": N, "OBC_NCL": N, "EWS": N, "GEN": N }` based on statutory affirmative action targets. |
| `women_reservation_pct`| `DECIMAL(4,2)`| No | Proposed PMIS | `CONSTRAINT` | Minimum percentage reserved for female candidates (e.g., 33.0%). |
| `pwd_reservation_pct` | `DECIMAL(4,2)`| No | Proposed PMIS | `CONSTRAINT` | Minimum percentage reserved for PwD candidates (e.g., 4.0%). |
| `required_languages` | `ARRAY<VARCHAR>`| No | Extracted / Proposed PMIS | `CONSTRAINT` | Local language requirement (e.g., `["Telugu"]` for field sales in Hyderabad). |
| `dedup_status` | `VARCHAR(16)` | Yes | Proposed Data Source Policy | `METADATA` | Deduplication flag: `'unique'`, `'primary_retained'`, `'duplicate_suppressed'`. |
| `created_at` | `TIMESTAMP` | Yes | System | `METADATA` | Ingestion timestamp. |

---

## 4. Table: `candidate_internship_pairs`

Represents an edge between a candidate and an internship. Serves as the inference and evaluation unit for the Tier-1 Pairwise Compatibility ML model.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `pair_id` | `VARCHAR(128)` | Yes | Proposed Canonical | `ID` | Canonical UUID (`pmis_pair_<hex16>`) or deterministic hash of `(candidate_id, internship_id)`. |
| `legacy_pair_id` | `VARCHAR(128)` | No | Observed (`phase2/3_pairs: pair_id`) | `ID` | Original legacy pair ID (e.g., `'101_linkedin_4258060723'`). Preserved for referential audit. |
| `candidate_id` | `VARCHAR(64)` | Yes | Foreign Key (`candidates.candidate_id`) | `ID` | Candidate identifier. |
| `internship_id` | `VARCHAR(64)` | Yes | Foreign Key (`internships.internship_id`) | `ID` | Internship identifier. |
| `source_phase` | `VARCHAR(32)` | Yes | Observed / Proposed | `METADATA` | Origin phase: `'phase2_mined'`, `'phase3_mined'`, `'cross_phase_shared'`, `'synthetic_pmis_v1'`. |
| `pair_type` | `VARCHAR(32)` | Yes | Observed (`pair_type`) | `METADATA` | Sampling stratagem: `'positive'`, `'hard_negative'`, `'negative'`, `'cross_family'`. |
| `skill_overlap_ratio`| `DECIMAL(4,3)`| Yes | Observed (`phase3: skill_overlap`) / Computed | `FEATURE` | Jaccard similarity or embedding cosine distance between candidate skills and required internship skills. |
| `education_tier_delta`| `INTEGER` | Yes | Derived | `FEATURE` | Difference in ordinal education tiers ($Tier_{cand} - Tier_{req}$). Negative values indicate deficit. |
| `is_education_eligible`| `BOOLEAN` | Yes | Derived | `CONSTRAINT` | Boolean flag indicating whether candidate strictly meets the internship minimum educational floor. |
| `location_distance_km`| `DECIMAL(8,2)`| No | Derived | `FEATURE` | Geographic Haversine distance between candidate home and work location (0.0 if same district or remote). |
| `is_same_district` | `BOOLEAN` | Yes | Derived | `FEATURE` | True if candidate district equals internship district. |
| `is_same_state` | `BOOLEAN` | Yes | Derived | `FEATURE` | True if candidate state equals internship state. |
| `is_role_family_match`| `BOOLEAN` | Yes | Derived | `FEATURE` | True if `candidates.role_family_preference` equals `internships.role_family`. |
| `language_compatibility`| `BOOLEAN` | Yes | Derived | `CONSTRAINT` | True if candidate knows all mandatory required languages of the internship. |
| `sampling_weight` | `DECIMAL(6,4)` | Yes | Proposed ML Design | `METADATA` | Inverse sampling probability weight to correct for negative mining and selection bias in loss functions. |
| `split_assignment` | `VARCHAR(16)` | Yes | Proposed ML Design | `METADATA` | Leakage-free dataset split: `'train'`, `'validation'`, `'test'`. Group-partitioned by candidate/internship. |

---

## 5. Table: `compatibility_labels`

Stores continuous and discrete suitability ratings assigned to a pair. Separates raw legacy labels from reconciled canonical supervision targets, documenting the complete provenance trail.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `label_id` | `VARCHAR(128)` | Yes | Proposed Canonical | `ID` | Canonical UUID (`pmis_lbl_<hex16>`). Primary key. |
| `pair_id` | `VARCHAR(128)` | Yes | Foreign Key (`candidate_internship_pairs.pair_id`) | `ID` | Foreign key referencing the evaluated pair. |
| `provenance_class` | `VARCHAR(32)` | Yes | Proposed Data Source Policy | `METADATA` | Rigorous provenance classification: `'human_verified'`, `'llm_heuristic'`, `'rule_heuristic'`, `'synthetic_pmis'`, `'unverified_legacy'`. |
| `raw_label_source` | `VARCHAR(64)` | No | Observed (`label_source`) | `METADATA` | Verbatim generator tag from raw files (e.g., `'gemini-2.5-flash-lite+static'`, `'unspecified_pop_a'`). |
| `review_status` | `VARCHAR(32)` | Yes | Observed (`review_status`) / Proposed | `METADATA` | Audit status: `'approved'`, `'pending'`, `'quarantined'`, `'unreviewed'`. |
| `skills_score` | `DECIMAL(5,2)` | Yes | Observed (`skills`) | `LABEL` | Granular skill match dimension (0.0 to 100.0). |
| `seniority_score` | `DECIMAL(5,2)` | Yes | Observed (`seniority`) | `LABEL` | Experience level alignment (0.0 to 100.0). |
| `domain_score` | `DECIMAL(5,2)` | Yes | Observed (`domain`) | `LABEL` | Sector and functional domain alignment (0.0 to 100.0). |
| `location_score` | `DECIMAL(5,2)` | Yes | Observed (`location`) | `LABEL` | Geographic fit score (0.0 to 100.0). |
| `composite_score` | `DECIMAL(5,2)` | Yes | Observed (`composite`) | `LABEL` | Overall suitability score (0.0 to 100.0). Main regression target $S_{ij}$. |
| `overqualified_flag`| `BOOLEAN` | Yes | Observed (`overqualified`) | `LABEL` | Binary flag indicating candidate significantly exceeds role level. |
| `rationale_text` | `TEXT` | No | Observed (`reasoning`) | `METADATA` | Explanatory text (observed in gold_labels Population A). |
| `matches_list` | `ARRAY<VARCHAR>`| No | Observed (`matches`) | `METADATA` | List of explicit skill/attribute intersections identified by labeler. |
| `gaps_list` | `ARRAY<VARCHAR>`| No | Observed (`gaps`) | `METADATA` | List of missing prerequisites identified by labeler. |
| `is_ground_truth` | `BOOLEAN` | Yes | Proposed Governance | `METADATA` | Strict governance flag: `True` ONLY if verified by human adjudication. `False` for all raw LLM/pending labels. |
| `reconciliation_method`| `VARCHAR(32)`| No | Proposed Pipeline | `METADATA` | How duplicate/divergent scores were merged: `'phase3_override'`, `'average'`, `'single_observation'`. |

---

## 6. Table: `allocation_scenarios`

Defines isolated allocation problem instances (cohorts and matching rounds) for evaluating the Tier-2 Optimization Engine.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `scenario_id` | `VARCHAR(64)` | Yes | Proposed Optimization Design | `ID` | Canonical scenario UUID (`pmis_scen_<hex8>`). |
| `scenario_name` | `VARCHAR(128)`| Yes | Proposed | `METADATA` | Descriptive name (e.g., `'National_Round_1_Pilot'`, `'Aspirational_Districts_Stress_Test'`). |
| `cohort_size_candidates`| `INTEGER` | Yes | Proposed | `METADATA` | Total candidate applicants in this scenario instance ($N$). |
| `total_vacancies` | `INTEGER` | Yes | Proposed | `METADATA` | Total internship vacancies available across all employers ($\sum C_j$). |
| `enforce_social_reservations`| `BOOLEAN`| Yes | Proposed | `CONSTRAINT` | Whether statutory reservation quotas (SC/ST/OBC/EWS) must be strictly satisfied. |
| `enforce_gender_reservations`| `BOOLEAN`| Yes | Proposed | `CONSTRAINT` | Whether 33% female allocation minimum constraint is activated. |
| `enforce_district_priority` | `BOOLEAN`| Yes | Proposed | `CONSTRAINT` | Whether candidates from Aspirational Districts receive affirmative weighting. |
| `max_allocations_per_candidate`| `INTEGER`| Yes | Proposed | `CONSTRAINT` | Allocation limit per candidate (statutory PMIS limit = **1**). |
| `min_compatibility_cutoff` | `DECIMAL(4,2)`| Yes | Proposed | `CONSTRAINT` | Minimum model compatibility score required to consider an assignment valid (e.g., 60.0). |
| `objective_weight_compatibility`| `DECIMAL(4,2)`| Yes | Proposed | `METADATA` | Weight $\alpha$ assigned to aggregate candidate–internship compatibility in objective function. |
| `objective_weight_diversity` | `DECIMAL(4,2)`| Yes | Proposed | `METADATA` | Weight $\beta$ assigned to demographic and affirmative action coverage in objective function. |
| `objective_weight_preference`| `DECIMAL(4,2)`| Yes | Proposed | `METADATA` | Weight $\gamma$ assigned to candidate choice satisfaction in objective function. |

---

## 7. Table: `allocation_preferences`

Records the explicit ranked choices submitted by candidates during the portal application process. Crucial for Tier-2 stable matching algorithms (e.g., Gale–Shapley Student-Optimal Matching).

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `preference_id` | `VARCHAR(64)` | Yes | Proposed Optimization Design | `ID` | Canonical UUID (`pmis_pref_<hex12>`). |
| `scenario_id` | `VARCHAR(64)` | Yes | Foreign Key (`allocation_scenarios.scenario_id`) | `ID` | Scenario context. |
| `candidate_id` | `VARCHAR(64)` | Yes | Foreign Key (`candidates.candidate_id`) | `ID` | Applying candidate. |
| `internship_id` | `VARCHAR(64)` | Yes | Foreign Key (`internships.internship_id`) | `ID` | Target internship opportunity. |
| `preference_rank` | `INTEGER` | Yes | Proposed PMIS | `FEATURE` | Applicant preference rank: $1, 2, \dots, K$ (PMIS portal allows up to 5 preferred choices). |
| `expressed_interest_statement`| `TEXT` | No | Proposed PMIS | `METADATA` | Statement of purpose or cover note provided by candidate. |
| `submitted_at` | `TIMESTAMP` | Yes | System | `METADATA` | Submission timestamp. |

---

## 8. Table: `company_exclusions_vetoes`

Encodes non-negotiable enterprise constraints and hard regulatory vetoes that disqualify a candidate from an internship regardless of ML compatibility score.

| Field Name | Type | Required | Source | Role | Description |
|:---|:---|:---:|:---|:---:|:---|
| `veto_id` | `VARCHAR(64)` | Yes | Proposed Optimization Design | `ID` | Canonical UUID (`pmis_veto_<hex12>`). |
| `internship_id` | `VARCHAR(64)` | Yes | Foreign Key (`internships.internship_id`) | `ID` | Specific internship rule applies to (`NULL` if universal organization policy). |
| `organization_name`| `VARCHAR(128)` | Yes | Foreign Key / Text | `ID` | Corporate entity enforcing the rule. |
| `rule_type` | `VARCHAR(32)` | Yes | Proposed PMIS | `CONSTRAINT` | Category: `'education_tier_hard_floor'`, `'degree_strict_exclusion'`, `'mandatory_local_language'`, `'age_ceiling'`, `'background_verification'`. |
| `rule_parameters` | `JSON` | Yes | Proposed PMIS | `CONSTRAINT` | Machine-readable rule payload (e.g., `{"min_tier": "Graduate_Technical"}`, `{"forbidden_degrees": ["BA", "BSc"]}`). |
| `is_hard_veto` | `BOOLEAN` | Yes | Proposed PMIS | `CONSTRAINT` | `True` = Candidate is strictly disqualified; `False` = Heavy penalty term applied to objective function. |
| `legal_justification`| `VARCHAR(256)` | No | Proposed PMIS | `METADATA` | Statutory or corporate safety rationale (e.g., `'Factory Safety Act certification mandatory for shop-floor mechanical roles'`). |

---

## 9. Summary Mapping: Observed Raw Fields vs Proposed Fields

| Table | Raw Observed Fields (Role Radar) | Proposed New PMIS Fields |
|:---|:---|:---|
| `candidates` | `id`, `name`, `role_family`, `seniority`, `experience_years`, `skills`, `education.degree` | `candidate_id`, `age`, `date_of_birth`, `gender`, `social_category`, `pwd_status`, `annual_family_income_inr`, `govt_job_family_member`, `highest_education_level`, `institution_type`, `home_state`, `home_district`, `is_aspirational_district`, `rural_background`, `languages_known`, `willing_to_relocate` |
| `internships` | `id`, `title`, `company`, `location`, `description`, `industry`, `role_family_hint`, `domain_hint`, `remote_hint`, `scraped_at` | `internship_id`, `description_clean`, `min_education_tier`, `eligible_degrees`, `work_location_district`, `work_location_state`, `monthly_stipend_inr`, `one_time_grant_inr`, `duration_months`, `total_openings`, `social_category_quotas`, `women_reservation_pct`, `pwd_reservation_pct`, `required_languages`, `dedup_status` |
| `candidate_internship_pairs`| `pair_id`, `pair_type`, `profile_id`, `job_id`, `skill_overlap` | `pair_id`, `education_tier_delta`, `is_education_eligible`, `location_distance_km`, `is_same_district`, `is_same_state`, `is_role_family_match`, `language_compatibility`, `sampling_weight`, `split_assignment` |
| `compatibility_labels` | `pair_id`, `skills`, `seniority`, `domain`, `location`, `composite`, `overqualified`, `matches`, `gaps`, `review_status`, `label_source`, `reasoning` | `label_id`, `provenance_class`, `is_ground_truth`, `reconciliation_method` |
| `allocation_scenarios` | *None (new optimization entity)* | *All fields proposed for Tier-2 optimization problem framing.* |
| `allocation_preferences` | *None (new optimization entity)* | *All fields proposed for applicant preference representation.* |
| `company_exclusions_vetoes`| *None (new optimization entity)* | *All fields proposed for enterprise constraint enforcement.* |
