# Dataset Build & Transformation Plan — PMIS Smart Allocation Engine

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Status**: Pipeline Specification & Transformation Architecture (Phase 2)  
> **Document Version**: 1.0.0  
> **Target Storage Format**: Apache Parquet (`snappy` compressed) + JSON metadata schemas  

---

## 1. Architectural Pipeline Overview

The dataset build pipeline ingests raw legacy data and program definitions, executes rigorous validation and deduplication, reconciles cross-phase anomalies, and synthesizes PMIS statutory fields to produce canonical tables for both the **Tier-1 ML Matching Engine** and the **Tier-2 Optimization Allocation Engine**.

The build pipeline enforces a strict three-tier storage layout:
* **Raw (`data/raw/`)**: Read-only source artifacts (`scraped_jobs.json`, `synthetic_profiles.json`, etc.). **Zero mutations allowed.**
* **Interim (`data/interim/`)**: Cleaned, deduplicated, quarantined, and audited intermediate tables.
* **Processed (`data/processed/`)**: Normalized, canonical, leakage-free partitioned datasets ready for model training, offline evaluation, and optimization solvers.

```mermaid
flowchart TD
    subgraph Raw_Zone["1. Read-Only Raw Zone (data/raw/)"]
        R_Jobs["scraped_jobs.json (2,500)"]
        R_Prof["synthetic_profiles.json (200)"]
        R_P2P["phase2_pairs.json (5,000)"]
        R_P2L["phase2_labels.json (4,945)"]
        R_P3P["phase3_pairs.json (5,000)"]
        R_P3L["phase3_labels.json (22,465)"]
        R_Gold["gold_labels.json (108)"]
        R_Bench["benchmarks.json (20)"]
    end

    subgraph Stage1["Stage 1: Ingestion, Validation & Deduplication"]
        V_Jobs["Job Dedup Policy (2,471 unique / 29 suppressed)"]
        V_Audit["Schema & Type Verification"]
    end

    subgraph Stage2["Stage 2: Entity Resolution & Orphan Triage"]
        M_Pairs["Merge Pairs (5,000 P2 + 5,000 P3 -> 9,935 Unique)"]
        M_Reconcile["Reconcile 65 Overlapping Labels"]
        Q_Orphans["Quarantine 17,490 Phase 3 Orphans"]
        Q_Gold["Isolate Pop A (48 unverified) & Pop B (60 pending)"]
    end

    subgraph Stage3["Stage 3: Interim Normalization (data/interim/)"]
        I_Cand["interim_candidates.parquet"]
        I_Int["interim_internships.parquet"]
        I_Pairs["interim_pairs_labels.parquet"]
        I_Quar["quarantine_phase3_orphans.parquet"]
    end

    subgraph Stage4["Stage 4: PMIS Augmentation & Feature Engineering"]
        Aug_PMIS["Synthesize Statutory PMIS Attributes (Quotas, Income, Districts)"]
        Opt_Scen["Generate Allocation Scenarios & Veto Rules"]
    end

    subgraph Stage5["Stage 5: Leakage-Free Partitioning (data/processed/)"]
        Split["Disjoint-Entity Group Hashing (Candidate-level splits)"]
        P_Train["train_pairs.parquet (70%)"]
        P_Val["val_pairs.parquet (15%)"]
        P_Test["test_pairs.parquet (15%)"]
        P_Opt["canonical_allocation_instances.parquet"]
    end

    Raw_Zone --> Stage1
    Stage1 --> Stage2
    Stage2 --> Stage3
    Stage3 --> Stage4
    Stage4 --> Stage5
```

---

## 2. Detailed Pipeline Stages

### Stage 1: Ingestion, Schema Verification & Job Deduplication
* **Inputs**: All 8 raw files under `data/raw/role_radar/`.
* **Execution**:
  1. Load files in streaming/batched JSON readers.
  2. Compute SHA-256 checksums and record counts against baseline audit logs.
  3. Apply `job_dedup_policy.json`:
     - Detect all 29 duplicate job IDs identified in Phase 1B.
     - Retain first row by ascending row index as `primary_retained`.
     - Flag second row as `duplicate_suppressed`.
     - Net output: exactly **2,471 valid job records**.
  4. Validate observed field presence: verify that `role_family_hint` is mapped, and that `domain_hint` and `experience_years_hint` are systematically populated via regex entity extraction.
* **Output Artifacts**:
  - `data/interim/clean_job_registry.parquet`
  - `data/interim/job_dedup_policy.json`

---

