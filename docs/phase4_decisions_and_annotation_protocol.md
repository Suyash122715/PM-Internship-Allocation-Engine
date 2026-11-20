# Phase 4 Data Governance Decisions & Human Annotation Protocol

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_decisions_and_annotation_protocol.md`  
> **Status**: Approved Architectural Decisions & Protocol Specification (Step 2 Deliverable)  
> **Date**: 2026-10-13  
> **Auditors**: AI Architecture & Data Engineering Pair  

---

## 1. Resolution of Outstanding Data Decision A: Human-Verified Labels

### 1.1 Audit Findings & Status of Legacy 108 Gold Labels
The audit conducted in [`docs/dataset_provenance_report.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_provenance_report.md) revealed that the 108 records in `data/raw/role_radar/gold_labels.json` consist of two distinct, unverified populations:
1. **Population A (48 records)**: Contains a telegraphic `reasoning` field, but **completely lacks** `label_source`, annotator identifiers, or review logs. While the concise style could reflect expert authoring, it is equally consistent with a structured LLM output template. Human origin cannot be confirmed from the file contents.
2. **Population B (60 records)**: Has `review_status = "pending"`, and matches the exact field schema of the Phase 2/3 LLM-generated label pipeline (`matches`, `gaps`, `job_family`, `strategy`). It is explicitly unreviewed.

### 1.2 Binding Governance Decisions on Existing Gold Labels
* **Decision A-1 (Preservation of Provenance)**:
  * Population A is classified as `provenance_class = 'unverified_legacy'` and `review_status = 'unverified'`.
  * Population B is classified as `provenance_class = 'llm_heuristic'` and `review_status = 'pending'`.
* **Decision A-2 (Ground Truth Prohibition)**:
  * In the canonical dataset, `is_ground_truth` is strictly set to **`False`** for all 108 legacy records.
  * No pending or unverified label will be relabeled as human-verified.
  * No human annotations will be fabricated or simulated.
* **Decision A-3 (Exclusion from Model Benchmark Scoring)**:
  * Model evaluation routines must **never** report predictive accuracy or test ROC-AUC/NDCG against these legacy records under the claim that they constitute ground-truth human judgments.
  * The target of 200–300 human-verified pairs documented in planning reports is treated as a **future milestone target**, not as completed work.

---

### 1.3 Reproducible Human-Adjudicated Benchmark Annotation Protocol

To establish a certified gold standard evaluation set in the future, the following protocol must be executed:

```mermaid
flowchart TD
    PairPool[Canonical Active Pairs: ~35,000] --> SampleStrat[Stratified Sampling: 250 Candidate-Internship Pairs]
    SampleStrat --> SplitPair[Double-Blind Pair Assignment]
    SplitPair --> AnnA[Expert Annotator A]
    SplitPair --> AnnB[Expert Annotator B]
    AnnA --> InterRater[Inter-Rater Agreement: Cohen Kappa & ICC]
    AnnB --> InterRater
    InterRater --> DisagreeCheck{Discrepancy > 15 pts on Composite?}
    DisagreeCheck -->|Yes| AdjPanel[Senior Adjudication Panel Sign-off]
    DisagreeCheck -->|No| Consensus[Averaged Consensus Score]
    AdjPanel --> GoldStore["canonical_compatibility_labels<br/>(provenance_class = 'human_verified', is_ground_truth = True)"]
    Consensus --> GoldStore
    GoldStore --> TestSplit[Isolated into Test Split: Zero Exposure to Training]
```

#### Step 1: Stratified Sampling Plan ($N = 250$ Pairs)
To ensure the gold benchmark covers the entire decision boundary, pairs will be sampled across four mutually exclusive strata:
* **Stratum 1 — High-Affinity Plausible Matches (30%, $n=75$)**: Pairs where candidate meets education floor, has $\ge 50\%$ skill overlap, and matching role family.
* **Stratum 2 — Subtle Hard Negatives (35%, $n=88$)**: Pairs where role family matches, but candidate is missing 1 critical mandatory skill, fails minimum education tier by 1 step, or has an unviable geographic commute.
* **Stratum 3 — Borderline Ambiguous Cases (20%, $n=50$)**: Candidates who are overqualified, transitioning across adjacent role families (e.g., IT Support to Junior Data), or possessing non-traditional vocational certifications.
* **Stratum 4 — Clear Non-Matches (15%, $n=37$)**: Disjoint role families and skills to verify baseline floor calibration.

