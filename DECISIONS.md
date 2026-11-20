# Architectural Decision Records (ADRs)
> **Document**: `DECISIONS.md`  
> **Status**: Approved Architectural Decisions  
> **Project**: SIH25033 — AI-Based Smart Allocation Engine for PMIS

---

### ADR-01: Immutable Raw Data & Quarantined Phase 3 Orphans
* **Context**: Historical Phase 3 dataset contained 16,828 label records referencing missing candidate profile IDs (311–510) and unindexed pairs.
* **Decision**: All 8 raw source files remain 100% immutable and bitwise verified with SHA-256 digests. The 16,828 orphaned records are preserved in `data/interim/quarantine_phase3_orphans.parquet`. They are never silently deleted and never promoted to canonical active tables.
* **Status**: Implemented & Audited (Gate QG-02, QG-10 passed).

---

### ADR-02: Strict Rejection of False Ground-Truth Claims
* **Context**: Legacy files labeled 108 records as "gold labels". An independent audit showed 48 lacked provenance logs and 60 had `review_status = "pending"`.
* **Decision**: All 34,865 canonical labels are classified as weak supervisory signals (`synthetic_pmis` or `llm_heuristic`) with `is_ground_truth = False`. No pending or synthetic record may be claimed as human ground truth.
* **Status**: Implemented & Audited (Gate QG-04, QG-05 passed).

---

### ADR-03: Candidate-Level Disjoint Split Strategy
* **Context**: Random pair-level splitting causes data leakage when the same candidate appears in both training and test partitions.
* **Decision**: All pairs associated with a specific candidate are assigned to exactly one partition using deterministic CRC32 hashing on `candidate_id` ($\text{CRC32} \pmod{100}$). This guarantees 0 candidate overlap between Train, Validation, and Test.
* **Status**: Implemented & Audited (Gate QG-07 passed).

---

### ADR-04: Decoupling Hard Statutory Eligibility from Compatibility Scoring
* **Context**: Conflating statutory eligibility (e.g., age 21–24, family income $\le$ ₹8L, premier institute exclusions) with soft machine learning compatibility scores risks allocating ineligible candidates or distorting score calibration.
* **Decision**: Statutory rules and corporate vetoes are enforced as deterministic hard disqualification filters prior to and within the allocation matching rounds. The ML model predicts soft suitability independently of statutory pass/fail status.
* **Status**: Approved Architecture.

---

### ADR-05: Strict Exclusion of Protected Demographic Attributes from ML Features
* **Context**: Including candidate caste, gender, religion, or disability status in the ML feature matrix allows the model to encode demographic proxies into compatibility scores.
* **Decision**: Protected demographic fields are strictly stripped from the feature pipeline. Compatibility scoring evaluates exclusively merit, technical skills, education tier, and geographic feasibility. Affirmative action is handled solely in the constrained allocation layer.
* **Status**: Implemented & Audited (Gate QG-06 passed).

---

### ADR-06: Parameterized Policy Modeling for Affirmative Action
* **Context**: Parliamentary replies and official guidelines confirm that constitutional private-sector hiring quotas are not rigid individual plant mandates under PMIS; the centralized portal applies affirmative diversity tools.
* **Decision**: Quotas (SC, ST, OBC, EWS, PwD, Women) and geographic priorities are modeled as configurable policy parameters within `allocation_scenarios.parquet` rather than hardcoded universal constants.
* **Status**: Implemented & Audited (Gate QG-06, QG-08 passed).

---

### ADR-07: Selection of Candidate-Proposing Deferred Acceptance (DA)
* **Context**: PMIS requires a stable, manipulation-proof, two-sided matching mechanism that respects both candidate preferences (top 5 choices) and employer requirements without creating unjustified envy.
* **Decision**: Implement a multi-seat candidate-proposing Gale-Shapley Deferred Acceptance algorithm extended with category compartments, Case B vacancy conversion, and Case C deterministic displacement.
* **Status**: Approved Core Algorithm.

---

### ADR-08: Separation of SHAP Explainability from Allocation Explainability
* **Context**: SHAP explains why an ML model assigned an 85% compatibility score to a candidate-internship pair. It cannot explain why the candidate was allocated, rejected, or displaced during multi-round Deferred Acceptance.
* **Decision**: Maintain two separate explanation mechanisms:
  1. **TreeSHAP**: Feature attributions for the compatibility score $S_{ij}$.
  2. **Allocation Decision Explainer**: Transparent log recording preference rank, category seat assignment, capacity limits, and displacement events.
* **Status**: Approved Architecture.
