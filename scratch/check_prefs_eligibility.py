import sys
import os
sys.path.insert(0, os.path.abspath("."))

import pandas as pd
from src.allocation.schemas import CandidateProfile, InternshipListing, CandidatePreference, EducationTier
from src.allocation.eligibility import EligibilityEngine

cands = pd.read_parquet("data/processed/canonical/candidates.parquet").set_index("candidate_id")
ints = pd.read_parquet("data/processed/canonical/internships.parquet").set_index("internship_id")
prefs = pd.read_parquet("data/processed/canonical/allocation_preferences.parquet")

ee = EligibilityEngine()
inelig_count = 0
inelig_tier = 0
inelig_statutory = 0

for _, row in prefs.iterrows():
    c_id, i_id = row["candidate_id"], row["internship_id"]
    c = cands.loc[c_id]
    i = ints.loc[i_id]
    cp = CandidateProfile(
        candidate_id=c_id,
        age=int(c["age"]),
        annual_family_income_inr=float(c["annual_family_income_inr"]),
        govt_job_family_member=bool(c["govt_job_family_member"]),
        highest_education_level=str(c["highest_education_level"]),
        institution_type=str(c["institution_type"]),
        degree_name=str(c["degree_name"])
    )
    il = InternshipListing(
        internship_id=i_id,
        organization_name=str(i["organization_name"]),
        min_education_tier=str(i["min_education_tier"]),
        total_openings=int(i["total_openings"])
    )
    res = ee.check_pair_eligibility(cp, il)
    if not res.is_eligible:
        inelig_count += 1
        if not EducationTier.satisfies_floor(cp.highest_education_level, il.min_education_tier):
            inelig_tier += 1
        cand_stat = ee.check_candidate_statutory_eligibility(cp)
        if not cand_stat.is_eligible:
            inelig_statutory += 1

print(f"Total candidate stated preferences: {len(prefs):,}")
print(f"Ineligible preferences:             {inelig_count:,} ({inelig_count/len(prefs)*100:.2f}%)")
print(f"  - Ineligible due to Tier Floor:   {inelig_tier:,} ({inelig_tier/len(prefs)*100:.2f}%)")
print(f"  - Ineligible due to Statutory:    {inelig_statutory:,} ({inelig_statutory/len(prefs)*100:.2f}%)")
print(f"Eligible preferences:               {len(prefs) - inelig_count:,} ({(len(prefs) - inelig_count)/len(prefs)*100:.2f}%)")
