"""
Phase 4: Controlled Synthetic PMIS Data Generator
=================================================
Generates reproducible, statistically calibrated synthetic PMIS candidate profiles,
internship listings, stratified pairs, deterministic compatibility labels,
candidate preference rankings, corporate veto rules, and optimization scenarios.

Strict Governance:
- Fixed Master Seed (20261013) with independent sub-PRNGs.
- Clear separation of Statutory Rules, Empirical Priors, and Simulation Assumptions.
- Protected demographic characteristics (social category, gender, PwD) are NEVER
  used to estimate candidate compatibility scores.
- Synthetic labels tagged `provenance_class = 'synthetic_pmis'` and `is_ground_truth = False`.
"""

import sys
import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
CONFIG_PATH = WORKSPACE_ROOT / "configs" / "generation_config.yaml"
INTERIM_DIR = WORKSPACE_ROOT / "data" / "interim"

# Load configuration
with open(CONFIG_PATH, "r", encoding="utf-8") as f:
    CONFIG = yaml.safe_load(f)

MASTER_SEED = CONFIG.get("global_seed", 20261013)

# Independent PRNG generators
rng_demo = np.random.default_rng(MASTER_SEED + 101)
rng_skills = np.random.default_rng(MASTER_SEED + 202)
rng_jobs = np.random.default_rng(MASTER_SEED + 303)
rng_pairs = np.random.default_rng(MASTER_SEED + 404)
rng_prefs = np.random.default_rng(MASTER_SEED + 505)

# Standard Geographic Reference (Census 2011 population-weighted Indian States & sample districts)
INDIAN_STATES = {
    "Uttar Pradesh": ["Varanasi", "Lucknow", "Kanpur", "Gorakhpur", "Chandauli (Aspirational)", "Fatehpur (Aspirational)"],
    "Maharashtra": ["Pune", "Mumbai", "Nagpur", "Nashik", "Nandurbar (Aspirational)", "Washim (Aspirational)"],
    "Bihar": ["Patna", "Gaya", "Muzaffarpur", "Bhagalpur", "Begusarai (Aspirational)", "Katihar (Aspirational)"],
    "West Bengal": ["Kolkata", "Howrah", "Durgapur", "Siliguri", "Birbhum (Aspirational)", "Maldah (Aspirational)"],
    "Madhya Pradesh": ["Bhopal", "Indore", "Jabalpur", "Gwalior", "Barwani (Aspirational)", "Vidisha (Aspirational)"],
    "Tamil Nadu": ["Chennai", "Coimbatore", "Madurai", "Tiruchirappalli", "Ramanathapuram (Aspirational)"],
    "Rajasthan": ["Jaipur", "Jodhpur", "Kota", "Udaipur", "Jaisalmer (Aspirational)", "Dholpur (Aspirational)"],
    "Karnataka": ["Bengaluru", "Mysuru", "Hubballi", "Mangaluru", "Yadgir (Aspirational)", "Raichur (Aspirational)"],
    "Gujarat": ["Ahmedabad", "Surat", "Vadodara", "Rajkot", "Narmada (Aspirational)", "Dahod (Aspirational)"],
    "Andhra Pradesh": ["Visakhapatnam", "Vijayawada", "Guntur", "Tirupati", "YSR Kadapa (Aspirational)", "Vizianagaram (Aspirational)"],
    "Odisha": ["Bhubaneswar", "Cuttack", "Rourkela", "Balasore", "Kalahandi (Aspirational)", "Rayagada (Aspirational)"],
    "Telangana": ["Hyderabad", "Warangal", "Nizamabad", "Karimnagar", "Bhadradri Kothagudem (Aspirational)"],
    "Jharkhand": ["Ranchi", "Jamshedpur", "Dhanbad", "Bokaro", "Dumka (Aspirational)", "Palamu (Aspirational)"],
    "Assam": ["Guwahati", "Dibrugarh", "Silchar", "Jorhat", "Darrang (Aspirational)", "Dhubri (Aspirational)"],
    "Punjab": ["Ludhiana", "Amritsar", "Jalandhar", "Patiala", "Firozpur (Aspirational)"],
    "Haryana": ["Gurugram", "Faridabad", "Panipat", "Ambala", "Mewat (Aspirational)"],
}
STATE_NAMES = list(INDIAN_STATES.keys())
STATE_WEIGHTS = np.array([0.16, 0.10, 0.09, 0.08, 0.06, 0.06, 0.06, 0.05, 0.05, 0.04, 0.03, 0.03, 0.03, 0.03, 0.02, 0.02])
STATE_WEIGHTS /= STATE_WEIGHTS.sum()

