# PMIS — Standardized Allocation Scenarios Specification
**AI-Based Smart Allocation Engine for PM Internship Scheme (SIH25033)**  
**Document ID:** `PMIS-DOC-ALLOC-SCENARIOS-01`  

---

## 1. Overview of Canonical Benchmark Scenarios

The allocation engine is evaluated against 5 canonical scenarios defined in `data/processed/canonical/allocation_scenarios.parquet`:

| Scenario ID | Scenario Name | Candidates ($N$) | Vacancies ($M$) | Social Quotas | Gender Quotas | District Priority | Cutoff Score | Objective Weights ($w_{\text{comp}}, w_{\text{div}}, w_{\text{pref}}$) |
|:---|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `pmis_scen_national_pilot` | **National Pilot Balanced Cohort** | 500 | 200 | True | True | True | 50.0 | $(0.50, 0.30, 0.20)$ |
| `pmis_scen_aspirational_stress` | **Aspirational District Stress Test** | 500 | 150 | True | True | True | 45.0 | $(0.40, 0.45, 0.15)$ |
| `pmis_scen_quota_saturation` | **Affirmative Quota Saturation Test** | 600 | 250 | True | True | False | 50.0 | $(0.45, 0.40, 0.15)$ |
| `pmis_scen_location_plant_scope` | **Local Plant Level Allocation Test** | 400 | 120 | True | False | True | 50.0 | $(0.60, 0.20, 0.20)$ |
| `pmis_scen_edge_case_ineligibility`| **Edge Case Veto & Filter Test** | 100 | 50 | False | False | False | 50.0 | $(0.80, 0.10, 0.10)$ |

---

## 2. Detailed Scenario Profiles

### Scenario 1: `pmis_scen_national_pilot`
- **Objective**: Standard balanced pilot cohort across India's top 500 participating companies.
- **Characteristics**: Enforces social category quotas, gender reservation (33% women target), and Aspirational District weighting.
- **Target Metrics**: Zero capacity or eligibility violations, high candidate welfare (average preference rank $\le 2.0$), 100% quota compliance where candidate supply permits.

### Scenario 2: `pmis_scen_aspirational_stress`
- **Objective**: Stress-tests affirmative geographic distribution towards India's 112 Aspirational Districts.
- **Characteristics**: Diversity weight elevated to $0.45$, cutoff lowered to $45.0$.
- **Target Metrics**: Measures the proportion of allocated candidates from Aspirational Districts vs standard cohorts.

### Scenario 3: `pmis_scen_quota_saturation`
- **Objective**: Evaluates behavior when certain reserved categories have high competition while others have low application counts.
- **Characteristics**: 600 candidates for 250 seats; exercises Case B (de-reservation) and Case C (displacement).

### Scenario 4: `pmis_scen_location_plant_scope`
- **Objective**: Simulates manufacturing and industrial plant postings where local commuting and district proximity dominate.
- **Characteristics**: High compatibility weight ($0.60$), strict district priority.

### Scenario 5: `pmis_scen_edge_case_ineligibility`
- **Objective**: Tests system security against statutory violations and hard vetoes.
- **Characteristics**: Cohort intentionally injected with ineligible candidates (e.g., IIT degree, income ₹12L, govt family member).
- **Target Metrics**: 100% rejection rate for all statutorily ineligible applicants.
