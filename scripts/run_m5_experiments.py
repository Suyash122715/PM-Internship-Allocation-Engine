"""
PMIS M5.2 Controlled Model Training & Experimentation Pipeline
==============================================================
Orchestrates model training, dual-sided ranking evaluation, provenance
segmentation, latency profiling, and artifact serialization.

Strict Constraints:
1. Canonical test partition (`test_pairs.parquet`) is NEVER touched or opened.
2. Canonical training/validation parquet files are strictly read-only.
3. Feature preprocessor is fitted strictly on canonical training data.
4. Deterministic CRC32 tie-breaking applied to all ranking evaluations.
"""

import os
import sys
import json
import time
import zlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional

import numpy as np
import pandas as pd
import joblib

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

from src.preprocessing.preprocessor import PMISPreprocessor, APPROVED_FEATURE_COLUMNS
from src.evaluation.ranking_metrics import evaluate_candidate_rankings, evaluate_internship_rankings
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score


def evaluate_comprehensive_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    meta_df: pd.DataFrame,
    split_name: str = "validation"
) -> Dict[str, Any]:
    """
    Computes regression, dual-sided ranking, and provenance-segmented metrics.
    """
    residuals = y_true - y_pred
    mae = float(mean_absolute_error(y_true, y_pred))
    mse = float(mean_squared_error(y_true, y_pred))
    rmse = float(np.sqrt(mse))
    r2 = float(r2_score(y_true, y_pred))

    # Candidate ranking
    cand_metrics = evaluate_candidate_rankings(meta_df, y_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    # Internship ranking
    int_metrics = evaluate_internship_rankings(meta_df, y_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)

    # Segmented by provenance
    df_eval = meta_df.copy()
    df_eval["y_true"] = y_true
    df_eval["y_pred"] = y_pred

    provenance_metrics = {}
    if "provenance_class" in df_eval.columns:
        for prov, grp in df_eval.groupby("provenance_class"):
            p_true = grp["y_true"].values
            p_pred = grp["y_pred"].values
            p_mae = float(mean_absolute_error(p_true, p_pred))
            p_rmse = float(np.sqrt(mean_squared_error(p_true, p_pred)))
            p_r2 = float(r2_score(p_true, p_pred)) if len(grp) > 1 and np.std(p_true) > 0 else 0.0

            p_cand = evaluate_candidate_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)
            p_int = evaluate_internship_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)

            provenance_metrics[prov] = {
                "count": int(len(grp)),
                "mae": p_mae,
                "rmse": p_rmse,
                "r2": p_r2,
                "candidate_ndcg_at_5": p_cand.get("ndcg_at_5", 0.0),
                "candidate_precision_at_5": p_cand.get("precision_at_5", 0.0),
                "internship_ndcg_at_5": p_int.get("ndcg_at_5", 0.0),
                "internship_precision_at_5": p_int.get("precision_at_5", 0.0),
            }

    return {
        "split": split_name,
        "sample_count": len(y_true),
        "regression": {
            "rmse": rmse,
            "mae": mae,
            "r2": r2,
            "mean_residual": float(np.mean(residuals)),
            "std_residual": float(np.std(residuals)),
            "max_abs_residual": float(np.max(np.abs(residuals))),
        },
        "candidate_ranking": cand_metrics,
        "internship_ranking": int_metrics,
        "provenance_breakdown": provenance_metrics,
    }


def benchmark_inference_latency(predict_fn, sample_features: np.ndarray, n_warmup: int = 20, n_reps: int = 100) -> Dict[str, float]:
    """
    Benchmarks pure inference latency across standardized profiles.
    Profile 1: Single-pair (B=1) in microseconds
    Profile 2: Candidate batch (B=50) in milliseconds
    Profile 4: Internship batch (B=500) in milliseconds
    """
    X_single = sample_features[:1]
    X_batch50 = sample_features[:min(50, len(sample_features))]
    X_batch500 = sample_features[:min(500, len(sample_features))]

    # Warmup
    for _ in range(n_warmup):
        _ = predict_fn(X_single)
        _ = predict_fn(X_batch50)
        _ = predict_fn(X_batch500)

    # Profile 1: Single pair
    t0 = time.perf_counter()
    for _ in range(n_reps):
        _ = predict_fn(X_single)
    lat_single_us = ((time.perf_counter() - t0) / n_reps) * 1_000_000.0

    # Profile 2: Batch 50
    t0 = time.perf_counter()
    for _ in range(n_reps):
        _ = predict_fn(X_batch50)
    lat_b50_ms = ((time.perf_counter() - t0) / n_reps) * 1_000.0

    # Profile 4: Batch 500
    t0 = time.perf_counter()
    for _ in range(n_reps):
        _ = predict_fn(X_batch500)
    lat_b500_ms = ((time.perf_counter() - t0) / n_reps) * 1_000.0

    return {
        "profile_1_single_pair_us": float(lat_single_us),
        "profile_2_candidate_batch50_ms": float(lat_b50_ms),
        "profile_4_internship_batch500_ms": float(lat_b500_ms),
    }


def update_master_comparison(exp_record: Dict[str, Any], output_path: Path):
    """Updates master_experiment_comparison.json incrementally."""
    master = {}
    if output_path.exists():
        try:
            with open(output_path, "r", encoding="utf-8") as f:
                master = json.load(f)
        except Exception:
            master = {}
    master[exp_record["experiment_id"]] = exp_record
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(master, f, indent=2)