# Standard Sector and Role Taxonomies
ROLE_TAXONOMY = {
    "manufacturing": {
        "sector": "Manufacturing & Engineering",
        "roles": ["Shopfloor Assembly Trainee", "Lathe Operator Apprentice", "Quality Inspection Associate", "Maintenance Technician", "CNC Operator Trainee"],
        "primary_skills": ["lathe operation", "machine maintenance", "shopfloor safety", "assembly line", "blueprint reading", "cnc basic", "vernier caliper", "welding basic"],
        "soft_skills": ["safety adherence", "physical stamina", "teamwork", "punctuality"],
        "education_affinity": ["ITI", "Polytechnic_Diploma", "10th_Pass", "12th_Pass"],
    },
    "logistics": {
        "sector": "Logistics & Supply Chain",
        "roles": ["Warehouse Associate", "Inventory Sorter", "Dispatch Coordinator", "Package Logistics Trainee", "Fleet Operations Assistant"],
        "primary_skills": ["inventory sorting", "warehouse management", "barcode scanning", "dispatch documentation", "stock auditing", "forklift assistance", "erp data entry"],
        "soft_skills": ["physical dexterity", "attention to detail", "reliability", "team coordination"],
        "education_affinity": ["10th_Pass", "12th_Pass", "ITI", "Polytechnic_Diploma", "Graduate_General"],
    },
    "retail": {
        "sector": "Retail & Consumer Goods",
        "roles": ["Store Counter Associate", "Retail Billing Trainee", "Merchandising Assistant", "Customer Assistance Trainee", "Inventory Stocker"],
        "primary_skills": ["pos billing", "cash counter handling", "customer service", "shelf arrangement", "inventory counting", "store operations"],
        "soft_skills": ["customer courtesy", "verbal communication", "multitasking", "active listening"],
        "education_affinity": ["12th_Pass", "Graduate_General", "10th_Pass", "Graduate_Technical"],
    },
    "bfsi": {
        "sector": "Banking, Financial Services & Insurance (BFSI)",
        "roles": ["Branch Operations Trainee", "Basic Bookkeeping Assistant", "KYC Verification Trainee", "Microfinance Loan Associate", "Tally Data Operator"],
        "primary_skills": ["tally erp", "ms excel", "basic bookkeeping", "kyc verification", "cash handling", "financial ledger entry", "document verification"],
        "soft_skills": ["ethical integrity", "accuracy", "customer communication", "punctuality"],
        "education_affinity": ["Graduate_General", "12th_Pass", "Graduate_Technical", "Polytechnic_Diploma"],
    },
    "it": {
        "sector": "IT & Digital Services",
        "roles": ["IT Support Helpdesk Trainee", "Data Entry Operator", "Hardware Maintenance Assistant", "Web Maintenance Trainee", "Junior Technical Assistant"],
        "primary_skills": ["basic computer operation", "ms office", "hardware troubleshooting", "data entry", "internet research", "windows troubleshooting", "basic python", "sql queries"],
        "soft_skills": ["problem solving", "patience", "communication", "adaptability"],
        "education_affinity": ["Graduate_Technical", "Polytechnic_Diploma", "Graduate_General", "ITI"],
    },
    "automotive": {
        "sector": "Automotive",
        "roles": ["Auto Assembly Trainee", "Spare Parts Associate", "Vehicle Inspection Assistant", "Automobile Service Trainee"],
        "primary_skills": ["auto parts assembly", "vehicle servicing", "tool handling", "component testing", "electrical wiring auto", "preventive inspection"],
        "soft_skills": ["safety focus", "teamwork", "manual dexterity", "discipline"],
        "education_affinity": ["ITI", "Polytechnic_Diploma", "12th_Pass"],
    },
    "healthcare": {
        "sector": "Healthcare & Pharmaceuticals",
        "roles": ["Pharmacy Store Assistant", "Hospital Desk Assistant", "Laboratory Maintenance Trainee", "Medical Inventory Clerk"],
        "primary_skills": ["pharmacy inventory", "hospital frontdesk", "hygiene standards", "patient assistance", "medical records entry", "lab equipment cleaning"],
        "soft_skills": ["empathy", "patience", "discretion", "cleanliness"],
        "education_affinity": ["12th_Pass", "Graduate_General", "Polytechnic_Diploma", "Graduate_Technical"],
    },
}
ROLE_FAMILY_KEYS = list(ROLE_TAXONOMY.keys())

