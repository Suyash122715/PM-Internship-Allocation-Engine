"""
Phase 3: Interim Normalization, Deduplication and Referential Integrity Pipeline
==================================================================================
Project: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme
Run: python scripts/build_interim_pipeline.py
Output:
  - data/interim/source_manifest.json
  - data/interim/interim_jobs.parquet
  - data/interim/job_dedup_audit.parquet
  - data/interim/job_dedup_audit.json
  - data/interim/interim_profiles.parquet
  - data/interim/interim_pairs.parquet
  - data/interim/interim_labels_phase2.parquet
  - data/interim/interim_labels_phase3.parquet
  - data/interim/quarantine_phase3_orphans.parquet
  - data/interim/reconciliation_audit.parquet
  - data/interim/interim_gold_labels.parquet
  - data/interim/pipeline_metrics.json
  - docs/interim_pipeline_report.md
"""

import sys
import os
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict, Counter

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

# Reconfigure stdout for utf-8 on Windows
try:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# Define paths
WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
RAW_DIR = WORKSPACE_ROOT / "data" / "raw" / "role_radar"
INTERIM_DIR = WORKSPACE_ROOT / "data" / "interim"
DOCS_DIR = WORKSPACE_ROOT / "docs"

INTERIM_DIR.mkdir(parents=True, exist_ok=True)
DOCS_DIR.mkdir(parents=True, exist_ok=True)

def compute_sha256(filepath: Path) -> str:
    hasher = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(65536):
            hasher.update(chunk)
    return hasher.hexdigest()

