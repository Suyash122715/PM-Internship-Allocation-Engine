"""
PMIS Matching Mechanism Benchmark Runner Script
===============================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Executes comprehensive comparative benchmarking across:
1. First-Come-First-Served (FCFS)
2. Global Greedy Compatibility Matching
3. Vanilla Candidate-Proposing Deferred Acceptance (DA)
4. PMIS Quota-Extended Allocation Engine (M3.2)

Evaluates on all 5 canonical scenarios and an isolated synthetic scalability sweep.
Saves JSON results to experiments/allocation/matching_benchmark_results.json.
"""

import sys
import json
import time
from pathlib import Path
from typing import Dict, List, Any

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

import pandas as pd
import numpy as np

from scripts.evaluate_allocation_scenarios import create_scenario_cohort
from src.allocation.preference_builder import PreferenceBuilder
from src.allocation.benchmarks.runner import BenchmarkRunner
from src.allocation.schemas import AllocationScenario, EducationTier, SocialCategory


def run_scalability_sweep(runner: BenchmarkRunner, master_seed: int = 42) -> List[Dict[str, Any]]:
    """Runs an isolated synthetic scalability benchmark across market sizes."""
    print("\n" + "=" * 90)
    print("RUNNING ISOLATED SYNTHETIC SCALABILITY BENCHMARK")
    print("=" * 90)

    sizes = [
        {"n_cands": 250, "n_seats": 100},
        {"n_cands": 500, "n_seats": 200},
        {"n_cands": 1000, "n_seats": 400},
        {"n_cands": 2000, "n_seats": 800},
    ]

    scalability_results: List[Dict[str, Any]] = []

    for item in sizes:
        n_c = item["n_cands"]
        n_s = item["n_seats"]
        print(f"\nBenchmarking Scale: {n_c} candidates, {n_s} openings...")

        synth_row = {
            "scenario_id": f"synth_scale_{n_c}",
            "scenario_name": f"Synthetic Scale Test {n_c}",
            "cohort_size_candidates": n_c,
            "total_vacancies": n_s,
            "enforce_social_reservations": True,
            "enforce_gender_reservations": False,
            "enforce_district_priority": True,
            "min_compatibility_cutoff": 0.0,
            "objective_weight_compatibility": 0.5,
            "objective_weight_diversity": 0.3,
            "objective_weight_preference": 0.2,
        }

        candidates, internships, raw_prefs, scenario = create_scenario_cohort(synth_row, master_seed=master_seed)
        pb = PreferenceBuilder()
        p_res = pb.build_preferences(raw_prefs, candidates, internships)

        scenario_reports = runner.evaluate_scenario(
            candidates=candidates,
            internships=internships,
            candidate_preferences=p_res.candidate_preferences,
            scenario=scenario,
        )

        scale_record: Dict[str, Any] = {
            "market_size": {"candidates": n_c, "seats": n_s},
            "mechanisms": {},
        }

        for m_id, rep in scenario_reports.items():
            scale_record["mechanisms"][m_id] = {
                "name": rep.mechanism_name,
                "runtime_seconds": rep.performance.runtime_seconds,
                "peak_memory_kb": rep.performance.peak_memory_kb,
                "allocated_candidates": rep.outcomes.allocated_candidates,
                "allocation_rate_pct": rep.outcomes.allocation_rate_pct,
                "blocking_pairs": rep.diagnostics.blocking_pairs_count,
            }
            print(
                f"  [{m_id.upper():10s}] Runtime: {rep.performance.runtime_seconds:.4f}s | "
                f"Peak Mem: {rep.performance.peak_memory_kb:.1f} KB | "
                f"Cands Alloc: {rep.outcomes.allocated_candidates}/{n_c} ({rep.outcomes.allocation_rate_pct:.1f}%) | "
                f"Seats Filled: {rep.capacity_utilisation.filled_physical_seats}/{n_s} ({rep.capacity_utilisation.capacity_utilisation_pct:.1f}%) | "
                f"BP: {rep.diagnostics.blocking_pairs_count}"
            )

        scalability_results.append(scale_record)

    return scalability_results