CSR_COMPANIES = {
    "manufacturing": ["Tata Motors", "Larsen & Toubro", "Bharat Forge", "Godrej & Boyce", "Thermax"],
    "logistics": ["Mahindra Logistics", "Delhivery", "Blue Dart", "Container Corporation of India", "TCI Express"],
    "retail": ["Reliance Retail", "Titan Company", "Trent Limited", "DMart (Avenue Supermarts)", "Shoppers Stop"],
    "bfsi": ["HDFC Bank", "State Bank of India CSR", "ICICI Prudential", "Bajaj Finance", "Kotak Mahindra Bank"],
    "it": ["Tata Consultancy Services (TCS)", "Infosys BPM", "Wipro Limited", "Tech Mahindra", "HCLTech"],
    "automotive": ["Mahindra & Mahindra", "Hero MotoCorp", "Bajaj Auto", "Maruti Suzuki CSR", "TVS Motor Company"],
    "healthcare": ["Sun Pharmaceutical", "Apollo Hospitals", "Dr. Reddy's Laboratories", "Cipla Limited", "Biocon"],
}

EDUCATION_TIERS_ORDINAL = {
    "10th_Pass": 1,
    "12th_Pass": 2,
    "ITI": 3,
    "Polytechnic_Diploma": 4,
    "Graduate_General": 5,
    "Graduate_Technical": 6,
}

