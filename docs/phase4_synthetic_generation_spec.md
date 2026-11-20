# Phase 4 Specification: Controlled Synthetic PMIS Data Generation & Compatibility Label Governance

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_synthetic_generation_spec.md`  
> **Status**: Implementation-Ready Architectural Specification (Awaiting Approval)  
> **Version**: 1.0.0  
> **Author**: AI Architecture & Data Engineering Pair  

---

## 1. Executive Summary & Foundational Principles

### 1.1 Purpose of Controlled Synthetic Generation
The existing real-world job corpus ([`scraped_jobs.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/raw/role_radar/scraped_jobs.json)) and candidate profile set ([`synthetic_profiles.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/raw/role_radar/synthetic_profiles.json)) capture software engineering, data science, and tech hiring in urban metropolitan centers. They lack the core statutory, economic, and affirmative-action dimensions of the **Prime Minister's Internship Scheme (PMIS)**:
1. **Statutory Age and Family Income Ceilings**: PMIS requires youth aged **21 to 24 years** with annual family income **$\le$ ₹8,00,000**.
2. **Inclusive Educational Tiers**: Unlike corporate tech hiring, PMIS serves **High School (10th Pass), Higher Secondary (12th Pass), ITI Certificate holders, Polytechnic Diploma holders, and General College Graduates (BA, B.Sc, B.Com)** alongside technical graduates.
3. **Statutory Affirmative Action (Quotas)**: Real allocation engines must enforce national reservation quotas (**SC: 15%, ST: 7.5%, OBC-NCL: 27%, EWS: 10%**), horizontal disability reservations (**PwD: 4%**), female inclusion targets (**$\ge$33%**), and affirmative weighting for candidates from **112 NITI Aayog Aspirational Districts**.
4. **Constrained Assignment Dynamics**: Each candidate submits up to **5 ranked preferences**; each corporate partner has finite capacity caps ($C_j$); and strict legal vetoes (e.g., premier institute exclusions, government employee family exclusions) must be satisfied.

To evaluate both the **Tier-1 Pairwise Compatibility ML Model** and the **Tier-2 Constrained Allocation Optimizer**, we design a reproducible, parametric synthetic data generator.

### 1.2 The Tripartite Evidence Boundary
To prevent the fabrication of synthetic artifacts as real data, every parameter and distribution in this generator is strictly segregated into three classes:

```mermaid
graph TD
    Evidence[Parameter Classification] --> E1["Class 1: Empirically Observed Distributions<br/>(Derived from Phase 1-3 Audits)"]
    Evidence --> E2["Class 2: Externally Verified Scheme Rules<br/>(Statutory PMIS / GoI Guidelines)"]
    Evidence --> E3["Class 3: Explicitly Assumed Generation Parameters<br/>(Configurable Simulation Hypotheses)"]

    E1 --> Gen[Parametric Synthetic Data Generator]
    E2 --> Gen
    E3 --> Gen
```

* **Class 1: Empirically Observed Distributions (`[EMPIRICAL]`)**: Quantified patterns measured from the existing audited dataset (e.g., skill overlap ratios, existing tech role family distributions, observed score ranges).
* **Class 2: Externally Verified Scheme Rules (`[STATUTORY]`)**: Hard regulatory criteria promulgated by the Ministry of Corporate Affairs (MCA), Government of India for the PM Internship Scheme (e.g., eligibility windows, stipend formulas, duration, exclusionary vetoes).
* **Class 3: Explicitly Assumed Generation Parameters (`[ASSUMED]`)**: Configurable simulation assumptions used to model missing variables (e.g., applicant preference utility parameters, corporate capacity distributions, regional migration tolerances).

---

## 2. Candidate Profile Generation Specification

### 2.1 Demographic & Affirmative Action Distributions

| Attribute Name | Variable Role | Evidence Class | Distribution / Rule Specification | Configurable Parameter Key |
|:---|:---:|:---:|:---|:---|
| `candidate_id` | `ID` | `[PROPOSED]` | Deterministic UUID: `'pmis_cand_' + md5(seed, index)[:12]` | N/A |
| `age` | `CONSTRAINT` | `[STATUTORY]` | Discrete uniform distribution: $\mathcal{U}\{21, 24\}$ | `candidate.age_min=21`, `candidate.age_max=24` |
| `date_of_birth` | `METADATA` | `[STATUTORY]` | Sampled uniformly across the 4-year calendar range corresponding to the scheme's cutoff | Derived |
| `gender` | `CONSTRAINT` | `[STATUTORY]` | Categorical sampling: Female: 42.0%, Male: 56.0%, Transgender/Non-binary: 2.0% (satisfies $\ge 33\%$ female affirmative threshold) | `candidate.gender_distribution` |
| `social_category` | `CONSTRAINT` | `[STATUTORY]` | Central Reservation Norms: SC: 15.0%, ST: 7.5%, OBC-NCL: 27.0%, EWS: 10.0%, General (GEN): 40.5% | `candidate.social_category_shares` |
| `pwd_status` | `CONSTRAINT` | `[STATUTORY]` | Bernoulli trial: $p = 0.040$ (4.0% benchmark disability requirement under Rights of Persons with Disabilities Act, 2016) | `candidate.pwd_prevalence=0.04` |
| `pwd_type` | `CONSTRAINT` | `[STATUTORY]` | If `pwd_status = True`, categorical: Locomotor (45%), Visual (25%), Hearing (20%), Multiple/Other (10%) | `candidate.pwd_type_distribution` |
| `annual_family_income_inr` | `CONSTRAINT` | `[STATUTORY]` | Truncated log-normal distribution bounded by $[₹40,000, ₹8,00,000]$: $\ln(\text{income}) \sim \mathcal{N}(\mu=12.2, \sigma=0.65)$, capped strictly at statutory ceiling ₹8,00,000 | `candidate.income_ceiling=800000`, `candidate.income_lognormal_mu=12.2` |
| `govt_job_family_member` | `CONSTRAINT` | `[STATUTORY]` | In active applicant pool: $0.0\%$ (statutory disqualifier). In edge-case test cohort: 5.0% to evaluate veto rejection filters | `candidate.govt_job_disqualification_rate=0.0` |
| `rural_background` | `FEATURE` | `[ASSUMED]` | Bernoulli trial: $p = 0.650$ (reflecting rural-to-urban population distribution in India) | `candidate.rural_proportion=0.65` |
| `is_aspirational_district` | `CONSTRAINT` | `[STATUTORY]` | Sampled according to official directory of **112 NITI Aayog Aspirational Districts**; affirmative weighting applied | `candidate.aspirational_district_target_pct=0.20` |

### 2.2 Educational Qualifications & Institutional Tiers

To bridge the gap between pure IT engineers and the true PMIS beneficiary population, educational backgrounds are sampled from six standardized qualification tiers:

```
Educational Qualification Tiers (PMIS Schema)
  ├── Tier 1: 10th_Pass (High School Certificate)              [12.0%]
  ├── Tier 2: 12th_Pass (Higher Secondary / Intermediate)      [18.0%]
  ├── Tier 3: ITI (Vocational Trade Certificate)                [22.0%]
  ├── Tier 4: Polytechnic_Diploma (3-Year Technical Diploma)    [18.0%]
  ├── Tier 5: Graduate_General (BA, B.Sc, B.Com)                [20.0%]
  └── Tier 6: Graduate_Technical (BCA, BBA, B.Tech non-premier) [10.0%]
```

| Educational Level | Sampled Degrees / Trades | Institution Types | Premier Institute Exclusions (`[STATUTORY]`) |
|:---|:---|:---|:---|
| `10th_Pass` | Matriculation State Board, CBSE, ICSE | Govt High School (70%), Rural School (30%) | Complies with PMIS rules |
| `12th_Pass` | Arts, Commerce, Science | Govt Inter College (60%), Aided School (40%) | Complies with PMIS rules |
| `ITI` | Electrician, Fitter, Welder, Machinist, COPA, Turner | Govt ITI (75%), Private ITI (25%) | Complies with PMIS rules |
| `Polytechnic_Diploma` | Mechanical, Civil, Electrical, Automobile, Electronics | State Polytechnic (80%), Private Poly (20%) | Complies with PMIS rules |
| `Graduate_General` | BA (History, Economics), B.Com, B.Sc (Maths, Chemistry) | State University Affiliated, Rural Colleges | Excludes CA, CS, CMA, MBBS, BDS |
| `Graduate_Technical` | BCA, BBA, B.Tech (Tier-2/3 State Colleges), B.Pharm | State Technical Univ, Private Tier-2/3 | **Strict Exclusions**: IIT, IIM, IISER, NIT, IIIT, NLU, MBA |

* `[STATUTORY]` **Statutory Premier Institution Exclusion Rule**: Candidates possessing degrees from Institutes of National Importance (IITs, IIMs, IISERs) or possessing professional post-graduate degrees (MBA, CA, CS, MD/MS) are legally disqualified from PMIS. In the active candidate pool, prevalence of these institutions is strictly **0.0%**. A dedicated edge-case cohort ($N=100$) will contain premier institute markers to verify that the allocation engine enforces this exclusion.

### 2.3 Skill Co-occurrence Graph & Realistic Combinations

In real employment markets, skills are not independent identically distributed draws; they follow rigid educational and domain co-occurrences. We define **Domain Skill Dependency Graphs** across 8 target PMIS operational role families.

```mermaid
graph LR
    subgraph BFSI["BFSI Operational Cluster"]
        B1[Tally ERP] --- B2[MS Excel]
        B2 --- B3[Basic Bookkeeping]
        B3 --- B4[KYC Verification]
        B4 --- B5[Cash Handling]
    end

    subgraph Mfg["Manufacturing & Shopfloor Cluster"]
        M1[Fitter Trade] --- M2[Lathe Operation]
        M2 --- M3[Shopfloor Safety OSHA]
        M3 --- M4[Vernier Caliper Measurement]
        M4 --- M5[Assembly Line Execution]
    end

    subgraph Retail["Retail & Customer Operations"]
        R1[Point of Sale POS] --- R2[Inventory Stocking]
        R2 --- R3[Customer Billing]
        R3 --- R4[Store Counter Assistance]
    end
```

#### Sampling Mechanism for Candidate Skills:
1. Candidate is assigned a primary `educational_level` and a `role_family_preference`.
2. A core skill vector is sampled conditioned on the educational tier:
   * **ITI Fitter / Turner**: `["lathe operation", "fitter assembly", "mechanical measurement", "industrial safety", "blueprint reading"]`.
   * **ITI COPA / Electrician**: `["basic computer operation", "ms office", "wiring maintenance", "hardware troubleshooting"]`.
   * **Polytechnic Mechanical / Auto**: `["cad modeling", "production planning", "preventive maintenance", "quality inspection", "hydraulic systems"]`.
   * **Graduate Commerce (B.Com)**: `["tally", "ms excel", "bank reconciliation", "gst filing basics", "financial accounting", "invoicing"]`.
   * **Graduate General (BA / B.Sc)**: `["data entry", "office administration", "client correspondence", "inventory documentation", "local dialect translation"]`.
   * **Graduate Technical (BCA / B.Tech)**: `["python basics", "sql querying", "web maintenance", "networking basics", "linux operations"]`.
3. Candidate is assigned:
   * 3 to 5 `primary_skills` (high proficiency, directly aligned with education).
   * 2 to 3 `secondary_skills` (basic proficiency).
   * 2 `soft_skills` drawn from `["local language fluency", "customer handling", "teamwork", "punctuality", "verbal communication", "adaptability"]`.

### 2.4 Geographic Domicile, Mobility & Preferences
* `[EMPIRICAL]` Domicile Sampling: Domiciles are sampled across all 28 Indian States and 8 Union Territories using Census 2011 population-weighted proportions.
* `[STATUTORY]` Priority Districts: 112 districts are cross-referenced with the official NITI Aayog Aspirational Districts directory.
* `[ASSUMED]` Relocation Propensity:
  * In the PMIS target demographic (entry-level youth, monthly stipend ₹5,000), physical relocation without accommodation support is financially challenging.
  * $p(\text{willing\_to\_relocate} = \text{True}) = 0.35$ (35% willing to travel out of district/state; 65% strictly prefer home district or adjacent home-state districts).
  * Candidate preferences include:
    * `preferred_locations`: Array of up to 3 preferred districts or `'HOME_DISTRICT_ONLY'` or `'PAN_INDIA'`.

---

## 3. Synthetic Internship Listing Specification

### 3.1 Corporate Partners, Industry Sectors & Capacity Limits

PMIS mandates participation from India's **Top 500 CSR-spending corporations** (under Section 135 of the Companies Act, 2013). Corporate partners represent capital goods, infrastructure, retail, banking, logistics, and automotive sectors.

| Industry Sector | Share of Total Openings (`[ASSUMED]`) | Representative Corporate Archetypes | Typical Internship Role Families |
|:---|:---:|:---|:---|
| **Manufacturing & Engineering** | 25.0% | Tata Motors, Larsen & Toubro, Bharat Forge, Godrej & Boyce | Shopfloor Trainee, Quality Inspector, Machine Operator Apprentice |
| **Banking, Financial Services & Insurance (BFSI)**| 20.0% | HDFC Bank, SBI Life, ICICI Lombard, Bajaj Finance | Branch Operations Trainee, Credit Appraisal Associate, Microfinance Trainee |
| **Retail & Consumer Goods (FMCG)** | 15.0% | Reliance Retail, Titan Company, Hindustan Unilever, DMart | Store Operations Assistant, Inventory Auditor, Counter Sales Associate |
| **Logistics & Supply Chain** | 15.0% | Delhivery, Mahindra Logistics, Blue Dart, Container Corp | Warehouse Associate, Dispatch Coordinator, Inventory Sorter |
| **Automotive & Auto-Components** | 10.0% | Mahindra & Mahindra, Hero MotoCorp, Bajaj Auto | Assembly Line Trainee, Spare Parts Coordinator, Service Advisor Apprentice |
| **IT, Digital Services & BPO** | 8.0% | TCS, Infosys, Wipro, Tech Mahindra | IT Helpdesk Assistant, BPO Voice/Non-Voice Trainee, Data Processing Operator |
| **Healthcare, Pharma & Life Sciences** | 7.0% | Sun Pharma, Apollo Hospitals, Dr. Reddy's Laboratories | Pharmacy Store Assistant, Lab Maintenance Trainee, Hospital Front-Desk Trainee |

### 3.2 Capacity Caps & Stipend Governance
* `[STATUTORY]` **Statutory Stipend**: Standardized across all participating companies:
  * Total Monthly Allowance: **₹5,000 per month**.
  * Disbursement breakdown: **₹4,500** directly disbursed by Central Government via Direct Benefit Transfer (DBT); **₹500** contributed by corporate partner from CSR budget.
  * Incidentals Grant: **₹6,000** one-time grant upon physical onboarding, disbursed by Central Government.
  * Duration: Fixed statutory term of **12 months** (non-renewable under scheme guidelines).
* `[ASSUMED]` **Vacancy Capacities ($C_j$)**:
  * Corporate vacancies per posting are sampled from a right-skewed discrete distribution:
    $$C_j \sim 1 + \text{Poisson}(\lambda=2.2), \quad C_j \in [1, 15]$$
  * Typical capacity: 2 to 4 openings per posting; large factory shopfloor postings may scale up to 15 openings.

### 3.3 Statutory Reservation Allocations per Internship
Under Indian public scheme guidelines, affirmative action targets are operationalized at the scenario or organizational level:
* Vertical Quotas per listing/cohort: SC (15%), ST (7.5%), OBC-NCL (27%), EWS (10%), Open/General (40.5%).
* Horizontal Quotas: Women ($\ge 33\%$), Persons with Benchmark Disabilities ($\ge 4\%$).
* In the canonical `internships` table, each corporate opening records:
  ```json
  "social_category_quotas": {
    "SC": 1,
    "ST": 0,
    "OBC_NCL": 1,
    "EWS": 0,
    "GEN": 2
  }
  ```
  calculated via standard proportional roster apportionment against opening capacity $C_j$.

---

## 4. Preference Formulation & Stable Matching Parameters

```mermaid
graph TD
    Cand[Candidate Pool] --> Pref1[Candidate Utility Function]
    Pref1 --> Rank1[Ranked Preference List: Top 5 Choices]

    Comp[Corporate Partner Pool] --> Pref2[Corporate Scoring Function]
    Pref2 --> Rank2[Corporate Priority Ranking]

    Veto[Statutory Exclusions & Corporate Hard Vetoes] --> Filter[Disqualification Filter]

    Rank1 --> Opt[Tier-2 Constrained Optimizer / ILP Solver]
    Rank2 --> Opt
    Filter --> Opt
    Opt --> FinalAlloc[Stable, Fair, Constrained Allocations]
```

### 4.1 Candidate Preference Rankings (Top-5 Choices)
Under PMIS portal rules, each candidate applicant submits a ranked list of up to **5 preferred internship opportunities**:
$$\mathcal{P}_i = (I_{i, (1)}, I_{i, (2)}, I_{i, (3)}, I_{i, (4)}, I_{i, (5)})$$

To generate realistic, non-random candidate preferences, candidate utility for internship $j$ is modeled using a Random Utility Maximization (RUM) framework:
$$U_{ij} = w_1 \cdot \text{SkillMatch}_{ij} + w_2 \cdot \text{LocationProximity}_{ij} + w_3 \cdot \text{OrgPrestige}_j + w_4 \cdot \text{RoleAlignment}_{ij} + \epsilon_{ij}$$
where:
* $\text{SkillMatch}_{ij} \in [0, 1]$: Jaccard overlap between candidate skills and required skills.
* $\text{LocationProximity}_{ij} = \begin{cases} 1.0 & \text{if candidate and internship are in the same district} \\ 0.7 & \text{if same state, different district} \\ 0.2 & \text{if out of state (and candidate willing to relocate)} \\ -5.0 & \text{if out of state (and candidate not willing to relocate)} \end{cases}$
* $\text{RoleAlignment}_{ij} = 1.0$ if candidate's `role_family_preference` equals internship's `role_family`, else $0.2$.
* $\epsilon_{ij} \sim \text{Gumbel}(0, \sigma=0.3)$ represents idiosyncratic candidate preference noise.
* Candidates rank their top 5 highest-utility eligible internships.

### 4.2 Corporate Employer Preference Rankings
Corporate employers rank applicants to satisfy role suitability and productivity:
$$V_{ji} = \gamma_1 \cdot \text{SkillCompatibility}_{ji} + \gamma_2 \cdot \text{EducationTierDelta}_{ji} + \gamma_3 \cdot \text{LocalLanguageFluency}_{ji} + \gamma_4 \cdot \text{AcademicMerit}_i + \eta_{ji}$$
where:
* $\text{EducationTierDelta}_{ji} = \text{Tier}_{cand} - \text{Tier}_{req}$. An exact tier match yields maximum score; severe under-qualification triggers a veto; over-qualification incurs a slight penalty.
* $\text{LocalLanguageFluency}_{ji} = 1.0$ if candidate speaks the vernacular language of the internship work location (e.g., Marathi in Pune, Tamil in Chennai).

### 4.3 Company Exclusions and Regulatory Vetoes
Certain conditions result in **immediate binary disqualification** ($X_{ij} = 0$), bypassing continuous scoring:
1. `veto_min_education`: Candidate education tier is strictly lower than internship minimum threshold (e.g., 10th Pass applicant for Polytechnic Mechanical CAD role).
2. `veto_premier_institute`: Candidate graduated from IIT/IIM/IISER/NIT (statutory PMIS prohibition).
3. `veto_govt_family`: Candidate has an immediate family member in permanent government service (statutory PMIS prohibition).
4. `veto_income_ceiling`: Candidate family income exceeds ₹8,00,000.
5. `veto_mandatory_local_language`: Internship is a frontline field sales/counter role requiring vernacular fluency that candidate does not possess.
6. `veto_unwilling_relocation`: Internship is in another state and candidate explicitly marked `willing_to_relocate = False`.

---

## 5. Candidate–Internship Pair Generation & Sampling Strategy

A complete Cartesian cross-product of $N=10,000$ candidates and $M=2,500$ internships would generate $2.5 \times 10^7$ pairs—computationally wasteful and dominated by trivial negative examples.

### 5.1 Stratified Pairing Architecture
Phase 4 implements a **stratified pair sampling strategy** targeting **30,000 to 50,000 total candidate–internship pairs**:

```
Total Generated Pairs: 35,000 (Target)
  ├── 1. Positive Pairs (Strong Fit, Eligible, Mutual Match):        35% (~12,250 pairs)
  ├── 2. Hard Negative Pairs (Same Domain, Fails Floor/Skill Gap):    35% (~12,250 pairs)
  ├── 3. Borderline Pairs (Near Cutoff, Distance/Overqualified):      15% (~5,250 pairs)
  └── 4. Easy Negative Pairs (Disjoint Role & Geography):            15% (~5,250 pairs)
```

| Pair Stratum | Generation Criteria | Purpose in ML / Optimization Pipeline |
|:---|:---|:---|
| **Positive Pairs** | Candidate meets education floor, has $\ge 50\%$ skill overlap, same role family, compatible location | Trains model to identify high-affinity assignments; feeds feasible matching edges to Tier-2 solver |
| **Hard Negative Pairs** | Same role family, BUT candidate lacks critical mandatory prerequisite (e.g., lacks CAD, or fails local language floor, or educational tier is 1 step below minimum) | Forces model to learn fine-grained requirement boundaries rather than relying on crude role-family correlation |
| **Borderline Pairs** | Overall compatibility score in the ambiguous range (55–65); candidate meets requirements but is overqualified (e.g. B.Tech applying for 10th pass retail stocking) or requires interstate travel | Stress-tests sensitivity and early-stopping boundaries in regression / ranking models |
| **Easy Negatives** | Disjoint role family (e.g., BFSI Accountant $\times$ Lathe Machine Operator) and disjoint state | Ensures model maintains baseline separability across orthogonal functional clusters |

---

## 6. Part C Deep Dive — Compatibility Labels & Model Readiness

### 6.1 Strict Ground-Truth Governance & The 5 Provenance Classes
In strict accordance with [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md), the dataset preserves five mutually exclusive provenance classes:

```mermaid
graph TD
    Labels[Supervisory Compatibility Labels] --> C1["1. human_verified<br/>(Adjudicated by Human Experts)"]
    Labels --> C2["2. llm_heuristic<br/>(Prompted LLM Inference)"]
    Labels --> C3["3. algorithmic_heuristic<br/>(Deterministic Jaccard / Math)"]
    Labels --> C4["4. synthetic_pmis<br/>(Calibrated Rubric Simulation)"]
    Labels --> C5["5. unverified_legacy<br/>(Missing Metadata / Quarantined)"]

    C1 -->|Usage| Bench[Gold Standard Benchmark: is_ground_truth=True]
    C2 -->|Usage| WeakTrain[Weak Supervision: is_ground_truth=False]
    C3 -->|Usage| FeatCalib[Feature Baselines: is_ground_truth=False]
    C4 -->|Usage| OptSim[Optimizer Stress Tests: is_ground_truth=False]
    C5 -->|Usage| Quar[Quarantine: Excluded from Active Sets]
```

#### Core Governance Rules:
1. `[STATUTORY PROVENANCE]` **No Synthetic or LLM Label is Ground Truth**: Under no circumstances will any row with `provenance_class` $\in \{$`llm_heuristic`, `algorithmic_heuristic`, `synthetic_pmis`, `unverified_legacy`$\}$ have `is_ground_truth = True`.
2. `[STATUTORY PROVENANCE]` **Evaluation Leakage Prohibition**: Model evaluation benchmarks must never test an ML compatibility model on synthetic PMIS pairs to claim real-world predictive validity. Synthetic records exist to benchmark **constrained allocation optimizer fulfillment, quota satisfaction, and algorithmic fairness**, not to certify NLP predictive accuracy.
3. `[STATUTORY PROVENANCE]` **Preservation of Raw Generator Tags**: Verbatim tags (`'gemini-2.5-flash-lite+static'`, `'unspecified_pop_a'`, `'calibrated_pmis_rubric_v1'`) must be immutably preserved in `raw_label_source`.

### 6.2 Reconciliation Protocol for Conflicting Cross-Phase Labels
The Phase 1B investigation revealed that **64 pair IDs** appear in both `phase2_labels.json` and `phase3_labels.json`, with skill scores diverging by up to **20 points** (e.g., `1_linkedin_4374745665`: Phase 2 = 60, Phase 3 = 80), and an overall cross-phase dual-labeled pool of **717 pairs** (with deltas up to 37 points).

To resolve conflicting labels without discarding information or arbitrarily averaging:
1. `[PROPOSED DESIGN]` **Dual-Score Retention in Audit Store**: Both original scores are retained in [`reconciliation_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/reconciliation_audit.parquet) with complete feature context.
2. `[PROPOSED DESIGN]` **Canonical Selection Rule**:
   * For the canonical `compatibility_labels` table, adopt the Phase 3 label:
     $$\text{canonical\_score} = \text{score}_{\text{phase3}}$$
   * *Documented Rationale*: Phase 3 represents a subsequent refinement run that incorporated explicit `skill_overlap` token overlap inputs and unified multi-family sampling.
   * *Audit Flags*: The record must record:
     * `reconciliation_method = 'phase3_override'`
     * `legacy_score_variance = |score_{\text{phase3}} - score_{\text{phase2}}|`
3. `[PROPOSED DESIGN]` **No Unjustified Averaging**: We do not compute $\frac{\text{Phase2} + \text{Phase3}}{2}$ because the two phases utilized different context prompts and feature spaces; simple averaging creates an unprincipled hybrid with unknown generative properties.

### 6.3 Algorithmic Generation Rubric for `synthetic_pmis` Labels
For newly generated synthetic candidate–internship pairs, labels are assigned using a **deterministic multi-attribute scoring rubric**:

$$\text{composite\_score} = 0.40 \cdot S_{\text{skills}} + 0.25 \cdot S_{\text{education}} + 0.20 \cdot S_{\text{location}} + 0.15 \cdot S_{\text{domain}}$$

1. **Skills Alignment Score ($S_{\text{skills}} \in [0, 100]$)**:
   $$S_{\text{skills}} = 100 \times \left( 0.7 \cdot \frac{|\text{CandSkills} \cap \text{ReqSkills}|}{|\text{ReqSkills}|} + 0.3 \cdot \frac{|\text{CandSkills} \cap \text{PrefSkills}|}{\max(1, |\text{PrefSkills}|)} \right)$$
2. **Education Alignment Score ($S_{\text{education}} \in [0, 100]$)**:
   * Let $\Delta_{\text{tier}} = \text{Tier}_{\text{cand}} - \text{Tier}_{\text{req}}$.
   * If $\Delta_{\text{tier}} < 0$ (underqualified): $S_{\text{education}} = \max(0, 50 + 25 \cdot \Delta_{\text{tier}})$.
   * If $\Delta_{\text{tier}} == 0$ (exact tier match): $S_{\text{education}} = 100$.
   * If $\Delta_{\text{tier}} == 1$ (1 tier above): $S_{\text{education}} = 90$ (good match).
   * If $\Delta_{\text{tier}} \ge 2$ (overqualified): $S_{\text{education}} = 70$ (flagged `overqualified = True`).
3. **Location Alignment Score ($S_{\text{location}} \in [0, 100]$)**:
   * Same District: $100$.
   * Same State, Adjacent District: $85$.
   * Same State, Non-adjacent District: $70$ (if willing to relocate) / $30$ (if not).
   * Interstate: $60$ (if willing to relocate) / $10$ (if not).
4. **Domain Alignment Score ($S_{\text{domain}} \in [0, 100]$)**:
   * Same role family & same sector: $100$.
   * Same role family, related sector: $80$.
   * Cross-family transferrable (e.g. IT $\times$ Data): $60$.
   * Orthogonal family (e.g. Fitter $\times$ Accountant): $20$.

### 6.4 Human-in-the-Loop Gold Standard Annotation Protocol
To claim real-world predictive validity, an independent human-adjudicated benchmark is mandatory.

```mermaid
flowchart LR
    Sample[Stratified Sample: 200 Pairs] --> Rubric[Standardized Human Scoring Rubric]
    Rubric --> Ann1[Expert Annotator 1]
    Rubric --> Ann2[Expert Annotator 2]
    Ann1 --> IAA[Measure Inter-Annotator Agreement: Cohen Kappa]
    Ann2 --> IAA
    IAA --> Adjudicate{Discrepancy > 15 pts?}
    Adjudicate -->|Yes| Senior[Senior Adjudicator Sign-Off]
    Adjudicate -->|No| Consensus[Average Consensus Score]
    Senior --> GoldStore["canonical_compatibility_labels<br/>(provenance_class = 'human_verified', is_ground_truth = True)"]
    Consensus --> GoldStore
```

* **Sample Size**: 200 to 500 candidate–internship pairs sampled across:
  * 40% positive matches.
  * 30% hard negatives (subtle skill/education deficits).
  * 30% borderline cases.
* **Evaluation Dimensions**:
  * Skill match ($0-100$).
  * Educational readiness ($0-100$).
  * Geographic practicality ($0-100$).
  * Overall hiring suitability ($0-100$).
* **Verification Governance**:
  * Records signed off by human adjudication are tagged `provenance_class = 'human_verified'` and `is_ground_truth = True`.
  * These records are isolated into the **Test Partition** and never exposed to training routines.

---

## 7. Edge-Case Scenarios & Robustness Stress Tests

To guarantee that Tier-1 and Tier-2 systems do not fail under real-world portal anomalies, the synthetic generator will inject specific **controlled edge cases**:

| Edge Case Code | Description of Anomaly | Sample Size | Expected System Response |
|:---:|:---|:---:|:---|
| `EC-01` | **Zero-Applicant District**: High-capacity internship openings located in remote/aspirational districts where zero local candidates applied | 50 internships | Allocation engine must either match willing-to-relocate candidates or report unfilled vacancy without crashing |
| `EC-02` | **Severely Over-Subscribed Quotas**: 1,000 SC candidates competing for 5 SC-reserved vacancies in a popular metro corporate office | 1,000 candidates | Allocation engine must allocate highest-utility candidates to quota, de-reserve unconstrained general seats lawfully, and route remaining candidates to secondary preferences |
| `EC-03` | **Candidate Extreme Over-qualification**: Candidate with Master's degree / 5 years prior tech experience applying for High School assembly trainee role | 100 pairs | Tier-1 model flags `overqualified = True`; Tier-2 optimizer deprioritizes candidate to protect affirmative action beneficiaries |
| `EC-04` | **Missing Optional Fields**: Candidate record with `null` soft skills, `null` GPA, and single primary skill | 250 candidates | Tier-1 scoring model handles null values gracefully via dedicated missingness indicators without imputing arbitrary values |
| `EC-05` | **Hard Veto Violations**: Candidates with premier institute degrees or government-employed family members | 100 pairs | Optimization engine enforces strict hard exclusion constraint ($X_{ij} = 0$) |
| `EC-06` | **Complete Preference Unfulfillment**: Candidate ranks 5 highly competitive roles and is out-competed for all 5 | 200 candidates | Engine correctly outputs `unallocated_status = 'preferences_exhausted'` without assigning an unranked non-preferred role unless non-preference allocation mode is toggled |

---

## 8. Reproducibility Controls & Generation Parameters

### 8.1 Random Seed Architecture & State Management
To guarantee exact bitwise reproducibility across independent executions:
1. `[PROPOSED DESIGN]` Master Seed: `PMIS_GENERATION_SEED = 20261013`.
2. `[PROPOSED DESIGN]` Isolated PRNG Streams: Independent `numpy.random.Generator` instances for distinct sub-components:
   * `rng_demographics = np.random.default_rng(seed + 101)`
   * `rng_skills = np.random.default_rng(seed + 202)`
   * `rng_internships = np.random.default_rng(seed + 303)`
   * `rng_preferences = np.random.default_rng(seed + 404)`
   * `rng_labels = np.random.default_rng(seed + 505)`
3. Execution Versioning: Output parquet files embed metadata headers:
   * `generator_version: "1.0.0"`
   * `random_seed: 20261013`
   * `generated_at_utc: <ISO-8601>`

### 8.2 Declarative Parameter Configuration File (`generation_config.yaml`)
All generation parameters will reside in an external YAML configuration file rather than hardcoded scripts:

```yaml
version: "1.0.0"
global_seed: 20261013

candidates:
  target_count: 7500
  age:
    min: 21
    max: 24
  social_categories:
    GEN: 0.405
    OBC_NCL: 0.270
    SC: 0.150
    EWS: 0.100
    ST: 0.075
  gender:
    Female: 0.420
    Male: 0.560
    Transgender_NonBinary: 0.020
  pwd_prevalence: 0.040
  income:
    ceiling: 800000
    lognormal_mu: 12.2
    lognormal_sigma: 0.65
  relocation_willingness_rate: 0.350
  aspirational_district_share: 0.200

internships:
  target_count: 2000
  capacity:
    poisson_lambda: 2.2
    min_capacity: 1
    max_capacity: 15
  stipend:
    monthly_inr: 5000.00
    one_time_grant_inr: 6000.00
    duration_months: 12

pairing:
  target_pairs: 35000
  strata_shares:
    positive: 0.35
    hard_negative: 0.35
    borderline: 0.15
    easy_negative: 0.15
```

---

## 9. Summary of Evidentiary Foundations

| Specification Area | `[EMPIRICAL]` (Observed in Data) | `[STATUTORY]` (Scheme Mandates) | `[ASSUMED]` (Simulation Assumptions) |
|:---|:---|:---|:---|
| **Candidate Demographics** | Tech engineer skew in legacy data | Age 21–24; Income $\le$ ₹8L; Central Quotas (SC 15%, ST 7.5%, OBC 27%, EWS 10%, PwD 4%, Female $\ge 33\%$) | Rural proportion 65%; Transgender 2%; Log-normal income parameterization |
| **Education & Skills** | Granular tech skill lists in profiles | Diverse tiers: 10th, 12th, ITI, Diploma, Non-premier degree | Tier proportions (ITI 22%, 12th 18%, etc.); Domain skill co-occurrence graph |
| **Internship Attributes** | Scraped corporate posting text | ₹5,000/mo stipend (₹4,500 DBT + ₹500 CSR); ₹6,000 grant; 12 months duration | Sector proportions across 500 CSR firms; Poisson opening capacity |
| **Preference & Matching** | Mined pair IDs from Phase 2/3 | Top 5 choice submission limit; Max allocation = 1; Disqualification vetoes | Random utility weights ($w_1 \dots w_4$); Relocation reluctance penalty |
| **Supervisory Labels** | LLM non-determinism (deltas up to 20 pts); Score floor at 56 | Gold standard requires human adjudication; Never treat synthetic as real | Algorithmic scoring weights ($0.40 S_{\text{skill}} + 0.25 S_{\text{edu}} + \dots$) |