### Stage 2: Pair Unification, Label Reconciliation & Orphan Triage
* **Inputs**: `phase2_pairs.json`, `phase2_labels.json`, `phase3_pairs.json`, `phase3_labels.json`, `gold_labels.json`.
* **Execution**:
  1. **Pair Merging**:
     - Load `phase2_pairs` (5,000) and `phase3_pairs` (5,000).
     - Identify the **65 shared pair IDs**.
     - Produce unified unique pair universe: $5,000 + 5,000 - 65 = \mathbf{9,935\text{ distinct pairs}}$.
     - Track provenance flags: `origin_phase: 'phase2' | 'phase3' | 'both'`.
  2. **Cross-Phase Label Reconciliation**:
     - For the 64 pairs labeled in both Phase 2 and Phase 3:
     - Apply precedence rule: adopt Phase 3 scores (`reconciliation_method = 'phase3_override'`).
     - Log score deltas ($\Delta \text{skills}$ up to 20 pts) in an audit trail table.
  3. **Phase 3 Orphan Triage**:
     - Isolate the **17,490 orphan records** from `phase3_labels.json`.
     - Check overlap against Phase 2: reconcile the **662 pairs** matching `phase2_pairs`.
     - The remaining **16,828 records** are extracted to `data/interim/quarantine_phase3_orphans.parquet`.
     - Deconstruct composite pair IDs into `(candidate_id_raw, job_id_raw)`.
     - Flag the 165 unknown profile IDs (IDs 312–840) as `quarantine_reason = 'unindexed_profile_id'`.
  4. **Gold Label Triage**:
     - Segregate Population A (48 records with `reasoning`) and Population B (60 records with `review_status: 'pending'`).
     - Tag both as `is_ground_truth = False`.
     - Write to `data/interim/legacy_gold_labels_triaged.parquet`.
* **Output Artifacts**:
  - `data/interim/unified_pair_labels.parquet` (9,935 rows)
  - `data/interim/quarantine_phase3_orphans.parquet` (16,828 rows)
  - `data/interim/cross_phase_reconciliation_audit.parquet` (65 rows)

---

### Stage 3: Entity Normalization & Canonical Schema Mapping
* **Inputs**: Cleaned jobs, 200 synthetic profiles, unified pairs.
* **Execution**:
  1. **Candidates Table Generation**:
     - Map 200 profiles from `synthetic_profiles.json` to canonical `candidates` schema.
     - Generate canonical UUIDs: `candidate_id = 'pmis_cand_' + md5(profile_id)[:12]`.
     - Standardize skills as lowercase token arrays.
     - Derive `experience_months = experience_years * 12`.
  2. **Internships Table Generation**:
     - Map 2,471 unique jobs to canonical `internships` schema.
     - Generate canonical UUIDs: `internship_id = 'pmis_int_' + md5(job_id)[:12]`.
     - Strip HTML artifacts and normalize whitespace in `description_clean`.
     - Parse location string into `work_location_district` and `work_location_state`.
  3. **Candidate-Internship Pairs Join**:
     - Construct `candidate_internship_pairs` joining canonical candidate IDs and internship IDs.
     - Link unified suitability scores to `compatibility_labels`.
* **Output Artifacts**:
  - `data/interim/interim_candidates.parquet`
  - `data/interim/interim_internships.parquet`
  - `data/interim/interim_pairs.parquet`

---

### Stage 4: PMIS Statutory Augmentation & Scenario Synthesis
* **Inputs**: Interim normalized tables + Government of India PMIS statutory rules.
* **Execution**:
  1. **Demographic & Affirmative Action Augmentation**:
     - For existing candidates and newly generated PMIS candidates:
     - Sample age uniformly between **21 and 24 years**.
     - Assign social categories according to National Reservation Norms: SC (15%), ST (7.5%), OBC-NCL (27%), EWS (10%), General (40.5%).
     - Assign gender ensuring ≥33% female representation.
     - Assign PwD flag with 4% distribution.
     - Sample family income: ensuring ≤ ₹8,00,000 ceiling.
     - Map home districts to official Census 2011 directory, including 112 Aspirational District flags.
  2. **Internship Regulatory Constraints**:
     - Inject mandatory stipend: ₹5,000/month (₹4,500 DBT + ₹500 CSR).
     - Inject 12-month fixed duration.
     - Assign corporate vacancy limits ($C_j \in [1, 10]$).
  3. **Optimization Scenarios & Veto Rules**:
     - Define 3 standardized test cohorts for the Tier-2 engine:
       * *Scenario 1 (Balanced Pilot)*: 500 candidates, 200 vacancies.
       * *Scenario 2 (Quota Stress Test)*: High proportion of SC/ST/PwD in Aspirational Districts.
       * *Scenario 3 (Extreme Geographic Dispersal)*: Heavy local-preference constraints.
     - Populate `company_exclusions_vetoes` with non-negotiable filters (minimum degree tier, local language requirement).