def main():
    print("=" * 80)
    print("Starting PMIS Interim Pipeline (Phase 3)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    # -------------------------------------------------------------------------
    # 1. RAW DATA INGESTION & INTEGRITY MANIFEST
    # -------------------------------------------------------------------------
    print("\n[Step 1] Ingesting Raw Data & Generating Manifest...")
    raw_files = [
        "scraped_jobs.json",
        "synthetic_profiles.json",
        "phase2_pairs.json",
        "phase2_labels.json",
        "phase3_pairs.json",
        "phase3_labels.json",
        "gold_labels.json",
        "benchmarks.json",
    ]

    manifest = {}
    raw_data = {}

    for fname in raw_files:
        fpath = RAW_DIR / fname
        if not fpath.exists():
            raise FileNotFoundError(f"CRITICAL: Required raw file missing: {fpath}")
        
        sha256_hash = compute_sha256(fpath)
        file_size = fpath.stat().st_size
        with open(fpath, "r", encoding="utf-8") as f:
            data = json.load(f)
        
        raw_data[fname] = data
        record_count = len(data) if isinstance(data, list) else (
            sum(len(v) for v in data.values() if isinstance(v, list)) if isinstance(data, dict) else 1
        )
        
        manifest[fname] = {
            "file_name": fname,
            "relative_path": f"data/raw/role_radar/{fname}",
            "sha256": sha256_hash,
            "file_size_bytes": file_size,
            "record_count": record_count,
            "container_type": type(data).__name__,
            "ingested_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        print(f"  [OK] {fname:25s} | {record_count:6d} records | {file_size/1024:8.1f} KB | SHA: {sha256_hash[:12]}...")

    manifest_path = INTERIM_DIR / "source_manifest.json"
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print(f"  -> Saved manifest to {manifest_path}")

    # -------------------------------------------------------------------------
    # 2. JOB NORMALIZATION & DEDUPLICATION AUDIT
    # -------------------------------------------------------------------------
    print("\n[Step 2] Normalizing Scraped Jobs & Deduplication Audit...")
    jobs_raw = raw_data["scraped_jobs.json"]
    total_raw_jobs = len(jobs_raw)
    assert total_raw_jobs == 2500, f"Expected 2500 jobs, found {total_raw_jobs}"

    # Group jobs by ID to detect duplicates
    jobs_by_id = defaultdict(list)
    for idx, job in enumerate(jobs_raw):
        jobs_by_id[job["id"]].append((idx, job))

    duplicate_groups = {jid: instances for jid, instances in jobs_by_id.items() if len(instances) > 1}
    print(f"  Total job records: {total_raw_jobs}")
    print(f"  Distinct job IDs: {len(jobs_by_id)}")
    print(f"  Duplicate job IDs detected: {len(duplicate_groups)}")

    # Audit each duplicate group
    dedup_audit_records = []
    job_normalized_records = []

    for idx, job in enumerate(jobs_raw):
        jid = job["id"]
        instances = jobs_by_id[jid]
        is_duplicate = len(instances) > 1
        
        if is_duplicate:
            # Determine rank within group
            instance_indices = [inst[0] for inst in instances]
            rank = instance_indices.index(idx) + 1
            primary_row = instance_indices[0]
            
            # Check if content is exact match with primary
            primary_job = instances[0][1]
            diff_fields = [k for k in job if job[k] != primary_job[k]]
            
            if rank == 1:
                dedup_status = "primary_retained"
            else:
                dedup_status = "duplicate_suppressed" if len(diff_fields) == 0 else "conflict_flagged"
            
            dedup_audit_records.append({
                "job_id": jid,
                "source_row_index": idx,
                "duplicate_group_size": len(instances),
                "duplicate_rank": rank,
                "primary_row_index": primary_row,
                "dedup_status": dedup_status,
                "is_exact_match": len(diff_fields) == 0,
                "differing_fields": diff_fields,
                "scraped_at": job.get("scraped_at"),
                "title": job.get("title"),
                "company": job.get("company"),
                "location": job.get("location"),
            })
        else:
            dedup_status = "unique"

        # Normalized record
        job_normalized_records.append({
            "internship_id": f"pmis_int_{jid}",
            "job_id": jid,
            "source_row_index": idx,
            "dedup_status": dedup_status,
            "is_duplicate": is_duplicate,
            "title": job.get("title"),
            "company": job.get("company"),
            "location": job.get("location"),
            "description": job.get("description"),
            "industry": job.get("industry"),
            "seniority_level": job.get("seniority_level"),
            "employment_type": job.get("employment_type"),
            "job_function": job.get("job_function"),
            "url": job.get("url"),
            "posted_at": job.get("posted_at"),
            "scraped_at": job.get("scraped_at"),
            "role_family_hint": job.get("role_family_hint"),
            "domain_hint": job.get("domain_hint"),
            "experience_years_hint": job.get("experience_years_hint"),
            "remote_hint": job.get("remote_hint"),
        })

    df_jobs = pd.DataFrame(job_normalized_records)
    df_dedup_audit = pd.DataFrame(dedup_audit_records)

    # Invariants check
    assert len(df_jobs) == 2500, "df_jobs row count mismatch"
    assert len(df_dedup_audit) == 58, f"Expected 58 duplicate rows in audit, got {len(df_dedup_audit)}"
    assert (df_jobs["dedup_status"] == "primary_retained").sum() == 29
    assert (df_jobs["dedup_status"] == "duplicate_suppressed").sum() == 29
    assert (df_jobs["dedup_status"] == "unique").sum() == 2442
    assert (df_jobs["dedup_status"].isin(["unique", "primary_retained"])).sum() == 2471

    # Save to Parquet
    df_jobs.to_parquet(INTERIM_DIR / "interim_jobs.parquet", engine="pyarrow", index=False)
    df_dedup_audit.to_parquet(INTERIM_DIR / "job_dedup_audit.parquet", engine="pyarrow", index=False)
    with open(INTERIM_DIR / "job_dedup_audit.json", "w", encoding="utf-8") as f:
        json.dump(dedup_audit_records, f, indent=2)
    print(f"  [OK] interim_jobs.parquet saved: {len(df_jobs)} rows (2,471 unique postings)")
    print(f"  [OK] job_dedup_audit.parquet & .json saved: {len(df_dedup_audit)} rows across {len(duplicate_groups)} duplicate IDs")

    # -------------------------------------------------------------------------
    # 3. CANDIDATE PROFILE NORMALIZATION
    # -------------------------------------------------------------------------
    print("\n[Step 3] Normalizing Candidate Profiles...")
    profiles_raw = raw_data["synthetic_profiles.json"]
    total_profiles = len(profiles_raw)
    assert total_profiles == 640, f"Expected 640 profiles, got {total_profiles}"

    profile_records = []
    seen_profile_ids = set()
    for idx, p in enumerate(profiles_raw):
        pid = p["profile_id"]
        assert pid not in seen_profile_ids, f"Duplicate profile_id {pid} found at index {idx}"
        seen_profile_ids.add(pid)

        # preferences dict
        pref = p.get("preferences", {}) or {}
        pref_locations = pref.get("locations", []) or []
        pref_remote = pref.get("remote", None)
        pref_min_salary = pref.get("min_salary", None)
        pref_company_sizes = pref.get("company_sizes", []) or []

        profile_records.append({
            "candidate_id": f"pmis_cand_{pid}",
            "profile_id": pid,
            "source_row_index": idx,
            "roles": p.get("roles", []),
            "skills_primary": p.get("skills_primary", []),
            "skills_secondary": p.get("skills_secondary", []),
            "experience_years": p.get("experience_years"),
            "seniority": p.get("seniority"),
            "domains": p.get("domains", []),
            "pref_locations": pref_locations,
            "pref_remote": pref_remote,
            "pref_min_salary": pref_min_salary,
            "pref_company_sizes": pref_company_sizes,
            "career_intent": p.get("career_intent"),
            "dealbreakers": p.get("dealbreakers", []),
        })

    df_profiles = pd.DataFrame(profile_records)
    assert len(df_profiles) == 640, "df_profiles count mismatch"
    assert df_profiles["profile_id"].min() == 1
    assert df_profiles["profile_id"].max() == 840

    df_profiles.to_parquet(INTERIM_DIR / "interim_profiles.parquet", engine="pyarrow", index=False)
    print(f"  [OK] interim_profiles.parquet saved: {len(df_profiles)} rows (IDs 1–840 with gap 311–510 preserved)")

    # -------------------------------------------------------------------------
    # 4. PAIR NORMALIZATION & REFERENTIAL INTEGRITY
    # -------------------------------------------------------------------------
    print("\n[Step 4] Normalizing Candidate–Job Pairs & Referential Integrity...")
    p2_pairs_raw = raw_data["phase2_pairs.json"]
    p3_pairs_raw = raw_data["phase3_pairs.json"]

    assert len(p2_pairs_raw) == 5000, "phase2_pairs count mismatch"
    assert len(p3_pairs_raw) == 5000, "phase3_pairs count mismatch"

    existing_job_ids = set(df_jobs["job_id"].unique())
    existing_profile_ids = set(df_profiles["profile_id"].unique())

    # Check cross-phase overlap
    p2_pair_ids = set(x["pair_id"] for x in p2_pairs_raw)
    p3_pair_ids = set(x["pair_id"] for x in p3_pairs_raw)
    shared_pair_ids = p2_pair_ids.intersection(p3_pair_ids)
    assert len(shared_pair_ids) == 65, f"Expected 65 shared pairs, got {len(shared_pair_ids)}"
    print(f"  Cross-phase shared pair IDs: {len(shared_pair_ids)}")

    pair_records = []
    
    # Ingest Phase 2 pairs
    for idx, p in enumerate(p2_pairs_raw):
        pid = p["profile_id"]
        jid = p["job_id"]
        pair_id = p["pair_id"]
        pair_records.append({
            "pair_id": pair_id,
            "source_phase": "phase2",
            "source_row_index": idx,
            "profile_id": pid,
            "job_id": jid,
            "candidate_id": f"pmis_cand_{pid}",
            "internship_id": f"pmis_int_{jid}",
            "pair_type": p.get("pair_type"),
            "profile_role_family": p.get("profile_role_family"),
            "job_role_family": p.get("job_role_family"),
            "profile_seniority": p.get("profile_seniority"),
            "skill_overlap": None,  # Not present in Phase 2
            "profile_exists": pid in existing_profile_ids,
            "job_exists": jid in existing_job_ids,
            "is_cross_phase_duplicate": pair_id in shared_pair_ids,
        })

    # Ingest Phase 3 pairs
    for idx, p in enumerate(p3_pairs_raw):
        pid = p["profile_id"]
        jid = p["job_id"]
        pair_id = p["pair_id"]
        pair_records.append({
            "pair_id": pair_id,
            "source_phase": "phase3",
            "source_row_index": idx,
            "profile_id": pid,
            "job_id": jid,
            "candidate_id": f"pmis_cand_{pid}",
            "internship_id": f"pmis_int_{jid}",
            "pair_type": p.get("pair_type"),
            "profile_role_family": p.get("profile_role_family"),
            "job_role_family": p.get("job_role_family"),
            "profile_seniority": p.get("profile_seniority"),
            "skill_overlap": p.get("skill_overlap"),
            "profile_exists": pid in existing_profile_ids,
            "job_exists": jid in existing_job_ids,
            "is_cross_phase_duplicate": pair_id in shared_pair_ids,
        })

    df_pairs = pd.DataFrame(pair_records)
    assert len(df_pairs) == 10000, "df_pairs total count mismatch"
    assert df_pairs["profile_exists"].all(), "Unexpected missing profile in pairs!"
    assert df_pairs["job_exists"].all(), "Unexpected missing job in pairs!"
    print(f"  [OK] Total pair records ingested: {len(df_pairs)} (5,000 Phase 2 + 5,000 Phase 3)")
    print(f"  [OK] Referential integrity: 100% profiles exist ({len(existing_profile_ids)} universe), 100% jobs exist")

    df_pairs.to_parquet(INTERIM_DIR / "interim_pairs.parquet", engine="pyarrow", index=False)
    print(f"  [OK] interim_pairs.parquet saved")

    # -------------------------------------------------------------------------
    # 5. LABEL NORMALIZATION & CROSS-PHASE RECONCILIATION
    # -------------------------------------------------------------------------
    print("\n[Step 5] Normalizing Labels & Cross-Phase Reconciliation...")
    p2_labels_raw = raw_data["phase2_labels.json"]
    p3_labels_raw = raw_data["phase3_labels.json"]

    assert len(p2_labels_raw) == 4945, "phase2_labels count mismatch"
    assert len(p3_labels_raw) == 22465, "phase3_labels count mismatch"

    # Map Phase 2 labels
    p2_label_map = {}
    p2_label_records = []
    for idx, l in enumerate(p2_labels_raw):
        pair_id = l["pair_id"]
        p2_label_map[pair_id] = l
        p2_label_records.append({
            "pair_id": pair_id,
            "source_row_index": idx,
            "skills": l.get("skills"),
            "seniority": l.get("seniority"),
            "domain": l.get("domain"),
            "location": l.get("location"),
            "composite": l.get("composite"),
            "overqualified": l.get("overqualified"),
            "matches": l.get("matches", []),
            "gaps": l.get("gaps", []),
            "label_source": l.get("label_source"),
            "confidence": l.get("confidence"),
            "provenance_class": "llm_heuristic",
            "is_ground_truth": False,
            "in_phase2_pairs": pair_id in p2_pair_ids,
            "in_phase3_pairs": pair_id in p3_pair_ids,
        })
    df_p2_labels = pd.DataFrame(p2_label_records)
    df_p2_labels.to_parquet(INTERIM_DIR / "interim_labels_phase2.parquet", engine="pyarrow", index=False)
    print(f"  [OK] interim_labels_phase2.parquet saved: {len(df_p2_labels)} rows")

    # Map Phase 3 labels & classify linkage
    p3_label_map = {}
    p3_label_records = []
    orphan_records = []

    matched_p3_count = 0
    matched_p2_only_count = 0
    orphan_count = 0

    for idx, l in enumerate(p3_labels_raw):
        pair_id = l["pair_id"]
        p3_label_map[pair_id] = l
        
        # Parse profile_id and job_id from pair_id "{pid}_{jid}"
        parts = pair_id.split("_", 1)
        pid = int(parts[0]) if parts[0].isdigit() else None
        jid = parts[1] if len(parts) > 1 else None

        in_p3 = pair_id in p3_pair_ids
        in_p2 = pair_id in p2_pair_ids

        if in_p3:
            linkage_status = "matched_phase3_pairs"
            matched_p3_count += 1
        elif in_p2:
            linkage_status = "matched_phase2_pairs_only"
            matched_p2_only_count += 1
        else:
            linkage_status = "unmatched_orphan"
            orphan_count += 1

            profile_exists = pid in existing_profile_ids if pid else False
            job_exists = jid in existing_job_ids if jid else False
            
            quarantine_reason = (
                "missing_pair_definition_and_unindexed_profile" if not profile_exists
                else "missing_pair_definition"
            )

            orphan_records.append({
                "pair_id": pair_id,
                "source_row_index": idx,
                "profile_id": pid,
                "job_id": jid,
                "skills": l.get("skills"),
                "seniority": l.get("seniority"),
                "domain": l.get("domain"),
                "location": l.get("location"),
                "composite": l.get("composite"),
                "overqualified": l.get("overqualified"),
                "matches": l.get("matches", []),
                "gaps": l.get("gaps", []),
                "label_source": l.get("label_source"),
                "confidence": l.get("confidence"),
                "provenance_class": "llm_heuristic",
                "is_ground_truth": False,
                "profile_exists_in_synthetic_profiles": profile_exists,
                "job_exists_in_scraped_jobs": job_exists,
                "quarantine_reason": quarantine_reason,
            })

        p3_label_records.append({
            "pair_id": pair_id,
            "source_row_index": idx,
            "profile_id_extracted": pid,
            "job_id_extracted": jid,
            "skills": l.get("skills"),
            "seniority": l.get("seniority"),
            "domain": l.get("domain"),
            "location": l.get("location"),
            "composite": l.get("composite"),
            "overqualified": l.get("overqualified"),
            "matches": l.get("matches", []),
            "gaps": l.get("gaps", []),
            "label_source": l.get("label_source"),
            "confidence": l.get("confidence"),
            "linkage_status": linkage_status,
            "provenance_class": "llm_heuristic",
            "is_ground_truth": False,
        })

    assert matched_p3_count == 4975, f"Expected 4975 matched P3 labels, got {matched_p3_count}"
    assert matched_p2_only_count == 662, f"Expected 662 P2-only matched labels, got {matched_p2_only_count}"
    assert orphan_count == 16828, f"Expected 16828 orphans, got {orphan_count}"
    assert len(orphan_records) == 16828

    df_p3_labels = pd.DataFrame(p3_label_records)
    df_orphans = pd.DataFrame(orphan_records)

    df_p3_labels.to_parquet(INTERIM_DIR / "interim_labels_phase3.parquet", engine="pyarrow", index=False)
    df_orphans.to_parquet(INTERIM_DIR / "quarantine_phase3_orphans.parquet", engine="pyarrow", index=False)
    print(f"  [OK] interim_labels_phase3.parquet saved: {len(df_p3_labels)} rows")
    print(f"  [OK] quarantine_phase3_orphans.parquet saved: {len(df_orphans)} quarantined rows (100% preserved)")

    # -------------------------------------------------------------------------
    # 6. CROSS-PHASE RECONCILIATION AUDIT (Preserving both versions)
    print("\n[Step 6] Constructing Cross-Phase Reconciliation Audit...")
    shared_labeled_pairs = sorted(list(set(p2_label_map.keys()).intersection(set(p3_label_map.keys()))))
    assert len(shared_labeled_pairs) == 717, f"Expected 717 pairs labeled in both phases, got {len(shared_labeled_pairs)}"
    shared_in_both_pair_files = [pid for pid in shared_labeled_pairs if pid in shared_pair_ids]
    assert len(shared_in_both_pair_files) == 64, f"Expected 64 in both pair files, got {len(shared_in_both_pair_files)}"

    reconciliation_records = []
    for pair_id in shared_labeled_pairs:
        l2 = p2_label_map[pair_id]
        l3 = p3_label_map[pair_id]

        delta_skills = l3["skills"] - l2["skills"]
        delta_composite = l3["composite"] - l2["composite"]
        delta_seniority = l3["seniority"] - l2["seniority"]
        delta_domain = l3["domain"] - l2["domain"]
        delta_location = l3["location"] - l2["location"]

        has_score_conflict = (delta_skills != 0 or delta_composite != 0 or 
                              delta_seniority != 0 or delta_domain != 0 or 
                              delta_location != 0 or l2["overqualified"] != l3["overqualified"])

        overlap_category = (
            "cross_phase_pair_and_label_overlap" if pair_id in shared_pair_ids
            else "phase2_pair_relabeled_in_phase3"
        )

        reconciliation_records.append({
            "pair_id": pair_id,
            "overlap_category": overlap_category,
            "has_score_conflict": has_score_conflict,
            "p2_skills": l2["skills"],
            "p3_skills": l3["skills"],
            "delta_skills": delta_skills,
            "p2_composite": l2["composite"],
            "p3_composite": l3["composite"],
            "delta_composite": delta_composite,
            "p2_seniority": l2["seniority"],
            "p3_seniority": l3["seniority"],
            "delta_seniority": delta_seniority,
            "p2_domain": l2["domain"],
            "p3_domain": l3["domain"],
            "delta_domain": delta_domain,
            "p2_location": l2["location"],
            "p3_location": l3["location"],
            "delta_location": delta_location,
            "p2_overqualified": l2["overqualified"],
            "p3_overqualified": l3["overqualified"],
            "overqualified_agrees": l2["overqualified"] == l3["overqualified"],
            "p2_matches": l2.get("matches", []),
            "p3_matches": l3.get("matches", []),
            "p2_gaps": l2.get("gaps", []),
            "p3_gaps": l3.get("gaps", []),
            "p2_label_source": l2.get("label_source"),
            "p3_label_source": l3.get("label_source"),
            "p2_confidence": l2.get("confidence"),
            "p3_confidence": l3.get("confidence"),
        })

    df_reconciliation = pd.DataFrame(reconciliation_records)
    df_reconciliation.to_parquet(INTERIM_DIR / "reconciliation_audit.parquet", engine="pyarrow", index=False)
    print(f"  [OK] reconciliation_audit.parquet saved: {len(df_reconciliation)} pairs")
    print(f"    - Score conflicts detected: {df_reconciliation['has_score_conflict'].sum()} / {len(df_reconciliation)}")
    print(f"    - Max skill delta: {df_reconciliation['delta_skills'].abs().max()} points")
    print(f"    - Max composite delta: {df_reconciliation['delta_composite'].abs().max()} points")

    # -------------------------------------------------------------------------
    # 7. GOLD LABELS NORMALIZATION
    # -------------------------------------------------------------------------
    print("\n[Step 7] Normalizing Gold Labels (Segregating Populations A & B)...")
    gold_raw = raw_data["gold_labels.json"]
    assert len(gold_raw) == 108, "gold_labels count mismatch"

    gold_records = []
    pop_a_count = 0
    pop_b_count = 0

    for idx, g in enumerate(gold_raw):
        pair_id = g["pair_id"]
        is_pop_a = "reasoning" in g and "review_status" not in g
        is_pop_b = "review_status" in g

        if is_pop_a:
            pop_a_count += 1
            population = "A_reasoning_only"
            provenance_class = "unverified_legacy"
            review_status = "unverified"
        elif is_pop_b:
            pop_b_count += 1
            population = "B_pending_review"
            provenance_class = "llm_heuristic"
            review_status = g.get("review_status")
        else:
            raise ValueError(f"Unknown gold label record structure at index {idx}: {g}")

        gold_records.append({
            "pair_id": pair_id,
            "source_row_index": idx,
            "population": population,
            "provenance_class": provenance_class,
            "is_ground_truth": False,  # Governed: Never classify as ground truth without evidence
            "review_status": review_status,
            "composite": g.get("composite"),
            "skills": g.get("skills"),
            "seniority": g.get("seniority"),
            "domain": g.get("domain"),
            "location": g.get("location"),
            "overqualified": g.get("overqualified"),
            "reasoning": g.get("reasoning"),
            "strategy": g.get("strategy"),
            "job_family": g.get("job_family"),
            "matches": g.get("matches", []),
            "gaps": g.get("gaps", []),
        })

    assert pop_a_count == 48, f"Expected 48 Pop A, got {pop_a_count}"
    assert pop_b_count == 60, f"Expected 60 Pop B, got {pop_b_count}"

    df_gold = pd.DataFrame(gold_records)
    df_gold.to_parquet(INTERIM_DIR / "interim_gold_labels.parquet", engine="pyarrow", index=False)
    print(f"  [OK] interim_gold_labels.parquet saved: {len(df_gold)} rows (Pop A: 48, Pop B: 60)")

    # -------------------------------------------------------------------------
    # 8. PIPELINE METRICS & INTEGRITY VALIDATION CHECKS
    # -------------------------------------------------------------------------
    print("\n[Step 8] Executing Automated Invariant Validation Checks...")
    validation_checks = [
        {"check": "Job raw row count preservation", "expected": 2500, "actual": len(df_jobs), "passed": len(df_jobs) == 2500},
        {"check": "Unique clean job postings", "expected": 2471, "actual": (df_jobs["dedup_status"].isin(["unique", "primary_retained"])).sum(), "passed": (df_jobs["dedup_status"].isin(["unique", "primary_retained"])).sum() == 2471},
        {"check": "Duplicate suppressed job rows", "expected": 29, "actual": (df_jobs["dedup_status"] == "duplicate_suppressed").sum(), "passed": (df_jobs["dedup_status"] == "duplicate_suppressed").sum() == 29},
        {"check": "Job dedup audit total records", "expected": 58, "actual": len(df_dedup_audit), "passed": len(df_dedup_audit) == 58},
        {"check": "Candidate profile count preservation", "expected": 640, "actual": len(df_profiles), "passed": len(df_profiles) == 640},
        {"check": "Candidate profile ID uniqueness", "expected": 640, "actual": df_profiles["profile_id"].nunique(), "passed": df_profiles["profile_id"].nunique() == 640},
        {"check": "Pairs row count preservation", "expected": 10000, "actual": len(df_pairs), "passed": len(df_pairs) == 10000},
        {"check": "Pairs candidate referential integrity", "expected": 10000, "actual": df_pairs["profile_exists"].sum(), "passed": df_pairs["profile_exists"].all()},
        {"check": "Pairs job referential integrity", "expected": 10000, "actual": df_pairs["job_exists"].sum(), "passed": df_pairs["job_exists"].all()},
        {"check": "Cross-phase pair ID overlap", "expected": 65, "actual": len(shared_pair_ids), "passed": len(shared_pair_ids) == 65},
        {"check": "Phase 2 label count preservation", "expected": 4945, "actual": len(df_p2_labels), "passed": len(df_p2_labels) == 4945},
        {"check": "Phase 3 label count preservation", "expected": 22465, "actual": len(df_p3_labels), "passed": len(df_p3_labels) == 22465},
        {"check": "Phase 3 orphan quarantine count", "expected": 16828, "actual": len(df_orphans), "passed": len(df_orphans) == 16828},
        {"check": "Dual-labeled pair overlap total", "expected": 717, "actual": len(df_reconciliation), "passed": len(df_reconciliation) == 717},
        {"check": "Shared pair IDs dual-labeled", "expected": 64, "actual": int((df_reconciliation["overlap_category"] == "cross_phase_pair_and_label_overlap").sum()), "passed": (df_reconciliation["overlap_category"] == "cross_phase_pair_and_label_overlap").sum() == 64},
        {"check": "Gold label total count preservation", "expected": 108, "actual": len(df_gold), "passed": len(df_gold) == 108},
        {"check": "Gold label ground truth governance", "expected": 0, "actual": int(df_gold["is_ground_truth"].sum()), "passed": df_gold["is_ground_truth"].sum() == 0},
    ]

    all_passed = True
    for c in validation_checks:
        status_sym = "[PASS]" if c["passed"] else "[FAIL]"
        print(f"  {status_sym} {c['check']:42s} | Exp: {c['expected']:6} | Act: {c['actual']:6}")
        if not c["passed"]:
            all_passed = False

    if not all_passed:
        raise AssertionError("CRITICAL: One or more validation checks failed!")

    metrics = {
        "pipeline_version": "1.0.0",
        "phase": "Phase 3 — Interim Normalization, Deduplication and Referential Integrity",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_source_files": len(manifest),
        "entities": {
            "jobs": {
                "raw_records": total_raw_jobs,
                "unique_postings": 2471,
                "exact_duplicates_suppressed": 29,
                "conflict_flagged": 0,
            },
            "profiles": {
                "raw_records": total_profiles,
                "distinct_profile_ids": df_profiles["profile_id"].nunique(),
                "min_id": int(df_profiles["profile_id"].min()),
                "max_id": int(df_profiles["profile_id"].max()),
                "unindexed_profile_gap": "IDs 311 to 510 (200 missing)",
            },
            "pairs": {
                "phase2_pairs": 5000,
                "phase3_pairs": 5000,
                "total_ingested_pairs": 10000,
                "distinct_pair_ids": df_pairs["pair_id"].nunique(),
                "cross_phase_overlap_count": 65,
                "profile_referential_integrity_pct": 100.0,
                "job_referential_integrity_pct": 100.0,
            },
            "labels": {
                "phase2_labels": 4945,
                "phase3_labels_total": 22465,
                "phase3_matched_phase3_pairs": 4975,
                "phase3_matched_phase2_pairs_only": 662,
                "phase3_quarantined_orphans": 16828,
                "reconciled_dual_labeled_pairs": 717,
                "shared_phase_pairs_dual_labeled": 64,
                "phase2_only_pairs_relabeled_in_phase3": 653,
                "cross_phase_score_conflict_count": int(df_reconciliation["has_score_conflict"].sum()),
            },
            "gold_labels": {
                "total": 108,
                "population_a_reasoning": 48,
                "population_b_pending": 60,
                "verified_ground_truth_count": 0,
            }
        },
        "validation_checks": validation_checks,
    }

    def json_serialize(obj):
        if hasattr(obj, "item"):
            return obj.item()
        if hasattr(obj, "__int__"):
            return int(obj)
        if hasattr(obj, "__float__"):
            return float(obj)
        return str(obj)

    with open(INTERIM_DIR / "pipeline_metrics.json", "w", encoding="utf-8") as f:
        json.dump(metrics, f, indent=2, default=json_serialize)

    # -------------------------------------------------------------------------
    # 9. GENERATE DETAILED PIPELINE REPORT
    # -------------------------------------------------------------------------
    print("\n[Step 9] Writing docs/interim_pipeline_report.md...")
    report_path = DOCS_DIR / "interim_pipeline_report.md"
    generate_report(report_path, manifest, metrics, df_reconciliation, df_orphans, df_dedup_audit)
    print(f"  [OK] docs/interim_pipeline_report.md generated successfully.")

    print("\n" + "=" * 80)
    print("Phase 3 Interim Pipeline Completed Successfully! All Invariants Verified.")
    print("=" * 80)

def generate_report(out_path: Path, manifest: dict, metrics: dict, df_reconciliation, df_orphans, df_dedup_audit):
    lines = []
    def p(text=""): lines.append(text)

    p("# Phase 3 Interim Pipeline Report: Normalization, Deduplication & Integrity")
    p()
    p("> **Project**: SIH25033 — AI-Based Smart Allocation Engine for the PM Internship Scheme (PMIS)  ")
    p(f"> **Execution Date**: {metrics['timestamp_utc']}  ")
    p("> **Pipeline Status**: [PASS] All Invariants Verified & Passed  ")
    p()
    p("---")
    p()
    p("## 1. Executive Summary")
    p()
    p("Phase 3 implemented the interim ingestion, normalization, and deduplication pipeline in strict accordance with:")
    p("- [`docs/data_dictionary.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_dictionary.md)")
    p("- [`docs/data_source_policy.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/data_source_policy.md)")
    p("- [`docs/dataset_build_plan.md`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/docs/dataset_build_plan.md)")
    p()
    p("### Core Guarantees Enforced:")
    p("1. **Raw-data immutability**: All 8 files in `data/raw/role_radar/` were read-only; SHA-256 hashes were recorded in `data/interim/source_manifest.json`.")
    p("2. **Zero silent dropping**: Every single source record was preserved in normalized parquet tables or quarantined with full provenance.")
    p("3. **Multi-version label preservation**: Conflicting Phase 2 and Phase 3 scores were preserved side-by-side in `reconciliation_audit.parquet` without premature merging.")
    p("4. **Strict Ground-Truth Governance**: 0 records were tagged as human ground truth; gold labels were partitioned into Population A (unverified) and Population B (pending).")
    p()
    p("---")
    p()
    p("## 2. Source Ingestion Manifest")
    p()
    p("| File Name | Record Count | Container Type | File Size | SHA-256 Digest (Truncated) |")
    p("|:---|:---:|:---:|:---:|:---|")
    for fname, m in manifest.items():
        p(f"| `{fname}` | {m['record_count']:,} | `{m['container_type']}` | {m['file_size_bytes']/1024:,.1f} KB | `{m['sha256'][:16]}...` |")
    p()
    p("---")
    p()
    p("## 3. Entity Normalization & Deduplication Results")
    p()
    p("### 3.1 Scraped Jobs Normalization & Deduplication (`interim_jobs.parquet`)")
    p("- **Total raw job rows**: 2,500")
    p("- **Distinct job IDs**: 2,471")
    p("- **Exact duplicate groups**: 29 job IDs appearing in 2 rows each (58 total rows).")
    p("- **Content comparison**: 29 / 29 duplicate pairs are 100% character-identical (0 metadata conflicts, 0 description conflicts).")
    p("- **Policy applied**: Row rank 1 retained as `primary_retained`; row rank 2 flagged as `duplicate_suppressed`.")
    p("- **Net unique, active postings**: **2,471**")
    p("- **Audit trail**: Published in [`data/interim/job_dedup_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/job_dedup_audit.parquet) and `.json`.")
    p()
    p("### 3.2 Candidate Profiles Normalization (`interim_profiles.parquet`)")
    p("- **Total profile rows**: 640")
    p("- **Profile ID range**: 1 to 840 (Min: 1, Max: 840).")
    p("- **Observed Gap**: Profiles 311 to 510 (exactly 200 IDs) are missing from the raw synthetic profiles batch.")
    p("- **Fields normalized**: Only existing fields were normalized (`roles`, `skills_primary`, `skills_secondary`, `experience_years`, `seniority`, `domains`, `preferences`, `career_intent`, `dealbreakers`). Zero synthetic fields were hallucinated.")
    p()
    p("### 3.3 Candidate–Job Pairs Normalization (`interim_pairs.parquet`)")
    p("- **Phase 2 pairs**: 5,000")
    p("- **Phase 3 pairs**: 5,000")
    p("- **Total pair records ingested**: 10,000")
    p("- **Distinct pair IDs**: 9,935")
    p("- **Cross-phase shared pair IDs**: 65 pairs appear in both Phase 2 and Phase 3.")
    p("- **Candidate referential integrity**: **100.0%** (10,000 / 10,000 pairs reference existing profile IDs).")
    p("- **Job referential integrity**: **100.0%** (10,000 / 10,000 pairs reference existing job IDs).")
    p()
    p("---")
    p()
    p("## 4. Label Provenance, Reconciliation & Quarantine")
    p()
    p("### 4.1 Phase 2 & Phase 3 Labels")
    p("- **Phase 2 labels (`interim_labels_phase2.parquet`)**: 4,945 rows (`provenance_class = 'llm_heuristic'`, `is_ground_truth = False`).")
    p("- **Phase 3 labels (`interim_labels_phase3.parquet`)**: 22,465 rows (`provenance_class = 'llm_heuristic'`, `is_ground_truth = False`).")
    p("  - Matches `phase3_pairs.json`: 4,975")
    p("  - Matches `phase2_pairs.json` only: 662")
    p("  - Unmatched orphans in quarantine: 16,828")
    p()
    p("### 4.2 Quarantine Table (`quarantine_phase3_orphans.parquet`)")
    p("- **Total quarantined rows**: **16,828**")
    p("- **Job existence**: 100% of embedded job IDs (16,828) exist in `scraped_jobs.json`.")
    p("- **Profile existence**:")
    p("  - 16,030 records reference profiles within the available 640 profiles (`quarantine_reason = 'missing_pair_definition'`).")
    p("  - 798 records reference 165 profile IDs in the missing 311–510 batch (`quarantine_reason = 'missing_pair_definition_and_unindexed_profile'`).")
    p("- **Integrity guarantee**: All 16,828 orphan records are preserved in full with original scores, matches, gaps, and provenance tags.")
    p()
    p("### 4.3 Cross-Phase Reconciliation Audit (`reconciliation_audit.parquet`)")
    p("For the **717 pairs** labeled in both `phase2_labels.json` and `phase3_labels.json` (64 in both pair files, 653 Phase 2 pairs re-labeled in Phase 3), scores are preserved side-by-side:")
    p()
    p("| Metric | Value | Notes |")
    p("|:---|:---:|:---|")
    p(f"| Total Dual-Labeled Pairs | {len(df_reconciliation)} | Evaluated across both phases |")
    p(f"| Shared Pair IDs in Both Pair Files | {(df_reconciliation['overlap_category'] == 'cross_phase_pair_and_label_overlap').sum()} | Overlap across phase2_pairs and phase3_pairs |")
    p(f"| Phase 2 Pairs Re-labeled in Phase 3 | {(df_reconciliation['overlap_category'] == 'phase2_pair_relabeled_in_phase3').sum()} | Mined in Phase 2, re-scored in Phase 3 run |")
    p(f"| Pairs with Conflicting Scores | {df_reconciliation['has_score_conflict'].sum()} | At least one score dimension differed |")
    p(f"| Max Absolute Skills Delta | {df_reconciliation['delta_skills'].abs().max()} pts | Phase 3 vs Phase 2 |")
    p(f"| Max Absolute Composite Delta | {df_reconciliation['delta_composite'].abs().max()} pts | Phase 3 vs Phase 2 |")
    p(f"| Overqualified Flag Agreement | {(df_reconciliation['overqualified_agrees']).sum()} / {len(df_reconciliation)} | 100% agreement |")
    p()
    p("Both sets of labels are retained without automatic override, preventing loss of provenance.")
    p()
    p("### 4.4 Gold Labels Triage (`interim_gold_labels.parquet`)")
    p("- **Total gold label rows**: 108")
    p("- **Population A (48 records)**: Contains `reasoning` text; `provenance_class = 'unverified_legacy'`; `review_status = 'unverified'`. Held separate.")
    p("- **Population B (60 records)**: Matches Phase 2/3 LLM schema; `provenance_class = 'llm_heuristic'`; `review_status = 'pending'`. Disqualified from benchmarks.")
    p("- **`is_ground_truth`**: **False** for all 108 records.")
    p()
    p("---")
    p()
    p("## 5. Automated Validation Invariant Summary")
    p()
    p("| Validation Invariant | Expected Value | Actual Value | Status |")
    p("|:---|:---:|:---:|:---:|")
    for c in metrics["validation_checks"]:
        p(f"| {c['check']} | {c['expected']} | {c['actual']} | {'[PASS] PASS' if c['passed'] else '[FAIL] FAIL'} |")
    p()
    p("---")
    p()
    p("## 6. Generated Interim Artifacts Directory")
    p()
    p("| File Path | Format | Record Count | Purpose |")
    p("|:---|:---:|:---:|:---|")
    p("| [`data/interim/source_manifest.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/source_manifest.json) | JSON | 8 files | Cryptographic SHA-256 ingestion audit |")
    p("| [`data/interim/interim_jobs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_jobs.parquet) | Parquet | 2,500 | Normalized jobs with `dedup_status` |")
    p("| [`data/interim/job_dedup_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/job_dedup_audit.parquet) | Parquet | 58 | Exact duplicate audit table |")
    p("| [`data/interim/interim_profiles.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_profiles.parquet) | Parquet | 640 | Normalized candidate profiles |")
    p("| [`data/interim/interim_pairs.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_pairs.parquet) | Parquet | 10,000 | Candidate–Job pairs with FK validation |")
    p("| [`data/interim/interim_labels_phase2.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_labels_phase2.parquet) | Parquet | 4,945 | Phase 2 supervisory labels |")
    p(f"| [`data/interim/interim_labels_phase3.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_labels_phase3.parquet) | Parquet | {metrics['entities']['labels']['phase3_labels_total']:,} | Phase 3 supervisory labels with linkage |")
    p(f"| [`data/interim/quarantine_phase3_orphans.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/quarantine_phase3_orphans.parquet) | Parquet | {len(df_orphans):,} | Quarantined orphan Phase 3 labels |")
    p(f"| [`data/interim/reconciliation_audit.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/reconciliation_audit.parquet) | Parquet | {len(df_reconciliation):,} | Side-by-side cross-phase label diffs |")
    p("| [`data/interim/interim_gold_labels.parquet`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/interim_gold_labels.parquet) | Parquet | 108 | Segregated Pop A / Pop B gold labels |")
    p("| [`data/interim/pipeline_metrics.json`](file:///c:/Users/suyas/OneDrive/Desktop/pmis/data/interim/pipeline_metrics.json) | JSON | Metrics dict | Machine-readable validation metrics |")
    p()
    p("---")
    p()
    p("## 7. Unresolved Issues & Recommendations for Phase 4")
    p()
    p("1. **Missing Candidate Profiles Batch (IDs 311–510)**: 200 profile definitions are absent from `synthetic_profiles.json`. 798 quarantined orphan labels reference these missing IDs. If the missing profile file is recovered, these records can be unquarantined.")
    p("2. **Label Score Reconciliation Strategy**: Phase 2 and Phase 3 yield up to a 20-point difference in skill overlap for identical pairs. In Phase 4, an explicit feature merge policy (such as feature averaging or taking the later run with a delta feature) must be formalized before feature matrix construction.")
    p("3. **Gold Label Verification**: Population A remains unverified. We recommend conducting human adjudication on a sample of 100 pairs from `interim_pairs.parquet` to establish a true ground-truth evaluation set.")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

if __name__ == "__main__":
    main()