def generate_synthetic_candidates(num_candidates: int = 5000) -> pd.DataFrame:
    print(f"\n[Step 1] Generating {num_candidates} controlled synthetic PMIS candidate profiles...")
    candidates = []
    
    # Probabilities from config
    social_cats = list(CONFIG["candidates"]["social_categories"].keys())
    social_probs = list(CONFIG["candidates"]["social_categories"].values())
    
    genders = list(CONFIG["candidates"]["gender"].keys())
    gender_probs = list(CONFIG["candidates"]["gender"].values())
    
    edu_tiers = list(CONFIG["candidates"]["education_tier_shares"].keys())
    edu_probs = list(CONFIG["candidates"]["education_tier_shares"].values())

    pwd_prev = CONFIG["candidates"]["pwd_prevalence"]
    income_ceiling = CONFIG["candidates"]["income"]["ceiling_inr"]
    inc_mu = CONFIG["candidates"]["income"]["lognormal_mu"]
    inc_sigma = CONFIG["candidates"]["income"]["lognormal_sigma"]
    rural_prob = CONFIG["candidates"]["rural_proportion"]
    reloc_prob = CONFIG["candidates"]["relocation_willingness_rate"]
    
    now_iso = datetime.now(timezone.utc).isoformat()

    for i in range(num_candidates):
        cand_id = f"pmis_cand_{hashlib.md5(f'cand_{MASTER_SEED}_{i}'.encode()).hexdigest()[:12]}"
        age = int(rng_demo.integers(21, 25)) # Discrete 21, 22, 23, 24
        dob_year = 2026 - age
        dob_month = rng_demo.integers(1, 13)
        dob_day = rng_demo.integers(1, 28)
        dob_str = f"{dob_year:04d}-{dob_month:02d}-{dob_day:02d}"

        gender = rng_demo.choice(genders, p=gender_probs)
        social_cat = rng_demo.choice(social_cats, p=social_probs)
        pwd_flag = bool(rng_demo.random() < pwd_prev)
        pwd_type = rng_demo.choice(["Locomotor", "Visual", "Hearing", "Other"]) if pwd_flag else None

        # Income: log-normal strictly bounded at ceiling
        income = float(np.exp(rng_demo.normal(inc_mu, inc_sigma)))
        income = min(income, income_ceiling - float(rng_demo.integers(100, 5000)))
        income = max(income, 45000.0) # Lower bound ~45k INR/year

        # Education
        edu_tier = rng_demo.choice(edu_tiers, p=edu_probs)
        degree_map = {
            "10th_Pass": "High School Certificate (State Board)",
            "12th_Pass": "Higher Secondary (10+2 Arts/Science/Commerce)",
            "ITI": rng_skills.choice(["ITI Fitter", "ITI Electrician", "ITI Welder", "ITI COPA (Computer Operator)"]),
            "Polytechnic_Diploma": rng_skills.choice(["Diploma in Mechanical Engg", "Diploma in Civil Engg", "Diploma in Electrical Engg", "Diploma in Automobile Engg"]),
            "Graduate_General": rng_skills.choice(["Bachelor of Arts (BA)", "Bachelor of Commerce (B.Com)", "Bachelor of Science (B.Sc)"]),
            "Graduate_Technical": rng_skills.choice(["Bachelor of Computer Applications (BCA)", "Bachelor of Business Admin (BBA)", "B.Tech (Non-Premier Tier-2/3)"]),
        }
        degree = degree_map[edu_tier]
        inst_type = rng_skills.choice(["Government", "Government_Aided", "Private_Tier2", "Rural_College"], p=[0.45, 0.25, 0.25, 0.05])
        grad_year = int(rng_demo.integers(2022, 2026))
        gpa = round(float(rng_demo.uniform(55.0, 88.0)), 2)

        # Role family & Skills
        role_family = rng_skills.choice(ROLE_FAMILY_KEYS)
        tax = ROLE_TAXONOMY[role_family]
        num_primary = int(rng_skills.integers(3, 6))
        prim_skills = list(rng_skills.choice(tax["primary_skills"], size=min(num_primary, len(tax["primary_skills"])), replace=False))
        soft_skills = list(rng_skills.choice(tax["soft_skills"], size=2, replace=False))

        # Geography
        state = rng_demo.choice(STATE_NAMES, p=STATE_WEIGHTS)
        districts = INDIAN_STATES[state]
        dist_choice = str(rng_demo.choice(districts))
        is_asp = "(Aspirational)" in dist_choice
        clean_dist = dist_choice.replace(" (Aspirational)", "").strip()

        rural_flag = bool(rng_demo.random() < rural_prob)
        reloc_flag = bool(rng_demo.random() < reloc_prob)
        pref_locs = [clean_dist, "PAN_INDIA"] if reloc_flag else [clean_dist]
        
        # Languages
        langs = ["Hindi", "English"] if state in ["Uttar Pradesh", "Bihar", "Madhya Pradesh", "Rajasthan"] else ["English", state[:5]]

        cand = {
            "candidate_id": cand_id,
            "legacy_profile_id": None,
            "source_dataset": "pmis_synthetic_v1",
            "data_origin_category": "synthetic_pmis_statutory",
            "full_name": f"Candidate_{i+1:05d}",
            "age": age,
            "date_of_birth": dob_str,
            "gender": gender,
            "social_category": social_cat,
            "pwd_status": pwd_flag,
            "pwd_type": pwd_type,
            "annual_family_income_inr": round(income, 2),
            "govt_job_family_member": False,
            "highest_education_level": edu_tier,
            "degree_name": degree,
            "institution_type": inst_type,
            "graduation_year": grad_year,
            "gpa_or_percentage": gpa,
            "primary_skills": prim_skills,
            "soft_skills": soft_skills,
            "role_family_preference": role_family,
            "experience_months": int(rng_demo.integers(0, 12)),
            "home_state": state,
            "home_district": clean_dist,
            "is_aspirational_district": is_asp,
            "willing_to_relocate": reloc_flag,
            "preferred_locations": pref_locs,
            "languages_known": langs,
            "rural_background": rural_flag,
            "created_at": now_iso,
            "is_quarantined": False,
        }
        candidates.append(cand)

    # Add 100 specific edge-case candidates for robustness testing
    print(f"Injecting 100 dedicated edge-case testing candidate profiles...")
    for j in range(100):
        c_edge = candidates[j].copy()
        c_edge["candidate_id"] = f"pmis_cand_edge_{j+1:04d}"
        c_edge["data_origin_category"] = "edge_case_fixture"
        c_edge["full_name"] = f"EdgeCase_Candidate_{j+1:04d}"
        if j < 25:
            # Overqualified (EC-03)
            c_edge["highest_education_level"] = "Graduate_Technical"
            c_edge["degree_name"] = "M.Tech / Post-Graduate"
            c_edge["experience_months"] = 48
        elif j < 50:
            # Income ceiling violation (EC-05)
            c_edge["annual_family_income_inr"] = 1200000.00
        elif j < 75:
            # Govt family member violation (EC-05)
            c_edge["govt_job_family_member"] = True
        else:
            # Missing optional fields (EC-04)
            c_edge["soft_skills"] = []
            c_edge["gpa_or_percentage"] = None
        candidates.append(c_edge)

    df_cand = pd.DataFrame(candidates)
    return df_cand

