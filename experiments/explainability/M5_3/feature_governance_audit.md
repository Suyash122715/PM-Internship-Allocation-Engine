# PMIS M5.3 — Feature Governance & Potential Proxy Risk Audit

> **Document ID**: `experiments/explainability/M5_3/feature_governance_audit.md`  
> **Milestone**: M5.3 (Model Explainability & Feature Governance)  
> **Model Evaluated**: EXP-09 (CatBoost Regressor, LLM Down-Weight $w_{\text{LLM}}=0.25$)  
> **Dataset**: Canonical Validation Partition ($N=4,988$)  
> **Date**: November 2026  

---

## 1. Feature Classification Taxonomy

All 12 approved features evaluated by `EXP-09` are classified according to their operational and normative role:

| Feature Name | Feature Category | Direct / Proxy Role | Mean |SHAP| (pts) | Importance Share (%) | Normative Justification & Risk Classification |
|---|---|---|---|---|---|
| `skill_overlap_ratio` | Direct Compatibility Signal | Direct Skill Fit | $8.54$ | $27.61\%$ | Core matching objective; primary signal of technical task readiness. Low legal risk. |
| `is_education_eligible` | Eligibility / Constraint Signal | Structural Prerequisite | $4.41$ | $14.26\%$ | Academic credential qualification gate; prevents invalid allocations. Low legal risk. |
| `education_tier_delta` | Administrative / Contextual | Institutional Alignment | $4.30$ | $13.91\%$ | Measures institution tier match. Moderate risk: must not proxy for socioeconomic status. |
| `is_role_family_match` | Direct Compatibility Signal | Functional Domain Fit | $3.93$ | $12.72\%$ | Aligns candidate background with internship role domain. Low legal risk. |
| `willing_to_relocate` | Contextual / Geographic Signal | Mobility Indicator | $3.50$ | $11.33\%$ | Mitigates geographic mismatch penalties when distance is large. Low legal risk. |
| `is_same_state` | Geographic Signal | Macro-Regional Proximity | $1.99$ | $6.42\%$ | State domicile match. Important for regional affirmative access. Low risk. |
| `is_same_district` | Geographic Signal | Micro-Local Proximity | $1.73$ | $5.58\%$ | Aspirational district match. Essential for local internship schemes. Low risk. |
| `experience_months` | Administrative Signal | Prior Work Exposure | $1.54$ | $4.97\%$ | Candidate experience. Moderate risk: not in synthetic rubric, learned from LLM cohort. |
| `location_distance_km` | Geographic Signal | Continuous Distance | $0.94$ | $3.03\%$ | Physical distance penalty. Interacts heavily with relocation willingness. Low risk. |
| `gpa_or_percentage` | Direct Academic Signal | Academic Merit | $0.02$ | $0.08\%$ | Minor linear score adjustment. Low risk; negligible model reliance. |
| `is_remote` | Contextual Work Signal | Workplace Mode | $0.02$ | $0.06\%$ | Negligible reliance; remote opportunities remain rare in PMIS data. Low risk. |
| `total_openings` | Market / Capacity Signal | Supply Context | $0.01$ | $0.02\%$ | Strictly non-distorting; model does not bias towards high-capacity roles. Clean. |

---

## 2. In-Depth Feature Governance Findings

### 2.1 The Role of `total_openings` (Capacity Neutrality)
- `total_openings` has virtually **zero predictive importance** (Mean |SHAP| $= 0.0074$ pts, $0.02\%$ share).
- **Audit Conclusion**: The compatibility score reflects pure candidate-internship suitability, uncorrupted by enterprise vacancy size. Capacity constraints are handled strictly by the Gale-Shapley matching engine quotas in M3.2, not by the compatibility model.

### 2.2 Education Eligibility: Gating Signal vs Hard Gate
- `is_education_eligible` contributes an average of $4.41$ score points ($14.26\%$ share).
- When a candidate is ineligible (`is_education_eligible = 0`), SHAP value drops sharply by $-4.35$ to $-5.10$ points.
- **Audit Finding**: In tree regression, education eligibility functions as a strong downward score penalty, not a hard mathematical zero. Hard prerequisite enforcement is guaranteed by the pre-allocation feasibility filter in M3.2 (`QG-08`), ensuring ineligible pairs are vetoed before matching.

### 2.3 Geographic Dynamics and Relocation Interaction
- Geographic features (`location_distance_km`, `is_same_district`, `is_same_state`, `willing_to_relocate`) collectively account for **$26.36\%$ of total model attribution**.
- `willing_to_relocate` strongly offsets distance penalties (interaction strength $0.54$ with same-district and $0.33$ with same-state).
- Candidates unwilling to relocate incur up to a $-3.8$ point penalty when distance exceeds $500\text{ km}$, whereas willing candidates incur near-zero distance penalties.

### 2.4 The `experience_months` Provenance Artifact
- `experience_months` accounts for $4.97\%$ of total importance (Mean |SHAP| $= 1.54$ pts).
- **Crucial Provenance Insight**: In the synthetic PMIS generation formula, `experience_months` had an explicit weight of $0.00$. However, in the LLM heuristic cohort, prompts rewarded candidates with prior internship experience.
- When LLM weight was down-weighted from $1.00$ (`EXP-03`) to $0.25$ (`EXP-09`), the mean |SHAP| of `experience_months` dropped from $2.26$ to $1.54$ points ($31.9\%$ reduction, falling from rank 6 to rank 8). This demonstrates that down-weighting the LLM cohort successfully suppressed this unverified heuristic signal.

---

## 3. Protected Demographic Exclusion & Fairness Affirmation

1. **Zero Protected Demographics**: Caste, religion, gender, parental income, and government family background remain **100% excluded from model inputs**.
2. **Epistemic Fairness Non-Proof**: The absence of protected demographic inputs does **NOT** guarantee demographic parity. Sociodemographic proxies (e.g. college tier, rural vs urban district proximity) can induce disparate allocation rates.
3. **Downstream Audit Requirement**: Affirmative action compliance (such as representation across reserved categories) must be audited directly on the Gale-Shapley matching outputs in Milestone M6, where explicit affirmative action quotas $\tau_{cj}$ are enforced.