#### Step 2: Scoring Rubric for Human Annotators
Annotators independently rate each candidate–internship pair across four granular dimensions (0–100 integer scale):
1. **Technical & Practical Skills Match ($S_{\text{skills}} \in [0, 100]$)**:
   * $90-100$: Candidate possesses all mandatory prerequisites and at least one preferred skill.
   * $70-89$: Candidate possesses core mandatory skills; minor peripheral gaps trainable within 2 weeks.
   * $40-69$: Partial match; candidate possesses basic related skills but lacks key tools.
   * $0-39$: Severe skill deficit; candidate cannot perform core tasks without extensive retraining.
2. **Educational & Formal Qualification Match ($S_{\text{edu}} \in [0, 100]$)**:
   * $100$: Exact educational tier match (e.g., ITI Fitter certificate for Machine Shop trainee).
   * $85-90$: Candidate is 1 tier above requirement, still well-suited for entry-level learning.
   * $60-70$: Candidate is significantly overqualified (e.g., B.Tech applying for 10th-pass retail clerk); flag `overqualified = True`.
   * $0$: Candidate fails the non-negotiable minimum education floor (hard veto).
3. **Geographic & Operational Practicality ($S_{\text{loc}} \in [0, 100]$)**:
   * $100$: Same district; daily commute feasible.
   * $80$: Same state, adjacent district; short commute or candidate willing to relocate.
   * $40$: Interstate; candidate explicitly willing to relocate but stipend (₹5,000) may create financial strain without company hostel support.
   * $0$: Interstate and candidate explicitly unwilling to relocate.
4. **Overall Allocation Suitability ($S_{\text{composite}} \in [0, 100]$)**:
   * Holistic judgment of whether an allocation officer should recommend this placement.

#### Step 3: Inter-Annotator Agreement & Disagreement Resolution
* Each pair is independently assessed by **two double-blind domain evaluators**.
* Inter-annotator reliability is quantified using **Cohen's Weighted Kappa ($\kappa_w$)** and **Intraclass Correlation Coefficient (ICC)**. Target threshold: $\kappa_w \ge 0.70$.
* If annotators diverge by $\le 15$ points on the composite score, the canonical score is the arithmetic mean.
* If annotators diverge by $> 15$ points, or disagree on hard eligibility, the pair is escalated to a **Senior Domain Adjudicator** for binding sign-off with a written justification.

#### Step 4: Strict Train/Test Separation
* 100% of human-verified gold pairs are partitioned into the **Test Split**.
* They are strictly quarantined from training routines to prevent evaluation data leakage.

---

## 2. Resolution of Outstanding Data Decision B: Orphaned Phase 3 Labels

### 2.1 Audit Findings & Traceability
Investigation in Phase 1B and Phase 3 confirmed that **16,828 records** in `data/raw/role_radar/phase3_labels.json` have no corresponding pair record in `phase3_pairs.json` or `phase2_pairs.json`:
* All 16,828 records contain valid composite pair IDs of the form `{profile_id}_{job_id}`.
* 100% of the embedded `job_id` values exist in `scraped_jobs.json`.
* 16,030 records reference valid profile IDs present in `synthetic_profiles.json` (IDs 1–200 and 511–840).
* 798 records reference 165 missing profile IDs in the observed gap of profiles 311–510.

