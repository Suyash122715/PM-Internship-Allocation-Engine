"""
PMIS M5.4 Final Frozen Test Evaluation & Generalization Audit Pipeline
======================================================================
Executes unblinded evaluation of selected production compatibility model EXP-09
and reference baseline EXP-03 on the canonical test partition (N=5,332).

Constraints & Safeguards:
1. Zero retraining, tuning, or optimization of any model.
2. Canonical test partition (test_pairs.parquet) is evaluated strictly via inference.
3. Preprocessor is strictly loaded from existing artifacts (never refitted).
4. Full dual-sided ranking, provenance breakdown, query-density, residual analysis,
   clustered bootstrap uncertainty intervals, and visualization generation.
5. All outputs saved under experiments/final_models/M5_4_FINAL_EVALUATION/.
"""

import os
import sys
import json
import time
import hashlib
from pathlib import Path

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from catboost import CatBoostRegressor

from src.evaluation.ranking_metrics import evaluate_candidate_rankings, evaluate_internship_rankings, compute_ndcg_at_k

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def compute_group_spearman(df: pd.DataFrame, group_col: str) -> float:
    rhos = []
    for _, grp in df.groupby(group_col):
        if len(grp) >= 2 and np.std(grp["composite_score"]) > 0 and np.std(grp["predicted_score"]) > 0:
            rho, _ = spearmanr(grp["composite_score"], grp["predicted_score"])
            if not np.isnan(rho):
                rhos.append(rho)
    return float(np.mean(rhos)) if rhos else 0.0