def generate_synthetic_internships(num_internships: int = 1500) -> pd.DataFrame:
    print(f"\n[Step 2] Generating {num_internships} synthetic PMIS internship openings...")
    internships = []
    now_iso = datetime.now(timezone.utc).isoformat()

    for k in range(num_internships):
        int_id = f"pmis_int_{hashlib.md5(f'int_{MASTER_SEED}_{k}'.encode()).hexdigest()[:12]}"
        role_fam = rng_jobs.choice(ROLE_FAMILY_KEYS)
        tax = ROLE_TAXONOMY[role_fam]
        title = str(rng_jobs.choice(tax["roles"]))
        company = str(rng_jobs.choice(CSR_COMPANIES[role_fam]))
        industry = tax["sector"]

        state = rng_jobs.choice(STATE_NAMES, p=STATE_WEIGHTS)
        districts = INDIAN_STATES[state]
        dist_choice = str(rng_jobs.choice(districts))
        clean_dist = dist_choice.replace(" (Aspirational)", "").strip()

        # Capacity: Poisson 1 + Poisson(2.2), capped at 15
        cap = int(1 + rng_jobs.poisson(2.2))
        cap = min(max(cap, 1), 15)

        # Minimum education tier
        min_edu = str(rng_jobs.choice(tax["education_affinity"]))

        # Required & Preferred skills
        all_skills = tax["primary_skills"]
        n_req = int(rng_jobs.integers(2, 4))
        req_skills = list(rng_jobs.choice(all_skills, size=n_req, replace=False))
        rem_skills = [s for s in all_skills if s not in req_skills]
        pref_skills = list(rng_jobs.choice(rem_skills, size=min(2, len(rem_skills)), replace=False)) if rem_skills else []

        # Description text
        desc = (
            f"{company} invites applications under the Prime Minister's Internship Scheme for the position of {title} "
            f"in {clean_dist}, {state}. The intern will undergo 12 months of structured on-the-job training in {industry}. "
            f"Key responsibilities include handling {', '.join(req_skills[:2])}. Minimum eligibility: {min_edu}. "
            f"Monthly stipend of ₹5,000 (Govt DBT + CSR) plus ₹6,000 one-time incidental grant provided."
        )

        # Quotas based on capacity
        sc_q = max(0, int(round(cap * 0.15)))
        st_q = max(0, int(round(cap * 0.075)))
        obc_q = max(0, int(round(cap * 0.27)))
        ews_q = max(0, int(round(cap * 0.10)))
        gen_q = max(1, cap - (sc_q + st_q + obc_q + ews_q))
        quota_dict = {"SC": sc_q, "ST": st_q, "OBC_NCL": obc_q, "EWS": ews_q, "GEN": gen_q}

        rec = {
            "internship_id": int_id,
            "legacy_job_id": None,
            "source_dataset": "synthetic_pmis_v1",
            "title": title,
            "organization_name": company,
            "industry_sector": industry,
            "role_family": role_fam,
            "domain": role_fam,
            "description_clean": desc,
            "description_raw": desc,
            "min_education_tier": min_edu,
            "eligible_degrees": [],
            "required_skills": req_skills,
            "preferred_skills": pref_skills,
            "work_location_district": clean_dist,
            "work_location_state": state,
            "is_remote": bool(rng_jobs.random() < 0.05),
            "monthly_stipend_inr": 5000.00,
            "one_time_grant_inr": 6000.00,
            "duration_months": 12,
            "total_openings": cap,
            "social_category_quotas": json.dumps(quota_dict),
            "women_reservation_pct": 33.0,
            "pwd_reservation_pct": 4.0,
            "required_languages": ["Hindi", "English"] if state in ["Uttar Pradesh", "Bihar", "Madhya Pradesh", "Rajasthan"] else ["English"],
            "dedup_status": "unique",
            "created_at": now_iso,
            "source_url": "https://pminternship.mca.gov.in/",
            "license_declared": "Statutory Scheme Specification",
        }
        internships.append(rec)

    df_int = pd.DataFrame(internships)
    return df_int

