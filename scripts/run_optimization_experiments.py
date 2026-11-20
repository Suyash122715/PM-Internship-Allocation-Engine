"""
PMIS Controlled Model Optimization Script (SIH25033 Phase 3)
=============================================================
Executes:
1. Experiment 1: Systematic Hyperparameter Optimization for XGBoost Regressor on GPU.
   - Evaluates search budget across tree depth, learning rate, regularization (L1/L2),
     subsample, colsample, min_child_weight, gamma with early stopping on validation.
   - Computes validation RMSE, MAE, R², and candidate-wise ranking metrics (NDCG, Precision, Recall)
     with deterministic unbiased tie-breaking.
2. Experiment 2: Feature Robustness & Location Artifact Analysis.
   - Model A: Best-tuned model on original 12 features.
   - Model B: Feature ablation removing location_distance_km (11 features).
   - Model C: Transformed continuous distance (log1p distance + relocation friction interaction).
   - In-depth subgroup breakdown (synthetic vs llm_heuristic, distance bins, local vs interstate).
3. Saves all artifacts to experiments/optimization/<exp_id>/ and plots to experiments/optimization/plots/.
4. Strictly preserves canonical datasets, split files, baseline models, and the frozen test set.
"""

import os
import sys
import json
import time
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
import joblib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns

import xgboost as xgb
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

from src.preprocessing.preprocessor import PMISPreprocessor, APPROVED_FEATURE_COLUMNS, BARRED_COLUMNS
from src.evaluation.ranking_metrics import evaluate_candidate_rankings

def compute_detailed_subgroup_metrics(y_true: np.ndarray, y_pred: np.ndarray, meta_df: pd.DataFrame, feature_df: pd.DataFrame) -> dict:
    """Computes regression and ranking metrics broken down by provenance, distance, and locale."""
    residuals = y_true - y_pred
    abs_errors = np.abs(residuals)
    
    df = meta_df.copy()
    df["y_true"] = y_true
    df["y_pred"] = y_pred
    df["residual"] = residuals
    df["abs_error"] = abs_errors
    
    for col in feature_df.columns:
        df[col] = feature_df[col].values

    # 1. Provenance Breakdown
    prov_metrics = {}
    if "provenance_class" in df.columns:
        for prov, grp in df.groupby("provenance_class"):
            prov_metrics[prov] = {
                "count": int(len(grp)),
                "mae": float(mean_absolute_error(grp["y_true"], grp["y_pred"])),
                "rmse": float(np.sqrt(mean_squared_error(grp["y_true"], grp["y_pred"]))),
                "r2": float(r2_score(grp["y_true"], grp["y_pred"])) if len(grp) > 1 and grp["y_true"].std() > 0 else 0.0,
            }

    # 2. Distance Bins Breakdown
    dist_metrics = {}
    if "location_distance_km" in df.columns:
        df["dist_bin"] = pd.cut(df["location_distance_km"], bins=[-1, 10, 100, 500], labels=["0-10km", "10-100km", "100-500km"])
        for dbin, grp in df.groupby("dist_bin", observed=True):
            dist_metrics[str(dbin)] = {
                "count": int(len(grp)),
                "mae": float(mean_absolute_error(grp["y_true"], grp["y_pred"])),
                "rmse": float(np.sqrt(mean_squared_error(grp["y_true"], grp["y_pred"]))),
            }

    # 3. Local vs Interstate Breakdown
    local_metrics = {}
    if "location_distance_km" in df.columns:
        df["is_local_50km"] = df["location_distance_km"] <= 50.0
        for is_loc, grp in df.groupby("is_local_50km"):
            lbl = "Local (<=50km)" if is_loc else "Interstate (>50km)"
            local_metrics[lbl] = {
                "count": int(len(grp)),
                "mae": float(mean_absolute_error(grp["y_true"], grp["y_pred"])),
                "rmse": float(np.sqrt(mean_squared_error(grp["y_true"], grp["y_pred"]))),
            }

    return {
        "provenance": prov_metrics,
        "distance_bins": dist_metrics,
        "locale": local_metrics,
    }

