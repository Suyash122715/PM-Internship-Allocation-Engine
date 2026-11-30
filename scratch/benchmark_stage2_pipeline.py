"""
PMIS M6 Stage 2: Pipeline Performance Benchmark
================================================
Measures latency breakdown and memory usage for the complete integrated pipeline
on canonical PMIS allocation data (5,740 candidates, 4,347 internships, 20,725 stated choices).
"""

import sys
import os
import time
import json
import psutil
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.abspath("."))

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    AllocationScenario,
    CandidatePreference,
)
from src.allocation.service import AllocationService


def run_benchmark():
    print("=" * 80)
    print("PMIS M6 STAGE 2: INTEGRATED PIPELINE BENCHMARK")
    print("=" * 80)

    canon_dir = os.path.abspath("data/processed/canonical")
    cand_df = pd.read_parquet(os.path.join(canon_dir, "candidates.parquet"))
    int_df = pd.read_parquet(os.path.join(canon_dir, "internships.parquet"))
    pref_df = pd.read_parquet(os.path.join(canon_dir, "allocation_preferences.parquet"))
    scen_df = pd.read_parquet(os.path.join(canon_dir, "allocation_scenarios.parquet"))

    print(f"Loaded Canonical Entities:")
    print(f"  Candidates:  {len(cand_df):,}")
    print(f"  Internships: {len(int_df):,}")
    print(f"  Preferences: {len(pref_df):,}")
    print(f"  Scenarios:   {len(scen_df)}")

    # 1. Instantiate Candidate Profiles
    candidates = {}
    for _, row in cand_df.iterrows():
        c_id = str(row["candidate_id"])
        candidates[c_id] = CandidateProfile(
            candidate_id=c_id,
            age=int(row["age"]),
            annual_family_income_inr=float(row["annual_family_income_inr"]),
            govt_job_family_member=bool(row["govt_job_family_member"]),
            highest_education_level=str(row["highest_education_level"]),
            institution_type=str(row.get("institution_type", "Normal")),
            degree_name=str(row.get("degree_name", "")),
            social_category=str(row.get("social_category", "GEN")),
            is_aspirational_district=bool(row.get("is_aspirational_district", False)),
            willing_to_relocate=bool(row.get("willing_to_relocate", True)),
            home_state=str(row["home_state"]) if pd.notna(row.get("home_state")) else None,
            home_district=str(row["home_district"]) if pd.notna(row.get("home_district")) else None,
            primary_skills=tuple(row.get("primary_skills", [])) if isinstance(row.get("primary_skills"), (list, tuple)) else (),
            experience_months=int(row.get("experience_months", 0)),
            gpa_or_percentage=float(row.get("gpa_or_percentage", 75.0)),
        )

    # 2. Instantiate Internship Listings
    internships = {}
    for _, row in int_df.iterrows():
        i_id = str(row["internship_id"])
        quotas = {}
        if "social_category_quotas" in row and isinstance(row["social_category_quotas"], dict):
            quotas = row["social_category_quotas"]
        internships[i_id] = InternshipListing(
            internship_id=i_id,
            organization_name=str(row["organization_name"]),
            min_education_tier=str(row["min_education_tier"]),
            total_openings=int(row["total_openings"]),
            work_location_district=str(row["work_location_district"]) if pd.notna(row.get("work_location_district")) else None,
            work_location_state=str(row["work_location_state"]) if pd.notna(row.get("work_location_state")) else None,
            is_remote=bool(row.get("is_remote", False)),
            required_skills=tuple(row.get("required_skills", [])) if isinstance(row.get("required_skills"), (list, tuple)) else (),
            social_category_quotas=quotas,
        )

    # 3. Instantiate Candidate Preferences
    raw_preferences = [
        CandidatePreference(
            candidate_id=str(row["candidate_id"]),
            internship_id=str(row["internship_id"]),
            preference_rank=int(row["preference_rank"]),
        )
        for _, row in pref_df.iterrows()
    ]

    service = AllocationService(master_seed=20261013)

    benchmark_results = {}

    for idx, scen_row in scen_df.iterrows():
        scen_id = str(scen_row["scenario_id"])
        scen_name = str(scen_row["scenario_name"])
        print("\n" + "-" * 80)
        print(f"BENCHMARKING SCENARIO [{scen_id}]: {scen_name}")
        print(f"  Quotas: {scen_row['enforce_social_reservations']}, Min Cutoff: {scen_row['min_compatibility_cutoff']}")

        scenario = AllocationScenario(
            scenario_id=scen_id,
            scenario_name=scen_name,
            enforce_social_reservations=bool(scen_row.get("enforce_social_reservations", False)),
            min_compatibility_cutoff=float(scen_row.get("min_compatibility_cutoff", 0.0)),
            objective_weight_compatibility=float(scen_row.get("objective_weight_compatibility", 1.0)),
            objective_weight_preference=float(scen_row.get("objective_weight_preference", 0.0)),
            objective_weight_diversity=float(scen_row.get("objective_weight_diversity", 0.0)),
        )

        process = psutil.Process(os.getpid())
        mem_before = process.memory_info().rss / (1024 * 1024)

        t_start = time.perf_counter()
        res = service.run_allocation_pipeline(
            candidates=candidates,
            internships=internships,
            raw_preferences=raw_preferences,
            scenario=scenario,
            generate_explanations=True,
            validate_matching=True,
        )
        total_wall_sec = time.perf_counter() - t_start

        mem_after = process.memory_info().rss / (1024 * 1024)
        mem_delta = mem_after - mem_before

        metrics = res.timing_metrics.to_dict()
        metrics["wall_clock_total_seconds"] = round(total_wall_sec, 4)
        metrics["process_memory_mb"] = round(mem_after, 2)
        metrics["memory_delta_mb"] = round(mem_delta, 2)

        matched_count = len([c for c, j in res.match_result.allocations.items() if j is not None])
        metrics["matched_candidates"] = matched_count
        metrics["unmatched_candidates"] = len(res.match_result.unmatched_candidates)
        metrics["total_proposals"] = res.match_result.total_proposals
        metrics["da_rounds"] = res.match_result.rounds_count
        metrics["validation_status"] = res.validation_report.summary if res.validation_report else "N/A"

        print("  Latency Profile:")
        print(f"    1. Feature Generation:       {metrics['feature_generation_seconds']:.4f} s")
        print(f"    2. Model Inference (EXP-09): {metrics['model_inference_seconds']:.4f} s")
        print(f"    3. Eligibility & Prefs:      {metrics['eligibility_and_preference_seconds']:.4f} s")
        print(f"    4. Matching Engine (DA):     {metrics['allocation_matching_seconds']:.4f} s")
        print(f"    5. Validation:               {metrics['validation_seconds']:.4f} s")
        print(f"    6. Explanations:             {metrics['explanation_seconds']:.4f} s")
        print(f"    TOTAL PIPELINE TIME:         {metrics['total_pipeline_seconds']:.4f} s")
        print(f"  Throughput:                    {metrics['throughput_pairs_per_sec']:,} pairs/sec")
        print(f"  Allocated Seats:               {matched_count} / {len(candidates)}")
        print(f"  Validation Summary:            {metrics['validation_status']}")

        benchmark_results[scen_id] = metrics

    out_file = os.path.abspath("scratch/stage2_benchmark_results.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(benchmark_results, f, indent=2)
    print("\n" + "=" * 80)
    print(f"BENCHMARK COMPLETE. Saved results to {out_file}")
    print("=" * 80)


if __name__ == "__main__":
    run_benchmark()