def main():
    print("=" * 80)
    print("STARTING MILESTONE M5.4 FINAL TEST EVALUATION PIPELINE")
    print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print("=" * 80)

    # 1. Paths Setup
    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    test_path = splits_dir / "test_pairs.parquet"
    train_path = splits_dir / "train_pairs.parquet"
    val_path = splits_dir / "val_pairs.parquet"

    exp09_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
    exp03_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-03-CATBOOST-REG"

    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "M5_4_FINAL_EVALUATION"
    plots_dir = out_dir / "plots"
    out_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    # 2. Pre-Analysis Artifact Hash Recording
    print("\n[Step 1] Recording Pre-Evaluation Hashes of Protected Artifacts...")
    protected_files = {
        "exp09_model": exp09_dir / "model.cbm",
        "exp09_preprocessor": exp09_dir / "preprocessor.joblib",
        "exp03_model": exp03_dir / "model.cbm",
        "exp03_preprocessor": exp03_dir / "preprocessor.joblib",
        "canonical_test_pairs": test_path,
        "canonical_val_pairs": val_path
    }
    initial_hashes = {}
    for name, path in protected_files.items():
        assert path.exists(), f"Protected file {path} does not exist!"
        h = get_sha256(path)
        initial_hashes[name] = h
        print(f"  {name:22s}: {h} ({path.stat().st_size:,} bytes)")

    # 3. Load Canonical Data & Perform Disjointness Audit
    print("\n[Step 2] Loading Canonical Test Partition & Verifying Candidate Disjointness...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
    test_pairs = pd.read_parquet(test_path)
    train_pairs = pd.read_parquet(train_path)
    val_pairs = pd.read_parquet(val_path)

    test_cands = set(test_pairs["candidate_id"].unique())
    train_cands = set(train_pairs["candidate_id"].unique())
    val_cands = set(val_pairs["candidate_id"].unique())

    print(f"  Test pairs loaded: {len(test_pairs):,} rows, {len(test_cands)} unique candidates.")
    assert len(train_cands.intersection(test_cands)) == 0, "FATAL: Train ∩ Test candidate leakage!"
    assert len(val_cands.intersection(test_cands)) == 0, "FATAL: Val ∩ Test candidate leakage!"
    assert test_pairs["pair_id"].duplicated().sum() == 0, "FATAL: Duplicate pair_id in test_pairs!"
    print("  [AUDIT PASS] Candidate disjointness strictly confirmed: 0 overlap with Train or Val.")

    # 4. Load Models & Frozen Preprocessors
    print("\n[Step 3] Loading Models & Preprocessing (Strictly Zero Fitting on Test Data)...")
    model09 = CatBoostRegressor()
    model09.load_model(str(exp09_dir / "model.cbm"))
    prep09 = joblib.load(exp09_dir / "preprocessor.joblib")

    model03 = CatBoostRegressor()
    model03.load_model(str(exp03_dir / "model.cbm"))
    prep03 = joblib.load(exp03_dir / "preprocessor.joblib")

    X_test_09, y_test, meta_test = prep09.transform(test_pairs, cand_df, int_df, labels_df)
    X_test_03, _, _ = prep03.transform(test_pairs, cand_df, int_df, labels_df)

    feature_names = prep09.feature_columns
    print(f"  Transformed test feature matrix: {X_test_09.shape}")
    print(f"  12 Approved Features: {feature_names}")

    # 5. Inference Execution & Latency Profiling
    print("\n[Step 4] Executing Inference & Benchmarking Latency...")
    t0 = time.perf_counter()
    preds_raw_09 = model09.predict(X_test_09)
    inference_time_total_s = time.perf_counter() - t0
    single_pair_latency_us = (inference_time_total_s / len(test_pairs)) * 1_000_000.0
    print(f"  EXP-09 Test Inference completed in {inference_time_total_s:.4f}s ({single_pair_latency_us:.2f} us/pair).")

    # Production Clipping
    preds_clipped_09 = np.clip(preds_raw_09, 0.0, 100.0)
    violations_count = int(((preds_raw_09 < 0.0) | (preds_raw_09 > 100.0)).sum())
    violations_pct = float(violations_count / len(preds_raw_09) * 100.0)
    print(f"  Raw Prediction Range: [{preds_raw_09.min():.4f}, {preds_raw_09.max():.4f}]")
    print(f"  Contract Violations outside [0, 100]: {violations_count} ({violations_pct:.2f}%)")

    # Save test predictions parquet
    df_test_preds = meta_test.copy()
    df_test_preds["composite_score"] = y_test
    df_test_preds["raw_predicted_score"] = preds_raw_09
    df_test_preds["predicted_score"] = preds_clipped_09
    df_test_preds["residual"] = y_test - preds_clipped_09
    
    # Also add feature values
    for col in feature_names:
        df_test_preds[col] = X_test_09[col].values

    test_preds_parquet_path = out_dir / "test_predictions.parquet"
    df_test_preds.to_parquet(test_preds_parquet_path, index=False)
    print(f"  Saved full test predictions to {test_preds_parquet_path} ({len(df_test_preds):,} rows)")

    # 6. Primary Regression Evaluation
    print("\n[Step 5] Evaluating Primary Regression Metrics...")
    residuals = y_test - preds_clipped_09
    rmse = float(np.sqrt(mean_squared_error(y_test, preds_clipped_09)))
    mae = float(mean_absolute_error(y_test, preds_clipped_09))
    r2 = float(r2_score(y_test, preds_clipped_09))
    mean_res = float(np.mean(residuals))
    std_res = float(np.std(residuals))
    max_abs_err = float(np.max(np.abs(residuals)))

    # Approved Validation Benchmark
    val_benchmark = {
        "rmse": 3.7036,
        "mae": 2.0720,
        "r2": 0.9636,
        "cand_ndcg_at_5": 0.993186,
        "int_ndcg_at_5": 0.997539
    }

    test_metrics = {
        "model_id": "EXP-09",
        "sample_size": len(test_pairs),
        "regression": {
            "test_rmse": rmse,
            "test_mae": mae,
            "test_r2": r2,
            "mean_residual": mean_res,
            "std_residual": std_res,
            "max_abs_error": max_abs_err,
            "raw_min_prediction": float(preds_raw_09.min()),
            "raw_max_prediction": float(preds_raw_09.max()),
            "violations_outside_0_100_count": violations_count,
            "violations_outside_0_100_pct": violations_pct
        },
        "validation_vs_test_comparison": {
            "rmse": {
                "validation": val_benchmark["rmse"],
                "test": rmse,
                "absolute_diff": rmse - val_benchmark["rmse"],
                "relative_pct_diff": ((rmse - val_benchmark["rmse"]) / val_benchmark["rmse"]) * 100.0
            },
            "mae": {
                "validation": val_benchmark["mae"],
                "test": mae,
                "absolute_diff": mae - val_benchmark["mae"],
                "relative_pct_diff": ((mae - val_benchmark["mae"]) / val_benchmark["mae"]) * 100.0
            },
            "r2": {
                "validation": val_benchmark["r2"],
                "test": r2,
                "absolute_diff": r2 - val_benchmark["r2"]
            }
        }
    }

    # 7. Dual-Sided Ranking Evaluation
    print("\n[Step 6] Evaluating Dual-Sided Ranking Metrics (Threshold = 50.0)...")
    cand_rank = evaluate_candidate_rankings(df_test_preds, preds_clipped_09, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    int_rank = evaluate_internship_rankings(df_test_preds, preds_clipped_09, relevance_threshold=50.0, k_list=[5, 10], seed=42)

    cand_spearman = compute_group_spearman(df_test_preds, "candidate_id")
    int_spearman = compute_group_spearman(df_test_preds, "internship_id")

    # Add comparison to validation
    test_metrics["validation_vs_test_comparison"]["cand_ndcg_at_5"] = {
        "validation": val_benchmark["cand_ndcg_at_5"],
        "test": cand_rank["ndcg_at_5"],
        "absolute_diff": cand_rank["ndcg_at_5"] - val_benchmark["cand_ndcg_at_5"],
        "relative_pct_diff": ((cand_rank["ndcg_at_5"] - val_benchmark["cand_ndcg_at_5"]) / val_benchmark["cand_ndcg_at_5"]) * 100.0
    }
    test_metrics["validation_vs_test_comparison"]["int_ndcg_at_5"] = {
        "validation": val_benchmark["int_ndcg_at_5"],
        "test": int_rank["ndcg_at_5"],
        "absolute_diff": int_rank["ndcg_at_5"] - val_benchmark["int_ndcg_at_5"],
        "relative_pct_diff": ((int_rank["ndcg_at_5"] - val_benchmark["int_ndcg_at_5"]) / val_benchmark["int_ndcg_at_5"]) * 100.0
    }

    ranking_metrics = {
        "candidate_centric_ranking": {
            **cand_rank,
            "spearman_rho": cand_spearman,
            "total_candidate_queries": int(df_test_preds["candidate_id"].nunique()),
            "singleton_queries_filtered": int(df_test_preds["candidate_id"].nunique() - cand_rank["evaluated_candidates_count"])
        },
        "internship_centric_ranking": {
            **int_rank,
            "spearman_rho": int_spearman,
            "total_internship_queries": int(df_test_preds["internship_id"].nunique()),
            "singleton_queries_filtered": int(df_test_preds["internship_id"].nunique() - int_rank["evaluated_internships_count"])
        }
    }

    test_metrics["ranking"] = ranking_metrics
    with open(out_dir / "test_metrics.json", "w", encoding="utf-8") as f:
        json.dump(test_metrics, f, indent=2)
    with open(out_dir / "ranking_metrics.json", "w", encoding="utf-8") as f:
        json.dump(ranking_metrics, f, indent=2)

    print(f"  Test RMSE: {rmse:.4f} (Val: {val_benchmark['rmse']:.4f}, Delta: {rmse - val_benchmark['rmse']:+.4f})")
    print(f"  Test Cand NDCG@5: {cand_rank['ndcg_at_5']:.6f} (Val: {val_benchmark['cand_ndcg_at_5']:.6f}, Delta: {cand_rank['ndcg_at_5'] - val_benchmark['cand_ndcg_at_5']:+.6f})")
    print(f"  Test Int NDCG@5:  {int_rank['ndcg_at_5']:.6f} (Val: {val_benchmark['int_ndcg_at_5']:.6f}, Delta: {int_rank['ndcg_at_5'] - val_benchmark['int_ndcg_at_5']:+.6f})")

    # 8. Provenance-Specific Breakdown
    print("\n[Step 7] Evaluating Provenance Cohort Breakdown (Synthetic vs LLM)...")
    provenance_metrics = {}
    val_prov_benchmark = {
        "synthetic_pmis": {"rmse": 1.1025, "mae": 0.7093, "r2": 0.9969},
        "llm_heuristic": {"rmse": 6.6499, "mae": 5.3970, "r2": 0.2284}
    }

    for prov, grp in df_test_preds.groupby("provenance_class"):
        p_true = grp["composite_score"].values
        p_pred = grp["predicted_score"].values
        p_res = p_true - p_pred
        p_rmse = float(np.sqrt(mean_squared_error(p_true, p_pred)))
        p_mae = float(mean_absolute_error(p_true, p_pred))
        p_r2 = float(r2_score(p_true, p_pred)) if len(grp) > 1 and np.std(p_true) > 0 else 0.0

        p_cand = evaluate_candidate_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)
        p_int = evaluate_internship_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)

        provenance_metrics[prov] = {
            "sample_count": len(grp),
            "sample_share_pct": len(grp) / len(df_test_preds) * 100.0,
            "rmse": p_rmse,
            "mae": p_mae,
            "r2": p_r2,
            "mean_residual": float(np.mean(p_res)),
            "std_residual": float(np.std(p_res)),
            "cand_ndcg_at_5": p_cand.get("ndcg_at_5", 0.0),
            "cand_precision_at_5": p_cand.get("precision_at_5", 0.0),
            "int_ndcg_at_5": p_int.get("ndcg_at_5", 0.0),
            "int_precision_at_5": p_int.get("precision_at_5", 0.0),
            "validation_comparison": {
                "val_rmse": val_prov_benchmark[prov]["rmse"],
                "rmse_delta": p_rmse - val_prov_benchmark[prov]["rmse"],
                "val_mae": val_prov_benchmark[prov]["mae"],
                "mae_delta": p_mae - val_prov_benchmark[prov]["mae"]
            }
        }
        print(f"  [{prov}] N={len(grp):,} | Test RMSE: {p_rmse:.4f} (Val: {val_prov_benchmark[prov]['rmse']:.4f}) | Test MAE: {p_mae:.4f}")

    with open(out_dir / "provenance_metrics.json", "w", encoding="utf-8") as f:
        json.dump(provenance_metrics, f, indent=2)

    # 9. Query-Density and Generalization Audit
    print("\n[Step 8] Conducting Query-Density Stratification Audit...")
    def stratify_density(df, group_col):
        grouped = df.groupby(group_col)
        counts = grouped.size()
        
        singletons = counts[counts == 1].index
        sparse = counts[(counts >= 2) & (counts <= 4)].index
        rich = counts[counts >= 5].index
        
        results = {}
        for category, indices in [("singleton", singletons), ("sparse", sparse), ("rich_gte5", rich)]:
            sub_df = df[df[group_col].isin(indices)]
            n_queries = len(indices)
            n_pairs = len(sub_df)
            
            if category == "singleton":
                # Ranking metrics undefined/trivial for singletons
                results[category] = {
                    "query_count": n_queries,
                    "pair_count": n_pairs,
                    "ndcg_at_5": 1.0,
                    "precision_at_5": float((sub_df["composite_score"] >= 50.0).mean()) if n_pairs > 0 else 0.0,
                    "recall_at_5": 1.0
                }
            else:
                eval_fn = evaluate_candidate_rankings if group_col == "candidate_id" else evaluate_internship_rankings
                rank_res = eval_fn(sub_df, sub_df["predicted_score"].values, relevance_threshold=50.0, k_list=[5], seed=42)
                results[category] = {
                    "query_count": n_queries,
                    "pair_count": n_pairs,
                    "ndcg_at_5": rank_res.get("ndcg_at_5", 0.0),
                    "precision_at_5": rank_res.get("precision_at_5", 0.0),
                    "recall_at_5": rank_res.get("recall_at_5", 0.0)
                }
        return results

    cand_density = stratify_density(df_test_preds, "candidate_id")
    int_density = stratify_density(df_test_preds, "internship_id")

    query_density_metrics = {
        "candidate_centric_density": cand_density,
        "internship_centric_density": int_density
    }
    with open(out_dir / "query_density_metrics.json", "w", encoding="utf-8") as f:
        json.dump(query_density_metrics, f, indent=2)

    print("  Candidate Query Density:")
    for cat, data in cand_density.items():
        print(f"    {cat:15s}: Queries={data['query_count']:4d} | Pairs={data['pair_count']:4d} | NDCG@5={data['ndcg_at_5']:.6f} | P@5={data['precision_at_5']:.4f}")
    print("  Internship Query Density:")
    for cat, data in int_density.items():
        print(f"    {cat:15s}: Queries={data['query_count']:4d} | Pairs={data['pair_count']:4d} | NDCG@5={data['ndcg_at_5']:.6f} | P@5={data['precision_at_5']:.4f}")

    # 10. Residual and Error Analysis
    print("\n[Step 9] Analyzing Residual Distributions & Covariate Error Bands...")
    # Add error segments
    df_err = df_test_preds.copy()
    df_err["abs_error"] = np.abs(df_err["residual"])
    df_err["squared_error"] = df_err["residual"] ** 2

    # Score bands
    score_bins = [0, 20, 40, 60, 80, 100]
    score_labels = ["0-20", "20-40", "40-60", "60-80", "80-100"]
    df_err["score_band"] = pd.cut(df_err["composite_score"], bins=score_bins, labels=score_labels, include_lowest=True)

    # Skill overlap bands
    skill_bins = [0.0, 0.25, 0.50, 0.75, 1.0]
    skill_labels = ["0.00-0.25", "0.25-0.50", "0.50-0.75", "0.75-1.00"]
    df_err["skill_band"] = pd.cut(df_err["skill_overlap_ratio"], bins=skill_bins, labels=skill_labels, include_lowest=True)

    # Distance bands
    dist_bins = [0, 50, 200, 500, 10000]
    dist_labels = ["Local (0-50km)", "Near (50-200km)", "Regional (200-500km)", "Remote (>500km)"]
    df_err["distance_band"] = pd.cut(df_err["location_distance_km"], bins=dist_bins, labels=dist_labels, include_lowest=True)

    # Experience bands
    exp_bins = [-1, 0, 6, 12, 1000]
    exp_labels = ["0 months", "1-6 months", "7-12 months", ">12 months"]
    df_err["exp_band"] = pd.cut(df_err["experience_months"], bins=exp_bins, labels=exp_labels, include_lowest=True)

    def summarize_band(df, col):
        out = {}
        for b, grp in df.groupby(col, observed=True):
            out[str(b)] = {
                "count": len(grp),
                "rmse": float(np.sqrt(mean_squared_error(grp["composite_score"], grp["predicted_score"]))),
                "mae": float(mean_absolute_error(grp["composite_score"], grp["predicted_score"])),
                "mean_residual": float(np.mean(grp["residual"]))
            }
        return out

    residual_analysis = {
        "overall_distribution": {
            "p25": float(np.percentile(residuals, 25)),
            "median": float(np.median(residuals)),
            "p75": float(np.percentile(residuals, 75)),
            "p95": float(np.percentile(residuals, 95)),
            "p99": float(np.percentile(residuals, 99)),
            "skewness": float(pd.Series(residuals).skew()),
            "kurtosis": float(pd.Series(residuals).kurtosis())
        },
        "by_score_band": summarize_band(df_err, "score_band"),
        "by_skill_overlap_band": summarize_band(df_err, "skill_band"),
        "by_education_eligibility": summarize_band(df_err, "is_education_eligible"),
        "by_distance_band": summarize_band(df_err, "distance_band"),
        "by_experience_band": summarize_band(df_err, "exp_band")
    }

    with open(out_dir / "residual_analysis.json", "w", encoding="utf-8") as f:
        json.dump(residual_analysis, f, indent=2)

    # 11. EXP-03 Reference Comparison
    print("\n[Step 10] Running Reference Model EXP-03 Evaluation on Test Set...")
    preds_03 = model03.predict(X_test_03)
    preds_03_clipped = np.clip(preds_03, 0.0, 100.0)

    rmse_03 = float(np.sqrt(mean_squared_error(y_test, preds_03_clipped)))
    mae_03 = float(mean_absolute_error(y_test, preds_03_clipped))
    r2_03 = float(r2_score(y_test, preds_03_clipped))

    cand_rank_03 = evaluate_candidate_rankings(df_test_preds, preds_03_clipped, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    int_rank_03 = evaluate_internship_rankings(df_test_preds, preds_03_clipped, relevance_threshold=50.0, k_list=[5, 10], seed=42)

    # Provenance for EXP-03
    p_rmse_03 = {}
    for prov, grp in df_test_preds.groupby("provenance_class"):
        idx = grp.index
        p_rmse_03[prov] = float(np.sqrt(mean_squared_error(y_test[idx], preds_03_clipped[idx])))

    exp03_comparison = {
        "selected_model": "EXP-09 (w_LLM = 0.25)",
        "reference_model": "EXP-03 (w_LLM = 1.00)",
        "comparison": {
            "overall_test_rmse": {"exp09": rmse, "exp03": rmse_03, "delta": rmse - rmse_03, "exp09_better": bool(rmse < rmse_03)},
            "overall_test_mae": {"exp09": mae, "exp03": mae_03, "delta": mae - mae_03, "exp09_better": bool(mae < mae_03)},
            "overall_test_r2": {"exp09": r2, "exp03": r2_03, "delta": r2 - r2_03, "exp09_better": bool(r2 > r2_03)},
            "cand_ndcg_at_5": {"exp09": cand_rank["ndcg_at_5"], "exp03": cand_rank_03["ndcg_at_5"], "delta": cand_rank["ndcg_at_5"] - cand_rank_03["ndcg_at_5"]},
            "int_ndcg_at_5": {"exp09": int_rank["ndcg_at_5"], "exp03": int_rank_03["ndcg_at_5"], "delta": int_rank["ndcg_at_5"] - int_rank_03["ndcg_at_5"], "exp09_better": bool(int_rank["ndcg_at_5"] > int_rank_03["ndcg_at_5"])},
            "synthetic_rmse": {"exp09": provenance_metrics["synthetic_pmis"]["rmse"], "exp03": p_rmse_03["synthetic_pmis"], "delta": provenance_metrics["synthetic_pmis"]["rmse"] - p_rmse_03["synthetic_pmis"], "exp09_better": bool(provenance_metrics["synthetic_pmis"]["rmse"] < p_rmse_03["synthetic_pmis"])},
            "llm_rmse": {"exp09": provenance_metrics["llm_heuristic"]["rmse"], "exp03": p_rmse_03["llm_heuristic"], "delta": provenance_metrics["llm_heuristic"]["rmse"] - p_rmse_03["llm_heuristic"], "exp09_better": bool(provenance_metrics["llm_heuristic"]["rmse"] < p_rmse_03["llm_heuristic"])},
            "raw_prediction_min": {"exp09": float(preds_raw_09.min()), "exp03": float(preds_03.min())},
            "raw_prediction_max": {"exp09": float(preds_raw_09.max()), "exp03": float(preds_03.max())}
        }
    }
    with open(out_dir / "exp03_vs_exp09_test_comparison.json", "w", encoding="utf-8") as f:
        json.dump(exp03_comparison, f, indent=2)

    print(f"  EXP-03 vs EXP-09: RMSE={rmse_03:.4f} vs {rmse:.4f} (EXP-09 delta: {rmse - rmse_03:+.4f})")
    print(f"  EXP-03 vs EXP-09: Synth RMSE={p_rmse_03['synthetic_pmis']:.4f} vs {provenance_metrics['synthetic_pmis']['rmse']:.4f} (EXP-09 better: {provenance_metrics['synthetic_pmis']['rmse'] < p_rmse_03['synthetic_pmis']})")
    print(f"  EXP-03 vs EXP-09: LLM RMSE={p_rmse_03['llm_heuristic']:.4f} vs {provenance_metrics['llm_heuristic']['rmse']:.4f} (EXP-09 better: {provenance_metrics['llm_heuristic']['rmse'] < p_rmse_03['llm_heuristic']})")
    print(f"  EXP-03 vs EXP-09: Int NDCG@5={int_rank_03['ndcg_at_5']:.6f} vs {int_rank['ndcg_at_5']:.6f} (EXP-09 better: {int_rank['ndcg_at_5'] > int_rank_03['ndcg_at_5']})")

    # 12. Clustered Bootstrap Confidence Intervals (B=1,000)
    print("\n[Step 11] Executing Clustered Bootstrap Uncertainty Estimation (B=1,000 iterations)...")
    B = 1000
    rng = np.random.RandomState(42)

    # A. Pair-Level / Clustered Bootstrap for RMSE & MAE
    unique_candidates = df_test_preds["candidate_id"].unique()
    cand_to_indices = df_test_preds.groupby("candidate_id").indices

    boot_rmse = []
    boot_mae = []
    boot_cand_ndcg = []

    for _ in range(B):
        # Sample candidate clusters with replacement
        sampled_cands = rng.choice(unique_candidates, size=len(unique_candidates), replace=True)
        sampled_idx = np.concatenate([cand_to_indices[c] for c in sampled_cands])
        
        y_b = y_test[sampled_idx]
        p_b = preds_clipped_09[sampled_idx]
        
        boot_rmse.append(float(np.sqrt(mean_squared_error(y_b, p_b))))
        boot_mae.append(float(mean_absolute_error(y_b, p_b)))

    # Candidate-level bootstrap for candidate NDCG@5
    # (Evaluate mean NDCG across sampled candidates with >=2 items)
    cand_ndcg_map = {}
    for c, group in df_test_preds.groupby("candidate_id"):
        if len(group) >= 2:
            scores = group.sort_values(by="predicted_score", ascending=False)["composite_score"].values
            cand_ndcg_map[c] = compute_ndcg_at_k(scores, min(5, len(scores)))

    valid_cands = list(cand_ndcg_map.keys())
    cand_ndcg_array = np.array([cand_ndcg_map[c] for c in valid_cands])
    for _ in range(B):
        sample_c = rng.choice(cand_ndcg_array, size=len(cand_ndcg_array), replace=True)
        boot_cand_ndcg.append(float(np.mean(sample_c)))

    # Internship-level bootstrap for internship NDCG@5
    int_ndcg_map = {}
    for i, group in df_test_preds.groupby("internship_id"):
        if len(group) >= 2:
            scores = group.sort_values(by="predicted_score", ascending=False)["composite_score"].values
            int_ndcg_map[i] = compute_ndcg_at_k(scores, min(5, len(scores)))

    valid_ints = list(int_ndcg_map.keys())
    int_ndcg_array = np.array([int_ndcg_map[i] for i in valid_ints])
    boot_int_ndcg = []
    for _ in range(B):
        sample_i = rng.choice(int_ndcg_array, size=len(int_ndcg_array), replace=True)
        boot_int_ndcg.append(float(np.mean(sample_i)))

    def get_ci(arr):
        return {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "ci_95_lower": float(np.percentile(arr, 2.5)),
            "ci_95_upper": float(np.percentile(arr, 97.5))
        }

    bootstrap_ci = {
        "bootstrap_iterations": B,
        "confidence_level": 0.95,
        "seed": 42,
        "resampling_units": {
            "rmse_mae": "candidate_clustered_pairs",
            "candidate_ndcg_at_5": "candidate_queries (N=811)",
            "internship_ndcg_at_5": "internship_queries (N=1,404)"
        },
        "metrics": {
            "rmse": get_ci(boot_rmse),
            "mae": get_ci(boot_mae),
            "candidate_ndcg_at_5": get_ci(boot_cand_ndcg),
            "internship_ndcg_at_5": get_ci(boot_int_ndcg)
        }
    }
    with open(out_dir / "bootstrap_confidence_intervals.json", "w", encoding="utf-8") as f:
        json.dump(bootstrap_ci, f, indent=2)

    print("  Bootstrap 95% Confidence Intervals:")
    print(f"    RMSE:                 [{bootstrap_ci['metrics']['rmse']['ci_95_lower']:.4f}, {bootstrap_ci['metrics']['rmse']['ci_95_upper']:.4f}]")
    print(f"    MAE:                  [{bootstrap_ci['metrics']['mae']['ci_95_lower']:.4f}, {bootstrap_ci['metrics']['mae']['ci_95_upper']:.4f}]")
    print(f"    Candidate NDCG@5:     [{bootstrap_ci['metrics']['candidate_ndcg_at_5']['ci_95_lower']:.6f}, {bootstrap_ci['metrics']['candidate_ndcg_at_5']['ci_95_upper']:.6f}]")
    print(f"    Internship NDCG@5:    [{bootstrap_ci['metrics']['internship_ndcg_at_5']['ci_95_lower']:.6f}, {bootstrap_ci['metrics']['internship_ndcg_at_5']['ci_95_upper']:.6f}]")

    # 13. Evaluation Metadata JSON
    evaluation_metadata = {
        "milestone": "M5.4",
        "timestamp_utc": time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime()),
        "selected_model": "EXP-09 (CatBoost Regressor, w_LLM=0.25)",
        "reference_model": "EXP-03 (CatBoost Regressor, w_LLM=1.00)",
        "test_partition": {
            "file": str(test_path),
            "sha256": initial_hashes["canonical_test_pairs"],
            "sample_count": len(test_pairs),
            "candidate_count": len(test_cands),
            "internship_count": test_pairs["internship_id"].nunique()
        },
        "hardware_environment": {
            "python_version": sys.version,
            "platform": sys.platform
        },
        "test_inference_runtime": {
            "total_seconds": inference_time_total_s,
            "latency_us_per_pair": single_pair_latency_us
        },
        "output_artifacts": {
            "predictions": str(test_preds_parquet_path),
            "metrics": str(out_dir / "test_metrics.json"),
            "ranking": str(out_dir / "ranking_metrics.json"),
            "provenance": str(out_dir / "provenance_metrics.json"),
            "density": str(out_dir / "query_density_metrics.json"),
            "residual": str(out_dir / "residual_analysis.json"),
            "exp03_comparison": str(out_dir / "exp03_vs_exp09_test_comparison.json"),
            "bootstrap_ci": str(out_dir / "bootstrap_confidence_intervals.json")
        }
    }
    with open(out_dir / "evaluation_metadata.json", "w", encoding="utf-8") as f:
        json.dump(evaluation_metadata, f, indent=2)

    # 14. Publication-Quality Visualizations
    print("\n[Step 12] Generating M5.4 Publication-Quality Visualizations...")
    sns.set_theme(style="whitegrid", font_scale=1.0)
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"

    # Plot 1: Predicted vs Actual Scatter Plot
    fig, ax = plt.subplots(figsize=(8, 8))
    sns.scatterplot(data=df_test_preds, x="composite_score", y="predicted_score",
                    hue="provenance_class", palette={"synthetic_pmis": "#2ca02c", "llm_heuristic": "#9467bd"},
                    alpha=0.5, s=15, ax=ax)
    ax.plot([0, 100], [0, 100], color="red", linestyle="--", linewidth=1.5, label="Perfect Alignment ($y = \hat{y}$)")
    ax.set_title("EXP-09 Test Set: Predicted vs Actual Compatibility Score ($N=5,332$)", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("True Proxy Score ($composite\_score \in [0, 100]$)", fontsize=11)
    ax.set_ylabel("EXP-09 Predicted Score ($[0, 100]$)", fontsize=11)
    ax.set_xlim(0, 105)
    ax.set_ylim(0, 105)
    ax.legend(title="Label Provenance", frameon=True, loc="upper left")
    plt.tight_layout()
    plt.savefig(plots_dir / "test_pred_vs_actual_scatter.png", dpi=300)
    plt.close()
    print("  [Plot 1] Saved: test_pred_vs_actual_scatter.png")

    # Plot 2: Residual Histogram with KDE
    fig, ax = plt.subplots(figsize=(10, 5))
    sns.histplot(residuals, kde=True, bins=60, color="#1f77b4", ax=ax)
    ax.axvline(0, color="red", linestyle="--", linewidth=1.2, label=f"Zero Mean (Obs: {mean_res:+.2f})")
    ax.set_title("EXP-09 Test Set: Residual Distribution ($y - \hat{y}$)", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Residual (Score Points)", fontsize=11)
    ax.set_ylabel("Pair Count", fontsize=11)
    ax.legend(frameon=True)
    plt.tight_layout()
    plt.savefig(plots_dir / "test_residual_histogram.png", dpi=300)
    plt.close()
    print("  [Plot 2] Saved: test_residual_histogram.png")

    # Plot 3: Residual vs Predicted Score
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.scatterplot(data=df_test_preds, x="predicted_score", y="residual",
                    hue="provenance_class", palette={"synthetic_pmis": "#2ca02c", "llm_heuristic": "#9467bd"},
                    alpha=0.5, s=15, ax=ax)
    ax.axhline(0, color="red", linestyle="--", linewidth=1.2)
    ax.set_title("EXP-09 Test Set: Residual vs Predicted Score", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("EXP-09 Predicted Score", fontsize=11)
    ax.set_ylabel("Residual ($y - \hat{y}$)", fontsize=11)
    ax.legend(title="Label Provenance", frameon=True)
    plt.tight_layout()
    plt.savefig(plots_dir / "test_residual_vs_predicted.png", dpi=300)
    plt.close()
    print("  [Plot 3] Saved: test_residual_vs_predicted.png")

    # Plot 4: Error by Provenance Cohort
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))
    prov_df = pd.DataFrame([
        {"Provenance": "Synthetic PMIS", "RMSE": provenance_metrics["synthetic_pmis"]["rmse"], "MAE": provenance_metrics["synthetic_pmis"]["mae"], "N": 3751},
        {"Provenance": "LLM Heuristic", "RMSE": provenance_metrics["llm_heuristic"]["rmse"], "MAE": provenance_metrics["llm_heuristic"]["mae"], "N": 1581}
    ])
    sns.barplot(data=prov_df, x="Provenance", y="RMSE", palette=["#2ca02c", "#9467bd"], ax=ax1)
    ax1.set_title("Test RMSE by Provenance Cohort", fontsize=12, fontweight="bold")
    ax1.set_ylabel("Root Mean Squared Error (pts)", fontsize=10)
    for p in ax1.patches:
        ax1.annotate(f"{p.get_height():.2f} pts", (p.get_x() + p.get_width()/2, p.get_height() + 0.1), ha="center", fontsize=10, fontweight="bold")

    sns.barplot(data=prov_df, x="Provenance", y="MAE", palette=["#2ca02c", "#9467bd"], ax=ax2)
    ax2.set_title("Test MAE by Provenance Cohort", fontsize=12, fontweight="bold")
    ax2.set_ylabel("Mean Absolute Error (pts)", fontsize=10)
    for p in ax2.patches:
        ax2.annotate(f"{p.get_height():.2f} pts", (p.get_x() + p.get_width()/2, p.get_height() + 0.1), ha="center", fontsize=10, fontweight="bold")

    plt.suptitle("EXP-09 Test Error Breakdown by Label Provenance", fontsize=13, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(plots_dir / "test_error_by_provenance.png", dpi=300)
    plt.close()
    print("  [Plot 4] Saved: test_error_by_provenance.png")

    # Plot 5: Error by Score Band
    fig, ax = plt.subplots(figsize=(10, 5))
    sb_df = pd.DataFrame.from_dict(residual_analysis["by_score_band"], orient="index").reset_index()
    sb_df.rename(columns={"index": "Score Band"}, inplace=True)
    sns.barplot(data=sb_df, x="Score Band", y="rmse", color="#3274a1", ax=ax)
    ax.set_title("EXP-09 Test Set: RMSE Stratified by Actual Score Band", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Composite Score Band ($[0, 100]$)", fontsize=11)
    ax.set_ylabel("RMSE (Points)", fontsize=11)
    for p in ax.patches:
        ax.annotate(f"{p.get_height():.2f} pts", (p.get_x() + p.get_width()/2, p.get_height() + 0.1), ha="center", fontsize=10)
    plt.tight_layout()
    plt.savefig(plots_dir / "test_error_by_score_band.png", dpi=300)
    plt.close()
    print("  [Plot 5] Saved: test_error_by_score_band.png")

    # Plot 6: Error by Skill Overlap Band
    fig, ax = plt.subplots(figsize=(10, 5))
    sk_df = pd.DataFrame.from_dict(residual_analysis["by_skill_overlap_band"], orient="index").reset_index()
    sk_df.rename(columns={"index": "Skill Overlap Band"}, inplace=True)
    sns.barplot(data=sk_df, x="Skill Overlap Band", y="rmse", color="#e1812c", ax=ax)
    ax.set_title("EXP-09 Test Set: RMSE Stratified by Skill Overlap Ratio", fontsize=13, fontweight="bold", pad=12)
    ax.set_xlabel("Skill Overlap Ratio ($[0.0, 1.0]$)", fontsize=11)
    ax.set_ylabel("RMSE (Points)", fontsize=11)
    for p in ax.patches:
        ax.annotate(f"{p.get_height():.2f} pts", (p.get_x() + p.get_width()/2, p.get_height() + 0.1), ha="center", fontsize=10)
    plt.tight_layout()
    plt.savefig(plots_dir / "test_error_by_skill_overlap.png", dpi=300)
    plt.close()
    print("  [Plot 6] Saved: test_error_by_skill_overlap.png")

    # 15. Post-Analysis Safeguard Verification
    print("\n[Step 13] Verifying Post-Analysis Safeguard Constraints...")
    for name, path in protected_files.items():
        curr_hash = get_sha256(path)
        assert curr_hash == initial_hashes[name], f"PROTECTED ASSET TAMPERED: {name} hash mismatch!"
        print(f"  [VERIFIED UNCHANGED] {name:22s}: {curr_hash}")

    print("\nMILESTONE M5.4 FINAL TEST EVALUATION PIPELINE COMPLETED SUCCESSFULLY!")
    print(f"All artifacts saved under: {out_dir}")

if __name__ == "__main__":
    main()
