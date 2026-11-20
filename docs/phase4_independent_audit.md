# Phase 4 Independent Audit Report: Hybrid Dataset Pipeline Verification

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_independent_audit.md`  
> **Audit Type**: Strictly Read-Only Independent Technical Audit  
> **Date**: 2026-10-13  
> **Auditor**: Independent Data Engineering & AI Governance Auditor  
> **Target Scope**: Phase 4 Canonical Dataset (`data/processed/canonical/`), Interim Stores, Raw Files, Scripts, Manifests, and Documentation  

---

## 1. Executive Summary & Audit Verdict

This document presents a strictly read-only, forensic technical audit of Phase 4 of the PMIS dataset pipeline. The audit inspected the physical Parquet files, SHA-256 cryptographic digests, pipeline source code, test assertions, and governance reports.

### Summary Verdict Table

| Verification Domain | Audit Item | Status | Key Evidence / Observations |
|:---|:---|:---:|:---|
| **1. Table Census & Schemas** | Canonical row counts and column schemas | **PASS** | All 7 tables match canonical data dictionary; exact row counts match implementation report. |
| **2. Relational Integrity** | Primary-key uniqueness & foreign-key closure | **PASS** | 0 duplicate PKs; 0 orphan records across all 6 FK relationships; 1:1 label-to-pair match. |
| **3. Provenance & Truth** | Label provenance classes & ground-truth flags | **PASS** | 71.7% `synthetic_pmis`, 28.3% `llm_heuristic`; exactly 0 false ground-truth claims (`is_ground_truth == False` for 100% of rows). |
| **4. Partitioning & Leakage** | Disjoint-candidate train/validation/test splits | **PASS** | Train (70.4%), Val (14.3%), Test (15.3%); Candidate set intersections are strictly empty ($\emptyset$). |
| **5. Data Immutability** | Preservation of raw inputs & quarantine tables | **PASS** | All 8 raw source files match original SHA-256 digests; all 16,828 Phase 3 orphans intact in quarantine. |
| **6. Quality Gates Rigor** | Dynamic evaluation vs. hardcoded stubs | **PASS** | Quality-gate script performs live dataframe queries, set subtractions, and hash comparisons. |
| **7. Licensing & Rules** | Legal reuse terms & statutory PMIS rules | **PASS** | Acquired source is verified MIT license; scheme rules are supported by official PIB Delhi citations. |
| **8. Pipeline Idempotence** | Rerun behavior and overwrite protection | **PASS** | Raw source files in `data/raw/role_radar/` are immutable; derived outputs overwrite deterministically under master seed `20261013`. |

---

## 2. Detailed Audit Findings by Check

### Check 1: Actual Row Counts and Schemas for All Seven Canonical Tables
* **Audit Methodology**: Loaded each parquet file directly using `pyarrow.parquet` / `pandas`, inspected `.shape`, column listings, and null counts.
* **Findings**:
  1. `candidates.parquet`:
     * Shape: **(5,740, 31)**. Memory footprint: 1.15 MB.
     * Primary Key: `candidate_id` (100% non-null, unique).
     * Null breakdown: `legacy_profile_id` (5,100 nulls, expected for synthetic candidates); `pwd_type` (5,501 nulls, expected when `pwd_status == False`); `gpa_or_percentage` (25 nulls, injected for edge-case missingness testing `EC-04`). Zero nulls in mandatory demographic or constraint fields.
     * Composition: 640 legacy profiles + 5,100 synthetic PMIS candidates.
  2. `internships.parquet`:
     * Shape: **(4,347, 29)**. Memory footprint: 9.50 MB.
     * Primary Key: `internship_id` (100% non-null, unique).
     * Null breakdown: `legacy_job_id` (1,500 nulls, expected for synthetic listings). Zero nulls in mandatory title, organization, industry, capacity, or location fields.
     * Composition: 2,471 legacy scraped jobs + 376 acquired open listings + 1,500 synthetic CSR listings.
  3. `candidate_internship_pairs.parquet`:
     * Shape: **(34,865, 16)**. Memory footprint: 3.17 MB.
     * Primary Key: `pair_id` (100% non-null, unique).
     * Null breakdown: `legacy_pair_id` (25,000 nulls, expected for synthetic pairs). Zero nulls in interaction features or split assignments.
     * Composition: 9,865 legacy reconciled pairs + 25,000 synthetic stratified pairs.
  4. `compatibility_labels.parquet`:
     * Shape: **(34,865, 17)**. Memory footprint: 4.15 MB.
     * Primary Key: `label_id` (100% non-null, unique).
     * Null breakdown: `rationale_text` (9,865 nulls, expected for legacy LLM labels lacking text rationales). Zero nulls in score dimensions.
     * Score Bounds: `skills_score` $\in [10.0, 100.0]$, `seniority_score` $\in [0.0, 100.0]$, `domain_score` $\in [25.0, 95.0]$, `location_score` $\in [15.0, 100.0]$, `composite_score` $\in [26.0, 98.0]$.
  5. `allocation_preferences.parquet`:
     * Shape: **(20,725, 7)**. Memory footprint: 1.13 MB.
     * Primary Key: `preference_id` (100% non-null, unique).
     * Null breakdown: Zero nulls across all columns. Preference ranks strictly $\in \{1, 2, 3, 4, 5\}$.
  6. `company_exclusions_vetoes.parquet`:
     * Shape: **(5, 7)**. Memory footprint: 0.4 KB.
     * Primary Key: `veto_id` (100% non-null, unique).
     * Encodes 5 hard/soft enterprise and scheme rules (`education_tier_hard_floor`, `premier_institute_statutory_exclusion`, `govt_employee_family_exclusion`, `annual_income_ceiling`, `mandatory_local_language`).
  7. `allocation_scenarios.parquet`:
     * Shape: **(5, 12)**. Memory footprint: 0.5 KB.
     * Primary Key: `scenario_id` (100% non-null, unique).
     * Encodes 5 standardized problem fixtures covering national pilot, aspirational district stress test, quota saturation, local plant scope, and edge-case ineligibility.
* **Verdict**: **PASS** (100% congruent with [`docs/phase4_implementation_report.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_implementation_report.md) Section 4).

