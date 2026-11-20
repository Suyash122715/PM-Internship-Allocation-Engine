# Research Boundaries, Data Limitations & Ethical Safeguards
> **Document**: `LIMITATIONS.md`  
> **Status**: Comprehensive Transparency & Limitations Record  
> **Project**: SIH25033 — AI-Based Smart Allocation Engine for PMIS

---

## 1. Weak Supervision & Label Caveats

### 1.1 No Human-Verified Ground Truth
- 100% of the 34,865 canonical labels in `compatibility_labels.parquet` have `is_ground_truth = False`.
- The dataset comprises:
  - 25,000 labels (71.7%) generated via a deterministic synthetic rubric (`synthetic_pmis`).
  - 9,865 labels (28.3%) generated via LLM prompt heuristics (`llm_heuristic`).
- **Research Boundary**: Achieving low RMSE or high NDCG on the validation set demonstrates that the ML model can learn the heuristic/synthetic scoring rules. **It does not validate real-world employer hiring accuracy, candidate workplace competence, or long-term internship completion.**

### 1.2 Future Gold-Standard Target
- Establishing a true empirical benchmark requires executing the double-blind human adjudication protocol specified in [`docs/phase4_decisions_and_annotation_protocol.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/phase4_decisions_and_annotation_protocol.md) across 250 stratified pairs with inter-rater reliability metrics ($\kappa_w \ge 0.70$). Until this is completed, all ML accuracy claims must remain bounded.

---

## 2. Synthetic Data Characteristics

- Synthetic candidate profiles (5,100 records) were generated using parametric statistical distributions (log-normal income, demographic proportions reflecting national census targets, Dirichlet sector shares).
- While realistic and strictly calibrated to GoI PMIS pilot guidelines (PIB Oct 2024), synthetic candidates do not represent living individuals or actual government database entries.

---

## 3. Quota & Affirmative Action Assumptions

### 3.1 Policy Flexibility vs Constitutional Mandates
- Under Indian law, private corporate sector internships under PMIS are CSR-partnered opportunities. As confirmed by parliamentary replies, constitutional reservations under Articles 15/16 do not apply as rigid individual plant quotas on private firms.
- Quotas for SC, ST, OBC, EWS, PwD, and Women are implemented as **configurable centralized policy targets** in `allocation_scenarios.parquet`.
- Changing the scenario parameters alters the allocation outcome; no specific quota percentage should be represented as an immutable legal fact across all private participants.

### 3.2 Case B (Vacancy Conversion) Trade-offs
- Converting unfilled reserved category seats into General/Open seats prevents seat wastage (deadweight loss).
- However, aggressive de-reservation may reduce representation in regions with low applicant density. The engine mitigates this by requiring explicit policy activation and logging full audit trails for every converted seat.

---

## 4. Matching Algorithm Assumptions & Stability Boundaries

### 4.1 Two-Sided Preference Integrity
- Candidates submit up to 5 preferred internships. If a candidate lists fewer than 5 or restricts choices to over-subscribed listings, they risk remaining unmatched even if qualified for other available seats.
- The matching engine does **not** force unranked internships onto candidates without explicit policy override.

### 4.2 Stability Under Quota Constraints
- In standard Gale-Shapley without capacity or affirmative action compartments, Deferred Acceptance guarantees candidate-optimal stable matching.
- When category quotas, horizontal reservations, and vacancy conversions are introduced, stability must be evaluated strictly against the **internship's quota-constrained choice function**. Standard rural-hospital stability theorems require responsive preferences; our implementation verifies blocking pairs dynamically against the exact policy choice function.

---

## 5. Algorithmic Fairness & Bias Mitigation

1. **Demographic Blindness in Compatibility**: Features describing caste, gender, disability, or family background are barred from ML scoring to ensure that predicted suitability reflects solely competence, qualifications, and logistics.
2. **Deterministic Tie-Breaking**: All tie-breaking uses pre-committed, auditable cryptographic hashing ($\text{CRC32}$) to prevent subjective tampering or favoritism.
3. **Auditability**: Every allocation, displacement, rejection, and de-reservation event produces an immutable structured decision log for administrative review.