### 2.2 Binding Governance Decisions on Quarantined Orphans
* **Decision B-1 (Zero Silent Deletion)**:
  * In strict compliance with the Data Source Policy, the 16,828 records will **never be silently deleted or dropped**.
  * They remain safely quarantined in [`data/interim/quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet) with complete source scores, matches, gaps, and quarantine reasons.
* **Decision B-2 (No Hallucinated Upstream Entities)**:
  * We will **NOT** fabricate candidate profiles (for IDs 311–510) or synthesize fictitious pair records merely to force foreign-key constraints to pass.
* **Decision B-3 (Strict Exclusion from Canonical Active Tables)**:
  * The canonical active tables (`candidate_internship_pairs`, `compatibility_labels`) strictly exclude all 16,828 orphaned records.
  * Every record in canonical `compatibility_labels` has an exact 1:1 foreign-key match to an active row in `candidate_internship_pairs`.
* **Decision B-4 (Recovery Condition)**:
  * If the upstream dataset originator provides the missing profile batch file (`synthetic_profiles_batch2.json`) and the missing pairing definitions, an audited un-quarantine script will be authored to promote them into canonical tables. Until that event, they remain quarantined.

---

## 3. Resolution of Outstanding Data Decision C: Quota & Allocation Granularity

### 3.1 Statutory Boundary vs Optimization Assumption
* `[STATUTORY]` **Verified Scheme Requirement**: Under the PM Internship Scheme, candidate eligibility criteria (age 21–24, family income $\le$ ₹8L, no permanent government employee in family, no premier institute degrees) are **hard statutory requirements**. Maximum allocation is strictly **1 internship per candidate**.
* `[ASSUMED]` **Unverified Legal Scope**: There is no authoritative government document establishing that constitutional reservation quotas (Articles 15/16) apply as rigid, mandatory hiring quotas on private participating corporate employers at the individual plant level. Rather, affirmative action operates in the centralized allocation engine to ensure demographic and geographic diversity.

### 3.2 Conceptual Distinction of System Constraints
To prevent conflation, the allocation architecture enforces a strict separation among four constraint layers:

```
Allocation Engine Constraint Architecture
  ├── Layer 1: Statutory Eligibility (Hard Disqualification)
  │     └── Candidate must be 21-24, income <= 8L, no govt family, no premier degree.
  ├── Layer 2: Corporate Vetoes (Hard Disqualification)
  │     └── Educational floor, mandatory local language fluency, physical relocation veto.
  ├── Layer 3: Physical Capacity Caps (Hard Upper Bound)
  │     └── Number of matched candidates cannot exceed opening capacity C_j.
  └── Layer 4: Affirmative Action Quotas (Configurable Optimization Objective / Constraint)
        └── Demographic shares (SC/ST/OBC/EWS/PwD/Women/Aspirational Districts)
            enforced at a configurable allocation scope.
```

### 3.3 Configurable Allocation Scope
In `allocation_scenarios`, the allocation scope is controlled by the configurable parameter `allocation_scope`:
1. **Scope A (`allocation_scope = 'national_enterprise'`)**:
   * Quotas are evaluated across the entire national intake of a participating corporate group (e.g., Tata Motors Pan-India intake of 200 interns).
   * Highly flexible; permits placing candidates across state lines where candidates express willingness to relocate.
2. **Scope B (`allocation_scope = 'location_plant'`)**:
   * Quotas and capacity limits are enforced strictly at the physical workplace / plant level (e.g., Tata Motors Pune Manufacturing Plant, 10 openings).
   * Guarantees localized representation but can lead to unfulfilled quotas if local candidate demographics are skewed.

### 3.4 Mathematical Feasibility Validation
For every scenario fixture generated in `allocation_scenarios`, the build pipeline validates that the constraints are mathematically feasible:
1. **Capacity Feasibility**: $\sum_j C_j \ge \text{Target Allocations}$.
2. **Quota Feasibility**: For any reserved category $k$, the total reserved seats across all participating internships cannot exceed the total number of eligible, qualified applicants belonging to category $k$:
   $$\text{ReservedSeats}_k \le \sum_{i \in \text{Candidates}_k} \mathbf{1}(\text{Candidate } i \text{ is eligible for at least 1 opening})$$
3. **De-reservation Policy**: If a scenario has fewer eligible category applicants than quota seats, unfulfilled quota seats transition to open/unreserved category to avoid artificial deadweight loss, logging an affirmative action shortfall metric.
