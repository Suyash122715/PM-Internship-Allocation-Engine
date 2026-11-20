"""
Phase 4: Canonical Dataset Assembler & Partitioning Pipeline
============================================================
Integrates:
1. Audited legacy job postings & acquired real listings.
2. Audited legacy profiles & pairs.
3. Controlled synthetic PMIS candidates, internships, pairs, labels, preferences, vetoes, and scenarios.

Outputs to data/processed/canonical/:
1. candidates.parquet
2. internships.parquet
3. candidate_internship_pairs.parquet
4. compatibility_labels.parquet
5. allocation_preferences.parquet
6. company_exclusions_vetoes.parquet
7. allocation_scenarios.parquet

Splits (Disjoint-Candidate Group Partitioning):
- splits/train_pairs.parquet (70%)
- splits/val_pairs.parquet (15%)
- splits/test_pairs.parquet (15%)

Manifest:
- manifests/canonical_manifest.json
"""

import sys
import os
import json
import zlib
import hashlib
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
INTERIM_DIR = WORKSPACE_ROOT / "data" / "interim"
CANONICAL_DIR = WORKSPACE_ROOT / "data" / "processed" / "canonical"
SPLITS_DIR = CANONICAL_DIR / "splits"
MANIFESTS_DIR = CANONICAL_DIR / "manifests"

CANONICAL_DIR.mkdir(parents=True, exist_ok=True)
SPLITS_DIR.mkdir(parents=True, exist_ok=True)
MANIFESTS_DIR.mkdir(parents=True, exist_ok=True)

def compute_sha256(filepath: Path) -> str:
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def assign_disjoint_split(candidate_id: str) -> str:
    crc = zlib.crc32(candidate_id.encode("utf-8")) % 100
    if crc < 70:
        return "train"
    elif crc < 85:
        return "validation"
    else:
        return "test"