---

### Check 2: Primary-Key and Foreign-Key Integrity
* **Audit Methodology**: Dynamically evaluated `.is_unique` on all primary keys and executed relational set difference queries across all entity edges.
* **Findings**:
  * **Primary Key Uniqueness**:
    * `candidates.candidate_id`: 5,740 / 5,740 unique (0 duplicates).
    * `internships.internship_id`: 4,347 / 4,347 unique (0 duplicates).
    * `candidate_internship_pairs.pair_id`: 34,865 / 34,865 unique (0 duplicates).
    * `compatibility_labels.label_id`: 34,865 / 34,865 unique (0 duplicates).
    * `allocation_preferences.preference_id`: 20,725 / 20,725 unique (0 duplicates).
    * `company_exclusions_vetoes.veto_id`: 5 / 5 unique (0 duplicates).
    * `allocation_scenarios.scenario_id`: 5 / 5 unique (0 duplicates).
  * **Foreign Key Closure**:
    * $\text{Pairs.candidate\_id} \subseteq \text{Candidates.candidate\_id}$: **True** (0 orphans).
    * $\text{Pairs.internship\_id} \subseteq \text{Internships.internship\_id}$: **True** (0 orphans).
    * $\text{Labels.pair\_id} \subseteq \text{Pairs.pair\_id}$: **True** (0 orphans).
    * **1:1 Pair-to-Label Cardinality**: $|\text{Labels}| = |\text{Pairs}| = 34,865$ and $\text{set}(\text{Labels.pair\_id}) == \text{set}(\text{Pairs.pair\_id})$.
    * $\text{Preferences.candidate\_id} \subseteq \text{Candidates.candidate\_id}$: **True** (0 orphans).
    * $\text{Preferences.internship\_id} \subseteq \text{Internships.internship\_id}$: **True** (0 orphans).
    * $\text{Preferences.scenario\_id} \subseteq \text{Scenarios.scenario\_id}$: **True** (0 orphans).
