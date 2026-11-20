# Phase 3 Interim Pipeline Report: Normalization, Deduplication & Integrity

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Execution Date**: 2026-10-13T08:25:42.901083+00:00  
> **Pipeline Status**: [PASS] All Invariants Verified & Passed  

---

## 1. Executive Summary

Phase 3 implemented the interim ingestion, normalization, and deduplication pipeline in strict accordance with:
- [`docs/data_dictionary.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_dictionary.md)
- [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md)
- [`docs/dataset_build_plan.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_build_plan.md)

### Core Guarantees Enforced:
1. **Raw-data immutability**: All 8 files in `data/raw/role_radar/` were read-only; SHA-256 hashes were recorded in `data/interim/source_manifest.json`.
2. **Zero silent dropping**: Every single source record was preserved in normalized parquet tables or quarantined with full provenance.
3. **Multi-version label preservation**: Conflicting Phase 2 and Phase 3 scores were preserved side-by-side in `reconciliation_audit.parquet` without premature merging.
4. **Strict Ground-Truth Governance**: 0 records were tagged as human ground truth; gold labels were partitioned into Population A (unverified) and Population B (pending).

---

## 2. Source Ingestion Manifest

| File Name | Record Count | Container Type | File Size | SHA-256 Digest (Truncated) |
|:---|:---:|:---:|:---:|:---|
| `scraped_jobs.json` | 2,500 | `list` | 9,685.1 KB | `63523b5e163bf711...` |
| `synthetic_profiles.json` | 640 | `list` | 417.9 KB | `85d0ca829024a8c3...` |
| `phase2_pairs.json` | 5,000 | `list` | 1,200.2 KB | `77326c9ccf3424a9...` |
| `phase2_labels.json` | 4,945 | `list` | 1,869.6 KB | `3826e392ef542058...` |
| `phase3_pairs.json` | 5,000 | `list` | 1,333.0 KB | `95ac2a74938a1810...` |
| `phase3_labels.json` | 22,465 | `list` | 8,623.6 KB | `7fa8df2b823733af...` |
| `gold_labels.json` | 108 | `list` | 37.3 KB | `12004aca784a3634...` |
| `benchmarks.json` | 50 | `dict` | 23.9 KB | `4356c45d805e68fe...` |

---

## 3. Entity Normalization & Deduplication Results

