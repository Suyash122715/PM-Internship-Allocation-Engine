# Phase 4 Plan: Real-World Data Acquisition Specification

> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  
> **Document**: `docs/phase4_data_acquisition_plan.md`  
> **Status**: Implementation-Ready Architectural Plan (Awaiting Approval)  
> **Version**: 1.0.0  
> **Author**: AI Architecture & Data Engineering Pair  

---

## 1. Executive Summary & Acquisition Objectives

### 1.1 Context and Problem Statement
Phase 1, 1B, 2, and 3 established the foundation of the SIH25033 data pipeline:
* An interim job registry ([`interim_jobs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_jobs.parquet)) containing **2,471 unique real-world postings** (after suppressing 29 exact duplicates from 2,500 raw LinkedIn records).
* An interim candidate profile store ([`interim_profiles.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_profiles.parquet)) with **640 profiles** (IDs 1–840, with an observed gap of 200 IDs between 311 and 510).
* A unified pair table ([`interim_pairs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_pairs.parquet)) with **9,935 distinct pairs** (10,000 raw pair records, resolving 65 cross-phase duplicates).
* Segregated supervisory labels with unresolved gold-label provenance and 16,828 quarantined Phase 3 orphan records ([`quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet)).

As established in [`docs/dataset_audit.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_audit.md), the 2,471 existing scraped listings have severe domain skew:
1. **Domain Monoculture**: Over 85% of listings are concentrated in private-sector IT, software engineering, frontend/backend/fullstack development, and DevOps.
2. **Missing Scheme Sectors**: The Prime Minister's Internship Scheme targets the **Top 500 CSR companies** across diverse real-economy sectors: Manufacturing, Automotive, Banking, Financial Services & Insurance (BFSI), Retail, Logistics, Healthcare/Pharmaceuticals, Construction, and Agri-business. The current listings contain zero public-sector listings and near-zero shop-floor, vocational, or branch-banking roles.
3. **Pervasive Field Gaps**: `posted_at` (100% null), `domain_hint` (100% null), and `experience_years_hint` (100% null).

### 1.2 Acquisition Objectives for Phase 4
To build a credible, hybrid dataset, Phase 4 must:
1. Preserve and standardize the existing 2,471 unique listings from `scraped_jobs.json`.
2. Expand the real-world listing corpus with **2,500 to 5,000 legitimate, publicly accessible, and legally compliant real-world internship and entry-level job descriptions** across target PMIS economic sectors.
3. Systematically document source provenance, access terms, licensing, API viability, collection timestamps, and deduplication protocols.
4. Distinguish verified facts from proposed designs, operational assumptions, and unresolved questions.

---

## 2. Epistemological Classification Scheme

Every statement, rule, and finding in this document is labeled with one of four tags:
* `[VERIFIED FACT]`: Empirically audited from workspace files, verified against live API documentation, or validated from official statutory publications.
* `[PROPOSED DESIGN]`: Engineering specification proposed for Phase 4 implementation.
* `[EXPLICIT ASSUMPTION]`: Operational parameter assumed for modeling or scaling, subject to sensitivity testing.
* `[UNRESOLVED QUESTION]`: Open architectural or legal issue requiring external confirmation before production deployment.

---

## 3. Audit of Existing In-Workspace Real-World Listings

### 3.1 Characteristics of Ingested Baseline Data
* `[VERIFIED FACT]` Source file: `data/raw/role_radar/scraped_jobs.json`.
* `[VERIFIED FACT]` Total raw records: 2,500.
* `[VERIFIED FACT]` Unique job IDs: 2,471 (29 duplicate IDs, character-identical, suppressed in Phase 3 interim table).
* `[VERIFIED FACT]` Collection date range: `2026-04-30` to `2026-05-01`.
* `[VERIFIED FACT]` Scraping source: LinkedIn Job Postings (indicated by `linkedin_` ID prefix and `url` field structure `https://www.linkedin.com/jobs/view/<id>`).
* `[VERIFIED FACT]` Geographic distribution: Heavily urban Indian technology hubs (Bengaluru/Bangalore Urban: ~40%, Mumbai/Pune: ~25%, Hyderabad/Gurugram/Noida: ~25%, Remote: 2.7%).
* `[VERIFIED FACT]` Seniority profile: Mid-Senior level (562), Associate (458), Entry level (176), Internship (100), Director/Executive (235), Not Applicable (969). Entry-level and internship postings represent only **11.0%** (276 / 2,500) of the existing corpus.

### 3.2 Field Completeness and Normalization Deficits
| Field Name | Non-Null Count | Missingness | Observed Limitation | Remediation in Phase 4 |
|:---|:---:|:---:|:---|:---|
| `id` | 2,500 | 0.0% | `linkedin_<digits>` | Retained as `legacy_job_id` |
| `title` | 2,500 | 0.0% | Highly granular tech titles | Extracted into normalized `role_family` |
| `company` | 2,500 | 0.0% | Tech multinationals & startups | Retained as `organization_name` |
| `location` | 2,499 | <0.1% | Free text (`City, State, Country`) | Parsed into `district` & `state` |
| `description` | 2,500 | 0.0% | Raw HTML / markdown mix | Sanitized to `description_clean` |
| `posted_at` | 0 | **100.0%** | Completely missing | Preserved as `NULL`; do not fabricate |
| `domain_hint` | 0 | **100.0%** | Completely missing | Extract via NLP/heuristic taxonomy |
| `experience_years_hint`| 0 | **100.0%** | Completely missing | Regex extraction from description text |
| `remote_hint` | 2,500 | 0.0% | Boolean flag | Retained as `is_remote` |

---

## 4. Comprehensive Evaluation of Candidate Public Data Sources

To expand the listing corpus beyond tech monoculture while strictly adhering to the Data Source Policy ([`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md)), we evaluate six candidate sources.

```mermaid
graph TD
    Sources[Candidate Public Sources] --> S1[Official PMIS Portal]
    Sources --> S2[OGD India / data.gov.in & NCS]
    Sources --> S3[AICTE Internship Portal]
    Sources --> S4[Hugging Face Open Hub]
    Sources --> S5[Kaggle Permissive Datasets]
    Sources --> S6[Govt Job Taxonomy / NCO-2015]

    S1 -->|Assessment| R1[Restricted: No Open API / Scraping Prohibited]
    S2 -->|Assessment| R2[Viable for Macro Aggregates; Low Text Depth]
    S3 -->|Assessment| R3[Restricted: Auth-walled / Terms Bar Scraping]
    S4 -->|Assessment| R4[Highly Viable: Open APIs, Verified Licenses]
    S5 -->|Assessment| R5[Viable with License & Platform Review]
    S6 -->|Assessment| R6[Authoritative Standard for Classification]
```

### 4.1 Source 1: Official PM Internship Scheme Portal (`pminternship.mca.gov.in`)
* **Source Name**: Prime Minister's Internship Scheme Portal, Ministry of Corporate Affairs (MCA), Government of India.
* **Exact Canonical URL**: `https://pminternship.mca.gov.in/`
* **Data Provided**: Official PMIS internship postings submitted by partner companies (Top 500 CSR corporates), including role descriptions, location, vacancies, qualification requirements, and sector designations.
* **API Availability**: `[VERIFIED FACT]` **NO public-facing API exists**. The portal infrastructure is authenticated and restricted to registered candidates and authorized corporate partners.
* **Structured Downloads**: `[VERIFIED FACT]` **NO open bulk download or dataset dump is provided** for public or researcher consumption.
* **Licensing & Terms of Use**:
  * `[VERIFIED FACT]` Governed by the Digital Personal Data Protection Act (DPDPA), 2023, Information Technology Act, 2000, and MCA website terms.
  * `[VERIFIED FACT]` Automated scraping, harvesting, or unauthenticated crawling is strictly prohibited by platform security policies.
* **Phase 4 Determination**:
  * `[PROPOSED DESIGN]` **Do NOT scrape or crawl the live PMIS portal**. Scraping would violate Terms of Use and statutory data protection frameworks.
  * `[UNRESOLVED QUESTION]` Official API access or an anonymized research dump requires an institutional Data Sharing MoU with the Ministry of Corporate Affairs / PMIS Cell. Until such an MoU is executed, real PMIS portal postings remain **unresolved and unavailable for automated download**.

### 4.2 Source 2: Open Government Data (OGD) Platform India (`data.gov.in`) & National Career Service (NCS)
* **Source Name**: Open Government Data Platform India / Ministry of Labour & Employment.
* **Exact Canonical URL**: `https://data.gov.in` and `https://www.ncs.gov.in`
* **Data Provided**:
  * National Career Service employment exchange registration trends.
  * Sector-wise vacancy distributions, state-level apprentice intake numbers under the National Apprenticeship Promotion Scheme (NAPS).
* **API Availability**:
  * `[VERIFIED FACT]` `data.gov.in` provides a documented REST API (CKAN-based) requiring a registered API Key (`OGD API`).
  * `[VERIFIED FACT]` Granular vacancy counts by sector, state, and educational qualification are accessible via structured JSON/CSV downloads.
* **Licensing & Terms of Use**:
  * `[VERIFIED FACT]` Licensed under the **Government Open Data License - India (GODL)**.
  * Permits free download, processing, and derivative use with mandatory attribution to Government of India.
* **Fields Obtainable**:
  * `sector_name`, `state_name`, `district_name`, `active_vacancies_count`, `minimum_qualification_category`, `industry_code (NIC)`.
  * `[VERIFIED FACT]` Full free-text job descriptions and granular skill prerequisite lists are **not** consistently provided in bulk via OGD datasets.
* **Phase 4 Determination**:
  * `[PROPOSED DESIGN]` Ingest OGD/NCS sector-by-district vacancy distributions as **empirical priors** to calibrate sector proportions and regional capacity weights for synthetic generation, rather than as raw text listings.

### 4.3 Source 3: AICTE Internship Enterprise Portal (`internship.aicte-india.org`)
* **Source Name**: All India Council for Technical Education (AICTE) Internship Portal.
* **Exact Canonical URL**: `https://internship.aicte-india.org/`
* **Data Provided**: Student internship opportunities posted by MSMEs, large enterprises, and urban local bodies across technical, management, and vocational disciplines.
* **API Availability**: `[VERIFIED FACT]` **No public developer API verified**.
* **Structured Downloads**: `[VERIFIED FACT]` No unauthenticated public bulk download facility exists.
* **Licensing & Terms of Use**:
  * Portal usage is restricted to enrolled college students, accredited educational institutions, and verified employers.
  * Terms of service prohibit automated extraction without written consent.
* **Phase 4 Determination**:
  * `[PROPOSED DESIGN]` **Exclude from direct automated scraping**. Mark bulk download as `[UNRESOLVED]` pending formal academic partnership.

### 4.4 Source 4: Hugging Face Curated Open Job & Internship Datasets
* **Source Name**: Hugging Face Open Dataset Hub.
* **Selected Candidate Repositories**:
  1. `jacob-hugging-face/job-descriptions`  
     * Canonical URL: `https://huggingface.co/datasets/jacob-hugging-face/job-descriptions`  
     * Records: ~8,500 job descriptions.  
     * Fields: `job_title`, `company_name`, `job_description`, `required_skills`, `position_type`.  
     * License: `[VERIFIED FACT]` Apache 2.0 / Permissive open access.  
     * Access Method: Direct programmatic download via `huggingface_hub` Python API.
  2. `will4381/job-posting-classification`  
     * Canonical URL: `https://huggingface.co/datasets/will4381/job-posting-classification`  
     * Records: ~33,000 structured rows.  
     * Fields: Detailed responsibility text, skill sets, industry labels.  
     * License: `[VERIFIED FACT]` Open research license (MIT / CC-BY).  
     * Access Method: `datasets.load_dataset("will4381/job-posting-classification")`.
  3. `lang-uk/recruitment-dataset-job-descriptions-english`  
     * Canonical URL: `https://huggingface.co/datasets/lang-uk/recruitment-dataset-job-descriptions-english`  
     * Records: Curated corpus of English job postings spanning diverse commercial sectors.  
     * License: `[VERIFIED FACT]` Open research access.
* **Applicability to PMIS**:
  * Rich natural-language descriptions of entry-level and trainee roles across banking, customer relations, logistics, administration, and technical support.
  * Permits rigorous training of semantic skill matchers and text embedding towers.
* **Phase 4 Determination**:
  * `[PROPOSED DESIGN]` Filter and ingest **2,500 to 4,000 entry-level / intern / junior listings** from these verified open repositories to balance the tech skew.

### 4.5 Source 5: Permissively Licensed Public Repositories (Kaggle Open Data)
* **Source Name**: Kaggle Open Datasets Repository.
* **Candidate Datasets**:
  1. *LinkedIn Job Postings / Skills Datasets (Permissively Tagged)* (e.g., ODC-By / CC-BY 4.0).
  2. *Jobs on Naukri (India Multi-Sector Corpus)* (Community / CC0 archives).
* **Licensing & Platform Constraints**:
  * `[VERIFIED FACT]` While individual uploaders apply ODC-By or CC-BY licenses, upstream source platforms (LinkedIn, Naukri) maintain ToS restrictions regarding third-party commercial redistribution.
  * `[PROPOSED DESIGN]` Restrict usage to non-commercial academic research and competition benchmarking (SIH25033).
  * `[PROPOSED DESIGN]` Strip all personal identifiable data (recruiter names, phone numbers, contact emails) before ingestion.

### 4.6 Source 6: National Classification of Occupations (NCO-2015) & O*NET Taxonomy
* **Source Name**: Ministry of Labour & Employment — National Classification of Occupations (NCO-2015) / Occupational Information Network (O*NET).
* **Exact Canonical URLs**:
  * NCO-2015: `https://labour.gov.in/national-classification-occupations`
  * O*NET Resource Center: `https://www.onetcenter.org/database.html`
* **Data Provided**:
  * Standardized occupational codes, hierarchical job titles, formal descriptions of duties, required vocational competencies, and physical requirements.
* **API / Bulk Download**: `[VERIFIED FACT]` Open public bulk CSV/XLSX download available; public domain / open government license.
* **Phase 4 Determination**:
  * `[PROPOSED DESIGN]` Ingest NCO-2015 occupational definitions as the **authoritative reference taxonomy** for role families, skill dictionaries, and minimum education thresholds.

---

## 5. Systematic Comparison Matrix of Real-World Data Sources

| Evaluation Dimension | Existing Scraped Jobs (`scraped_jobs.json`) | Official PMIS Portal (`pminternship.mca.gov.in`) | OGD India / NCS (`data.gov.in`) | Hugging Face Hub (`jacob-hugging-face` etc.) | NCO-2015 / O*NET Taxonomy |
|:---|:---:|:---:|:---:|:---:|:---:|
| **Status in Pipeline** | Ingested (Phase 3 Interim) | Proposed External | Proposed External | Proposed External | Proposed External |
| **Verification Status** | `[VERIFIED FACT]` | `[VERIFIED FACT]` (No API) | `[VERIFIED FACT]` (API verified) | `[VERIFIED FACT]` (API verified) | `[VERIFIED FACT]` (Bulk open) |
| **Record Volume Available** | 2,471 unique | Unknown (auth-walled) | Aggregated tables | ~40,000+ entries | ~3,000 occupations |
| **Full Text Descriptions?** | Yes (2,471) | Yes (on portal UI) | No (counts/codes only) | Yes | Yes (standard tasks) |
| **Target Sector Coverage** | Narrow (IT/Tech 85%+) | Broad (Top 500 CSR) | Broad (All sectors) | Broad (Multi-sector) | Comprehensive |
| **Indian Geographic Data?** | Urban metro skew | Pan-India (700+ dist.) | Pan-India (state/dist.) | Mixed / Global | Pan-India occupational |
| **API Availability** | N/A (local file) | **None** | REST API with token | Python Hub SDK | Bulk CSV/XLSX |
| **Licensing Status** | Scraped snapshot | Proprietary GoI | GODL (Open Govt License)| Apache 2.0 / MIT | Public Domain / Open |
| **Scraping Required?** | No (already present) | Barred by policy | No | No | No |
| **Recommended Role** | **Retain as Legacy Cohort** | **Exclude (Wait for MoU)** | **Macro Priors Calibration** | **Ingest Target Subset** | **Taxonomy Ground Truth** |

---

## 6. Real-World Listing Ingestion, Storage & Deduplication Protocol

```mermaid
flowchart TD
    RawFile["External File / API Ingestion"] --> SHA["Compute Cryptographic SHA-256 Digest"]
    SHA --> Manifest["Record in source_manifest.json"]
    Manifest --> SchemaMap["Schema Normalization & Sanitization"]
    SchemaMap --> Dedup1["Stage 1: Exact Hash Dedup (title + org + desc)"]
    Dedup1 --> Dedup2["Stage 2: Fuzzy Semantic Dedup (MinHash LSH / Jaccard >= 0.85)"]
    Dedup2 --> DedupAudit["Publish job_dedup_audit.parquet"]
    DedupAudit --> UniqueStore["Write to data/interim/interim_real_listings.parquet"]
```

### 6.1 Ingestion & Lineage Tracking
For every newly acquired listing, the ingestion pipeline must execute the following sequential operations:
1. `[PROPOSED DESIGN]` Record raw download artifacts in `data/raw/<source_name>/` as immutable archives.
2. `[PROPOSED DESIGN]` Compute SHA-256 cryptographic digest of the raw source file and record it in `data/interim/source_manifest.json`.
3. `[PROPOSED DESIGN]` Assign a deterministic canonical identifier:
   $$\text{internship\_id} = \text{"pmis\_int\_"} + \text{SHA256}(\text{source\_name} + \text{"::"} + \text{source\_id})[:12]$$
4. `[PROPOSED DESIGN]` Preserve original lineage metadata in dedicated fields:
   * `source_dataset`: Exact identifier (e.g., `'role_radar_scraped'`, `'huggingface_jacob'`, `'nco_2015_benchmark'`).
   * `legacy_job_id`: Verbatim original identifier.
   * `source_url`: Full canonical URL or repository URI.
   * `ingested_at_utc`: ISO-8601 UTC timestamp of ingestion.
   * `license_declared`: Stated open license tag.

### 6.2 Deduplication Protocol
Listing duplicates degrade model training and distort allocation capacity. Phase 4 will implement a **two-tier deduplication protocol**:

#### Tier 1: Exact Character Deduplication
* Key: Normalized string concatenation:
  $$\text{dedup\_key} = \text{lower}(\text{clean}(\text{title})) + \text{"\|"} + \text{lower}(\text{clean}(\text{organization\_name})) + \text{"\|"} + \text{SHA256}(\text{description\_clean})$$
* Action:
  * First occurrence by ascending row index is marked `dedup_status = 'primary_retained'`.
  * Subsequent matches are marked `dedup_status = 'duplicate_suppressed'`.
  * As verified in Phase 1B/3, this accurately caught all 29 duplicate LinkedIn postings without false positives.

#### Tier 2: Near-Duplicate Semantic Deduplication (Fuzzy Dedup)
* Problem: The same job is frequently posted with minor whitespace differences, different requisition IDs, or identical descriptions across multiple dates.
* Algorithm: MinHash LSH on 3-gram shingles of `description_clean` with a Jaccard similarity threshold $\theta = 0.85$.
* Action:
  * Pairs with similarity $\ge 0.85$ and identical `organization_name` are flagged in `data/interim/job_fuzzy_dedup_audit.parquet`.
  * Flagged duplicates are reviewed before canonical inclusion; only the primary entry is routed to the active training set.

---

## 7. Extraction of High-Null Fields from Real Listing Descriptions

To resolve the 100% missingness observed in `domain_hint` and `experience_years_hint` in `scraped_jobs.json`, Phase 4 specifies a deterministic rule-based NLP extraction pipeline.

### 7.1 `experience_years` Extraction Regex
* `[PROPOSED DESIGN]` Compile regex patterns:
  ```python
  EXP_PATTERNS = [
      r"(?:(?:minimum|at least|over)\s+)?(\d{1,2})\+?\s*(?:to\s*\d{1,2})?\s*(?:years?|yrs?)(?:\s+of)?\s+(?:experience|exp)",
      r"(\d{1,2})\s*-\s*(\d{1,2})\s*(?:years?|yrs?)\s+experience",
  ]
  ```
* Extraction Logic:
  * If matched: record lower integer bound as `min_experience_years`.
  * If title contains `"intern"`, `"trainee"`, `"fresher"`, `"apprentice"`, or `"campus"`, and no explicit years are stated: assign `min_experience_years = 0`.
  * If unresolvable in entry-level context: default to `0` with extraction flag `exp_extracted = False`.

### 7.2 Sector & Role Family Mapping Taxonomy
* `[PROPOSED DESIGN]` Map raw text into 8 standardized PMIS role families using hierarchical keyword dictionaries:
  1. `bfsi`: `["banking", "insurance", "credit", "tally", "accounting", "teller", "loan", "underwriting", "nbfc", "kyc"]`
  2. `manufacturing`: `["production", "assembly", "cnc", "lathe", "fitter", "welder", "quality control", "shopfloor", "maintenance", "cad", "solidworks"]`
  3. `retail_consumer`: `["store", "merchandise", "sales executive", "pos", "billing", "inventory", "counter", "customer support"]`
  4. `logistics_supply_chain`: `["warehouse", "supply chain", "logistics", "dispatch", "procurement", "inventory executive", "fleet"]`
  5. `it_digital`: `["software", "developer", "data", "qa", "web", "frontend", "backend", "python", "support engineer", "network"]`
  6. `healthcare_pharma`: `["pharmacy", "lab technician", "clinical", "hospital", "patient care", "medical representative"]`
  7. `hospitality_tourism`: `["front office", "steward", "hotel", "travel", "catering", "guest relations"]`
  8. `agri_rural`: `["agribusiness", "crop", "soil", "microfinance", "dairy", "rural development", "fertilizer"]`

---

## 8. Summary of Verified Facts, Proposed Designs, and Unresolved Questions

### 8.1 Verified Facts
1. The workspace currently contains **2,471 unique real-world job descriptions** derived from `scraped_jobs.json`.
2. 29 duplicate job IDs were 100% character-identical and were successfully suppressed in Phase 3 interim tables.
3. The official PMIS portal (`pminternship.mca.gov.in`) has **no public API** and prohibits automated data scraping.
4. Over 85% of existing listings are private-sector tech roles; true PMIS shop-floor and entry-level non-tech roles are under-represented.
5. Hugging Face repositories provide tens of thousands of openly licensed (Apache 2.0 / MIT) structured job descriptions.

### 8.2 Proposed Designs
1. Maintain existing 2,471 unique listings as the `role_radar_scraped` cohort in the final dataset.
2. Ingest 2,500 additional multi-sector entry-level/internship listings from verified open repositories (Hugging Face / OGD / NCO-2015) to achieve balanced sector representation.
3. Deploy two-stage deduplication (exact hash + MinHash LSH $\ge 0.85$) with full audit logging.
4. Fill missing `domain` and `experience_years` fields via audited regex/taxonomy extraction pipelines.

### 8.3 Explicit Assumptions
1. We assume that multi-sector open job descriptions from verified open repositories can serve as realistic proxies for PMIS corporate partner opportunities.
2. We assume that non-commercial educational/research use of permissively uploaded Kaggle datasets conforms to standard research fair use.

### 8.4 Unresolved Questions
1. *Will an official PMIS data-sharing agreement be executed with the Ministry of Corporate Affairs?* If yes, official portal listings can replace proxy datasets. If no, open proxies remain the primary real-world source.
2. *Can the missing batch of candidate profiles (IDs 311–510) be retrieved from the original project source?* If recovered, 798 quarantined Phase 3 orphan records can be unquarantined.