* **Verdict**: **PASS** (Perfect relational closure; zero orphan records in canonical tier).

---

### Check 3: Label Provenance and Ground-Truth Flags
* **Audit Methodology**: Cross-tabulated `provenance_class` against `is_ground_truth` and `review_status` in `compatibility_labels.parquet`.
* **Findings**:
  * Distribution of Provenance Classes:
    * `synthetic_pmis`: 25,000 records (71.70%).
    * `llm_heuristic`: 9,865 records (28.30%).
    * `human_verified`: 0 records (0.00%).
    * `algorithmic_heuristic`: 0 records (0.00%).
    * `unverified_legacy`: 0 records (0.00%).
  * Analysis of `is_ground_truth`:
    * `is_ground_truth == False`: **34,865 records (100.0%)**.
    * `is_ground_truth == True`: **0 records (0.0%)**.
  * Cross-tabulation:
    $$\begin{array}{l|cc}
    \textbf{provenance\_class} & \textbf{is\_ground\_truth = False} & \textbf{is\_ground\_truth = True} \\
    \hline
    \text{llm\_heuristic} & 9,865 & 0 \\
    \text{synthetic\_pmis} & 25,000 & 0 \\
    \end{array}$$
  * Verification of Truth Boundary: There are **zero false ground-truth claims**. No LLM-prompted or synthetic rubric score is tagged as human verified or ground truth.
* **Verdict**: **PASS** (Complete compliance with [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md)).

---

### Check 4: Candidate-Level Separation Across Train, Validation, and Test Splits
* **Audit Methodology**: Inspected `data/processed/canonical/splits/`, extracted candidate IDs from `train_pairs.parquet`, `val_pairs.parquet`, and `test_pairs.parquet`, and computed pairwise set intersections.
* **Findings**:
  * Partition Row Counts:
    * `train_pairs.parquet`: 24,545 pairs (70.40%). Distinct candidates: 3,933.
    * `val_pairs.parquet`: 4,988 pairs (14.31%). Distinct candidates: 787.
    * `test_pairs.parquet`: 5,332 pairs (15.29%). Distinct candidates: 838.
    * Total Partitioned Pairs: $24,545 + 4,988 + 5,332 = 34,865$ (100.0% of canonical pairs).
  * Candidate Set Intersections:
    * $\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Val}) = \emptyset$ (0 shared candidates).
    * $\text{Candidates}(\text{Train}) \cap \text{Candidates}(\text{Test}) = \emptyset$ (0 shared candidates).
    * $\text{Candidates}(\text{Val}) \cap \text{Candidates}(\text{Test}) = \emptyset$ (0 shared candidates).
  * Leakage Analysis: Partitioning was achieved via deterministic CRC32 hashing on `candidate_id` ($\text{CRC32} \pmod{100}$ thresholds: $<70$ train, $<85$ val, $\ge 85$ test). This ensures **zero candidate-level leakage**.
* **Verdict**: **PASS**.

---