def generate_stratified_pairs_and_labels(df_cand: pd.DataFrame, df_int: pd.DataFrame, num_pairs: int = 25000) -> tuple:
    print(f"\n[Step 3] Generating {num_pairs} stratified candidate-internship pairs & deterministic compatibility labels...")
    pairs = []
    labels = []
    now_iso = datetime.now(timezone.utc).isoformat()

    cand_records = df_cand[df_cand["data_origin_category"] != "edge_case_fixture"].to_dict(orient="records")
    int_records = df_int.to_dict(orient="records")

    num_c = len(cand_records)
    num_i = len(int_records)

    n_pos = int(num_pairs * 0.35)
    n_hard = int(num_pairs * 0.35)
    n_border = int(num_pairs * 0.15)
    n_easy = num_pairs - (n_pos + n_hard + n_border)

    strata_counts = [("positive", n_pos), ("hard_negative", n_hard), ("borderline", n_border), ("easy_negative", n_easy)]
    pair_set = set()

    for strata_type, count in strata_counts:
        attempts = 0
        generated = 0
        while generated < count and attempts < count * 20:
            attempts += 1
            c_idx = rng_pairs.integers(0, num_c)
            cand = cand_records[c_idx]

            if strata_type == "positive":
                # Find matching role family & location or willing to relocate
                cands_ints = [i for i, x in enumerate(int_records) if x["role_family"] == cand["role_family_preference"]]
                if not cands_ints:
                    continue
                i_idx = rng_pairs.choice(cands_ints)
                job = int_records[i_idx]
            elif strata_type == "hard_negative":
                # Same role family, but education deficit or missing key skills
                cands_ints = [i for i, x in enumerate(int_records) if x["role_family"] == cand["role_family_preference"]]
                if not cands_ints:
                    continue
                i_idx = rng_pairs.choice(cands_ints)
                job = int_records[i_idx]
            elif strata_type == "borderline":
                # Cross-family or overqualified
                i_idx = rng_pairs.integers(0, num_i)
                job = int_records[i_idx]
            else: # easy_negative
                # Completely disjoint role family and state
                diff_ints = [i for i, x in enumerate(int_records) if x["role_family"] != cand["role_family_preference"] and x["work_location_state"] != cand["home_state"]]
                if not diff_ints:
                    continue
                i_idx = rng_pairs.choice(diff_ints)
                job = int_records[i_idx]

            pair_tuple = (cand["candidate_id"], job["internship_id"])
            if pair_tuple in pair_set:
                continue
            pair_set.add(pair_tuple)

            pair_uuid = f"pmis_pair_{hashlib.md5(f'{pair_tuple[0]}_{pair_tuple[1]}'.encode()).hexdigest()[:16]}"
            label_uuid = f"pmis_lbl_{hashlib.md5(f'{pair_uuid}'.encode()).hexdigest()[:16]}"

            # Skill overlap
            c_skills = set(cand["primary_skills"])
            j_req_skills = set(job["required_skills"])
            j_pref_skills = set(job["preferred_skills"])

            inter_req = len(c_skills.intersection(j_req_skills))
            skill_ratio = inter_req / max(1, len(j_req_skills))
            
            # Education delta
            c_tier_val = EDUCATION_TIERS_ORDINAL.get(cand["highest_education_level"], 1)
            j_tier_val = EDUCATION_TIERS_ORDINAL.get(job["min_education_tier"], 1)
            edu_delta = c_tier_val - j_tier_val
            is_edu_eligible = edu_delta >= 0

            # Geography
            is_same_dist = cand["home_district"] == job["work_location_district"]
            is_same_st = cand["home_state"] == job["work_location_state"]
            dist_km = 0.0 if is_same_dist else (50.0 if is_same_st else 450.0)

            # Language
            lang_compat = any(l in cand["languages_known"] for l in job["required_languages"])

            # Feature role match
            is_rf_match = cand["role_family_preference"] == job["role_family"]

            # Compute Rubric Scores (0-100)
            # 1. Skill Score
            skill_score = min(100.0, max(10.0, skill_ratio * 90.0 + len(c_skills.intersection(j_pref_skills)) * 5.0))
            # 2. Education Score
            if edu_delta < 0:
                edu_score = max(0.0, 50.0 + 25.0 * edu_delta)
            elif edu_delta == 0:
                edu_score = 100.0
            elif edu_delta == 1:
                edu_score = 90.0
            else:
                edu_score = 70.0 # Overqualified penalty
            # 3. Location Score
            if is_same_dist:
                loc_score = 100.0
            elif is_same_st:
                loc_score = 80.0 if cand["willing_to_relocate"] else 40.0
            else:
                loc_score = 60.0 if cand["willing_to_relocate"] else 15.0
            # 4. Domain Score
            dom_score = 95.0 if is_rf_match else 25.0

            # Composite Score (Zero protected demographic attributes included)
            comp_score = round(0.40 * skill_score + 0.25 * edu_score + 0.20 * loc_score + 0.15 * dom_score, 2)
            overq_flag = bool(edu_delta >= 2 or (edu_delta >= 1 and cand["experience_months"] >= 10))

            # Matched and gap items
            matches = list(c_skills.intersection(j_req_skills))
            gaps = list(j_req_skills.difference(c_skills))

            # Pair record
            pair_row = {
                "pair_id": pair_uuid,
                "legacy_pair_id": None,
                "candidate_id": cand["candidate_id"],
                "internship_id": job["internship_id"],
                "source_phase": "synthetic_pmis_v1",
                "pair_type": strata_type,
                "skill_overlap_ratio": round(float(skill_ratio), 3),
                "education_tier_delta": int(edu_delta),
                "is_education_eligible": bool(is_edu_eligible),
                "location_distance_km": float(dist_km),
                "is_same_district": bool(is_same_dist),
                "is_same_state": bool(is_same_st),
                "is_role_family_match": bool(is_rf_match),
                "language_compatibility": bool(lang_compat),
                "sampling_weight": 1.0,
                "split_assignment": "train", # will be partitioned in build_canonical
            }
            pairs.append(pair_row)

            # Label record
            label_row = {
                "label_id": label_uuid,
                "pair_id": pair_uuid,
                "provenance_class": "synthetic_pmis",
                "raw_label_source": "calibrated_pmis_rubric_v1",
                "review_status": "unreviewed",
                "skills_score": round(float(skill_score), 2),
                "seniority_score": round(float(edu_score), 2),
                "domain_score": round(float(dom_score), 2),
                "location_score": round(float(loc_score), 2),
                "composite_score": float(comp_score),
                "overqualified_flag": overq_flag,
                "rationale_text": f"Synthetic rubric evaluation for {strata_type} pair.",
                "matches_list": matches,
                "gaps_list": gaps,
                "is_ground_truth": False,
                "reconciliation_method": "single_observation",
                "legacy_score_variance": 0.0,
            }
            labels.append(label_row)
            generated += 1

    df_pairs = pd.DataFrame(pairs)
    df_labels = pd.DataFrame(labels)
    return df_pairs, df_labels

