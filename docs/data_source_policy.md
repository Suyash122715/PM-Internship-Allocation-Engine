# Data Source & Provenance Policy — PMIS Smart Allocation Engine

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Status**: Governance & Source-Selection Standard (Phase 2)  
> **Document Version**: 1.0.0  
> **Audience**: ML Researchers, Data Engineers, Quality Assurance Auditors  

---

## 1. Executive Summary & Core Principles

The Prime Minister's Internship Scheme (PMIS) smart allocation engine relies on a **hybrid data strategy**:
1. **Real-world job descriptions** (scraped industry requirements).
2. **Existing candidate–job matching datasets** (Role Radar legacy pairs and labels).
3. **Controlled synthetic PMIS data** (statutory affirmative action, demographic, and educational profiles).

Because raw source data originates from different generation runs with varying degrees of automation, this policy establishes **strict governance rules** to prevent unverified labels from contaminating evaluation benchmarks or corrupting model training.

### Core Policy Principles:
* **Principle 1 — Non-Destructive Ingestion**: Never modify, overwrite, or delete raw source files. All cleanups and reconciliations occur strictly in derived tables (`data/interim/` and `data/processed/`).
* **Principle 2 — Provenance Immutability**: Every row in every table must preserve its origin file, original primary key (`legacy_id`), and generating mechanism (`provenance_class`).
* **Principle 3 — Strict Truth Boundary**: No synthetic, heuristic, or LLM-generated label may ever be tagged `is_ground_truth = True`. Only verified human expert adjudications may serve as gold-standard benchmark labels.
* **Principle 4 — Traceable Quarantine**: Data anomalies (such as orphan labels or unmapped profiles) must not be silently discarded. They must be moved to documented quarantine structures with explicit triage rules.

---

## 2. Taxonomy of Label Provenance Classes

To eliminate ambiguity across legacy and synthetic datasets, every supervisory label is mapped to one of five mutually exclusive **Provenance Classes**:

```mermaid
graph TD
    Raw[Raw Input Data] --> Classify{Provenance Classification}
    Classify -->|Human Signed-off| C1[1. Human-Verified Benchmark]
    Classify -->|LLM Prompted| C2[2. LLM-Generated Heuristic]
    Classify -->|Algorithmic/Rule| C3[3. Algorithmic Heuristic]
    Classify -->|Controlled Generative| C4[4. Synthetic PMIS Native]
    Classify -->|Missing Metadata| C5[5. Unverified / Quarantined]

    C1 -->|Usage| Eval[Primary Test Benchmark]
    C2 -->|Usage| Pretrain[Weak-Supervision Pretraining Only]
    C3 -->|Usage| Feat[Feature Calibration / Cold Start]
    C4 -->|Usage| Sim[Fairness & Quota Stress Testing]
    C5 -->|Usage| Triage[Quarantine: Excluded from Training]
```

### 2.1 Class Definitions & Training Eligibility

| Class ID | Provenance Class Name | Generating Mechanism | Verification Level | Eligible for Training? | Eligible for Benchmark Eval? |
|:---|:---|:---|:---|:---:|:---:|
| `C1` | `human_verified` | Multi-expert adjudication with documented rubric | Verified Human | Yes (Validation / Test) | **Yes (Gold Benchmark)** |
| `C2` | `llm_heuristic` | LLM zero/few-shot prompting (`gemini-2.5-flash-lite`, etc.) | Unreviewed Automated | Yes (Weak Supervised Train) | **No** (Leakage / Hallucination Risk) |
| `C3` | `algorithmic_heuristic` | Deterministic rules (Jaccard skill match, geographic Haversine) | Mathematical Rule | Yes (Feature engineering / Weak Baseline) | **No** |
| `C4` | `synthetic_pmis` | Statistically controlled demographic generation matching Census/PMIS criteria | Calibrated Synthetic | Yes (Constrained Optimization Simulation) | **No** (Synthetic fidelity bounds) |
| `C5` | `unverified_legacy` | Legacy records missing lineage, generator tags, or review sign-off | Unknown / Pending | **No (Held in Quarantine)** | **No** |

---

## 3. Policy on Existing Legacy Files (Phase 1 & 1B Findings)

Based on the verified findings of [`docs/dataset_audit.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_audit.md) and [`docs/dataset_provenance_report.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_provenance_report.md), the following binding rules apply to legacy artifacts:

### 3.1 Policy on `gold_labels.json` (108 Records)

Investigation revealed two mutually exclusive populations in `gold_labels.json`:

1. **Population A (48 records — contains `reasoning`, lacks `review_status`)**:
   * *Status*: Missing `label_source` and annotator metadata. While the compact reasoning suggests structured curation, **human authorship cannot be proven from file contents alone**.
   * *Policy*: Classify as `provenance_class = 'unverified_legacy'`. Set `is_ground_truth = False`.
   * *Action*: Do **not** use Population A as a gold evaluation set until the dataset author provides explicit sign-off logs. Population A may only be utilized as an exploratory case-study pool.

2. **Population B (60 records — contains `review_status: "pending"`)**:
   * *Status*: Confirmed unreviewed. The schema perfectly matches the Phase 2/3 LLM generation pipeline.
   * *Policy*: Classify as `provenance_class = 'llm_heuristic'`. Set `is_ground_truth = False`.
   * *Action*: Disqualify from evaluation benchmarks. If ingested for training, treat strictly as weak supervisory labels alongside Phase 2/3 data.

---