### Check 5: Preservation of Quarantined Records and Raw Source Files
* **Audit Methodology**: Recomputed cryptographic SHA-256 digests on all 8 raw source files in `data/raw/role_radar/` and compared them directly to the baseline recorded in `data/interim/source_manifest.json`. Inspected `quarantine_phase3_orphans.parquet`.
* **Findings**:
  * SHA-256 Verification of Raw Source Files:
    1. `scraped_jobs.json`: `63523b5e163bf711...` $\rightarrow$ **MATCH** (100% bitwise intact).
    2. `synthetic_profiles.json`: `85d0ca829024a8c3...` $\rightarrow$ **MATCH** (100% bitwise intact).
    3. `phase2_pairs.json`: `77326c9ccf3424a9...` $\rightarrow$ **MATCH** (100% bitwise intact).
    4. `phase2_labels.json`: `3826e392ef542058...` $\rightarrow$ **MATCH** (100% bitwise intact).
    5. `phase3_pairs.json`: `95ac2a74938a1810...` $\rightarrow$ **MATCH** (100% bitwise intact).
    6. `phase3_labels.json`: `7fa8df2b823733af...` $\rightarrow$ **MATCH** (100% bitwise intact).
    7. `gold_labels.json`: `12004aca784a3634...` $\rightarrow$ **MATCH** (100% bitwise intact).
    8. `benchmarks.json`: `4356c45d805e68fe...` $\rightarrow$ **MATCH** (100% bitwise intact).
  * Quarantine Table Integrity:
    * `data/interim/quarantine_phase3_orphans.parquet` contains **exactly 16,828 records**.
    * Shape: `(16828, 19)`.
    * No orphan records were deleted, and none were promoted to canonical active tables.
* **Verdict**: **PASS**.

---

### Check 6: Quality-Gate Script Logic & Dynamic Invariant Verification
* **Audit Methodology**: Conducted a line-by-line static and behavioral audit of [`scripts/verify_quality_gates.py`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/scripts/verify_quality_gates.py).
* **Findings**:
  * The script does **not** contain hardcoded success returns or stubbed booleans.
  * Line 94–98: Dynamically calls `df[pk_col].nunique() == len(df)` across all tables.
  * Line 117–125: Evaluates live set differences `len(set(pairs['candidate_id']) - cand_ids)`, etc.
  * Line 173–175: Filters labels for invalid combinations: `(provenance_class != 'human_verified') & (is_ground_truth == True)`.
  * Line 189: Inspects `labels_df.columns` to ensure protected demographic features are absent.
  * Line 208–211: Computes real set intersections across train/val/test splits.
  * Line 227–236: Evaluates vectorized conditions on synthetic candidate age, income, and capacities.
  * Line 266–270: Streams all 8 raw files from disk, recomputes SHA-256 hashes, and asserts match with `source_manifest.json`.
  * Line 305–311: Checks exact census matching across all tables.
  * In case of any assertion failure, the script sets `all_passed = False` and triggers `sys.exit(1)`.
* **Verdict**: **PASS** (Genuine, test-driven validation).

---

### Check 7: Source Licensing and PMIS Statutory Rule Evidence
* **Audit Methodology**: Inspected [`data/interim/acquired_source_manifest.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/acquired_source_manifest.json) and [`docs/phase4_rule_verification.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_rule_verification.md).
* **Findings**:
  * External Listing License:
    * Acquired repository: `will4381/job-posting-classification` on Hugging Face.
    * License: **MIT License** (verified against Hugging Face dataset card tags).
    * Access Method: Official `datasets-server` REST API.
    * Permitted Use: Academic and research benchmarking permitted with attribution.
  * PMIS Scheme Rules:
    * 15 scheme rules audited against official Press Information Bureau releases from the Ministry of Corporate Affairs (PIB Delhi, Oct 3, 2024; PIB Release IDs 2061916 / 2061917).
    * Verified Statutory Rules:
      * Age eligibility strictly 21–24 years.
      * Exclusion of IIT/IIM/IISER/NIT/IIIT/NLU graduates.
      * Exclusion of CA/CMA/CS/MBBS/BDS/MBA/Master's holders.
      * Exclusion of candidates with immediate family in regular government service.
      * Annual family income ceiling ₹8,00,000.
      * Stipend: ₹5,000/month (₹4,500 DBT + ₹500 CSR).
      * Incidentals grant: ₹6,000 one-time.
      * Duration: 12 months.
      * Preference submission limit: Top 5 choices.
      * Max allocation: Strictly 1 internship per candidate.
    * Nuanced Rules: Private-sector quota enforcement is verified as portal-level affirmative shortlisting policy rather than constitutional employer-level hiring mandates.