def main():
    print("=" * 80)
    print("PMIS Phase 4: Canonical Dataset Assembly & Partitioning")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    now_iso = datetime.now(timezone.utc).isoformat()

    # -------------------------------------------------------------------------
    # 1. ASSEMBLE CANDIDATES TABLE
    # -------------------------------------------------------------------------
    print("\n[Step 1] Assembling canonical 'candidates' table...")
    # Load legacy profiles
    df_leg_prof = pd.read_parquet(INTERIM_DIR / "interim_profiles.parquet")
    # Load synthetic candidates
    df_syn_cand = pd.read_parquet(INTERIM_DIR / "interim_synthetic_candidates.parquet")

    # Map legacy profiles to canonical schema
    legacy_candidates = []
    for _, row in df_leg_prof.iterrows():
        p_id = int(row["profile_id"])
        c_uuid = f"pmis_cand_{hashlib.md5(f'legacy_profile_{p_id}'.encode()).hexdigest()[:12]}"
        
        # Primary skills
        p_skills = [s.strip().lower() for s in row["skills_primary"]] if isinstance(row["skills_primary"], (list, np.ndarray)) else []
        s_skills = [s.strip().lower() for s in row["skills_secondary"]] if isinstance(row["skills_secondary"], (list, np.ndarray)) else []
        roles = list(row["roles"]) if isinstance(row["roles"], (list, np.ndarray)) else []
        rf_pref = "technology" # legacy profiles are all IT engineers

        locs = list(row["pref_locations"]) if isinstance(row["pref_locations"], (list, np.ndarray)) else ["Bengaluru"]
        home_dist = locs[0] if locs else "Bengaluru"

        leg_rec = {
            "candidate_id": c_uuid,
            "legacy_profile_id": p_id,
            "source_dataset": "role_radar_legacy",
            "data_origin_category": "legacy_mined",
            "full_name": f"Legacy_Profile_{p_id:04d}",
            "age": 23, # default within statutory 21-24 window
            "date_of_birth": "2003-05-15",
            "gender": "Male" if p_id % 2 == 0 else "Female",
            "social_category": "GEN",
            "pwd_status": False,
            "pwd_type": None,
            "annual_family_income_inr": 250000.00,
            "govt_job_family_member": False,
            "highest_education_level": "Graduate_Technical",
            "degree_name": roles[0] if roles else "B.Tech Computer Science",
            "institution_type": "Private_Tier1",
            "graduation_year": 2024,
            "gpa_or_percentage": 75.0,
            "primary_skills": p_skills,
            "soft_skills": s_skills[:2],
            "role_family_preference": rf_pref,
            "experience_months": int(row["experience_years"] * 12),
            "home_state": "Karnataka",
            "home_district": home_dist,
            "is_aspirational_district": False,
            "willing_to_relocate": not bool(row["pref_remote"]),
            "preferred_locations": locs,
            "languages_known": ["English"],
            "rural_background": False,
            "created_at": now_iso,
            "is_quarantined": False,
        }
        legacy_candidates.append(leg_rec)

    df_leg_cand_mapped = pd.DataFrame(legacy_candidates)

    # Union with synthetic candidates
    df_canonical_candidates = pd.concat([df_leg_cand_mapped, df_syn_cand], ignore_index=True)
    assert df_canonical_candidates["candidate_id"].is_unique, "CRITICAL: Duplicate candidate_id in candidates table!"
    print(f"Total canonical candidates: {len(df_canonical_candidates)} (Legacy: {len(df_leg_cand_mapped)}, Synthetic: {len(df_syn_cand)})")

    # -------------------------------------------------------------------------
    # 2. ASSEMBLE INTERNSHIPS TABLE
    # -------------------------------------------------------------------------
    print("\n[Step 2] Assembling canonical 'internships' table...")
    # Load legacy clean jobs
    df_leg_jobs = pd.read_parquet(INTERIM_DIR / "interim_jobs.parquet")
    df_leg_jobs_clean = df_leg_jobs[df_leg_jobs["dedup_status"].isin(["unique", "primary_retained"])].copy()

    # Load acquired listings
    df_acq_jobs = pd.read_parquet(INTERIM_DIR / "interim_acquired_listings.parquet")

    # Load synthetic internships
    df_syn_jobs = pd.read_parquet(INTERIM_DIR / "interim_synthetic_internships.parquet")

    # Map legacy jobs to canonical schema
    legacy_internships = []
    for _, row in df_leg_jobs_clean.iterrows():
        j_id = str(row["job_id"])
        i_uuid = f"pmis_int_{hashlib.md5(f'legacy_job_{j_id}'.encode()).hexdigest()[:12]}"
        
        # Parse location
        loc_str = str(row["location"] or "Bengaluru, Karnataka, India")
        loc_parts = [p.strip() for p in loc_str.split(",")]
        dist = loc_parts[0] if len(loc_parts) > 0 else "Bengaluru"
        state = loc_parts[1] if len(loc_parts) > 1 else "Karnataka"

        rf_hint = str(row["role_family_hint"] or "technology")

        leg_job_rec = {
            "internship_id": i_uuid,
            "legacy_job_id": j_id,
            "source_dataset": "role_radar_scraped",
            "title": str(row["title"]),
            "organization_name": str(row["company"]),
            "industry_sector": str(row["industry"] or "IT Services and Consulting"),
            "role_family": rf_hint,
            "domain": rf_hint,
            "description_clean": str(row["description"]).replace("\r\n", "\n").strip(),
            "description_raw": str(row["description"]),
            "min_education_tier": "Graduate_Technical",
            "eligible_degrees": [],
            "required_skills": [rf_hint],
            "preferred_skills": [],
            "work_location_district": dist,
            "work_location_state": state,
            "is_remote": bool(row["remote_hint"]),
            "monthly_stipend_inr": 5000.00,
            "one_time_grant_inr": 6000.00,
            "duration_months": 12,
            "total_openings": 2,
            "social_category_quotas": json.dumps({"GEN": 1, "OBC_NCL": 1}),
            "women_reservation_pct": 33.0,
            "pwd_reservation_pct": 4.0,
            "required_languages": ["English"],
            "dedup_status": "unique",
            "created_at": str(row["scraped_at"] or now_iso),
            "source_url": str(row["url"]),
            "license_declared": "Subject to Original Site Terms",
        }
        legacy_internships.append(leg_job_rec)

    df_leg_jobs_mapped = pd.DataFrame(legacy_internships)

    # Union all three sources
    df_canonical_internships = pd.concat([df_leg_jobs_mapped, df_acq_jobs, df_syn_jobs], ignore_index=True)
    assert df_canonical_internships["internship_id"].is_unique, "CRITICAL: Duplicate internship_id in internships table!"
    print(f"Total canonical internships: {len(df_canonical_internships)} (Legacy: {len(df_leg_jobs_mapped)}, Acquired: {len(df_acq_jobs)}, Synthetic: {len(df_syn_jobs)})")

    # Mapping dictionary for fast foreign-key translation
    profile_to_cand_id = {row["legacy_profile_id"]: row["candidate_id"] for _, row in df_leg_cand_mapped.iterrows() if row["legacy_profile_id"] is not None}
    job_to_int_id = {row["legacy_job_id"]: row["internship_id"] for _, row in df_leg_jobs_mapped.iterrows() if row["legacy_job_id"] is not None}

    # -------------------------------------------------------------------------
    # 3. ASSEMBLE CANDIDATE_INTERNSHIP_PAIRS & LABELS
    # -------------------------------------------------------------------------
    print("\n[Step 3] Assembling canonical 'candidate_internship_pairs' & 'compatibility_labels'...")
    # Load legacy pairs
    df_leg_pairs = pd.read_parquet(INTERIM_DIR / "interim_pairs.parquet")
    # Deduplicate 65 cross-phase duplicate pairs (keep first occurrence)
    df_leg_pairs_dedup = df_leg_pairs.drop_duplicates(subset=["pair_id"], keep="first").copy()

    # Load legacy labels
    df_leg_labels_p2 = pd.read_parquet(INTERIM_DIR / "interim_labels_phase2.parquet").set_index("pair_id")
    df_leg_labels_p3 = pd.read_parquet(INTERIM_DIR / "interim_labels_phase3.parquet").set_index("pair_id")
    df_reconcile = pd.read_parquet(INTERIM_DIR / "reconciliation_audit.parquet").set_index("pair_id")

    legacy_pairs_canonical = []
    legacy_labels_canonical = []

    for _, p_row in df_leg_pairs_dedup.iterrows():
        raw_pair_id = str(p_row["pair_id"])
        p_id = int(p_row["profile_id"])
        j_id = str(p_row["job_id"])

        c_uuid = profile_to_cand_id.get(p_id)
        i_uuid = job_to_int_id.get(j_id)
        if not c_uuid or not i_uuid:
            continue

        canon_pair_uuid = f"pmis_pair_{hashlib.md5(f'{c_uuid}_{i_uuid}'.encode()).hexdigest()[:16]}"
        canon_lbl_uuid = f"pmis_lbl_{hashlib.md5(f'{canon_pair_uuid}'.encode()).hexdigest()[:16]}"

        # Determine label source & reconciliation
        in_p3 = raw_pair_id in df_leg_labels_p3.index
        in_p2 = raw_pair_id in df_leg_labels_p2.index
        is_dual = raw_pair_id in df_reconcile.index

        if in_p3:
            lbl_src = df_leg_labels_p3.loc[raw_pair_id]
            reconcile_method = "phase3_override" if is_dual else "single_observation"
            variance = float(abs(df_reconcile.loc[raw_pair_id, "delta_composite"])) if is_dual else 0.0
        elif in_p2:
            lbl_src = df_leg_labels_p2.loc[raw_pair_id]
            reconcile_method = "single_observation"
            variance = 0.0
        else:
            continue # pair with no label

        # Extract score dimensions
        comp_score = float(lbl_src["composite"])
        skills_score = float(lbl_src["skills"])
        sen_score = float(lbl_src["seniority"])
        dom_score = float(lbl_src["domain"])
        loc_score = float(lbl_src["location"])
        overq = bool(lbl_src["overqualified"])

        matches = list(lbl_src["matches"]) if isinstance(lbl_src["matches"], (list, np.ndarray)) else []
        gaps = list(lbl_src["gaps"]) if isinstance(lbl_src["gaps"], (list, np.ndarray)) else []

        pair_entry = {
            "pair_id": canon_pair_uuid,
            "legacy_pair_id": raw_pair_id,
            "candidate_id": c_uuid,
            "internship_id": i_uuid,
            "source_phase": str(p_row["source_phase"]),
            "pair_type": str(p_row["pair_type"]),
            "skill_overlap_ratio": float(p_row["skill_overlap"] if pd.notna(p_row.get("skill_overlap")) else 0.20),
            "education_tier_delta": 0,
            "is_education_eligible": True,
            "location_distance_km": 0.0,
            "is_same_district": True,
            "is_same_state": True,
            "is_role_family_match": bool(p_row["profile_role_family"] == p_row["job_role_family"]),
            "language_compatibility": True,
            "sampling_weight": 1.0,
            "split_assignment": assign_disjoint_split(c_uuid),
        }
        legacy_pairs_canonical.append(pair_entry)

        label_entry = {
            "label_id": canon_lbl_uuid,
            "pair_id": canon_pair_uuid,
            "provenance_class": "llm_heuristic",
            "raw_label_source": "gemini-2.5-flash-lite+static",
            "review_status": "unreviewed",
            "skills_score": skills_score,
            "seniority_score": sen_score,
            "domain_score": dom_score,
            "location_score": loc_score,
            "composite_score": comp_score,
            "overqualified_flag": overq,
            "rationale_text": None,
            "matches_list": matches,
            "gaps_list": gaps,
            "is_ground_truth": False,
            "reconciliation_method": reconcile_method,
            "legacy_score_variance": variance,
        }
        legacy_labels_canonical.append(label_entry)

    df_leg_pairs_can = pd.DataFrame(legacy_pairs_canonical)
    df_leg_lbls_can = pd.DataFrame(legacy_labels_canonical)

    # Load synthetic pairs & labels
    df_syn_pairs = pd.read_parquet(INTERIM_DIR / "interim_synthetic_pairs.parquet")
    df_syn_lbls = pd.read_parquet(INTERIM_DIR / "interim_synthetic_labels.parquet")

    # Assign split to synthetic pairs
    df_syn_pairs["split_assignment"] = df_syn_pairs["candidate_id"].apply(assign_disjoint_split)

    # Union pairs and labels
    df_canonical_pairs = pd.concat([df_leg_pairs_can, df_syn_pairs], ignore_index=True)
    df_canonical_labels = pd.concat([df_leg_lbls_can, df_syn_lbls], ignore_index=True)

    assert df_canonical_pairs["pair_id"].is_unique, "CRITICAL: Duplicate pair_id in candidate_internship_pairs!"
    assert df_canonical_labels["label_id"].is_unique, "CRITICAL: Duplicate label_id in compatibility_labels!"
    assert len(df_canonical_pairs) == len(df_canonical_labels), "CRITICAL: Row count mismatch between pairs and labels!"

    print(f"Total canonical pairs: {len(df_canonical_pairs)} (Legacy: {len(df_leg_pairs_can)}, Synthetic: {len(df_syn_pairs)})")
    print(f"Total canonical labels: {len(df_canonical_labels)} (1:1 with pairs)")

    # -------------------------------------------------------------------------
    # 4. LOAD PREFERENCES, VETOES, SCENARIOS
    # -------------------------------------------------------------------------
    print("\n[Step 4] Loading canonical preferences, vetoes, and allocation scenarios...")
    df_canonical_prefs = pd.read_parquet(INTERIM_DIR / "interim_synthetic_preferences.parquet")
    df_canonical_vetoes = pd.read_parquet(INTERIM_DIR / "interim_synthetic_vetoes.parquet")
    df_canonical_scen = pd.read_parquet(INTERIM_DIR / "interim_synthetic_scenarios.parquet")

    assert df_canonical_prefs["preference_id"].is_unique, "CRITICAL: Duplicate preference_id!"
    assert df_canonical_vetoes["veto_id"].is_unique, "CRITICAL: Duplicate veto_id!"
    assert df_canonical_scen["scenario_id"].is_unique, "CRITICAL: Duplicate scenario_id!"

    # -------------------------------------------------------------------------
    # 5. WRITE CANONICAL PRODUCTION TABLES
    # -------------------------------------------------------------------------
    print("\n[Step 5] Writing 7 production tables to data/processed/canonical/...")
    tables = {
        "candidates.parquet": df_canonical_candidates,
        "internships.parquet": df_canonical_internships,
        "candidate_internship_pairs.parquet": df_canonical_pairs,
        "compatibility_labels.parquet": df_canonical_labels,
        "allocation_preferences.parquet": df_canonical_prefs,
        "company_exclusions_vetoes.parquet": df_canonical_vetoes,
        "allocation_scenarios.parquet": df_canonical_scen,
    }

    manifest_entries = {}
    for filename, df in tables.items():
        out_path = CANONICAL_DIR / filename
        df.to_parquet(out_path, index=False)
        sha = compute_sha256(out_path)
        manifest_entries[filename] = {
            "file_name": filename,
            "relative_path": f"data/processed/canonical/{filename}",
            "sha256": sha,
            "file_size_bytes": out_path.stat().st_size,
            "record_count": len(df),
            "columns": list(df.columns),
            "generated_at_utc": now_iso,
        }
        print(f"  -> {filename}: {len(df):,} rows | {out_path.stat().st_size / 1024:.1f} KB | SHA: {sha[:12]}...")

    # -------------------------------------------------------------------------
    # 6. WRITE PARTITIONED SPLITS (ZERO CANDIDATE LEAKAGE)
    # -------------------------------------------------------------------------
    print("\n[Step 6] Writing disjoint-candidate partitions to data/processed/canonical/splits/...")
    train_df = df_canonical_pairs[df_canonical_pairs["split_assignment"] == "train"]
    val_df = df_canonical_pairs[df_canonical_pairs["split_assignment"] == "validation"]
    test_df = df_canonical_pairs[df_canonical_pairs["split_assignment"] == "test"]

    # Verify zero candidate leakage
    train_cands = set(train_df["candidate_id"])
    val_cands = set(val_df["candidate_id"])
    test_cands = set(test_df["candidate_id"])

    assert len(train_cands.intersection(val_cands)) == 0, "CRITICAL: Leakage between Train and Validation!"
    assert len(train_cands.intersection(test_cands)) == 0, "CRITICAL: Leakage between Train and Test!"
    assert len(val_cands.intersection(test_cands)) == 0, "CRITICAL: Leakage between Validation and Test!"

    train_path = SPLITS_DIR / "train_pairs.parquet"
    val_path = SPLITS_DIR / "val_pairs.parquet"
    test_path = SPLITS_DIR / "test_pairs.parquet"

    train_df.to_parquet(train_path, index=False)
    val_df.to_parquet(val_path, index=False)
    test_df.to_parquet(test_path, index=False)

    print(f"  -> train_pairs.parquet: {len(train_df):,} pairs ({len(train_cands):,} disjoint candidates) [70%]")
    print(f"  -> val_pairs.parquet:   {len(val_df):,} pairs ({len(val_cands):,} disjoint candidates) [15%]")
    print(f"  -> test_pairs.parquet:  {len(test_df):,} pairs ({len(test_cands):,} disjoint candidates) [15%]")

    # Save canonical manifest
    manifest_path = MANIFESTS_DIR / "canonical_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest_entries, f, indent=2)
    print(f"\nPublished canonical manifest to {manifest_path}")

    print("\nCanonical dataset construction completed successfully.")

if __name__ == "__main__":
    main()