def main():
    print("=" * 90)
    print("PMIS MILESTONE M4: MATCHING MECHANISM COMPARATIVE BENCHMARK")
    print("=" * 90)

    out_dir = WORKSPACE_ROOT / "experiments" / "allocation"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical scenarios
    canon_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    scen_df = pd.read_parquet(canon_dir / "allocation_scenarios.parquet")
    print(f"Loaded {len(scen_df)} canonical scenarios from {canon_dir.name}.\n")

    runner = BenchmarkRunner(master_seed=42)
    pb = PreferenceBuilder()

    all_scenario_benchmarks: List[Dict[str, Any]] = []

    for _, row in scen_df.iterrows():
        scen_id = row["scenario_id"]
        scen_name = row["scenario_name"]
        print("-" * 90)
        print(f"CANONICAL SCENARIO: {scen_name} [{scen_id}]")
        print(f"Cohort Size: {row['cohort_size_candidates']} candidates | Total Seats: {row['total_vacancies']}")
        print(f"Social Quotas: {row['enforce_social_reservations']} | District Priority: {row['enforce_district_priority']}")

        candidates, internships, raw_prefs, scenario = create_scenario_cohort(row.to_dict(), master_seed=42)
        pref_res = pb.build_preferences(raw_prefs, candidates, internships)

        print(f"Preferences: {pref_res.total_raw_preferences} raw -> {pref_res.total_accepted_preferences} eligible ({pref_res.total_pruned_preferences} pruned)")

        # Run benchmark
        scenario_reports = runner.evaluate_scenario(
            candidates=candidates,
            internships=internships,
            candidate_preferences=pref_res.candidate_preferences,
            scenario=scenario,
        )

        scen_benchmark_entry: Dict[str, Any] = {
            "scenario_id": scen_id,
            "scenario_name": scen_name,
            "cohort_size_candidates": int(row["cohort_size_candidates"]),
            "total_vacancies": int(row["total_vacancies"]),
            "enforce_social_reservations": bool(row["enforce_social_reservations"]),
            "enforce_district_priority": bool(row["enforce_district_priority"]),
            "mechanisms": {k: v.to_dict() for k, v in scenario_reports.items()},
        }
        all_scenario_benchmarks.append(scen_benchmark_entry)

        # Print Comparative Summary Table
        print("\nComparative Summary:")
        header = f"{'Mechanism':<26} | {'Cands Alloc':<14} | {'Alloc Rate':<10} | {'Seats Filled':<14} | {'Seat Util':<10} | {'Mean Comp':<9} | {'Top-1 (Mtch)':<12} | {'Rank (Mtch)':<11} | {'BP':<4} | {'Runtime':<7}"
        print(header)
        print("-" * len(header))
        for m_id, rep in scenario_reports.items():
            m_name = rep.mechanism_name[:24]
            cands_str = f"{rep.outcomes.allocated_candidates}/{row['cohort_size_candidates']}"
            alloc_rate_str = f"{rep.outcomes.allocation_rate_pct:.1f}%"
            seat_str = f"{rep.capacity_utilisation.filled_physical_seats}/{row['total_vacancies']}"
            seat_util_str = f"{rep.capacity_utilisation.capacity_utilisation_pct:.1f}%"
            comp_str = f"{rep.outcomes.mean_compatibility_score:.2f}"
            top1_str = f"{rep.preference_satisfaction.first_choice_pct_matched:.1f}%"
            rank_str = f"{rep.preference_satisfaction.mean_preference_rank_matched:.2f}"
            bp_str = f"{rep.diagnostics.blocking_pairs_count}"
            time_str = f"{rep.performance.runtime_seconds:.3f}s"

            print(f"{m_name:<26} | {cands_str:<14} | {alloc_rate_str:<10} | {seat_str:<14} | {seat_util_str:<10} | {comp_str:<9} | {top1_str:<12} | {rank_str:<11} | {bp_str:<4} | {time_str:<7}")
        print()

    # 2. Run Scalability Sweep
    scalability_sweep = run_scalability_sweep(runner, master_seed=42)

    # 3. Save comprehensive JSON artifacts
    full_benchmark_output = {
        "benchmark_metadata": {
            "execution_timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "python_version": sys.version,
            "master_seed": 42,
            "mechanisms_evaluated": [
                {"id": "fcfs", "name": "First-Come-First-Served (FCFS)"},
                {"id": "greedy", "name": "Global Greedy Compatibility Matching"},
                {"id": "vanilla_da", "name": "Vanilla Candidate-Proposing Deferred Acceptance"},
                {"id": "pmis", "name": "PMIS Quota-Extended Allocation Engine (M3.2)"},
            ],
        },
        "canonical_scenarios": all_scenario_benchmarks,
        "scalability_sweep": scalability_sweep,
    }

    out_json = out_dir / "matching_benchmark_results.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(full_benchmark_output, f, indent=2)

    print("\n" + "=" * 90)
    print("BENCHMARK EXECUTION COMPLETE")
    print(f"Results saved to: {out_json}")
    print("=" * 90)


if __name__ == "__main__":
    main()