def main():
    print("=" * 80)
    print("PMIS: PHASE 3 CONTROLLED BASELINE OPTIMIZATION")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("Hardware: NVIDIA GeForce RTX 3050 6GB Laptop GPU (CUDA)")
    print("=" * 80)

    # Output directories
    opt_dir = WORKSPACE_ROOT / "experiments" / "optimization"
    plots_dir = opt_dir / "plots"
    opt_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    # Load canonical dataset and splits (Read-Only)
    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"

    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")
    # Note: test_pairs is NOT loaded for tuning or model selection! (Test set strictly protected)

    print(f"Loaded Train Pairs: {len(train_pairs):,} | Val Pairs: {len(val_pairs):,}")

    # Load base preprocessor
    preprocessor = PMISPreprocessor.load(str(WORKSPACE_ROOT / "models" / "baseline" / "preprocessing_pipeline.joblib"))
    X_train_base, y_train, meta_train = preprocessor.transform(train_pairs, cand_df, int_df, labels_df)
    X_val_base, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"Base Feature Matrix: Train={X_train_base.shape}, Val={X_val_base.shape}")

    # =========================================================================
    # EXPERIMENT 1: HYPERPARAMETER TUNING SEARCH
    # =========================================================================
    print("\n" + "=" * 80)
    print("EXPERIMENT 1: SYSTEMATIC HYPERPARAMETER SEARCH")
    print("=" * 80)

    hp_grid = [
        {"max_depth": 5, "learning_rate": 0.10, "n_estimators": 250, "min_child_weight": 3, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 4, "learning_rate": 0.08, "n_estimators": 300, "min_child_weight": 5, "subsample": 0.85, "colsample_bytree": 0.85, "reg_alpha": 0.5, "reg_lambda": 5.0, "gamma": 0.2},
        {"max_depth": 6, "learning_rate": 0.06, "n_estimators": 300, "min_child_weight": 5, "subsample": 0.85, "colsample_bytree": 0.85, "reg_alpha": 0.2, "reg_lambda": 4.0, "gamma": 0.2},
        {"max_depth": 5, "learning_rate": 0.05, "n_estimators": 350, "min_child_weight": 3, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 4, "learning_rate": 0.12, "n_estimators": 200, "min_child_weight": 3, "subsample": 0.95, "colsample_bytree": 0.95, "reg_alpha": 0.0, "reg_lambda": 2.0, "gamma": 0.05},
        {"max_depth": 5, "learning_rate": 0.08, "n_estimators": 300, "min_child_weight": 4, "subsample": 0.88, "colsample_bytree": 0.88, "reg_alpha": 0.2, "reg_lambda": 4.0, "gamma": 0.15},
        {"max_depth": 6, "learning_rate": 0.10, "n_estimators": 200, "min_child_weight": 4, "subsample": 0.90, "colsample_bytree": 0.85, "reg_alpha": 0.5, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 3, "learning_rate": 0.10, "n_estimators": 350, "min_child_weight": 3, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 5, "learning_rate": 0.04, "n_estimators": 400, "min_child_weight": 3, "subsample": 0.85, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 5.0, "gamma": 0.1},
        {"max_depth": 6, "learning_rate": 0.08, "n_estimators": 250, "min_child_weight": 3, "subsample": 0.80, "colsample_bytree": 0.80, "reg_alpha": 0.5, "reg_lambda": 2.0, "gamma": 0.1},
        {"max_depth": 7, "learning_rate": 0.04, "n_estimators": 350, "min_child_weight": 7, "subsample": 0.85, "colsample_bytree": 0.85, "reg_alpha": 0.5, "reg_lambda": 5.0, "gamma": 0.2},
        {"max_depth": 5, "learning_rate": 0.15, "n_estimators": 200, "min_child_weight": 5, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 4, "learning_rate": 0.05, "n_estimators": 350, "min_child_weight": 3, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.2, "reg_lambda": 3.0, "gamma": 0.1},
        {"max_depth": 5, "learning_rate": 0.07, "n_estimators": 300, "min_child_weight": 3, "subsample": 0.85, "colsample_bytree": 0.85, "reg_alpha": 0.3, "reg_lambda": 4.0, "gamma": 0.15},
        {"max_depth": 6, "learning_rate": 0.15, "n_estimators": 180, "min_child_weight": 4, "subsample": 0.90, "colsample_bytree": 0.90, "reg_alpha": 0.1, "reg_lambda": 2.0, "gamma": 0.1},
        {"max_depth": 5, "learning_rate": 0.06, "n_estimators": 350, "min_child_weight": 4, "subsample": 0.85, "colsample_bytree": 0.85, "reg_alpha": 0.25, "reg_lambda": 3.5, "gamma": 0.15},
    ]

    tuning_results = []
    best_candidate_idx = -1
    best_val_rmse = float("inf")
    best_model_obj = None
    best_params = None

    for idx, params in enumerate(hp_grid):
        trial_id = f"HP-TRIAL-{idx+1:02d}"
        full_params = {
            "tree_method": "hist",
            "device": "cuda",
            "random_state": 42,
            "early_stopping_rounds": 15,
            **params
        }

        t0 = time.perf_counter()
        model = xgb.XGBRegressor(**full_params)
        model.fit(X_train_base, y_train, eval_set=[(X_val_base, y_val)], verbose=False)
        dur = time.perf_counter() - t0

        val_preds = model.predict(X_val_base)
        val_rmse = float(np.sqrt(mean_squared_error(y_val, val_preds)))
        val_mae = float(mean_absolute_error(y_val, val_preds))
        val_r2 = float(r2_score(y_val, val_preds))

        ranking_m = evaluate_candidate_rankings(meta_val, val_preds, seed=42)
        ndcg5 = ranking_m["ndcg_at_5"]
        p5 = ranking_m["precision_at_5"]
        r5 = ranking_m["recall_at_5"]

        trial_record = {
            "trial_id": trial_id,
            "params": params,
            "best_iteration": int(model.best_iteration) if hasattr(model, "best_iteration") else params["n_estimators"],
            "duration_sec": round(dur, 2),
            "val_rmse": round(val_rmse, 4),
            "val_mae": round(val_mae, 4),
            "val_r2": round(val_r2, 4),
            "val_ndcg_at_5": round(ndcg5, 4),
            "val_ndcg_at_10": round(ranking_m["ndcg_at_10"], 4),
            "val_precision_at_5": round(p5, 4),
            "val_recall_at_5": round(r5, 4),
            "gte5_precision_at_5": round(ranking_m.get("gte5_precision_at_5", 0.0), 4),
        }
        tuning_results.append(trial_record)

        print(f"[{trial_id}] depth={params['max_depth']}, lr={params['learning_rate']:.2f}, n_est={params['n_estimators']}, best_iter={trial_record['best_iteration']} -> Val RMSE: {val_rmse:.4f} | R²: {val_r2:.4f} | NDCG@5: {ndcg5:.4f} ({dur:.2f}s)")

        if val_rmse < best_val_rmse:
            best_val_rmse = val_rmse
            best_candidate_idx = idx
            best_model_obj = model
            best_params = full_params

    print(f"\nBest Hyperparameter Configuration: {tuning_results[best_candidate_idx]['trial_id']} with Val RMSE: {best_val_rmse:.4f}")
    print("Best Parameters:", json.dumps(best_params, indent=2))

    # Save hyperparameter tuning search results
    with open(opt_dir / "hyperparameter_search_results.json", "w", encoding="utf-8") as f:
        json.dump(tuning_results, f, indent=2)

    # Save Best Tuned Model (Experiment OPT-01)
    opt1_dir = opt_dir / "OPT-01-BEST-TUNED"
    opt1_dir.mkdir(parents=True, exist_ok=True)
    best_model_obj.save_model(str(opt1_dir / "model.json"))

    val_preds_best = best_model_obj.predict(X_val_base)
    opt1_subgroups = compute_detailed_subgroup_metrics(y_val, val_preds_best, meta_val, X_val_base)
    opt1_ranking = evaluate_candidate_rankings(meta_val, val_preds_best, seed=42)

    opt1_metrics = {
        "experiment_id": "OPT-01-BEST-TUNED",
        "description": "Best-tuned XGBoost Regressor on full 12 features",
        "val_rmse": float(np.sqrt(mean_squared_error(y_val, val_preds_best))),
        "val_mae": float(mean_absolute_error(y_val, val_preds_best)),
        "val_r2": float(r2_score(y_val, val_preds_best)),
        "ranking": opt1_ranking,
        "subgroups": opt1_subgroups,
        "feature_importances": dict(zip(X_val_base.columns, [float(x) for x in best_model_obj.feature_importances_])),
        "params": best_params
    }
    with open(opt1_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(opt1_metrics, f, indent=2)

    # =========================================================================
    # EXPERIMENT 2: FEATURE ROBUSTNESS & LOCATION ARTIFACT INVESTIGATION
    # =========================================================================
    print("\n" + "=" * 80)
    print("EXPERIMENT 2: FEATURE ROBUSTNESS & LOCATION ARTIFACT INVESTIGATION")
    print("=" * 80)

    # Variant B: Remove location_distance_km completely (11 features)
    print("\n--- Training Model B (OPT-02-NO-DISTANCE): Ablate location_distance_km ---")
    cols_no_dist = [c for c in X_train_base.columns if c != "location_distance_km"]
    X_train_no_dist = X_train_base[cols_no_dist]
    X_val_no_dist = X_val_base[cols_no_dist]

    model_no_dist = xgb.XGBRegressor(**best_params)
    t0 = time.perf_counter()
    model_no_dist.fit(X_train_no_dist, y_train, eval_set=[(X_val_no_dist, y_val)], verbose=False)
    dur_b = time.perf_counter() - t0

    preds_no_dist = model_no_dist.predict(X_val_no_dist)
    rmse_b = float(np.sqrt(mean_squared_error(y_val, preds_no_dist)))
    mae_b = float(mean_absolute_error(y_val, preds_no_dist))
    r2_b = float(r2_score(y_val, preds_no_dist))
    ranking_b = evaluate_candidate_rankings(meta_val, preds_no_dist, seed=42)
    subgroups_b = compute_detailed_subgroup_metrics(y_val, preds_no_dist, meta_val, X_val_base)

    print(f"Model B (No Distance) -> Val RMSE: {rmse_b:.4f} | R²: {r2_b:.4f} | NDCG@5: {ranking_b['ndcg_at_5']:.4f} | Prec@5: {ranking_b['precision_at_5']:.4f}")

    opt2_dir = opt_dir / "OPT-02-NO-DISTANCE"
    opt2_dir.mkdir(parents=True, exist_ok=True)
    model_no_dist.save_model(str(opt2_dir / "model.json"))
    opt2_metrics = {
        "experiment_id": "OPT-02-NO-DISTANCE",
        "description": "Feature ablation: location_distance_km completely removed (11 features)",
        "duration_sec": round(dur_b, 2),
        "val_rmse": rmse_b,
        "val_mae": mae_b,
        "val_r2": r2_b,
        "ranking": ranking_b,
        "subgroups": subgroups_b,
        "feature_importances": dict(zip(cols_no_dist, [float(x) for x in model_no_dist.feature_importances_])),
        "params": best_params
    }
    with open(opt2_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(opt2_metrics, f, indent=2)

    # Variant C: Continuous Transformed Distance & Relocation Interaction
    print("\n--- Training Model C (OPT-03-TRANSFORMED-DISTANCE): Continuous Log Distance + Relocation Friction ---")
    def create_transformed_features(df_in: pd.DataFrame) -> pd.DataFrame:
        df_out = df_in.copy()
        # Logarithmic transform of distance to diminish extreme 450km penalty step
        df_out["log_location_distance"] = np.log1p(df_out["location_distance_km"]).astype(np.float32)
        # Interaction: commute distance penalty only applies when candidate is NOT willing to relocate
        df_out["commute_relocation_friction"] = (df_out["location_distance_km"] * (1.0 - df_out["willing_to_relocate"])).astype(np.float32)
        # Drop raw distance to avoid collinear redundancy
        df_out = df_out.drop(columns=["location_distance_km"])
        return df_out

    X_train_trans = create_transformed_features(X_train_base)
    X_val_trans = create_transformed_features(X_val_base)

    model_trans = xgb.XGBRegressor(**best_params)
    t0 = time.perf_counter()
    model_trans.fit(X_train_trans, y_train, eval_set=[(X_val_trans, y_val)], verbose=False)
    dur_c = time.perf_counter() - t0

    preds_trans = model_trans.predict(X_val_trans)
    rmse_c = float(np.sqrt(mean_squared_error(y_val, preds_trans)))
    mae_c = float(mean_absolute_error(y_val, preds_trans))
    r2_c = float(r2_score(y_val, preds_trans))
    ranking_c = evaluate_candidate_rankings(meta_val, preds_trans, seed=42)
    subgroups_c = compute_detailed_subgroup_metrics(y_val, preds_trans, meta_val, X_val_base)

    print(f"Model C (Transformed Distance) -> Val RMSE: {rmse_c:.4f} | R²: {r2_c:.4f} | NDCG@5: {ranking_c['ndcg_at_5']:.4f} | Prec@5: {ranking_c['precision_at_5']:.4f}")

    opt3_dir = opt_dir / "OPT-03-TRANSFORMED-DISTANCE"
    opt3_dir.mkdir(parents=True, exist_ok=True)
    model_trans.save_model(str(opt3_dir / "model.json"))
    opt3_metrics = {
        "experiment_id": "OPT-03-TRANSFORMED-DISTANCE",
        "description": "Continuous transformation: log1p(distance) + relocation friction interaction (13 features)",
        "duration_sec": round(dur_c, 2),
        "val_rmse": rmse_c,
        "val_mae": mae_c,
        "val_r2": r2_c,
        "ranking": ranking_c,
        "subgroups": subgroups_c,
        "feature_importances": dict(zip(X_train_trans.columns, [float(x) for x in model_trans.feature_importances_])),
        "params": best_params
    }
    with open(opt3_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(opt3_metrics, f, indent=2)

    # =========================================================================
    # MULTI-MODEL COMPARISON TABLE
    # =========================================================================
    print("\n" + "=" * 80)
    print("MASTER CANDIDATE COMPARISON MATRIX (VALIDATION SET)")
    print("=" * 80)

    # Load original baseline metrics
    with open(WORKSPACE_ROOT / "models" / "baseline" / "evaluation_metrics.json") as f:
        base_metrics = json.load(f)

    # Evaluate Dummy with unbiased deterministic tie-break
    dummy_val_preds = np.full(len(y_val), np.mean(y_train))
    dummy_unbiased_ranking = evaluate_candidate_rankings(meta_val, dummy_val_preds, seed=42)

    comparison_table = [
        {
            "candidate": "Dummy Baseline (Original Stable Sort)",
            "val_rmse": 19.4311,
            "val_mae": 16.3385,
            "val_r2": -0.0016,
            "val_ndcg5": 0.9436,
            "val_prec5": 0.5878,
            "val_recall5": 0.8998,
            "provenance_synthetic_rmse": 19.62,
            "provenance_llm_rmse": 18.96,
        },
        {
            "candidate": "Dummy Baseline (Corrected Random Tie-Break)",
            "val_rmse": 19.4311,
            "val_mae": 16.3385,
            "val_r2": -0.0016,
            "val_ndcg5": round(dummy_unbiased_ranking["ndcg_at_5"], 4),
            "val_prec5": round(dummy_unbiased_ranking["precision_at_5"], 4),
            "val_recall5": round(dummy_unbiased_ranking["recall_at_5"], 4),
            "provenance_synthetic_rmse": 19.62,
            "provenance_llm_rmse": 18.96,
        },
        {
            "candidate": "XGBoost Baseline (Original Default)",
            "val_rmse": round(base_metrics["xgboost_baseline"]["val"]["regression"]["rmse"], 4),
            "val_mae": round(base_metrics["xgboost_baseline"]["val"]["regression"]["mae"], 4),
            "val_r2": round(base_metrics["xgboost_baseline"]["val"]["regression"]["r2"], 4),
            "val_ndcg5": round(base_metrics["xgboost_baseline"]["val"]["ranking"]["ndcg_at_5"], 4),
            "val_prec5": round(base_metrics["xgboost_baseline"]["val"]["ranking"]["precision_at_5"], 4),
            "val_recall5": round(base_metrics["xgboost_baseline"]["val"]["ranking"]["recall_at_5"], 4),
            "provenance_synthetic_rmse": round(base_metrics["xgboost_baseline"]["val"]["segmented_by_provenance"]["synthetic_pmis"]["rmse"], 4),
            "provenance_llm_rmse": round(base_metrics["xgboost_baseline"]["val"]["segmented_by_provenance"]["llm_heuristic"]["rmse"], 4),
        },
        {
            "candidate": "Candidate 1A: OPT-01 (Best Tuned, 12 Features)",
            "val_rmse": round(opt1_metrics["val_rmse"], 4),
            "val_mae": round(opt1_metrics["val_mae"], 4),
            "val_r2": round(opt1_metrics["val_r2"], 4),
            "val_ndcg5": round(opt1_metrics["ranking"]["ndcg_at_5"], 4),
            "val_prec5": round(opt1_metrics["ranking"]["precision_at_5"], 4),
            "val_recall5": round(opt1_metrics["ranking"]["recall_at_5"], 4),
            "provenance_synthetic_rmse": round(opt1_subgroups["provenance"]["synthetic_pmis"]["rmse"], 4),
            "provenance_llm_rmse": round(opt1_subgroups["provenance"]["llm_heuristic"]["rmse"], 4),
        },
        {
            "candidate": "Candidate 2B: OPT-02 (Ablated Distance, 11 Features)",
            "val_rmse": round(opt2_metrics["val_rmse"], 4),
            "val_mae": round(opt2_metrics["val_mae"], 4),
            "val_r2": round(opt2_metrics["val_r2"], 4),
            "val_ndcg5": round(opt2_metrics["ranking"]["ndcg_at_5"], 4),
            "val_prec5": round(opt2_metrics["ranking"]["precision_at_5"], 4),
            "val_recall5": round(opt2_metrics["ranking"]["recall_at_5"], 4),
            "provenance_synthetic_rmse": round(subgroups_b["provenance"]["synthetic_pmis"]["rmse"], 4),
            "provenance_llm_rmse": round(subgroups_b["provenance"]["llm_heuristic"]["rmse"], 4),
        },
        {
            "candidate": "Candidate 2C: OPT-03 (Transformed Log-Dist, 13 Features)",
            "val_rmse": round(opt3_metrics["val_rmse"], 4),
            "val_mae": round(opt3_metrics["val_mae"], 4),
            "val_r2": round(opt3_metrics["val_r2"], 4),
            "val_ndcg5": round(opt3_metrics["ranking"]["ndcg_at_5"], 4),
            "val_prec5": round(opt3_metrics["ranking"]["precision_at_5"], 4),
            "val_recall5": round(opt3_metrics["ranking"]["recall_at_5"], 4),
            "provenance_synthetic_rmse": round(subgroups_c["provenance"]["synthetic_pmis"]["rmse"], 4),
            "provenance_llm_rmse": round(subgroups_c["provenance"]["llm_heuristic"]["rmse"], 4),
        },
    ]

    df_comp = pd.DataFrame(comparison_table)
    print(df_comp.to_string(index=False))

    with open(opt_dir / "master_model_comparison.json", "w", encoding="utf-8") as f:
        json.dump(comparison_table, f, indent=2)

    # =========================================================================
    # DIAGNOSTIC VISUALIZATIONS
    # =========================================================================
    print("\n--- Generating Comparison & Feature Importance Visualizations ---")

    # Plot 1: Feature Importance Comparison across Models
    plt.figure(figsize=(12, 6))
    f_opt1 = opt1_metrics["feature_importances"]
    sorted_f = sorted(f_opt1.items(), key=lambda x: x[1], reverse=True)
    sns.barplot(x=[x[1] for x in sorted_f], y=[x[0] for x in sorted_f], palette="mako")
    plt.title("OPT-01 (Best Tuned 12-Feature): Relative Feature Importance (Gain)", fontsize=13, pad=12)
    plt.xlabel("Importance (Gain Fraction)", fontsize=11)
    plt.tight_layout()
    plt.savefig(plots_dir / "opt01_feature_importance.png", dpi=200)
    plt.close()

    # Plot 2: Model Comparison Bar Chart (RMSE & R²)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    model_names = ["Baseline", "OPT-01 (Tuned)", "OPT-02 (NoDist)", "OPT-03 (LogDist)"]
    rmses = [comparison_table[2]["val_rmse"], comparison_table[3]["val_rmse"], comparison_table[4]["val_rmse"], comparison_table[5]["val_rmse"]]
    r2s = [comparison_table[2]["val_r2"], comparison_table[3]["val_r2"], comparison_table[4]["val_r2"], comparison_table[5]["val_r2"]]

    sns.barplot(x=model_names, y=rmses, ax=ax1, palette="crest")
    ax1.set_title("Validation RMSE Comparison (Lower is Better)", fontsize=12)
    ax1.set_ylabel("RMSE")
    for i, v in enumerate(rmses):
        ax1.text(i, v + 0.1, f"{v:.3f}", ha="center", fontweight="bold")

    sns.barplot(x=model_names, y=r2s, ax=ax2, palette="viridis")
    ax2.set_title("Validation R² Comparison (Higher is Better)", fontsize=12)
    ax2.set_ylabel("R²")
    for i, v in enumerate(r2s):
        ax2.text(i, v - 0.05, f"{v:.3f}", ha="center", color="white", fontweight="bold")

    plt.tight_layout()
    plt.savefig(plots_dir / "model_comparison_metrics.png", dpi=200)
    plt.close()

    # Plot 3: Subgroup Error Comparison (Synthetic vs LLM Heuristic)
    plt.figure(figsize=(10, 5))
    prov_df = pd.DataFrame([
        {"Model": "Baseline", "Synthetic PMIS RMSE": comparison_table[2]["provenance_synthetic_rmse"], "LLM Heuristic RMSE": comparison_table[2]["provenance_llm_rmse"]},
        {"Model": "OPT-01 (Tuned)", "Synthetic PMIS RMSE": comparison_table[3]["provenance_synthetic_rmse"], "LLM Heuristic RMSE": comparison_table[3]["provenance_llm_rmse"]},
        {"Model": "OPT-02 (NoDist)", "Synthetic PMIS RMSE": comparison_table[4]["provenance_synthetic_rmse"], "LLM Heuristic RMSE": comparison_table[4]["provenance_llm_rmse"]},
        {"Model": "OPT-03 (LogDist)", "Synthetic PMIS RMSE": comparison_table[5]["provenance_synthetic_rmse"], "LLM Heuristic RMSE": comparison_table[5]["provenance_llm_rmse"]},
    ]).melt(id_vars="Model", var_name="Provenance Subgroup", value_name="RMSE")

    sns.barplot(data=prov_df, x="Model", y="RMSE", hue="Provenance Subgroup", palette=["#1f77b4", "#ff7f0e"])
    plt.title("Validation RMSE by Supervisory Provenance Subgroup", fontsize=13, pad=12)
    plt.ylabel("RMSE")
    plt.grid(True, linestyle=":", alpha=0.5, axis="y")
    plt.tight_layout()
    plt.savefig(plots_dir / "subgroup_rmse_comparison.png", dpi=200)
    plt.close()

    print("\n" + "=" * 80)
    print("PHASE 3 CONTROLLED OPTIMIZATION EXPERIMENTS COMPLETE (SUCCESS)")
    print(f"Artifacts saved to: {opt_dir}")
    print("=" * 80)

if __name__ == "__main__":
    main()