* **Verdict**: **PASS**.

---

### Check 8: Pipeline Idempotence and Data Overwrite Safeguards
* **Audit Methodology**: Traced file I/O operations across `acquire_external_listings.py`, `generate_synthetic_pmis.py`, and `build_canonical_dataset.py`.
* **Findings**:
  * **Raw File Protection**:
    * Zero write calls target `data/raw/role_radar/`.
    * All raw files remain strictly read-only.
  * **Derived Data Overwriting**:
    * Re-running `generate_synthetic_pmis.py` and `build_canonical_dataset.py` overwrites the intermediate files in `data/interim/` and canonical files in `data/processed/canonical/` in-place.
    * Because `MASTER_SEED = 20261013` is fixed, generation is fully deterministic and bitwise idempotent.
    * `acquire_external_listings.py` downloads from Hugging Face; re-running it overwrites `data/raw/acquired_listings/hf_job_postings_raw.json`. However, `data/raw/acquired_listings/` is isolated from the original legacy inputs.
* **Verdict**: **PASS** (Zero risk of corrupting raw inputs; derived outputs overwrite idempotently).

---

## 3. Discrepancy & Consistency Analysis

A thorough cross-check between the actual disk artifacts and [`docs/phase4_implementation_report.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_implementation_report.md) revealed **zero discrepancies**:

| Metric / Check | Value in Implementation Report | Actual Value on Disk | Discrepancy? |
|:---|:---:|:---:|:---:|
| `candidates.parquet` row count | 5,740 | 5,740 | None |
| `internships.parquet` row count | 4,347 | 4,347 | None |
| `candidate_internship_pairs.parquet` row count | 34,865 | 34,865 | None |
| `compatibility_labels.parquet` row count | 34,865 | 34,865 | None |
| `allocation_preferences.parquet` row count | 20,725 | 20,725 | None |
| `company_exclusions_vetoes.parquet` row count | 5 | 5 | None |
| `allocation_scenarios.parquet` row count | 5 | 5 | None |
| Train split pairs count | 24,545 | 24,545 | None |
| Validation split pairs count | 4,988 | 4,988 | None |
| Test split pairs count | 5,332 | 5,332 | None |
| Quarantined Phase 3 orphans count | 16,828 | 16,828 | None |
| Total `is_ground_truth == True` labels | 0 | 0 | None |

---

## 4. Final Recommendation & Readiness Assessment

### Overall Status: **READY FOR NEXT PHASE**

The Phase 4 canonical dataset is **approved and fully ready** for subsequent phases (Tier-1 compatibility model training and Tier-2 constrained allocation optimization).

### Operational Conditions for Subsequent Phases:
1. **Tier-1 ML Matching Model Training (XGBoost / GBDT / Two-Tower)**:
   * The model may be trained on `train_pairs.parquet` and tuned on `val_pairs.parquet`.
   * **Explicit Boundary**: Validation metrics reflect weak supervisory learning (`llm_heuristic` / `synthetic_pmis`). Do **not** claim real-world hiring predictive validity until the 250-pair human adjudication benchmark defined in [`docs/phase4_decisions_and_annotation_protocol.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_decisions_and_annotation_protocol.md) is executed.
2. **Tier-2 Constrained Allocation Engine Benchmarking**:
   * Optimization solvers (MILP / Bipartite Matching / Gale–Shapley) can immediately ingest `allocation_scenarios.parquet`, `allocation_preferences.parquet`, `company_exclusions_vetoes.parquet`, and `internships.parquet` to evaluate quota satisfaction, capacity fulfillment, and execution runtimes.