* **Output Artifacts**:
  - `data/processed/canonical_candidates.parquet`
  - `data/processed/canonical_internships.parquet`
  - `data/processed/allocation_scenarios.parquet`
  - `data/processed/allocation_preferences.parquet`
  - `data/processed/company_exclusions_vetoes.parquet`

---

### Stage 5: Train / Validation / Test Leakage-Free Partitioning

To train and evaluate the Tier-1 Pairwise Compatibility ML model (e.g., GBDT / XGBoost ranker), data must be split **without data leakage**.

#### Leakage Risks & Mitigation:
* **The Risk**: If pairs featuring the same candidate or the same internship appear in both training and test sets, the model can memorize specific candidate resumes or company templates rather than learning generalized compatibility.
* **The Solution — Disjoint-Candidate Group Partitioning**:
  1. Grouping Key: All pairs belonging to a given `candidate_id` are strictly confined to a single partition.
  2. Split Proportions:
     - **Train (70%)**: Mined pairs for parameter learning.
     - **Validation (15%)**: Unseen candidates for hyperparameter tuning & early stopping.
     - **Test (15%)**: Completely unseen candidates for final generalization evaluation.
  3. Deterministic Hashing:
     $$\text{hash\_val} = \text{CRC32}(\text{candidate\_id}) \pmod{100}$$
     - $\text{hash\_val} < 70 \implies \text{Train}$
     - $70 \le \text{hash\_val} < 85 \implies \text{Validation}$
     - $85 \le \text{hash\_val} < 100 \implies \text{Test}$

```
Total Pairs: 9,935
  ├── Train Split:      ~6,955 pairs (disjoint candidate cohort)
  ├── Validation Split: ~1,490 pairs (disjoint candidate cohort)
  └── Test Split:       ~1,490 pairs (disjoint candidate cohort)
```

* **Output Artifacts**:
  - `data/processed/train_pairs.parquet`
  - `data/processed/val_pairs.parquet`
  - `data/processed/test_pairs.parquet`

---

## 3. Data Quality Gates & Validation Assertions

The automated build script must pass six mandatory **Quality Gates** before writing to `data/processed/`. Any failure halts the pipeline:

| Gate ID | Check | Target Entity | Assertion Rule | Severity |
|:---:|:---|:---|:---|:---:|
| **QG-1** | Unique Job Count | `clean_job_registry` | Count must equal **exactly 2,471** unique IDs | Critical |
| **QG-2** | Deduplication Integrity | `clean_job_registry` | Duplicate ID count must equal **0** | Critical |
| **QG-3** | Orphan Quarantine Count | `quarantine_phase3_orphans`| Must contain **exactly 16,828** quarantined records | Critical |
| **QG-4** | Cross-Phase Overlap Resolution | `unified_pair_labels` | Overlapping pair IDs (65) must appear **exactly once** | Critical |
| **QG-5** | Zero Partition Leakage | `train_pairs` vs `test_pairs` | Intersection of `candidate_id` sets must equal $\emptyset$ | Critical |
| **QG-6** | Score Boundary Validity | `compatibility_labels` | All scores (`skills`, `composite`) must be $\in [0.0, 100.0]$ | Critical |

---

## 4. Missing-Value Imputation & Defaulting Strategy

| Field | Missingness Observed | Imputation / Default Policy |
|:---|:---:|:---|
| `domain_hint` | 100% in raw jobs | Rule-based regex keyword extraction from `title` and `description` (e.g., `'logistics'`, `'analytics'`). If unresolvable, set to `'general'`. |
| `experience_years_hint` | 100% in raw jobs | Regex pattern matching `(\d+)\+?\s*years?` in description. Default to `0` for internship-level postings. |
| `remote_hint` | Present in raw jobs | If `null`, infer from `location` text (flag true if contains `'remote'`, `'work from home'`, else false). |
| `posted_at` | 100% `null` in raw jobs | Preserve as `NULL` in metadata; do not invent synthetic calendar dates. |
| `matches` / `gaps` in labels | 48 records in gold labels | Populate with empty array `[]` in normalized table. |

---

## 5. Unresolved Questions Requiring Architectural Review

1. **Origin of Orphan Profiles 201–840**:
   * *Status*: Can the upstream team provide the original `synthetic_profiles_batch2.json` containing profiles 201–840? If provided, all 16,828 quarantined Phase 3 orphan labels can be immediately unlocked and incorporated into training.
2. **Gold Label Population A Sign-off**:
   * *Status*: Can the original annotator confirm whether Population A reasoning strings were generated by human curators or LLM prompting? Until verified, they remain excluded from formal evaluation benchmarks.
3. **Allocation Quota Granularity**:
   * *Status*: Should corporate affirmative action quotas be enforced at the **company level** (e.g., Tata Group national cohort) or at the **individual role location level** (e.g., specific plant in Pune)? The current schema accommodates both via `social_category_quotas` JSON.