### 3.2 Policy on `phase3_labels.json` and Orphan Records (17,490 Orphans)

Investigation verified that of 22,465 labels in `phase3_labels.json`:
* **4,975** correspond to `phase3_pairs.json`.
* **662** correspond to `phase2_pairs.json`.
* **16,828** have no pair counterpart in either phase, and 165 referenced profile IDs (IDs 312–324, etc.) are missing from `synthetic_profiles.json`.

#### Binding Triage Rules:
1. **Never Silently Discard**: Dropping 17,490 records without traceability violates data integrity.
2. **Matched Phase 3 Subgroup (4,975 rows)**: Merge into canonical `candidate_internship_pairs` and `compatibility_labels` as active training data (`provenance_class = 'llm_heuristic'`).
3. **Phase 2 Overlap Subgroup (662 rows)**: Resolve against Phase 2 records using the **Reconciliation Policy** (§3.3 below).
4. **Unmatched Orphan Subgroup (16,828 rows)**: Route directly into `data/interim/quarantine_phase3_orphans.parquet`.
   * Reconstruct partial pair headers `(profile_id, job_id)` from the composite key string.
   * Tag each with `quarantine_reason = 'missing_pair_definition'` or `'unresolvable_profile_id'`.
   * Keep segregated until missing upstream profile batches (profiles 201–840) are recovered.

---

### 3.3 Policy on Cross-Phase Overlapping Pairs (65 Shared Pair IDs)

65 pair IDs appear in both `phase2_pairs.json` and `phase3_pairs.json`. In the corresponding label files:
* 64 pairs have labels in both files.
* Seniority, domain, and location scores match closely, but `skills` score diverges by up to **20 points** (e.g., `pair_id: 1_linkedin_4374745665`: Phase 2 = 60, Phase 3 = 80).
* This divergence proves non-deterministic LLM re-annotation.

#### Binding Reconciliation Protocol:
To prevent data leakage and label ambiguity during training:
1. **Deduplication Key**: Canonical primary key is `pair_id`. Only **one** canonical label record is permitted in `compatibility_labels`.
2. **Precedence Hierarchy**:
   $$\text{Canonical Label} = \text{Phase 3 Label (Refined Generation Run)}$$
   * Rationale: Phase 3 incorporates explicit `skill_overlap` metadata and represents the latest prompting revision.
3. **Audit Tracking**: The canonical label record must populate:
   * `reconciliation_method = 'phase3_override'`
   * `legacy_scores_diff = {'p2_skills': S2, 'p3_skills': S3, 'delta': S3 - S2}`
4. Both original phase records are archived in `data/interim/cross_phase_audit_trail.json`.

---

### 3.4 Policy on Duplicate Job Records in `scraped_jobs.json` (29 Duplicate IDs)

Investigation verified that exactly 29 job IDs appear in 2 duplicate rows each (58 total rows out of 2,500), and all 29 pairs are **exact 100% character-identical duplicates** caused by scraper pagination overlaps on `2026-05-01`.

#### Binding Deduplication Protocol:
1. **Zero Raw Mutation**: `scraped_jobs.json` remains unaltered.
2. **Canonical Selection**: For each duplicate ID, retain the record with the earliest row index as `dedup_status = 'primary_retained'`.
3. **Duplicate Suppression**: The second occurrence is tagged `dedup_status = 'duplicate_suppressed'` and omitted from canonical `internships`.
4. **Registry Generation**: Publish `data/interim/job_dedup_policy.json` mapping all 2,500 rows to `primary_retained`, `unique`, or `duplicate_suppressed`.
5. Net usable unique scraped internships: **2,471**.

---

## 4. Policy on Controlled Synthetic PMIS Data

Because legacy Role Radar data reflects general tech/corporate hiring and lacks Indian statutory affirmative action dimensions, **controlled synthetic PMIS data** must be generated for the Tier-2 allocation engine.

### 4.1 Strict Constraints on Synthetic Generation
* **Demographic Realism**: Candidate demographic distributions (Social Category: SC 15%, ST 7.5%, OBC 27%, EWS 10%, GEN 40.5%; Gender: ≥33% female; PwD: ≥4%) must be drawn from official Government of India Census and PMIS program benchmarks.
* **Geographic Alignment**: Home districts must align with Census 2011 district directories and the 112 NITI Aayog Aspirational Districts.
* **Separation from ML Test Benchmarks**: Synthetic candidates and internships must **never** be evaluated on ML compatibility models to claim real-world model accuracy. They are strictly reserved for:
  1. Constraint satisfaction testing of the ILP optimizer.
  2. Fairness and quota fulfillment stress tests.
  3. Edge-case robustness analysis (e.g., zero-applicant districts, over-subscribed quotas).

---

## 5. Provenance Governance Checklist

Before any dataset split is accepted for training or evaluation, the Data Pipeline Auditor must verify:

- [ ] Every record in `compatibility_labels` has an assigned `provenance_class`.
- [ ] No label with `provenance_class != 'human_verified'` has `is_ground_truth = True`.
- [ ] No `review_status: 'pending'` record is included in the evaluation benchmark.
- [ ] All 65 cross-phase overlapping pairs are resolved via the explicit precedence policy.
- [ ] All 17,490 orphan Phase 3 labels are safely quarantined with full header traceability.
- [ ] Exactly 29 duplicate job records are suppressed, yielding exactly 2,471 canonical listings.
- [ ] Candidate/Job split hashing guarantees strict zero-leakage between train, validation, and test partitions.