def generate_preferences_and_vetoes(df_cand: pd.DataFrame, df_int: pd.DataFrame, df_pairs: pd.DataFrame) -> tuple:
    print("\n[Step 4] Generating candidate preference rankings and corporate veto rules...")
    preferences = []
    vetoes = []
    now_iso = datetime.now(timezone.utc).isoformat()

    # Create candidate preference rankings (Top 1-5 per candidate)
    # Group pairs by candidate
    cand_pairs = df_pairs.groupby("candidate_id")
    for cand_id, group in cand_pairs:
        # Sort by composite utility approximation: skill overlap + same state
        sorted_pairs = group.sort_values(by=["skill_overlap_ratio", "is_same_state"], ascending=[False, False])
        top_k = sorted_pairs.head(5)
        for rank, (_, row) in enumerate(top_k.iterrows(), start=1):
            pref_uuid = f"pmis_pref_{hashlib.md5(f'{cand_id}_{row.internship_id}'.encode()).hexdigest()[:12]}"
            pref_row = {
                "preference_id": pref_uuid,
                "scenario_id": "pmis_scen_national_pilot",
                "candidate_id": cand_id,
                "internship_id": row["internship_id"],
                "preference_rank": rank,
                "expressed_interest_statement": f"Expressed choice rank {rank} for {row.internship_id}.",
                "submitted_at": now_iso,
            }
            preferences.append(pref_row)

    # Corporate Vetoes
    veto_types = [
        ("education_tier_hard_floor", "Candidate education tier strictly below required floor.", True),
        ("premier_institute_statutory_exclusion", "Graduation from IIT/IIM/IISER/NIT legally barred under PMIS rules.", True),
        ("govt_employee_family_exclusion", "Permanent government employee in family barred under PMIS rules.", True),
        ("annual_income_ceiling", "Annual family income exceeding ₹8,00,000 barred under PMIS rules.", True),
        ("mandatory_local_language", "Vernacular fluency required for frontline customer operations.", False),
    ]

    for v_idx, (r_type, r_just, is_hard) in enumerate(veto_types, start=1):
        v_uuid = f"pmis_veto_{hashlib.md5(f'veto_{v_idx}'.encode()).hexdigest()[:12]}"
        v_row = {
            "veto_id": v_uuid,
            "internship_id": None, # Universal scheme policy
            "organization_name": "Scheme Policy / Corporate Partners",
            "rule_type": r_type,
            "rule_parameters": json.dumps({"active": True}),
            "is_hard_veto": is_hard,
            "legal_justification": r_just,
        }
        vetoes.append(v_row)

    df_prefs = pd.DataFrame(preferences)
    df_vetoes = pd.DataFrame(vetoes)
    return df_prefs, df_vetoes