### 3.1 Scraped Jobs Normalization & Deduplication (`interim_jobs.parquet`)
- **Total raw job rows**: 2,500
- **Distinct job IDs**: 2,471
- **Exact duplicate groups**: 29 job IDs appearing in 2 rows each (58 total rows).
- **Content comparison**: 29 / 29 duplicate pairs are 100% character-identical (0 metadata conflicts, 0 description conflicts).
- **Policy applied**: Row rank 1 retained as `primary_retained`; row rank 2 flagged as `duplicate_suppressed`.
- **Net unique, active postings**: **2,471**
- **Audit trail**: Published in [`data/interim/job_dedup_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/job_dedup_audit.parquet) and `.json`.

### 3.2 Candidate Profiles Normalization (`interim_profiles.parquet`)
- **Total profile rows**: 640
- **Profile ID range**: 1 to 840 (Min: 1, Max: 840).
- **Observed Gap**: Profiles 311 to 510 (exactly 200 IDs) are missing from the raw synthetic profiles batch.
- **Fields normalized**: Only existing fields were normalized (`roles`, `skills_primary`, `skills_secondary`, `experience_years`, `seniority`, `domains`, `preferences`, `career_intent`, `dealbreakers`). Zero synthetic fields were hallucinated.

### 3.3 Candidate–Job Pairs Normalization (`interim_pairs.parquet`)
- **Phase 2 pairs**: 5,000
- **Phase 3 pairs**: 5,000
- **Total pair records ingested**: 10,000
- **Distinct pair IDs**: 9,935
- **Cross-phase shared pair IDs**: 65 pairs appear in both Phase 2 and Phase 3.
- **Candidate referential integrity**: **100.0%** (10,000 / 10,000 pairs reference existing profile IDs).
- **Job referential integrity**: **100.0%** (10,000 / 10,000 pairs reference existing job IDs).

---

## 4. Label Provenance, Reconciliation & Quarantine

### 4.1 Phase 2 & Phase 3 Labels
- **Phase 2 labels (`interim_labels_phase2.parquet`)**: 4,945 rows (`provenance_class = 'llm_heuristic'`, `is_ground_truth = False`).
- **Phase 3 labels (`interim_labels_phase3.parquet`)**: 22,465 rows (`provenance_class = 'llm_heuristic'`, `is_ground_truth = False`).
  - Matches `phase3_pairs.json`: 4,975
  - Matches `phase2_pairs.json` only: 662
  - Unmatched orphans in quarantine: 16,828

### 4.2 Quarantine Table (`quarantine_phase3_orphans.parquet`)
- **Total quarantined rows**: **16,828**
- **Job existence**: 100% of embedded job IDs (16,828) exist in `scraped_jobs.json`.
- **Profile existence**:
  - 16,030 records reference profiles within the available 640 profiles (`quarantine_reason = 'missing_pair_definition'`).
  - 798 records reference 165 profile IDs in the missing 311–510 batch (`quarantine_reason = 'missing_pair_definition_and_unindexed_profile'`).
- **Integrity guarantee**: All 16,828 orphan records are preserved in full with original scores, matches, gaps, and provenance tags.

### 4.3 Cross-Phase Reconciliation Audit (`reconciliation_audit.parquet`)
For the **717 pairs** labeled in both `phase2_labels.json` and `phase3_labels.json` (64 in both pair files, 653 Phase 2 pairs re-labeled in Phase 3), scores are preserved side-by-side:

| Metric | Value | Notes |
|:---|:---:|:---|
| Total Dual-Labeled Pairs | 717 | Evaluated across both phases |
| Shared Pair IDs in Both Pair Files | 64 | Overlap across phase2_pairs and phase3_pairs |
| Phase 2 Pairs Re-labeled in Phase 3 | 653 | Mined in Phase 2, re-scored in Phase 3 run |
| Pairs with Conflicting Scores | 155 | At least one score dimension differed |
| Max Absolute Skills Delta | 37 pts | Phase 3 vs Phase 2 |
| Max Absolute Composite Delta | 18 pts | Phase 3 vs Phase 2 |
| Overqualified Flag Agreement | 717 / 717 | 100% agreement |

Both sets of labels are retained without automatic override, preventing loss of provenance.

### 4.4 Gold Labels Triage (`interim_gold_labels.parquet`)
- **Total gold label rows**: 108
- **Population A (48 records)**: Contains `reasoning` text; `provenance_class = 'unverified_legacy'`; `review_status = 'unverified'`. Held separate.
- **Population B (60 records)**: Matches Phase 2/3 LLM schema; `provenance_class = 'llm_heuristic'`; `review_status = 'pending'`. Disqualified from benchmarks.
- **`is_ground_truth`**: **False** for all 108 records.

---

## 5. Automated Validation Invariant Summary

| Validation Invariant | Expected Value | Actual Value | Status |
|:---|:---:|:---:|:---:|
| Job raw row count preservation | 2500 | 2500 | [PASS] PASS |
| Unique clean job postings | 2471 | 2471 | [PASS] PASS |
| Duplicate suppressed job rows | 29 | 29 | [PASS] PASS |
| Job dedup audit total records | 58 | 58 | [PASS] PASS |
| Candidate profile count preservation | 640 | 640 | [PASS] PASS |
| Candidate profile ID uniqueness | 640 | 640 | [PASS] PASS |
| Pairs row count preservation | 10000 | 10000 | [PASS] PASS |
| Pairs candidate referential integrity | 10000 | 10000 | [PASS] PASS |
| Pairs job referential integrity | 10000 | 10000 | [PASS] PASS |
| Cross-phase pair ID overlap | 65 | 65 | [PASS] PASS |
| Phase 2 label count preservation | 4945 | 4945 | [PASS] PASS |
| Phase 3 label count preservation | 22465 | 22465 | [PASS] PASS |
| Phase 3 orphan quarantine count | 16828 | 16828 | [PASS] PASS |
| Dual-labeled pair overlap total | 717 | 717 | [PASS] PASS |
| Shared pair IDs dual-labeled | 64 | 64 | [PASS] PASS |
| Gold label total count preservation | 108 | 108 | [PASS] PASS |
| Gold label ground truth governance | 0 | 0 | [PASS] PASS |

---

## 6. Generated Interim Artifacts Directory

| File Path | Format | Record Count | Purpose |
|:---|:---:|:---:|:---|
| [`data/interim/source_manifest.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/source_manifest.json) | JSON | 8 files | Cryptographic SHA-256 ingestion audit |
| [`data/interim/interim_jobs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_jobs.parquet) | Parquet | 2,500 | Normalized jobs with `dedup_status` |
| [`data/interim/job_dedup_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/job_dedup_audit.parquet) | Parquet | 58 | Exact duplicate audit table |
| [`data/interim/interim_profiles.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_profiles.parquet) | Parquet | 640 | Normalized candidate profiles |
| [`data/interim/interim_pairs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_pairs.parquet) | Parquet | 10,000 | Candidate–Job pairs with FK validation |
| [`data/interim/interim_labels_phase2.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_labels_phase2.parquet) | Parquet | 4,945 | Phase 2 supervisory labels |
| [`data/interim/interim_labels_phase3.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_labels_phase3.parquet) | Parquet | 22,465 | Phase 3 supervisory labels with linkage |
| [`data/interim/quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet) | Parquet | 16,828 | Quarantined orphan Phase 3 labels |
| [`data/interim/reconciliation_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/reconciliation_audit.parquet) | Parquet | 717 | Side-by-side cross-phase label diffs |
| [`data/interim/interim_gold_labels.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_gold_labels.parquet) | Parquet | 108 | Segregated Pop A / Pop B gold labels |
| [`data/interim/pipeline_metrics.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/pipeline_metrics.json) | JSON | Metrics dict | Machine-readable validation metrics |

---

## 7. Unresolved Issues & Recommendations for Phase 4

1. **Missing Candidate Profiles Batch (IDs 311–510)**: 200 profile definitions are absent from `synthetic_profiles.json`. 798 quarantined orphan labels reference these missing IDs. If the missing profile file is recovered, these records can be unquarantined.
2. **Label Score Reconciliation Strategy**: Phase 2 and Phase 3 yield up to a 20-point difference in skill overlap for identical pairs. In Phase 4, an explicit feature merge policy (such as feature averaging or taking the later run with a delta feature) must be formalized before feature matrix construction.
3. **Gold Label Verification**: Population A remains unverified. We recommend conducting human adjudication on a sample of 100 pairs from `interim_pairs.parquet` to establish a true ground-truth evaluation set.