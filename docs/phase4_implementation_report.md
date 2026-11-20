# Phase 4 Implementation Report: Unified Hybrid Dataset & Quality Verification

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_implementation_report.md`  
> **Execution Date**: 2026-10-13  
> **Pipeline Status**: [PASS] All 12 Automated Quality Gates Verified & Passed  
> **Target Production Storage**: `data/processed/canonical/` (Apache Parquet + JSON Manifests)  

---

## 1. Executive Summary & Pipeline Accomplishments

Phase 4 successfully implemented the **unified hybrid dataset pipeline** for the PM Internship Scheme smart allocation engine. The resulting production dataset combines:
1. **Audited Real-World Job Listings**: 2,471 unique postings from the historical LinkedIn scrape ([`scraped_jobs.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/raw/role_radar/scraped_jobs.json)) plus **376 newly acquired multi-sector listings** from a verified open repository ([`will4381/job-posting-classification`](https://huggingface.co/datasets/will4381/job-posting-classification), MIT licensed), for a total of **2,847 unique real-world postings**.
2. **Reconciled Legacy Matching Cohorts**: 640 candidate profiles, **9,865 unique legacy candidate–job pairs**, and **9,865 legacy supervisory labels** reconciled using documented Phase 3 override precedence and variance tracking.
3. **Controlled Synthetic PMIS Cohorts**: **5,100 synthetic candidates** (5,000 active + 100 edge-case test fixtures), **1,500 synthetic CSR internships**, **25,000 stratified pairs**, **25,000 deterministic rubric labels**, **20,725 candidate preference rankings**, **5 corporate veto rules**, and **5 standardized allocation scenario fixtures**.
4. **Leakage-Free Partitioning**: Candidate-level disjoint group hashing strictly isolates **Train (24,545 pairs, 70.4%)**, **Validation (4,988 pairs, 14.3%)**, and **Test (5,332 pairs, 15.3%)** with **0 candidate leakage**.
5. **Zero Data Destruction & Quarantine Preservation**: All 8 raw source files remain 100% bitwise intact (SHA-256 confirmed); all **16,828 Phase 3 orphan records** remain safely quarantined in [`data/interim/quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet).
6. **Strict Truth Boundary**: **0 synthetic, algorithmic, or LLM labels are tagged as ground truth**. The human-verified evaluation set is documented as an uncompleted target requiring independent human adjudication.

---

## 2. Inventory of Files Created or Modified

| Path | Format | Status | Description |
|:---|:---:|:---:|:---|
| `docs/phase4_rule_verification.md` | Markdown | Created | Comprehensive audit of 15 scheme rules against official PIB/MCA sources. |
| `docs/phase4_decisions_and_annotation_protocol.md` | Markdown | Created | Resolutions for Decisions A, B, C and future 250-pair human annotation protocol. |
| `docs/phase4_implementation_report.md` | Markdown | Created | This formal Phase 4 completion and audit report. |
| `configs/generation_config.yaml` | YAML | Created | External declarative parameters, master seed `20261013`, and quota ratios. |
| `scripts/acquire_external_listings.py` | Python | Created | Programmatic acquisition of MIT-licensed listings via Hugging Face REST API. |
| `scripts/generate_synthetic_pmis.py` | Python | Created | Deterministic synthetic generator for candidates, internships, pairs, prefs, vetoes, scenarios. |
| `scripts/build_canonical_dataset.py` | Python | Created | Canonical 7-table assembler, label reconciler, and disjoint partitioner. |
| `scripts/verify_quality_gates.py` | Python | Created | Automated test suite enforcing all 12 validation invariants. |
| `data/raw/acquired_listings/hf_job_postings_raw.json` | JSON | Created | Raw immutable archive of 500 acquired open job postings. |
| `data/interim/acquired_source_manifest.json` | JSON | Created | Cryptographic SHA-256 manifest for acquired external listings. |
| `data/interim/interim_acquired_listings.parquet` | Parquet | Created | 376 clean, deduplicated acquired real listings. |
| `data/interim/interim_synthetic_candidates.parquet` | Parquet | Created | 5,100 synthetic PMIS candidates. |
| `data/interim/interim_synthetic_internships.parquet` | Parquet | Created | 1,500 synthetic CSR internships. |
| `data/interim/interim_synthetic_pairs.parquet` | Parquet | Created | 25,000 stratified synthetic candidate–internship pairs. |
| `data/interim/interim_synthetic_labels.parquet` | Parquet | Created | 25,000 deterministic rubric compatibility labels. |
| `data/interim/interim_synthetic_preferences.parquet`| Parquet | Created | 20,725 candidate preference rankings ($1 \dots 5$). |
| `data/interim/interim_synthetic_vetoes.parquet` | Parquet | Created | 5 enterprise hard/soft veto rule definitions. |
| `data/interim/interim_synthetic_scenarios.parquet` | Parquet | Created | 5 standardized allocation scenario fixtures. |
| `data/processed/canonical/candidates.parquet` | Parquet | Created | Production canonical Candidates store (5,740 rows). |
| `data/processed/canonical/internships.parquet` | Parquet | Created | Production canonical Internships store (4,347 rows). |
| `data/processed/canonical/candidate_internship_pairs.parquet` | Parquet | Created | Production canonical Pairs interaction store (34,865 rows). |
| `data/processed/canonical/compatibility_labels.parquet` | Parquet | Created | Production canonical Reconciled Labels store (34,865 rows). |
| `data/processed/canonical/allocation_preferences.parquet` | Parquet | Created | Production canonical Candidate Choices store (20,725 rows). |
| `data/processed/canonical/company_exclusions_vetoes.parquet` | Parquet | Created | Production canonical Corporate Vetoes store (5 rows). |
| `data/processed/canonical/allocation_scenarios.parquet` | Parquet | Created | Production canonical Optimization Scenarios store (5 rows). |
| `data/processed/canonical/splits/train_pairs.parquet` | Parquet | Created | Disjoint train partition (24,545 pairs, 70.4%). |
| `data/processed/canonical/splits/val_pairs.parquet` | Parquet | Created | Disjoint validation partition (4,988 pairs, 14.3%). |
| `data/processed/canonical/splits/test_pairs.parquet` | Parquet | Created | Disjoint test partition (5,332 pairs, 15.3%). |
| `data/processed/canonical/manifests/canonical_manifest.json` | JSON | Created | Cryptographic SHA-256 manifest of production tables. |
| `data/processed/canonical/manifests/quality_gates_report.json` | JSON | Created | Machine-readable validation audit results. |

---

## 3. Data Sources Acquired & Verified Reuse Status

| Source Name | Ingested File / Endpoint | License Verified | Permitted Reuse & Terms | Volume Acquired | Net Unique Ingested |
|:---|:---|:---:|:---|:---:|:---:|
| **LinkedIn Legacy Scrape** | `data/raw/role_radar/scraped_jobs.json` | Subject to platform terms | Non-commercial research / competition benchmarking (SIH25033); raw file immutable | 2,500 raw rows | **2,471 unique** (29 duplicates suppressed) |
| **Hugging Face Open Hub** (`will4381/job-posting-classification`) | `https://datasets-server.huggingface.co/rows` | **MIT License** (Verified) | Permissive open access; commercial & academic redistribution permitted with attribution | 500 raw rows | **376 unique** (124 duplicates suppressed) |
| **Controlled Synthetic PMIS Engine** | `scripts/generate_synthetic_pmis.py` | Apache 2.0 / Native | Generated via master seed `20261013` adhering to GoI statutory guidelines | 5,100 cands / 1,500 ints | **5,100 cands / 1,500 ints** |

---

## 4. Final Canonical Row Counts & Census

```
========================================================================================
                      CANONICAL DATASET CENSUS (Phase 4 Production)
========================================================================================
Entity Table                   Total Rows  Legacy Rows  Acquired Rows  Synthetic Rows
----------------------------------------------------------------------------------------
candidates.parquet                  5,740          640              0           5,100
internships.parquet                 4,347        2,471            376           1,500
candidate_internship_pairs.parquet 34,865        9,865              0          25,000
compatibility_labels.parquet       34,865        9,865              0          25,000
allocation_preferences.parquet     20,725            0              0          20,725
company_exclusions_vetoes.parquet       5            0              0               5
allocation_scenarios.parquet            5            0              0               5
========================================================================================
Disjoint Partitions:
  -> train_pairs.parquet: 24,545 pairs (3,933 disjoint candidates) [70.4%]
  -> val_pairs.parquet:    4,988 pairs   (787 disjoint candidates) [14.3%]
  -> test_pairs.parquet:   5,332 pairs   (838 disjoint candidates) [15.3%]
========================================================================================
Quarantine & Deduplication Stores:
  -> quarantine_phase3_orphans.parquet: 16,828 records (100% preserved)
  -> job_dedup_audit.parquet:               58 records (29 duplicate pairs preserved)
  -> interim_gold_labels.parquet:          108 records (48 Pop-A unverified, 60 Pop-B pending)
========================================================================================
```

---

## 5. Complete Accounting of Records

### 5.1 Internships Accounting
* Raw scraped jobs: 2,500
  * Suppressed character duplicates: 29
  * Unique legacy jobs retained: 2,471
* Acquired open listings: 500
  * Suppressed duplicate listings: 124
  * Unique acquired listings retained: 376
* Synthetic PMIS listings: 1,500
* **Total Canonical Internships**: $2,471 + 376 + 1,500 = \mathbf{4,347}$.

### 5.2 Candidates Accounting
* Raw synthetic profiles: 640
  * Unindexed ID gap (IDs 311–510): 200 IDs missing in raw batch (quarantined, zero hallucinated profiles created).
  * Valid legacy candidates retained: 640
* Synthetic PMIS candidates: 5,100 (5,000 active demographic candidates + 100 dedicated edge cases).
* **Total Canonical Candidates**: $640 + 5,100 = \mathbf{5,740}$.

### 5.3 Pairs & Labels Accounting
* Ingested legacy pairs: 10,000 (5,000 Phase 2 + 5,000 Phase 3).
  * Shared cross-phase pair IDs: 65.
  * Pairs with no label in Phase 2/3: 70.
  * Reconciled unique legacy pairs with active labels: 9,865.
* Synthetic PMIS pairs: 25,000.
* **Total Canonical Pairs & Labels**: $9,865 + 25,000 = \mathbf{34,865}$.
* **Quarantined Phase 3 Orphan Labels**: **16,828** (strictly isolated in `quarantine_phase3_orphans.parquet`).

---

## 6. Provenance & Supervisory Label Breakdown

In strict compliance with [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md), the 34,865 canonical labels are classified into explicit provenance classes:

| Provenance Class | Record Count | Percentage | Generating Mechanism | Verification Level | `is_ground_truth` | Role in ML & Optimization Pipeline |
|:---|:---:|:---:|:---|:---|:---:|:---|
| `llm_heuristic` | 9,865 | 28.3% | Gemini-2.5-flash-lite + static prompt heuristics | Unreviewed automated | **`False`** | Weak supervisory pretraining for pairwise ML matching models. |
| `synthetic_pmis` | 25,000 | 71.7% | Deterministic multi-attribute scoring rubric ($S_{\text{skills}}, S_{\text{edu}}, S_{\text{loc}}, S_{\text{domain}}$) | Calibrated synthetic | **`False`** | Feasibility and constraint stress-testing for Tier-2 optimization solver. |
| `human_verified` | 0 | 0.0% | Multi-expert double-blind human adjudication | Human signed-off | **`True`** | Future gold-standard test benchmark (Protocol defined in Step 2). |
| `algorithmic_heuristic` | 0 | 0.0% | Mathematical Jaccard distance | Mathematical rule | **`False`** | Feature inputs (`skill_overlap_ratio`). |
| `unverified_legacy` | 0 (Active) / 48 (Interim) | 0.0% | Population A legacy gold labels | Unknown / unverified | **`False`** | Quarantined in `interim_gold_labels.parquet`. |

---

## 7. Automated Quality Gates Audit Results

All 12 automated verification checks executed by `scripts/verify_quality_gates.py` passed with **zero errors and zero warnings**:

```
========================================================================================
                            QUALITY GATES VERIFICATION SUMMARY
========================================================================================
Gate ID | Quality Check Description                             | Status | Observed Result
----------------------------------------------------------------------------------------
QG-01   | Primary-Key Uniqueness                                | [PASS] | All 7 tables have 100% unique PKs (0 dups)
QG-02   | Foreign-Key Integrity & Zero Unresolved Orphans       | [PASS] | 0 orphan records across all relationships
QG-03   | Deterministic Deduplication                           | [PASS] | 29 legacy dups suppressed; 0 canonical dups
QG-04   | Provenance Completeness                               | [PASS] | 100% labels tagged valid class; 0 nulls
QG-05   | Correct Ground-Truth Flags                            | [PASS] | 0 false GT claims; Total GT labels = 0
QG-06   | Verified-Rule vs Assumed-Rule Separation              | [PASS] | Protected fields excluded from compatibility
QG-07   | Disjoint-Candidate Train/Val/Test Partitioning        | [PASS] | 0 candidate overlap across splits (0 leakage)
QG-08   | Capacity, Eligibility, Preference Feasibility         | [PASS] | Age 21-24, income <= 8L, cap >= 1, ranks 1-5
QG-09   | Reproducibility Across Fixed Seed Runs                | [PASS] | Master seed 20261013 & manifest digests logged
QG-10   | Preservation of Raw Inputs and Quarantine Records     | [PASS] | All 8 raw files match SHA-256; 16,828 orphans
QG-11   | Schema Validation and Mandatory Null Handling         | [PASS] | 0 nulls in mandatory fields across all tables
QG-12   | Complete Accounting of Included/Quarantined Records   | [PASS] | Cands=5,740; Ints=4,347; Pairs=34,865
========================================================================================
```

---

## 8. Cryptographic Manifest & File Hashes

The production parquet files in `data/processed/canonical/` have been verified with SHA-256 cryptographic digests recorded in `data/processed/canonical/manifests/canonical_manifest.json`:

```json
{
  "candidates.parquet": {
    "record_count": 5740,
    "file_size_bytes": 325257,
    "sha256": "d4b3222b587d46377e686c12c75a4005cbb6892e62ea69d71bf4604d7c88b0ea"
  },
  "internships.parquet": {
    "record_count": 4347,
    "file_size_bytes": 9728096,
    "sha256": "9942928987dcf72aa1b4260d80c05b8a07c390a36417fae4a77e52b22037cb8a"
  },
  "candidate_internship_pairs.parquet": {
    "record_count": 34865,
    "file_size_bytes": 1094038,
    "sha256": "01df3577341e42f56f34551d5e317042a98f7beea0c54117b0709b1f0fa04f98"
  },
  "compatibility_labels.parquet": {
    "record_count": 34865,
    "file_size_bytes": 1796913,
    "sha256": "2ba6791423068f8695f543fe7d036ea1f8f7ae22ebbfd9b152d514fa64e2978f"
  },
  "allocation_preferences.parquet": {
    "record_count": 20725,
    "file_size_bytes": 608906,
    "sha256": "61cd9c83af6a69533f86aa5fec34fb7ea90c4fb6ca7a5a8a65f1422730ca7ea7"
  },
  "company_exclusions_vetoes.parquet": {
    "record_count": 5,
    "file_size_bytes": 5424,
    "sha256": "f5a0afc07c2b33908ff9486c8f9db56e877119ff3da80a560c5ea1f237f8ebfd"
  },
  "allocation_scenarios.parquet": {
    "record_count": 5,
    "file_size_bytes": 9037,
    "sha256": "90679c71988df9f2e307c81335eb2f4625b16e4566c1b30aa3bafe1859c8fa32"
  }
}
```

---

## 9. What This Dataset Can and Cannot Support (Data Limitations)

### 9.1 What the Dataset CAN Support
1. **Tier-1 Pairwise Compatibility Modeling Experiments**:
   * Training and evaluating gradient boosting (GBDT / XGBoost / LightGBM) or dual-encoder neural matching models on text similarity, skill co-occurrence, and educational tier deltas using weak supervisory labels.
   * Evaluating candidate-level generalization without train/test data leakage.
2. **Tier-2 Constrained Optimization & Combinatorial Matching**:
   * Benchmarking Mixed-Integer Linear Programming (MILP), Gale–Shapley stable matching, and bipartite matching algorithms under hard capacity caps ($C_j$), candidate top-5 choices, and affirmative action diversity constraints.
   * Stress-testing optimization performance under extreme edge cases (e.g. over-subscribed quotas, zero-applicant districts, statutory premier institute exclusions).
3. **Auditable Fairness & Diversity Analytics**:
   * Quantifying affirmative action fulfillment (SC/ST/OBC/EWS/PwD/Women) across national vs. plant-level allocation scopes.

### 9.2 What the Dataset CANNOT Support (Explicit Boundaries)
1. **Claims of Real-World Predictive Hiring Accuracy**:
   * Because 100% of current supervisory labels are `llm_heuristic` or `synthetic_pmis` (`is_ground_truth = False`), achieving a high validation AUC or low RMSE merely proves that an ML model can approximate the LLM prompt or synthetic rubric. **It does NOT prove that the model predicts real-world human employer hiring decisions or intern job performance.**
2. **Real Individual Identity Analysis**:
   * Synthetic candidates are fictional fixtures; they do not represent real Indian applicants or real Aadhaar records.
3. **Official MCA Program Certification**:
   * Real PMIS portal allocations operate under live corporate selection rounds on `pminternship.mca.gov.in`. This dataset is an engineering research benchmark developed for SIH25033.

---

## 10. Commands to Reproduce the Entire Phase 4 Pipeline

The entire pipeline is deterministically reproducible from scratch using the following sequence of commands:

```bash
# 1. Acquire and normalize external MIT-licensed listings from Hugging Face
python scripts/acquire_external_listings.py

# 2. Generate controlled synthetic PMIS profiles, openings, pairs, labels, and scenarios
python scripts/generate_synthetic_pmis.py

# 3. Assemble the canonical 7-table production dataset and leakage-free splits
python scripts/build_canonical_dataset.py

# 4. Execute the automated quality gates test suite
python scripts/verify_quality_gates.py
```