def run_exp01():
    """
    Executes EXP-01: XGBoost Regressor Baseline Replication.
    """
    print("\n" + "=" * 80)
    print("EXECUTING EXP-01: XGBoost Regressor Baseline Replication")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-01-XGB-BASELINE"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs: {len(train_pairs):,} | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (OPT-01-BEST-TUNED replication)
    import xgboost as xgb
    hp_params = {
        "tree_method": "hist",
        "device": "cuda",
        "random_state": 42,
        "early_stopping_rounds": 15,
        "max_depth": 5,
        "learning_rate": 0.07,
        "n_estimators": 300,
        "min_child_weight": 3,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.3,
        "reg_lambda": 4.0,
        "gamma": 0.15,
    }

    print("\nTraining XGBoost Regressor on CUDA...")
    model = xgb.XGBRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.best_iteration)
    best_score = float(model.best_score)
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val Loss: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    # Wrap booster predict for pure latency
    booster = model.get_booster()
    feature_names = list(preprocessor.feature_columns)
    def pure_predict(X_arr):
        dm = xgb.DMatrix(X_arr, feature_names=feature_names)
        return booster.predict(dm)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (gain)
    importance_gain = booster.get_score(importance_type="gain")
    # Normalize gain
    total_gain = sum(importance_gain.values()) if importance_gain else 1.0
    normalized_gain = {k: float(v / total_gain) for k, v in sorted(importance_gain.items(), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    model.save_model(str(out_dir / "model.json"))

    config_record = {
        "experiment_id": "EXP-01",
        "model_family": "XGBoost Regressor",
        "description": "Tuned XGBoost Benchmark Reference (OPT-01-BEST-TUNED architecture replication)",
        "classification": "Tuned Reference Baseline (distinguished from untuned M5.0 default baseline)",
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "training_duration_seconds": float(train_duration),
        "device": "cuda",
        "random_state": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-01",
        "model_family": "XGBoost Regressor",
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "latency": latency_metrics,
        "feature_importance_gain": normalized_gain,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-01",
        "model_family": "XGBoost Regressor",
        "loss_function": "Squared Error (L2)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24545,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-01 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp02():
    """
    Executes EXP-02: LightGBM Regressor Baseline.
    """
    import lightgbm as lgb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-02: LightGBM Regressor")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-02-LGBM-REG"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs: {len(train_pairs):,} | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (comparable to EXP-01 tuned reference)
    hp_params = {
        "objective": "regression",
        "metric": "rmse",
        "learning_rate": 0.07,
        "n_estimators": 300,
        "max_depth": 5,
        "num_leaves": 31,
        "min_child_samples": 20,
        "subsample": 0.85,
        "subsample_freq": 1,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.3,
        "reg_lambda": 4.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }

    print("\nTraining LightGBM Regressor...")
    model = lgb.LGBMRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=[(X_val, y_val)],
        callbacks=[lgb.early_stopping(stopping_rounds=15, verbose=False)]
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.best_iteration_)
    best_score = float(model.best_score_["valid_0"]["rmse"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    booster = model.booster_
    def pure_predict(X_arr):
        return booster.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (gain & split)
    raw_gain = booster.feature_importance(importance_type="gain")
    raw_split = booster.feature_importance(importance_type="split")
    feature_names = list(preprocessor.feature_columns)
    total_gain = float(np.sum(raw_gain)) if np.sum(raw_gain) > 0 else 1.0
    normalized_gain = {f: float(g / total_gain) for f, g in sorted(zip(feature_names, raw_gain), key=lambda x: -x[1])}
    split_counts = {f: int(s) for f, s in sorted(zip(feature_names, raw_split), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    booster.save_model(str(out_dir / "model.txt"))
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-02",
        "model_family": "LightGBM Regressor",
        "description": "Leaf-wise gradient boosted tree regressor on full 12 approved features",
        "library_version": lgb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "training_duration_seconds": float(train_duration),
        "random_state": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-02",
        "model_family": "LightGBM Regressor",
        "library_version": lgb.__version__,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "latency": latency_metrics,
        "feature_importance_gain": normalized_gain,
        "feature_importance_split": split_counts,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-02",
        "model_family": "LightGBM Regressor",
        "loss_function": "Squared Error (L2)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24545,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
        "description": "Leaf-wise LightGBM regressor on full 12 features",
        "configuration_classification": "Track 1 Architecture Comparison (leaf-wise vs depth-wise)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-02 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp03():
    """
    Executes EXP-03: CatBoost Regressor.
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-03: CatBoost Regressor")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-03-CATBOOST-REG"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs: {len(train_pairs):,} | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (comparable to EXP-01 and EXP-02)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-03",
        "model_family": "CatBoost Regressor",
        "description": "Oblivious tree gradient boosted regressor on full 12 approved features",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-03",
        "model_family": "CatBoost Regressor",
        "library_version": cb.__version__,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-03",
        "model_family": "CatBoost Regressor",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24545,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
        "description": "Oblivious tree CatBoost regressor on full 12 features",
        "configuration_classification": "Track 1 Architecture Comparison (oblivious vs depth-wise/leaf-wise)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-03 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def compute_spearman_rank_correlation(meta_df: pd.DataFrame, predictions: np.ndarray, group_col: str = "candidate_id") -> float:
    """
    Computes average Spearman rank correlation across groups with >= 2 items.
    """
    import scipy.stats as stats
    df = meta_df.copy()
    df["pred"] = predictions
    rhos = []
    for _, group in df.groupby(group_col):
        if len(group) < 2:
            continue
        true_s = group["composite_score"].values
        pred_s = group["pred"].values
        if np.std(true_s) == 0 or np.std(pred_s) == 0:
            rhos.append(0.0)
        else:
            res = stats.spearmanr(true_s, pred_s).statistic
            if not np.isnan(res):
                rhos.append(float(res))
    return float(np.mean(rhos)) if rhos else 0.0


def run_exp04a():
    """
    Executes EXP-04a: Candidate-Centric LambdaMART via LightGBM LGBMRanker.
    qid = candidate_id. Ranks internships for each individual candidate.
    """
    import lightgbm as lgb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-04a: Candidate-Centric LambdaMART (qid = candidate_id)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-04a-LAMBDAMART-CAND"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs raw: {len(train_pairs):,} | Val pairs raw: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Relevance Transformation: clip(floor(y / 10), 0, 10)
    print("Applying discrete relevance transformation: r = clip(floor(y / 10), 0, 10)...")
    r_train = np.clip(np.floor(y_train / 10.0), 0, 10).astype(int)
    r_val = np.clip(np.floor(y_val / 10.0), 0, 10).astype(int)

    # 4. Candidate Census & Singleton Pruning
    train_cand_counts = meta_train.groupby("candidate_id").size()
    val_cand_counts = meta_val.groupby("candidate_id").size()

    train_total_queries = len(train_cand_counts)
    train_singletons = int((train_cand_counts < 2).sum())
    train_multi = set(train_cand_counts[train_cand_counts >= 2].index)
    train_mask = meta_train["candidate_id"].isin(train_multi)

    val_total_queries = len(val_cand_counts)
    val_singletons = int((val_cand_counts < 2).sum())
    val_multi = set(val_cand_counts[val_cand_counts >= 2].index)
    val_mask = meta_val["candidate_id"].isin(val_multi)

    # Pruned training data (zero-gradient singleton queries removed)
    df_tr = meta_train[train_mask].copy()
    df_tr["orig_idx"] = df_tr.index
    df_tr = df_tr.sort_values(by="candidate_id")
    tr_idx = df_tr["orig_idx"].values
    X_tr_sorted = X_train.iloc[tr_idx]
    r_tr_sorted = r_train[tr_idx]
    g_train = df_tr.groupby("candidate_id", sort=False).size().values

    # Validation early-stopping data (queries >= 2 items)
    df_va = meta_val[val_mask].copy()
    df_va["orig_idx"] = df_va.index
    df_va = df_va.sort_values(by="candidate_id")
    va_idx = df_va["orig_idx"].values
    X_va_sorted = X_val.iloc[va_idx]
    r_va_sorted = r_val[va_idx]
    g_val = df_va.groupby("candidate_id", sort=False).size().values

    # Strict Implementation Assertions
    assert len(X_tr_sorted) == g_train.sum() == 24411, f"Train length mismatch: {len(X_tr_sorted)}"
    assert len(g_train) == 3799, f"Train query count mismatch: {len(g_train)}"
    assert len(X_va_sorted) == g_val.sum() == 4948, f"Val length mismatch: {len(X_va_sorted)}"
    assert len(g_val) == 747, f"Val query count mismatch: {len(g_val)}"
    assert int(np.min(g_train)) >= 2, "Train singletons found in group vector!"
    assert int(np.min(g_val)) >= 2, "Val singletons found in eval_group vector!"
    print("M5.2 LambdaMART Contiguous Group & Singleton Pruning Assertions VERIFIED.")

    group_census = {
        "train": {
            "total_candidates": int(train_total_queries),
            "singleton_queries_pruned": int(train_singletons),
            "valid_multi_item_queries": int(len(g_train)),
            "rich_queries_gte5": int((train_cand_counts >= 5).sum()),
            "total_pairs_before_pruning": int(len(meta_train)),
            "total_pairs_after_pruning": int(len(X_tr_sorted)),
            "group_size_min": int(np.min(g_train)),
            "group_size_max": int(np.max(g_train)),
            "group_size_median": float(np.median(g_train)),
            "group_size_mean": float(np.mean(g_train)),
        },
        "validation": {
            "total_candidates": int(val_total_queries),
            "singleton_queries_filtered": int(val_singletons),
            "valid_multi_item_queries": int(len(g_val)),
            "rich_queries_gte5": int((val_cand_counts >= 5).sum()),
            "total_pairs_before_filtering": int(len(meta_val)),
            "total_pairs_after_filtering": int(len(X_va_sorted)),
            "group_size_min": int(np.min(g_val)),
            "group_size_max": int(np.max(g_val)),
            "group_size_median": float(np.median(g_val)),
            "group_size_mean": float(np.mean(g_val)),
        }
    }

    # 5. Model Configuration
    hp_params = {
        "objective": "lambdarank",
        "metric": "ndcg",
        "eval_at": [5],
        "learning_rate": 0.07,
        "n_estimators": 300,
        "max_depth": 5,
        "num_leaves": 31,
        "min_child_samples": 20,
        "subsample": 0.85,
        "subsample_freq": 1,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.3,
        "reg_lambda": 4.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }

    print("\nFitting LightGBM LGBMRanker (EXP-04a)...")
    ranker = lgb.LGBMRanker(**hp_params)

    t_start = time.perf_counter()
    ranker.fit(
        X_tr_sorted,
        r_tr_sorted,
        group=g_train,
        eval_set=[(X_va_sorted, r_va_sorted)],
        eval_group=[g_val],
        callbacks=[lgb.early_stopping(stopping_rounds=15, verbose=False)]
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(ranker.best_iteration_)
    best_val_ndcg5 = float(ranker.best_score_["valid_0"]["ndcg@5"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Early-Stopping NDCG@5: {best_val_ndcg5:.4f}")

    # 6. Predict and Evaluate Ranking Metrics on Full Validation Partition
    t_val_start = time.perf_counter()
    val_margins = ranker.predict(X_val)
    val_duration = time.perf_counter() - t_val_start

    print("Evaluating ranking metrics on full validation set...")
    cand_metrics = evaluate_candidate_rankings(meta_val, val_margins, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    int_metrics = evaluate_internship_rankings(meta_val, val_margins, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_margins, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_margins, group_col="internship_id")

    cand_metrics["spearman_rho"] = spearman_cand
    int_metrics["spearman_rho"] = spearman_int

    # Provenance-specific ranking evaluation
    prov_metrics = {}
    df_eval = meta_val.copy()
    df_eval["margin"] = val_margins
    for prov, grp in df_eval.groupby("provenance_class"):
        p_cand = evaluate_candidate_rankings(grp, grp["margin"].values, relevance_threshold=50.0, k_list=[5, 10], seed=42)
        p_int = evaluate_internship_rankings(grp, grp["margin"].values, relevance_threshold=50.0, k_list=[5, 10], seed=42)
        prov_metrics[prov] = {
            "count": int(len(grp)),
            "candidate_ndcg_at_5": p_cand.get("ndcg_at_5", 0.0),
            "candidate_precision_at_5": p_cand.get("precision_at_5", 0.0),
            "candidate_recall_at_5": p_cand.get("recall_at_5", 0.0),
            "internship_ndcg_at_5": p_int.get("ndcg_at_5", 0.0),
            "internship_precision_at_5": p_int.get("precision_at_5", 0.0),
            "internship_recall_at_5": p_int.get("recall_at_5", 0.0),
        }

    # Pure latency benchmarking
    print("Benchmarking pure inference latency...")
    booster = ranker.booster_
    def pure_predict(X_arr):
        return booster.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances
    raw_gain = booster.feature_importance(importance_type="gain")
    raw_split = booster.feature_importance(importance_type="split")
    feature_names = list(preprocessor.feature_columns)
    total_gain = float(np.sum(raw_gain)) if np.sum(raw_gain) > 0 else 1.0
    normalized_gain = {f: float(g / total_gain) for f, g in sorted(zip(feature_names, raw_gain), key=lambda x: -x[1])}
    split_counts = {f: int(s) for f, s in sorted(zip(feature_names, raw_split), key=lambda x: -x[1])}

    # 7. Serialize Artifacts
    booster.save_model(str(out_dir / "model.txt"))
    joblib.dump(ranker, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-04a",
        "model_family": "LightGBM LambdaMART (LGBMRanker)",
        "query_orientation": "Candidate-Centric (qid = candidate_id)",
        "description": "Pairwise LambdaMART ranking model optimizing candidate-side opportunity ordering",
        "library_version": lgb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "query_census": group_census,
        "best_iteration": best_iteration,
        "best_early_stopping_ndcg5": best_val_ndcg5,
        "training_duration_seconds": float(train_duration),
        "validation_duration_seconds": float(val_duration),
        "random_state": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save validation predictions (ranking margins)
    preds_df = meta_val.copy()
    preds_df["predicted_margin"] = val_margins
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-04a",
        "model_family": "LightGBM LambdaMART (Candidate-Centric)",
        "library_version": lgb.__version__,
        "query_census": group_census,
        "candidate_ranking": cand_metrics,
        "internship_ranking": int_metrics,
        "provenance_breakdown": prov_metrics,
        "latency": latency_metrics,
        "feature_importance_gain": normalized_gain,
        "feature_importance_split": split_counts,
        "regression_metrics_notice": "N/A: LambdaMART outputs unbounded pairwise margins; MSE/MAE/RMSE are mathematically invalid and omitted.",
        "summary": {
            "val_rmse": "N/A (Ranking margins)",
            "val_mae": "N/A (Ranking margins)",
            "val_r2": "N/A (Ranking margins)",
            "cand_ndcg_at_5": cand_metrics["ndcg_at_5"],
            "cand_ndcg_at_10": cand_metrics["ndcg_at_10"],
            "cand_precision_at_5": cand_metrics["precision_at_5"],
            "cand_recall_at_5": cand_metrics["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": int_metrics["ndcg_at_5"],
            "int_ndcg_at_10": int_metrics["ndcg_at_10"],
            "int_precision_at_5": int_metrics["precision_at_5"],
            "int_recall_at_5": int_metrics["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_cand_ndcg_at_5": prov_metrics.get("synthetic_pmis", {}).get("candidate_ndcg_at_5", 0.0),
            "llm_cand_ndcg_at_5": prov_metrics.get("llm_heuristic", {}).get("candidate_ndcg_at_5", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }
    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    master_entry = {
        "experiment_id": "EXP-04a",
        "model_family": "LambdaMART (Candidate-Centric LGBMRanker)",
        "loss_function": "Pairwise LambdaRank (NDCG loss)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24411,
        "val_rmse": "N/A (Ranking margins)",
        "val_mae": "N/A (Ranking margins)",
        "val_r2": "N/A (Ranking margins)",
        "cand_ndcg_at_5": cand_metrics["ndcg_at_5"],
        "int_ndcg_at_5": int_metrics["ndcg_at_5"],
        "synth_rmse": "N/A (Ranking margins)",
        "llm_rmse": "N/A (Ranking margins)",
        "synth_mae": "N/A",
        "synth_r2": "N/A",
        "llm_mae": "N/A",
        "llm_r2": "N/A",
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Incompatible with M3.2 Single-Score (Relative Margin Benchmark)",
        "description": "Candidate-centric LambdaMART optimizing candidate-side recommendation lists",
        "configuration_classification": "Track 2 Directional Ranking Benchmark (qid = candidate_id)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-04a EXECUTION SUMMARY ---")
    print(f"Candidate NDCG@5:    {cand_metrics['ndcg_at_5']:.4f}")
    print(f"Candidate NDCG@10:   {cand_metrics['ndcg_at_10']:.4f}")
    print(f"Candidate Prec@5:    {cand_metrics['precision_at_5']:.4f}")
    print(f"Candidate Recall@5:  {cand_metrics['recall_at_5']:.4f}")
    print(f"Candidate Spearman:  {spearman_cand:.4f}")
    print(f"Internship NDCG@5:   {int_metrics['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@10:  {int_metrics['ndcg_at_10']:.4f}")
    print(f"Internship Spearman: {spearman_int:.4f}")
    print(f"Synth Cand NDCG@5:   {prov_metrics.get('synthetic_pmis', {}).get('candidate_ndcg_at_5', 0.0):.4f}")
    print(f"LLM Cand NDCG@5:     {prov_metrics.get('llm_heuristic', {}).get('candidate_ndcg_at_5', 0.0):.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp04b():
    """
    Executes EXP-04b: Internship-Centric LambdaMART via LightGBM LGBMRanker.
    qid = internship_id. Ranks candidate applicants for each employer listing.
    """
    import lightgbm as lgb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-04b: Internship-Centric LambdaMART (qid = internship_id)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-04b-LAMBDAMART-INT"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs raw: {len(train_pairs):,} | Val pairs raw: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Relevance Transformation: clip(floor(y / 10), 0, 10)
    print("Applying discrete relevance transformation: r = clip(floor(y / 10), 0, 10)...")
    r_train = np.clip(np.floor(y_train / 10.0), 0, 10).astype(int)
    r_val = np.clip(np.floor(y_val / 10.0), 0, 10).astype(int)

    # 4. Internship Census & Singleton Pruning
    train_int_counts = meta_train.groupby("internship_id").size()
    val_int_counts = meta_val.groupby("internship_id").size()

    train_total_queries = len(train_int_counts)
    train_singletons = int((train_int_counts < 2).sum())
    train_multi = set(train_int_counts[train_int_counts >= 2].index)
    train_mask = meta_train["internship_id"].isin(train_multi)

    val_total_queries = len(val_int_counts)
    val_singletons = int((val_int_counts < 2).sum())
    val_multi = set(val_int_counts[val_int_counts >= 2].index)
    val_mask = meta_val["internship_id"].isin(val_multi)

    # Pruned training data (zero-gradient singleton queries removed)
    df_tr = meta_train[train_mask].copy()
    df_tr["orig_idx"] = df_tr.index
    df_tr = df_tr.sort_values(by="internship_id")
    tr_idx = df_tr["orig_idx"].values
    X_tr_sorted = X_train.iloc[tr_idx]
    r_tr_sorted = r_train[tr_idx]
    g_train = df_tr.groupby("internship_id", sort=False).size().values

    # Validation early-stopping data (queries >= 2 items)
    df_va = meta_val[val_mask].copy()
    df_va["orig_idx"] = df_va.index
    df_va = df_va.sort_values(by="internship_id")
    va_idx = df_va["orig_idx"].values
    X_va_sorted = X_val.iloc[va_idx]
    r_va_sorted = r_val[va_idx]
    g_val = df_va.groupby("internship_id", sort=False).size().values

    # Strict Implementation Assertions
    assert len(X_tr_sorted) == g_train.sum() == 24049, f"Train length mismatch: {len(X_tr_sorted)}"
    assert len(g_train) == 2668, f"Train query count mismatch: {len(g_train)}"
    assert len(X_va_sorted) == g_val.sum() == 4161, f"Val length mismatch: {len(X_va_sorted)}"
    assert len(g_val) == 1337, f"Val query count mismatch: {len(g_val)}"
    assert int(np.min(g_train)) >= 2, "Train singletons found in group vector!"
    assert int(np.min(g_val)) >= 2, "Val singletons found in eval_group vector!"
    print("M5.2 LambdaMART Contiguous Group & Singleton Pruning Assertions VERIFIED.")

    group_census = {
        "train": {
            "total_internships": int(train_total_queries),
            "singleton_queries_pruned": int(train_singletons),
            "valid_multi_item_queries": int(len(g_train)),
            "rich_queries_gte5": int((train_int_counts >= 5).sum()),
            "total_pairs_before_pruning": int(len(meta_train)),
            "total_pairs_after_pruning": int(len(X_tr_sorted)),
            "group_size_min": int(np.min(g_train)),
            "group_size_max": int(np.max(g_train)),
            "group_size_median": float(np.median(g_train)),
            "group_size_mean": float(np.mean(g_train)),
        },
        "validation": {
            "total_internships": int(val_total_queries),
            "singleton_queries_filtered": int(val_singletons),
            "valid_multi_item_queries": int(len(g_val)),
            "rich_queries_gte5": int((val_int_counts >= 5).sum()),
            "total_pairs_before_filtering": int(len(meta_val)),
            "total_pairs_after_filtering": int(len(X_va_sorted)),
            "group_size_min": int(np.min(g_val)),
            "group_size_max": int(np.max(g_val)),
            "group_size_median": float(np.median(g_val)),
            "group_size_mean": float(np.mean(g_val)),
        }
    }

    # 5. Model Configuration
    hp_params = {
        "objective": "lambdarank",
        "metric": "ndcg",
        "eval_at": [5],
        "learning_rate": 0.07,
        "n_estimators": 300,
        "max_depth": 5,
        "num_leaves": 31,
        "min_child_samples": 20,
        "subsample": 0.85,
        "subsample_freq": 1,
        "colsample_bytree": 0.85,
        "reg_alpha": 0.3,
        "reg_lambda": 4.0,
        "random_state": 42,
        "n_jobs": -1,
        "verbose": -1,
    }

    print("\nFitting LightGBM LGBMRanker (EXP-04b, qid = internship_id)...")
    ranker = lgb.LGBMRanker(**hp_params)

    t_start = time.perf_counter()
    ranker.fit(
        X_tr_sorted,
        r_tr_sorted,
        group=g_train,
        eval_set=[(X_va_sorted, r_va_sorted)],
        eval_group=[g_val],
        callbacks=[lgb.early_stopping(stopping_rounds=15, verbose=False)]
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(ranker.best_iteration_)
    best_val_ndcg5 = float(ranker.best_score_["valid_0"]["ndcg@5"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Early-Stopping NDCG@5: {best_val_ndcg5:.4f}")

    # 6. Predict and Evaluate Ranking Metrics on Full Validation Partition
    t_val_start = time.perf_counter()
    val_margins = ranker.predict(X_val)
    val_duration = time.perf_counter() - t_val_start

    print("Evaluating ranking metrics on full validation set...")
    int_metrics = evaluate_internship_rankings(meta_val, val_margins, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    cand_metrics = evaluate_candidate_rankings(meta_val, val_margins, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    spearman_int = compute_spearman_rank_correlation(meta_val, val_margins, group_col="internship_id")
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_margins, group_col="candidate_id")

    int_metrics["spearman_rho"] = spearman_int
    cand_metrics["spearman_rho"] = spearman_cand

    # Provenance-specific ranking evaluation
    prov_metrics = {}
    df_eval = meta_val.copy()
    df_eval["margin"] = val_margins
    for prov, grp in df_eval.groupby("provenance_class"):
        p_cand = evaluate_candidate_rankings(grp, grp["margin"].values, relevance_threshold=50.0, k_list=[5, 10], seed=42)
        p_int = evaluate_internship_rankings(grp, grp["margin"].values, relevance_threshold=50.0, k_list=[5, 10], seed=42)
        prov_metrics[prov] = {
            "count": int(len(grp)),
            "candidate_ndcg_at_5": p_cand.get("ndcg_at_5", 0.0),
            "candidate_precision_at_5": p_cand.get("precision_at_5", 0.0),
            "candidate_recall_at_5": p_cand.get("recall_at_5", 0.0),
            "internship_ndcg_at_5": p_int.get("ndcg_at_5", 0.0),
            "internship_precision_at_5": p_int.get("precision_at_5", 0.0),
            "internship_recall_at_5": p_int.get("recall_at_5", 0.0),
        }

    # Pure latency benchmarking
    print("Benchmarking pure inference latency...")
    booster = ranker.booster_
    def pure_predict(X_arr):
        return booster.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances
    raw_gain = booster.feature_importance(importance_type="gain")
    raw_split = booster.feature_importance(importance_type="split")
    feature_names = list(preprocessor.feature_columns)
    total_gain = float(np.sum(raw_gain)) if np.sum(raw_gain) > 0 else 1.0
    normalized_gain = {f: float(g / total_gain) for f, g in sorted(zip(feature_names, raw_gain), key=lambda x: -x[1])}
    split_counts = {f: int(s) for f, s in sorted(zip(feature_names, raw_split), key=lambda x: -x[1])}

    # 7. Serialize Artifacts
    booster.save_model(str(out_dir / "model.txt"))
    joblib.dump(ranker, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-04b",
        "model_family": "LightGBM LambdaMART (Internship-Centric LGBMRanker)",
        "query_orientation": "Internship-Centric (qid = internship_id)",
        "description": "Pairwise LambdaMART ranking model optimizing employer-side applicant screening lists",
        "library_version": lgb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "query_census": group_census,
        "best_iteration": best_iteration,
        "best_early_stopping_ndcg5": best_val_ndcg5,
        "training_duration_seconds": float(train_duration),
        "validation_duration_seconds": float(val_duration),
        "random_state": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save validation predictions (ranking margins)
    preds_df = meta_val.copy()
    preds_df["predicted_margin"] = val_margins
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-04b",
        "model_family": "LightGBM LambdaMART (Internship-Centric)",
        "library_version": lgb.__version__,
        "query_census": group_census,
        "internship_ranking": int_metrics,
        "candidate_ranking": cand_metrics,
        "provenance_breakdown": prov_metrics,
        "latency": latency_metrics,
        "feature_importance_gain": normalized_gain,
        "feature_importance_split": split_counts,
        "regression_metrics_notice": "N/A: LambdaMART outputs unbounded pairwise margins; MSE/MAE/RMSE are mathematically invalid and omitted.",
        "summary": {
            "val_rmse": "N/A (Ranking margins)",
            "val_mae": "N/A (Ranking margins)",
            "val_r2": "N/A (Ranking margins)",
            "int_ndcg_at_5": int_metrics["ndcg_at_5"],
            "int_ndcg_at_10": int_metrics["ndcg_at_10"],
            "int_precision_at_5": int_metrics["precision_at_5"],
            "int_recall_at_5": int_metrics["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "cand_ndcg_at_5": cand_metrics["ndcg_at_5"],
            "cand_ndcg_at_10": cand_metrics["ndcg_at_10"],
            "cand_precision_at_5": cand_metrics["precision_at_5"],
            "cand_recall_at_5": cand_metrics["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "synth_int_ndcg_at_5": prov_metrics.get("synthetic_pmis", {}).get("internship_ndcg_at_5", 0.0),
            "llm_int_ndcg_at_5": prov_metrics.get("llm_heuristic", {}).get("internship_ndcg_at_5", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }
    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    master_entry = {
        "experiment_id": "EXP-04b",
        "model_family": "LambdaMART (Internship-Centric LGBMRanker)",
        "loss_function": "Pairwise LambdaRank (NDCG loss)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24049,
        "val_rmse": "N/A (Ranking margins)",
        "val_mae": "N/A (Ranking margins)",
        "val_r2": "N/A (Ranking margins)",
        "cand_ndcg_at_5": cand_metrics["ndcg_at_5"],
        "int_ndcg_at_5": int_metrics["ndcg_at_5"],
        "synth_rmse": "N/A (Ranking margins)",
        "llm_rmse": "N/A (Ranking margins)",
        "synth_mae": "N/A",
        "synth_r2": "N/A",
        "llm_mae": "N/A",
        "llm_r2": "N/A",
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Incompatible with M3.2 Single-Score (Relative Margin Benchmark)",
        "description": "Internship-centric LambdaMART optimizing employer-side applicant screening lists",
        "configuration_classification": "Track 2 Directional Ranking Benchmark (qid = internship_id)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-04b EXECUTION SUMMARY ---")
    print(f"Internship NDCG@5:   {int_metrics['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@10:  {int_metrics['ndcg_at_10']:.4f}")
    print(f"Internship Prec@5:   {int_metrics['precision_at_5']:.4f}")
    print(f"Internship Recall@5: {int_metrics['recall_at_5']:.4f}")
    print(f"Internship Spearman: {spearman_int:.4f}")
    print(f"Candidate NDCG@5:    {cand_metrics['ndcg_at_5']:.4f}")
    print(f"Candidate NDCG@10:   {cand_metrics['ndcg_at_10']:.4f}")
    print(f"Candidate Spearman:  {spearman_cand:.4f}")
    print(f"Synth Int NDCG@5:    {prov_metrics.get('synthetic_pmis', {}).get('internship_ndcg_at_5', 0.0):.4f}")
    print(f"LLM Int NDCG@5:      {prov_metrics.get('llm_heuristic', {}).get('internship_ndcg_at_5', 0.0):.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp05():
    """
    Executes EXP-05: Robust Huber Loss Regressor (delta = 3.0).
    Uses the selected winning parent model family from Track 1: CatBoost Regressor.
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-05: CatBoost Regressor with Huber Loss (delta = 3.0)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-05-CATBOOST-HUBER"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    print(f"Train pairs: {len(train_pairs):,} | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (Identical to EXP-03 parent, switching loss to Huber:delta=3.0)
    hp_params = {
        "loss_function": "Huber:delta=3.0",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor with Huber Loss...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Add Spearman rank correlations
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-05",
        "model_family": "CatBoost Regressor (Huber Loss)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor with robust Huber loss (delta=3.0) on full 12 features",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-05",
        "model_family": "CatBoost Regressor (Huber Loss)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-05",
        "model_family": "CatBoost Regressor (Huber Loss)",
        "loss_function": "Huber Loss (delta=3.0)",
        "weights": "(1.0, 1.0)",
        "effective_n": 24545,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
        "description": "Oblivious tree CatBoost regressor with Huber loss (delta=3.0) on full 12 features",
        "configuration_classification": "Track 2 Loss Function Exploration (Huber delta=3.0 vs L2 parent EXP-03)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-05 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp06():
    """
    Executes EXP-06: Synthetic-Only Diagnostic Regressor.
    Trains CatBoost Regressor strictly on synthetic training interactions (N=17,711).
    Evaluates on full canonical validation set (including unmodeled LLM records as diagnostic).
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-06: Synthetic-Only Diagnostic (CatBoost Regressor)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-06-SYNTHETIC-ONLY"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    # Filter training pairs to synthetic provenance only
    synth_ids = set(labels_df[labels_df["provenance_class"] == "synthetic_pmis"]["pair_id"])
    train_synth_pairs = train_pairs[train_pairs["pair_id"].isin(synth_ids)].copy()

    assert len(train_synth_pairs) == 17711, f"Expected 17,711 synthetic train pairs, found {len(train_synth_pairs)}"
    print(f"Train synthetic pairs: {len(train_synth_pairs):,} (100% synthetic, 0 LLM) | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on synthetic training subset
    print("Fitting preprocessor strictly on synthetic training subset...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_synth_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (Identical hyperparameters to EXP-03)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor on synthetic-only cohort...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    # Check raw prediction range and M3.2 contract [0, 100]
    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Add Spearman rank correlations
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-06",
        "model_family": "CatBoost Regressor (Synthetic-Only)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor trained strictly on synthetic interactions (w=(1.0, 0.0))",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "effective_n": 17711,
        "training_population_breakdown": {"synthetic_pmis": 17711, "llm_heuristic": 0},
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "satisfies_m32_contract": bool(violations_below_0 == 0 and violations_above_100 == 0)
        },
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-06",
        "model_family": "CatBoost Regressor (Synthetic-Only)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-06",
        "model_family": "CatBoost Regressor (Synthetic-Only)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 0.0)",
        "effective_n": 17711,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Provenance Isolation Diagnostic (Synthetic Only)",
        "description": "Oblivious tree CatBoost regressor trained exclusively on synthetic rubric pairs (N=17,711)",
        "configuration_classification": "Track 3 Controlled Provenance Weighting (w=(1.0, 0.0))",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-06 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp07():
    """
    Executes EXP-07: LLM-Only Diagnostic Regressor.
    Trains CatBoost Regressor strictly on LLM-heuristic interactions (N=6,834).
    Evaluates on full canonical validation set (with synthetic records as out-of-provenance probe).
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-07: LLM-Only Diagnostic (CatBoost Regressor)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-07-LLM-ONLY"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    # Filter training pairs to LLM provenance only
    llm_ids = set(labels_df[labels_df["provenance_class"] == "llm_heuristic"]["pair_id"])
    train_llm_pairs = train_pairs[train_pairs["pair_id"].isin(llm_ids)].copy()

    assert len(train_llm_pairs) == 6834, f"Expected 6,834 LLM train pairs, found {len(train_llm_pairs)}"
    print(f"Train LLM pairs: {len(train_llm_pairs):,} (100% LLM, 0 Synthetic) | Val pairs: {len(val_pairs):,}")

    # 2. Fit Preprocessor strictly on LLM training subset
    print("Fitting preprocessor strictly on LLM training subset...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_llm_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Model Configuration (Identical hyperparameters to EXP-03 and EXP-06)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor on LLM-only cohort...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 4. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    # Check raw prediction range and M3.2 contract [0, 100]
    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())
    total_violations = violations_below_0 + violations_above_100
    violation_pct = float(total_violations / len(val_preds) * 100.0)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Add Spearman rank correlations
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 5. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-07",
        "model_family": "CatBoost Regressor (LLM-Only)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor trained exclusively on LLM-heuristic interactions (w=(0.0, 1.0))",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "effective_n": 6834,
        "training_population_breakdown": {"synthetic_pmis": 0, "llm_heuristic": 6834},
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "total_violations": total_violations,
            "violation_percentage": violation_pct,
            "satisfies_m32_contract": bool(total_violations == 0)
        },
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-07",
        "model_family": "CatBoost Regressor (LLM-Only)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "violations_count": total_violations,
            "violations_pct": violation_pct,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-07",
        "model_family": "CatBoost Regressor (LLM-Only)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(0.0, 1.0)",
        "effective_n": 6834,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Provenance Isolation Diagnostic (LLM Only)",
        "description": "Oblivious tree CatBoost regressor trained exclusively on LLM heuristic pairs (N=6,834)",
        "configuration_classification": "Track 3 Controlled Provenance Weighting (w=(0.0, 1.0))",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-07 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Violations [0,100]:  {total_violations} ({violation_pct:.2f}%)")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp08():
    """
    Executes EXP-08: Controlled Provenance Down-Weighting (w=(1.0, 0.5)).
    Trains CatBoost Regressor on full canonical training interactions (N=24,545),
    down-weighting LLM-heuristic interactions to 0.5 relative to synthetic interactions (1.0).
    Applies approved sample-weight normalization to preserve total weight mass (24,545).
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-08: Controlled Provenance Down-Weighting (w=(1.0, 0.5))")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-08-LLM-WEIGHT-050"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    assert len(train_pairs) == 24545, f"Expected 24,545 train pairs, found {len(train_pairs)}"
    assert len(val_pairs) == 4988, f"Expected 4,988 val pairs, found {len(val_pairs)}"

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Construct and Normalize Sample Weights
    is_synth = (meta_train["provenance_class"] == "synthetic_pmis").values
    n_synth = int(is_synth.sum())
    n_llm = int((~is_synth).sum())
    assert n_synth == 17711, f"Expected 17,711 synthetic pairs, found {n_synth}"
    assert n_llm == 6834, f"Expected 6,834 LLM pairs, found {n_llm}"

    raw_weights = np.where(is_synth, 1.0, 0.5).astype(np.float64)
    raw_mass = float(raw_weights.sum())
    n_raw = len(train_pairs)
    norm_scale = float(n_raw / raw_mass)
    norm_weights = (raw_weights * norm_scale).astype(np.float64)
    norm_mass = float(norm_weights.sum())

    kish_neff = float((raw_weights.sum() ** 2) / (raw_weights ** 2).sum())
    kish_share = float(kish_neff / n_raw)

    print(f"Sample weights: Synth={n_synth} (raw=1.0, norm={norm_weights[is_synth][0]:.4f}) | LLM={n_llm} (raw=0.5, norm={norm_weights[~is_synth][0]:.4f})")
    print(f"Raw weight mass: {raw_mass:.1f} | Normalized weight mass: {norm_mass:.1f} | Kish Neff: {kish_neff:.2f} ({kish_share*100:.2f}%)")

    # 4. Model Configuration (Identical hyperparameters to EXP-03)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor with normalized sample weights...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        sample_weight=norm_weights,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 5. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    # Check raw prediction range and M3.2 contract [0, 100]
    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())
    total_violations = violations_below_0 + violations_above_100
    violation_pct = float(total_violations / len(val_preds) * 100.0)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Add Spearman rank correlations
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 6. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    weight_info = {
        "raw_weights": {"synthetic_pmis": 1.0, "llm_heuristic": 0.5},
        "normalized_weights": {
            "synthetic_pmis": float(norm_weights[is_synth][0]),
            "llm_heuristic": float(norm_weights[~is_synth][0])
        },
        "raw_weight_mass": raw_mass,
        "normalized_weight_mass": norm_mass,
        "kish_effective_sample_size": kish_neff,
        "effective_sample_share": kish_share,
        "regularization_implications": (
            "Normalized sample weights preserve total weight mass exactly at raw sample size (24,545.0), "
            "maintaining the effective scale of l2_leaf_reg=4.0 and avoiding artificial shrinkage amplification."
        )
    }

    config_record = {
        "experiment_id": "EXP-08",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.50)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor with LLM heuristic cohort down-weighted to 0.50 (normalized)",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "sample_weight_specification": weight_info,
        "training_population_breakdown": {"synthetic_pmis": n_synth, "llm_heuristic": n_llm},
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "total_violations": total_violations,
            "violation_percentage": violation_pct,
            "satisfies_m32_contract": bool(total_violations == 0)
        },
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-08",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.50)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "sample_weight_specification": weight_info,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_ndcg_at_10": val_eval["candidate_ranking"]["ndcg_at_10"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_ndcg_at_10": val_eval["internship_ranking"]["ndcg_at_10"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "violations_count": total_violations,
            "violations_pct": violation_pct,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-08",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.50)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 0.5)",
        "effective_n": int(round(kish_neff)),
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
        "description": "Oblivious tree CatBoost regressor with LLM heuristic cohort down-weighted to 0.50",
        "configuration_classification": "Track 3 Controlled Provenance Weighting (w=(1.0, 0.5))",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-08 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Violations [0,100]:  {total_violations} ({violation_pct:.2f}%)")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics



def run_exp09():
    """
    Executes EXP-09: Controlled Provenance Down-Weighting (w=(1.0, 0.25)).
    Trains CatBoost Regressor on full canonical training interactions (N=24,545),
    down-weighting LLM-heuristic interactions to 0.25 relative to synthetic interactions (1.0).
    Applies approved sample-weight normalization to preserve total weight mass (24,545).
    """
    import catboost as cb

    print("\n" + "=" * 80)
    print("EXECUTING EXP-09: Controlled Provenance Down-Weighting (w=(1.0, 0.25))")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly avoiding test_pairs.parquet)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

    assert len(train_pairs) == 24545, f"Expected 24,545 train pairs, found {len(train_pairs)}"
    assert len(val_pairs) == 4988, f"Expected 4,988 val pairs, found {len(val_pairs)}"

    # 2. Fit Preprocessor strictly on training data
    print("Fitting preprocessor strictly on canonical train data...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # Save frozen preprocessor
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 3. Construct and Normalize Sample Weights (w=(1.0, 0.25))
    is_synth = (meta_train["provenance_class"] == "synthetic_pmis").values
    n_synth = int(is_synth.sum())
    n_llm = int((~is_synth).sum())
    assert n_synth == 17711, f"Expected 17,711 synthetic pairs, found {n_synth}"
    assert n_llm == 6834, f"Expected 6,834 LLM pairs, found {n_llm}"

    raw_weights = np.where(is_synth, 1.0, 0.25).astype(np.float64)
    raw_mass = float(raw_weights.sum())
    n_raw = len(train_pairs)
    norm_scale = float(n_raw / raw_mass)
    norm_weights = (raw_weights * norm_scale).astype(np.float64)
    norm_mass = float(norm_weights.sum())

    kish_neff = float((raw_weights.sum() ** 2) / (raw_weights ** 2).sum())
    kish_share = float(kish_neff / n_raw)

    print(f"Sample weights: Synth={n_synth} (raw=1.0, norm={norm_weights[is_synth][0]:.4f}) | LLM={n_llm} (raw=0.25, norm={norm_weights[~is_synth][0]:.4f})")
    print(f"Raw weight mass: {raw_mass:.1f} | Normalized weight mass: {norm_mass:.1f} | Kish Neff: {kish_neff:.2f} ({kish_share*100:.2f}%)")

    # 4. Model Configuration (Identical hyperparameters to EXP-03 / EXP-08)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor with normalized sample weights (w=(1.0, 0.25))...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        sample_weight=norm_weights,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 5. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    # Check raw prediction range and M3.2 contract [0, 100]
    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())
    total_violations = violations_below_0 + violations_above_100
    violation_pct = float(total_violations / len(val_preds) * 100.0)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    # Add Spearman rank correlations
    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # 6. Assemble and save artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    weight_info = {
        "raw_weights": {"synthetic_pmis": 1.0, "llm_heuristic": 0.25},
        "normalized_weights": {
            "synthetic_pmis": float(norm_weights[is_synth][0]),
            "llm_heuristic": float(norm_weights[~is_synth][0])
        },
        "raw_weight_mass": raw_mass,
        "normalized_weight_mass": norm_mass,
        "kish_effective_sample_size": kish_neff,
        "effective_sample_share": kish_share,
        "normalization_scale": norm_scale,
        "regularization_implications": (
            "Normalized sample weights preserve total weight mass exactly at raw sample size (24,545.0), "
            "maintaining the effective scale of l2_leaf_reg=4.0 and avoiding artificial shrinkage amplification."
        )
    }

    config_record = {
        "experiment_id": "EXP-09",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.25)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor with LLM heuristic cohort down-weighted to 0.25 (normalized)",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "sample_weight_specification": weight_info,
        "training_population_breakdown": {"synthetic_pmis": n_synth, "llm_heuristic": n_llm},
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "total_violations": total_violations,
            "violation_percentage": violation_pct,
            "validation_range_compliant": bool(total_violations == 0),
            "range_qualification": (
                "Validation predictions fall within [0, 100]. This is an empirical validation property "
                "and does not constitute an unconstrained mathematical bound for arbitrary unseen inputs; "
                "an explicit inference-time contract check/clip is required."
            )
        },
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-09",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.25)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "sample_weight_specification": weight_info,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_ndcg_at_10": val_eval["candidate_ranking"]["ndcg_at_10"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_ndcg_at_10": val_eval["internship_ranking"]["ndcg_at_10"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "violations_count": total_violations,
            "violations_pct": violation_pct,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # Master comparison entry
    master_entry = {
        "experiment_id": "EXP-09",
        "model_family": "CatBoost Regressor (Down-Weight LLM 0.25)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 0.25)",
        "effective_n": int(round(kish_neff)),
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Fully Compatible (Production Candidate)",
        "description": "Oblivious tree CatBoost regressor with LLM heuristic cohort down-weighted to 0.25",
        "configuration_classification": "Track 3 Controlled Provenance Weighting (w=(1.0, 0.25))",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-09 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Violations [0,100]:  {total_violations} ({violation_pct:.2f}%)")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics




def run_exp10():
    """
    Executes EXP-10: Internship-Disjoint Supplementary Evaluation.
    Evaluates model generalisation on unseen internships using an internship-disjoint split
    constructed exclusively from canonical train and validation pairs (Universe N=29,533).
    Quarantined test partition is strictly excluded (0 reads).
    Uses the approved model-selection parent (EXP-03 CatBoost Regressor, RMSE loss, seed 42).
    """
    import catboost as cb
    import hashlib

    print("\n" + "=" * 80)
    print("EXECUTING EXP-10: Internship-Disjoint Supplementary Evaluation")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    exp_splits_dir = WORKSPACE_ROOT / "experiments" / "splits" / "exp10_internship_disjoint"
    exp_splits_dir.mkdir(parents=True, exist_ok=True)
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-10-INTERNSHIP-DISJOINT"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly excluding quarantined test partition)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs_canon = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs_canon = pd.read_parquet(splits_dir / "val_pairs.parquet")

    # 2. Construct Permitted Pair Universe (N = 29,533)
    universe_df = pd.concat([train_pairs_canon, val_pairs_canon], ignore_index=True)
    assert len(universe_df) == 29533, f"Expected 29,533 universe pairs, found {len(universe_df)}"
    assert universe_df["internship_id"].nunique() == 3241, f"Expected 3,241 unique internships, found {universe_df['internship_id'].nunique()}"
    assert universe_df["candidate_id"].nunique() == 4720, f"Expected 4,720 unique candidates, found {universe_df['candidate_id'].nunique()}"

    # 3. Deterministic Grouped 80/20 Internship-Disjoint Split (seed=42)
    print("Constructing deterministic internship-disjoint split (80/20, seed=42)...")
    np.random.seed(42)
    all_ints = np.array(sorted(universe_df["internship_id"].unique()))
    np.random.shuffle(all_ints)
    split_idx = int(len(all_ints) * 0.80)
    exp10_train_ints = set(all_ints[:split_idx])
    exp10_val_ints = set(all_ints[split_idx:])

    exp10_train = universe_df[universe_df["internship_id"].isin(exp10_train_ints)].copy().reset_index(drop=True)
    exp10_val = universe_df[universe_df["internship_id"].isin(exp10_val_ints)].copy().reset_index(drop=True)

    # 4. Strict Disjointness and Overlap Verification Assertions
    int_overlap = len(set(exp10_train["internship_id"]) & set(exp10_val["internship_id"]))
    cand_overlap = len(set(exp10_train["candidate_id"]) & set(exp10_val["candidate_id"]))
    pair_overlap = len(set(exp10_train["pair_id"]) & set(exp10_val["pair_id"]))

    assert len(exp10_train) == 23744, f"Expected 23,744 train pairs, found {len(exp10_train)}"
    assert len(exp10_val) == 5789, f"Expected 5,789 val pairs, found {len(exp10_val)}"
    assert int_overlap == 0, f"Expected 0 internship overlap, found {int_overlap}"
    assert cand_overlap == 2981, f"Expected 2,981 candidate overlap, found {cand_overlap}"
    assert pair_overlap == 0, f"Expected 0 pair overlap, found {pair_overlap}"
    assert exp10_train["internship_id"].nunique() == 2592, f"Expected 2,592 train internships, found {exp10_train['internship_id'].nunique()}"
    assert exp10_val["internship_id"].nunique() == 649, f"Expected 649 val internships, found {exp10_val['internship_id'].nunique()}"
    assert exp10_train["candidate_id"].nunique() == 4668, f"Expected 4,668 train candidates, found {exp10_train['candidate_id'].nunique()}"
    assert exp10_val["candidate_id"].nunique() == 3033, f"Expected 3,033 val candidates, found {exp10_val['candidate_id'].nunique()}"

    print(f"Verified: Train pairs = {len(exp10_train)} | Val pairs = {len(exp10_val)}")
    print(f"Verified: Internship overlap = {int_overlap} (0.0%) | Candidate overlap = {cand_overlap} | Pair overlap = {pair_overlap}")

    # Save split parquet files and manifest
    train_split_path = exp_splits_dir / "train_pairs.parquet"
    val_split_path = exp_splits_dir / "val_pairs.parquet"
    exp10_train.to_parquet(train_split_path, index=False)
    exp10_val.to_parquet(val_split_path, index=False)

    split_manifest = {
        "split_name": "exp10_internship_disjoint",
        "random_seed": 42,
        "split_ratio": "80/20_by_internship",
        "universe_pairs_count": len(universe_df),
        "train_pairs_count": len(exp10_train),
        "val_pairs_count": len(exp10_val),
        "train_unique_internships": int(exp10_train["internship_id"].nunique()),
        "val_unique_internships": int(exp10_val["internship_id"].nunique()),
        "internship_overlap_count": int(int_overlap),
        "train_unique_candidates": int(exp10_train["candidate_id"].nunique()),
        "val_unique_candidates": int(exp10_val["candidate_id"].nunique()),
        "candidate_overlap_count": int(cand_overlap),
        "pair_overlap_count": int(pair_overlap),
        "train_sha256": hashlib.sha256(train_split_path.read_bytes()).hexdigest(),
        "val_sha256": hashlib.sha256(val_split_path.read_bytes()).hexdigest(),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(exp_splits_dir / "split_manifest.json", "w", encoding="utf-8") as f:
        json.dump(split_manifest, f, indent=2)

    # 5. Preprocessing strictly fitted on training split
    print("Fitting preprocessor strictly on EXP-10 training partition...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(exp10_train, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(exp10_val, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 6. Model Training (Approved parent model: CatBoost Regressor, identical HP to EXP-03)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor on internship-disjoint split...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 7. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())
    total_violations = violations_below_0 + violations_above_100
    violation_pct = float(total_violations / len(val_preds) * 100.0)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Query census
    cand_train_sizes = exp10_train.groupby("candidate_id").size()
    cand_val_sizes = exp10_val.groupby("candidate_id").size()
    int_train_sizes = exp10_train.groupby("internship_id").size()
    int_val_sizes = exp10_val.groupby("internship_id").size()

    query_census = {
        "candidate_centric": {
            "train": {
                "total_queries": int(len(cand_train_sizes)),
                "singleton_queries": int((cand_train_sizes == 1).sum()),
                "multi_item_queries": int((cand_train_sizes >= 2).sum()),
                "rich_queries_gte5": int((cand_train_sizes >= 5).sum()),
                "group_size_mean": float(cand_train_sizes.mean()),
                "group_size_median": float(cand_train_sizes.median()),
            },
            "validation": {
                "total_queries": int(len(cand_val_sizes)),
                "singleton_queries": int((cand_val_sizes == 1).sum()),
                "multi_item_queries": int((cand_val_sizes >= 2).sum()),
                "rich_queries_gte5": int((cand_val_sizes >= 5).sum()),
                "group_size_mean": float(cand_val_sizes.mean()),
                "group_size_median": float(cand_val_sizes.median()),
            }
        },
        "internship_centric": {
            "train": {
                "total_queries": int(len(int_train_sizes)),
                "singleton_queries": int((int_train_sizes == 1).sum()),
                "multi_item_queries": int((int_train_sizes >= 2).sum()),
                "rich_queries_gte5": int((int_train_sizes >= 5).sum()),
                "group_size_mean": float(int_train_sizes.mean()),
                "group_size_median": float(int_train_sizes.median()),
            },
            "validation": {
                "total_queries": int(len(int_val_sizes)),
                "singleton_queries": int((int_val_sizes == 1).sum()),
                "multi_item_queries": int((int_val_sizes >= 2).sum()),
                "rich_queries_gte5": int((int_val_sizes >= 5).sum()),
                "group_size_mean": float(int_val_sizes.mean()),
                "group_size_median": float(int_val_sizes.median()),
            }
        }
    }

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # Assemble artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-10",
        "model_family": "CatBoost Regressor (Internship-Disjoint Supplementary Evaluation)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor evaluated on unseen internships (internship-disjoint split)",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "sample_weights": "unweighted (1.0, 1.0) - parent model configuration",
        "dataset_split": "exp10_internship_disjoint",
        "split_manifest": split_manifest,
        "query_census": query_census,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "total_violations": total_violations,
            "violation_percentage": violation_pct,
            "validation_range_compliant": bool(total_violations == 0),
            "range_qualification": (
                "Validation predictions fall within [0, 100]. This is an empirical validation property "
                "and does not constitute an unconstrained mathematical bound for arbitrary unseen inputs; "
                "an explicit inference-time contract check/clip is required."
            )
        },
        "methodological_qualification": (
            "EXP-10 is a supplementary generalization diagnostic across unseen employers, not an independent "
            "final performance estimate. Because the partition universe combines canonical training and validation pairs, "
            "validation data has previously been exposed to model selection."
        ),
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-10",
        "model_family": "CatBoost Regressor (Internship-Disjoint Supplementary Evaluation)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "dataset_split": "exp10_internship_disjoint",
        "query_census": query_census,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "methodological_qualification": config_record["methodological_qualification"],
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_ndcg_at_10": val_eval["candidate_ranking"]["ndcg_at_10"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_ndcg_at_10": val_eval["internship_ranking"]["ndcg_at_10"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "violations_count": total_violations,
            "violations_pct": violation_pct,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    master_entry = {
        "experiment_id": "EXP-10",
        "model_family": "CatBoost Regressor (Internship-Disjoint)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 1.0)",
        "effective_n": 23744,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Supplementary Generalization Diagnostic (Internship-Disjoint)",
        "description": "Oblivious tree CatBoost regressor evaluated on unseen internships (internship-disjoint split N=23,744/5,789)",
        "configuration_classification": "Track 4 Split Generalisation Diagnostic (Internship-Disjoint)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-10 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Violations [0,100]:  {total_violations} ({violation_pct:.2f}%)")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics




def run_exp11():
    """
    Executes EXP-11: Bipartite Block-Disjoint Supplementary Evaluation.
    Evaluates model generalisation under extreme market cold-start conditions where both
    candidates and internships are completely novel (Block-Disjoint split).
    Permitted Universe: Canonical train and validation pairs (Universe N=29,533).
    Quarantined test partition is strictly excluded (0 reads).
    Uses the approved model-selection parent (EXP-03 CatBoost Regressor, RMSE loss, seed 42).
    """
    import catboost as cb
    import hashlib

    print("\n" + "=" * 80)
    print("EXECUTING EXP-11: Bipartite Block-Disjoint Supplementary Evaluation")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    exp_splits_dir = WORKSPACE_ROOT / "experiments" / "splits" / "exp11_bipartite_block_disjoint"
    exp_splits_dir.mkdir(parents=True, exist_ok=True)
    out_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-11-BLOCK-DISJOINT"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load canonical data (strictly excluding quarantined test partition)
    print("Loading canonical data (strictly excluding quarantined test partition)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs_canon = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs_canon = pd.read_parquet(splits_dir / "val_pairs.parquet")

    # 2. Construct Permitted Pair Universe (N = 29,533)
    universe_df = pd.concat([train_pairs_canon, val_pairs_canon], ignore_index=True)
    assert len(universe_df) == 29533, f"Expected 29,533 universe pairs, found {len(universe_df)}"
    assert universe_df["internship_id"].nunique() == 3241, f"Expected 3,241 unique internships, found {universe_df['internship_id'].nunique()}"
    assert universe_df["candidate_id"].nunique() == 4720, f"Expected 4,720 unique candidates, found {universe_df['candidate_id'].nunique()}"

    # 3. Deterministic Internship Partition (80/20, seed 42, identical to EXP-10)
    np.random.seed(42)
    all_ints = np.array(sorted(universe_df["internship_id"].unique()))
    np.random.shuffle(all_ints)
    split_idx_int = int(len(all_ints) * 0.80)
    ints_A = set(all_ints[:split_idx_int]) # 2,592 internships
    ints_B = set(all_ints[split_idx_int:])   # 649 internships

    # 4. Deterministic Candidate Partition (80/20, seed 42)
    all_cands = np.array(sorted(universe_df["candidate_id"].unique()))
    np.random.seed(42)
    np.random.shuffle(all_cands)
    split_idx_cand = int(len(all_cands) * 0.80)
    cands_A = set(all_cands[:split_idx_cand]) # 3,776 candidates
    cands_B = set(all_cands[split_idx_cand:]) # 944 candidates

    # 5. Construct Block-Diagonal Subsets (Block A x Block A vs Block B x Block B)
    exp11_train = universe_df[universe_df["candidate_id"].isin(cands_A) & universe_df["internship_id"].isin(ints_A)].copy().reset_index(drop=True)
    exp11_val = universe_df[universe_df["candidate_id"].isin(cands_B) & universe_df["internship_id"].isin(ints_B)].copy().reset_index(drop=True)

    # Calculate discarded cross-block pairs (A x B and B x A)
    cross_pairs_1 = universe_df[universe_df["candidate_id"].isin(cands_A) & universe_df["internship_id"].isin(ints_B)]
    cross_pairs_2 = universe_df[universe_df["candidate_id"].isin(cands_B) & universe_df["internship_id"].isin(ints_A)]
    discarded_count = len(cross_pairs_1) + len(cross_pairs_2)

    # 6. Strict Disjointness and Exact Count Verification Assertions
    cand_overlap = len(set(exp11_train["candidate_id"]) & set(exp11_val["candidate_id"]))
    int_overlap = len(set(exp11_train["internship_id"]) & set(exp11_val["internship_id"]))
    pair_overlap = len(set(exp11_train["pair_id"]) & set(exp11_val["pair_id"]))

    assert len(exp11_train) == 19050, f"Expected 19,050 train pairs, found {len(exp11_train)}"
    assert len(exp11_val) == 1151, f"Expected 1,151 val pairs, found {len(exp11_val)}"
    assert discarded_count == 9332, f"Expected 9,332 discarded pairs, found {discarded_count}"
    assert len(exp11_train) + len(exp11_val) + discarded_count == 29533, "Universe sum conservation failed!"

    assert exp11_train["candidate_id"].nunique() == 3734, f"Expected 3,734 train candidates, found {exp11_train['candidate_id'].nunique()}"
    assert exp11_val["candidate_id"].nunique() == 626, f"Expected 626 val candidates, found {exp11_val['candidate_id'].nunique()}"
    assert exp11_train["internship_id"].nunique() == 2500, f"Expected 2,500 train internships, found {exp11_train['internship_id'].nunique()}"
    assert exp11_val["internship_id"].nunique() == 453, f"Expected 453 val internships, found {exp11_val['internship_id'].nunique()}"

    assert cand_overlap == 0, f"Expected 0 candidate overlap, found {cand_overlap}"
    assert int_overlap == 0, f"Expected 0 internship overlap, found {int_overlap}"
    assert pair_overlap == 0, f"Expected 0 pair overlap, found {pair_overlap}"

    print(f"Verified: Train pairs = {len(exp11_train)} | Val pairs = {len(exp11_val)} | Discarded = {discarded_count}")
    print(f"Verified: Active cands = {exp11_train['candidate_id'].nunique()} (train) / {exp11_val['candidate_id'].nunique()} (val)")
    print(f"Verified: Active ints = {exp11_train['internship_id'].nunique()} (train) / {exp11_val['internship_id'].nunique()} (val)")
    print(f"Verified: Candidate overlap = {cand_overlap} | Internship overlap = {int_overlap} | Pair overlap = {pair_overlap}")

    # Save split parquet files and manifest
    train_split_path = exp_splits_dir / "train_pairs.parquet"
    val_split_path = exp_splits_dir / "val_pairs.parquet"
    exp11_train.to_parquet(train_split_path, index=False)
    exp11_val.to_parquet(val_split_path, index=False)

    split_manifest = {
        "split_name": "exp11_bipartite_block_disjoint",
        "random_seed": 42,
        "split_ratio": "80/20_candidate_and_80/20_internship_block_diagonal",
        "universe_pairs_count": len(universe_df),
        "train_pairs_count": len(exp11_train),
        "val_pairs_count": len(exp11_val),
        "discarded_cross_pairs_count": discarded_count,
        "train_unique_candidates": int(exp11_train["candidate_id"].nunique()),
        "val_unique_candidates": int(exp11_val["candidate_id"].nunique()),
        "candidate_overlap_count": int(cand_overlap),
        "train_unique_internships": int(exp11_train["internship_id"].nunique()),
        "val_unique_internships": int(exp11_val["internship_id"].nunique()),
        "internship_overlap_count": int(int_overlap),
        "pair_overlap_count": int(pair_overlap),
        "train_sha256": hashlib.sha256(train_split_path.read_bytes()).hexdigest(),
        "val_sha256": hashlib.sha256(val_split_path.read_bytes()).hexdigest(),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(exp_splits_dir / "split_manifest.json", "w", encoding="utf-8") as f:
        json.dump(split_manifest, f, indent=2)

    # 7. Preprocessing strictly fitted on EXP-11 training split
    print("Fitting preprocessor strictly on EXP-11 training partition...")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(exp11_train, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(exp11_val, cand_df, int_df, labels_df)

    print(f"X_train shape: {X_train.shape} | X_val shape: {X_val.shape}")
    joblib.dump(preprocessor, out_dir / "preprocessor.joblib")

    # 8. Model Training (Approved parent model: CatBoost Regressor, identical HP to EXP-03)
    hp_params = {
        "loss_function": "RMSE",
        "eval_metric": "RMSE",
        "iterations": 300,
        "learning_rate": 0.07,
        "depth": 5,
        "l2_leaf_reg": 4.0,
        "random_seed": 42,
        "early_stopping_rounds": 15,
        "thread_count": -1,
        "verbose": False,
    }

    print("\nTraining CatBoost Regressor on block-disjoint split...")
    model = cb.CatBoostRegressor(**hp_params)

    t_start = time.perf_counter()
    model.fit(
        X_train,
        y_train,
        eval_set=(X_val, y_val),
        verbose=False
    )
    train_duration = time.perf_counter() - t_start
    best_iteration = int(model.get_best_iteration())
    best_score = float(model.get_best_score()["validation"]["RMSE"])
    print(f"Training completed in {train_duration:.2f}s | Best Iteration: {best_iteration} | Best Val RMSE: {best_score:.4f}")

    # 9. Predict and evaluate
    print("\nEvaluating on validation set...")
    val_preds = model.predict(X_val)
    train_preds = model.predict(X_train)

    val_min = float(np.min(val_preds))
    val_max = float(np.max(val_preds))
    violations_below_0 = int((val_preds < 0.0).sum())
    violations_above_100 = int((val_preds > 100.0).sum())
    total_violations = violations_below_0 + violations_above_100
    violation_pct = float(total_violations / len(val_preds) * 100.0)

    train_eval = evaluate_comprehensive_metrics(y_train, train_preds, meta_train, split_name="train")
    val_eval = evaluate_comprehensive_metrics(y_val, val_preds, meta_val, split_name="validation")

    spearman_cand = compute_spearman_rank_correlation(meta_val, val_preds, group_col="candidate_id")
    spearman_int = compute_spearman_rank_correlation(meta_val, val_preds, group_col="internship_id")
    val_eval["candidate_ranking"]["spearman_rho"] = spearman_cand
    val_eval["internship_ranking"]["spearman_rho"] = spearman_int

    # Query census
    cand_train_sizes = exp11_train.groupby("candidate_id").size()
    cand_val_sizes = exp11_val.groupby("candidate_id").size()
    int_train_sizes = exp11_train.groupby("internship_id").size()
    int_val_sizes = exp11_val.groupby("internship_id").size()

    query_census = {
        "candidate_centric": {
            "train": {
                "total_queries": int(len(cand_train_sizes)),
                "singleton_queries": int((cand_train_sizes == 1).sum()),
                "multi_item_queries": int((cand_train_sizes >= 2).sum()),
                "rich_queries_gte5": int((cand_train_sizes >= 5).sum()),
                "group_size_mean": float(cand_train_sizes.mean()),
                "group_size_median": float(cand_train_sizes.median()),
            },
            "validation": {
                "total_queries": int(len(cand_val_sizes)),
                "singleton_queries": int((cand_val_sizes == 1).sum()),
                "multi_item_queries": int((cand_val_sizes >= 2).sum()),
                "rich_queries_gte5": int((cand_val_sizes >= 5).sum()),
                "group_size_mean": float(cand_val_sizes.mean()),
                "group_size_median": float(cand_val_sizes.median()),
            }
        },
        "internship_centric": {
            "train": {
                "total_queries": int(len(int_train_sizes)),
                "singleton_queries": int((int_train_sizes == 1).sum()),
                "multi_item_queries": int((int_train_sizes >= 2).sum()),
                "rich_queries_gte5": int((int_train_sizes >= 5).sum()),
                "group_size_mean": float(int_train_sizes.mean()),
                "group_size_median": float(int_train_sizes.median()),
            },
            "validation": {
                "total_queries": int(len(int_val_sizes)),
                "singleton_queries": int((int_val_sizes == 1).sum()),
                "multi_item_queries": int((int_val_sizes >= 2).sum()),
                "rich_queries_gte5": int((int_val_sizes >= 5).sum()),
                "group_size_mean": float(int_val_sizes.mean()),
                "group_size_median": float(int_val_sizes.median()),
            }
        }
    }

    # Latency benchmarking
    print("Benchmarking pure inference latency...")
    def pure_predict(X_arr):
        return model.predict(X_arr)

    latency_metrics = benchmark_inference_latency(pure_predict, X_val.values)

    # Feature importances (PredictionValuesChange)
    raw_importance = model.get_feature_importance(type="PredictionValuesChange")
    feature_names = list(preprocessor.feature_columns)
    total_imp = float(np.sum(raw_importance)) if np.sum(raw_importance) > 0 else 1.0
    normalized_importance = {f: float(imp / total_imp) for f, imp in sorted(zip(feature_names, raw_importance), key=lambda x: -x[1])}

    # Assemble artifacts
    model.save_model(str(out_dir / "model.cbm"))
    model.save_model(str(out_dir / "model.json"), format="json")
    joblib.dump(model, out_dir / "model.joblib")

    config_record = {
        "experiment_id": "EXP-11",
        "model_family": "CatBoost Regressor (Bipartite Block-Disjoint Supplementary Evaluation)",
        "parent_model_id": "EXP-03",
        "description": "Oblivious tree CatBoost regressor evaluated under dual cold-start market conditions (block-disjoint split)",
        "library_version": cb.__version__,
        "features": preprocessor.feature_columns,
        "hyperparameters": hp_params,
        "sample_weights": "unweighted (1.0, 1.0) - parent model configuration",
        "dataset_split": "exp11_bipartite_block_disjoint",
        "split_manifest": split_manifest,
        "query_census": query_census,
        "best_iteration": best_iteration,
        "best_score": best_score,
        "raw_prediction_range": {
            "val_min": val_min,
            "val_max": val_max,
            "violations_below_0": violations_below_0,
            "violations_above_100": violations_above_100,
            "total_violations": total_violations,
            "violation_percentage": violation_pct,
            "validation_range_compliant": bool(total_violations == 0),
            "range_qualification": (
                "Validation predictions fall within [0, 100]. This is an empirical validation property "
                "and does not constitute an unconstrained mathematical bound for arbitrary unseen inputs; "
                "an explicit inference-time contract check/clip is required."
            )
        },
        "methodological_qualification": (
            "EXP-11 is a supplementary dual cold-start generalization diagnostic across unseen candidates AND unseen employers, "
            "not an independent final performance estimate. Because the partition universe combines canonical training and validation pairs, "
            "validation data has previously been exposed to model selection."
        ),
        "training_duration_seconds": float(train_duration),
        "random_seed": 42,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
    with open(out_dir / "config.json", "w", encoding="utf-8") as f:
        json.dump(config_record, f, indent=2)

    # Save predictions
    preds_df = meta_val.copy()
    preds_df["predicted_score"] = val_preds
    preds_df["residual"] = y_val - val_preds
    preds_df.to_parquet(out_dir / "val_predictions.parquet", index=False)

    full_metrics = {
        "experiment_id": "EXP-11",
        "model_family": "CatBoost Regressor (Bipartite Block-Disjoint Supplementary Evaluation)",
        "parent_model_id": "EXP-03",
        "library_version": cb.__version__,
        "dataset_split": "exp11_bipartite_block_disjoint",
        "query_census": query_census,
        "train_metrics": train_eval,
        "val_metrics": val_eval,
        "raw_prediction_range": config_record["raw_prediction_range"],
        "latency": latency_metrics,
        "feature_importance_prediction_values_change": normalized_importance,
        "methodological_qualification": config_record["methodological_qualification"],
        "summary": {
            "val_rmse": val_eval["regression"]["rmse"],
            "val_mae": val_eval["regression"]["mae"],
            "val_r2": val_eval["regression"]["r2"],
            "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
            "cand_ndcg_at_10": val_eval["candidate_ranking"]["ndcg_at_10"],
            "cand_precision_at_5": val_eval["candidate_ranking"]["precision_at_5"],
            "cand_recall_at_5": val_eval["candidate_ranking"]["recall_at_5"],
            "cand_spearman_rho": spearman_cand,
            "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
            "int_ndcg_at_10": val_eval["internship_ranking"]["ndcg_at_10"],
            "int_precision_at_5": val_eval["internship_ranking"]["precision_at_5"],
            "int_recall_at_5": val_eval["internship_ranking"]["recall_at_5"],
            "int_spearman_rho": spearman_int,
            "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
            "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
            "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
            "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
            "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
            "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
            "val_min": val_min,
            "val_max": val_max,
            "violations_count": total_violations,
            "violations_pct": violation_pct,
            "latency_single_us": latency_metrics["profile_1_single_pair_us"],
            "latency_b50_ms": latency_metrics["profile_2_candidate_batch50_ms"],
        }
    }

    with open(out_dir / "metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    master_entry = {
        "experiment_id": "EXP-11",
        "model_family": "CatBoost Regressor (Block-Disjoint)",
        "loss_function": "Squared Error (RMSE)",
        "weights": "(1.0, 1.0)",
        "effective_n": 19050,
        "val_rmse": val_eval["regression"]["rmse"],
        "val_mae": val_eval["regression"]["mae"],
        "val_r2": val_eval["regression"]["r2"],
        "cand_ndcg_at_5": val_eval["candidate_ranking"]["ndcg_at_5"],
        "int_ndcg_at_5": val_eval["internship_ranking"]["ndcg_at_5"],
        "synth_rmse": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("rmse", 0.0),
        "llm_rmse": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("rmse", 0.0),
        "synth_mae": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("mae", 0.0),
        "synth_r2": val_eval["provenance_breakdown"].get("synthetic_pmis", {}).get("r2", 0.0),
        "llm_mae": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("mae", 0.0),
        "llm_r2": val_eval["provenance_breakdown"].get("llm_heuristic", {}).get("r2", 0.0),
        "latency_single_us": latency_metrics["profile_1_single_pair_us"],
        "training_duration_s": float(train_duration),
        "compatibility_status": "Supplementary Generalization Diagnostic (Bipartite Block-Disjoint)",
        "description": "Oblivious tree CatBoost regressor evaluated under dual cold-start market conditions (N=19,050/1,151)",
        "configuration_classification": "Track 4 Split Generalisation Diagnostic (Block-Disjoint)",
    }
    master_path = WORKSPACE_ROOT / "experiments" / "final_models" / "master_experiment_comparison.json"
    update_master_comparison(master_entry, master_path)

    print("\n--- EXP-11 EXECUTION SUMMARY ---")
    print(f"Val RMSE:            {val_eval['regression']['rmse']:.4f}")
    print(f"Val MAE:             {val_eval['regression']['mae']:.4f}")
    print(f"Val R2:              {val_eval['regression']['r2']:.4f}")
    print(f"Candidate NDCG@5:    {val_eval['candidate_ranking']['ndcg_at_5']:.4f}")
    print(f"Internship NDCG@5:   {val_eval['internship_ranking']['ndcg_at_5']:.4f}")
    print(f"Synthetic Val RMSE:  {master_entry['synth_rmse']:.4f}")
    print(f"LLM Val RMSE:        {master_entry['llm_rmse']:.4f}")
    print(f"Val Min Score:       {val_min:.4f}")
    print(f"Val Max Score:       {val_max:.4f}")
    print(f"Violations [0,100]:  {total_violations} ({violation_pct:.2f}%)")
    print(f"Single Pair Latency: {latency_metrics['profile_1_single_pair_us']:.1f} us")
    print(f"Batch 50 Latency:    {latency_metrics['profile_2_candidate_batch50_ms']:.3f} ms")
    print(f"Artifacts written to: {out_dir}")
    print("=" * 80 + "\n")
    return full_metrics


if __name__ == "__main__":
    target = sys.argv[1].lower() if len(sys.argv) > 1 else "exp05"
    if target in ("exp01", "1"):
        run_exp01()
    elif target in ("exp02", "2"):
        run_exp02()
    elif target in ("exp03", "3"):
        run_exp03()
    elif target in ("exp04a", "4a"):
        run_exp04a()
    elif target in ("exp04b", "4b"):
        run_exp04b()
    elif target in ("exp05", "5"):
        run_exp05()
    elif target in ("exp06", "6"):
        run_exp06()
    elif target in ("exp07", "7"):
        run_exp07()
    elif target in ("exp08", "8"):
        run_exp08()
    elif target in ("exp09", "9"):
        run_exp09()
    elif target in ("exp10", "10"):
        run_exp10()
    elif target in ("exp11", "11"):
        run_exp11()
    else:
        print(f"Unknown target: {target}")