def generate_allocation_scenarios() -> pd.DataFrame:
    print("\n[Step 5] Generating standardized allocation problem scenarios...")
    scenarios = [
        {
            "scenario_id": "pmis_scen_national_pilot",
            "scenario_name": "National Pilot Balanced Cohort",
            "cohort_size_candidates": 500,
            "total_vacancies": 200,
            "enforce_social_reservations": True,
            "enforce_gender_reservations": True,
            "enforce_district_priority": True,
            "max_allocations_per_candidate": 1,
            "min_compatibility_cutoff": 50.0,
            "objective_weight_compatibility": 0.50,
            "objective_weight_diversity": 0.30,
            "objective_weight_preference": 0.20,
        },
        {
            "scenario_id": "pmis_scen_aspirational_stress",
            "scenario_name": "Aspirational District Representation Stress Test",
            "cohort_size_candidates": 500,
            "total_vacancies": 150,
            "enforce_social_reservations": True,
            "enforce_gender_reservations": True,
            "enforce_district_priority": True,
            "max_allocations_per_candidate": 1,
            "min_compatibility_cutoff": 45.0,
            "objective_weight_compatibility": 0.40,
            "objective_weight_diversity": 0.45,
            "objective_weight_preference": 0.15,
        },
        {
            "scenario_id": "pmis_scen_quota_saturation",
            "scenario_name": "Affirmative Quota Saturation Feasibility Test",
            "cohort_size_candidates": 600,
            "total_vacancies": 250,
            "enforce_social_reservations": True,
            "enforce_gender_reservations": True,
            "enforce_district_priority": False,
            "max_allocations_per_candidate": 1,
            "min_compatibility_cutoff": 50.0,
            "objective_weight_compatibility": 0.45,
            "objective_weight_diversity": 0.40,
            "objective_weight_preference": 0.15,
        },
        {
            "scenario_id": "pmis_scen_location_plant_scope",
            "scenario_name": "Local Plant Level Allocation Feasibility Test",
            "cohort_size_candidates": 400,
            "total_vacancies": 120,
            "enforce_social_reservations": True,
            "enforce_gender_reservations": False,
            "enforce_district_priority": True,
            "max_allocations_per_candidate": 1,
            "min_compatibility_cutoff": 50.0,
            "objective_weight_compatibility": 0.60,
            "objective_weight_diversity": 0.20,
            "objective_weight_preference": 0.20,
        },
        {
            "scenario_id": "pmis_scen_edge_case_ineligibility",
            "scenario_name": "Edge Case Veto & Ineligibility Filter Test",
            "cohort_size_candidates": 100,
            "total_vacancies": 50,
            "enforce_social_reservations": False,
            "enforce_gender_reservations": False,
            "enforce_district_priority": False,
            "max_allocations_per_candidate": 1,
            "min_compatibility_cutoff": 50.0,
            "objective_weight_compatibility": 0.80,
            "objective_weight_diversity": 0.10,
            "objective_weight_preference": 0.10,
        },
    ]
    df_scen = pd.DataFrame(scenarios)
    return df_scen

def main():
    print("=" * 80)
    print("PMIS Phase 4: Controlled Synthetic Data Generator")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print(f"Master Seed: {MASTER_SEED}")
    print("=" * 80)

    # 1. Candidates
    target_cands = CONFIG["candidates"]["synthetic_target_count"]
    df_cands = generate_synthetic_candidates(num_candidates=target_cands)
    cands_path = INTERIM_DIR / "interim_synthetic_candidates.parquet"
    df_cands.to_parquet(cands_path, index=False)
    print(f"Saved {len(df_cands)} synthetic candidates to {cands_path}")

    # 2. Internships
    target_ints = CONFIG["internships"]["synthetic_target_count"]
    df_ints = generate_synthetic_internships(num_internships=target_ints)
    ints_path = INTERIM_DIR / "interim_synthetic_internships.parquet"
    df_ints.to_parquet(ints_path, index=False)
    print(f"Saved {len(df_ints)} synthetic internships to {ints_path}")

    # 3. Pairs & Labels
    target_pairs = CONFIG["pairing"]["synthetic_target_pairs"]
    df_pairs, df_labels = generate_stratified_pairs_and_labels(df_cands, df_ints, num_pairs=target_pairs)
    pairs_path = INTERIM_DIR / "interim_synthetic_pairs.parquet"
    labels_path = INTERIM_DIR / "interim_synthetic_labels.parquet"
    df_pairs.to_parquet(pairs_path, index=False)
    df_labels.to_parquet(labels_path, index=False)
    print(f"Saved {len(df_pairs)} synthetic pairs to {pairs_path}")
    print(f"Saved {len(df_labels)} synthetic labels to {labels_path}")

    # 4. Preferences & Vetoes
    df_prefs, df_vetoes = generate_preferences_and_vetoes(df_cands, df_ints, df_pairs)
    prefs_path = INTERIM_DIR / "interim_synthetic_preferences.parquet"
    vetoes_path = INTERIM_DIR / "interim_synthetic_vetoes.parquet"
    df_prefs.to_parquet(prefs_path, index=False)
    df_vetoes.to_parquet(vetoes_path, index=False)
    print(f"Saved {len(df_prefs)} preferences to {prefs_path}")
    print(f"Saved {len(df_vetoes)} vetoes to {vetoes_path}")

    # 5. Scenarios
    df_scen = generate_allocation_scenarios()
    scen_path = INTERIM_DIR / "interim_synthetic_scenarios.parquet"
    df_scen.to_parquet(scen_path, index=False)
    print(f"Saved {len(df_scen)} scenarios to {scen_path}")

    print("\nSynthetic PMIS generation completed successfully.")

if __name__ == "__main__":
    main()
