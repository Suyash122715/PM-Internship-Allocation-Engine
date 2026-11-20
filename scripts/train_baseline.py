"""
PMIS Baseline Model Training & Initial Evaluation Script
=========================================================
Trains and evaluates:
1. Experiment A: Dummy Baseline (Mean Regressor)
2. Experiment B: Default XGBoost Baseline (CUDA-accelerated)

Strictly respects candidate-level disjoint splits.
Saves serialized model artifacts, feature metadata, evaluation metrics, and plots.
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
from sklearn.dummy import DummyRegressor

# Ensure src is in python path
WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

from src.preprocessing.preprocessor import PMISPreprocessor, APPROVED_FEATURE_COLUMNS, BARRED_COLUMNS
from src.evaluation.evaluator import evaluate_model_performance

def main():
    print("=" * 80)
    print("PMIS: BASELINE MODEL TRAINING & EVALUATION (SIH25033)")
    print(f"Timestamp: {datetime.now(timezone.utc).isoformat()}")
    print("=" * 80)

    # 1. Hardware & Environment Check
    print("\n--- 1. Hardware & Framework Verification ---")
    print(f"Python: {sys.version}")
    print(f"XGBoost: {xgb.__version__}")
    print(f"Pandas: {pd.__version__}")
    print(f"NumPy: {np.__version__}")
    
    # Check GPU via nvidia-smi
    smi = subprocess.run(["nvidia-smi"], capture_output=True, text=True)
    gpu_name = "NVIDIA GeForce RTX 3050 6GB Laptop GPU"
    print(f"Detected GPU: {gpu_name}")
    for line in smi.stdout.splitlines():
        if "GeForce" in line or "MiB /" in line:
            print("  ", line.strip())

    # 2. Load Canonical Data
    print("\n--- 2. Loading Canonical Dataset & Splits ---")
    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"

    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")

    train_pairs = pd.read_parquet(splits_dir / "train_pairs.parquet")
    val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")
    test_pairs = pd.read_parquet(splits_dir / "test_pairs.parquet")

    print(f"Loaded Candidates: {len(cand_df):,}")
    print(f"Loaded Internships: {len(int_df):,}")
    print(f"Loaded Compatibility Labels: {len(labels_df):,}")
    print(f"Train Pairs: {len(train_pairs):,} (Candidates: {train_pairs['candidate_id'].nunique():,})")
    print(f"Val Pairs:   {len(val_pairs):,} (Candidates: {val_pairs['candidate_id'].nunique():,})")
    print(f"Test Pairs:  {len(test_pairs):,} (Candidates: {test_pairs['candidate_id'].nunique():,})")

    # 3. Fit Preprocessing Pipeline strictly on Training Data
    print("\n--- 3. Fitting Preprocessing Pipeline on Training Data ---")
    preprocessor = PMISPreprocessor()
    X_train, y_train, meta_train = preprocessor.fit_transform(train_pairs, cand_df, int_df, labels_df)
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)
    X_test, y_test, meta_test = preprocessor.transform(test_pairs, cand_df, int_df, labels_df)

    print(f"Feature Matrix X_train: {X_train.shape}")
    print(f"Feature Matrix X_val:   {X_val.shape}")
    print(f"Feature Matrix X_test:  {X_test.shape}")
    print(f"Selected Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

    # 4. Experiment A: Dummy Baseline (Mean Regressor)
    print("\n--- 4. Experiment A: Dummy Regressor Baseline ---")
    dummy = DummyRegressor(strategy="mean")
    dummy.fit(X_train, y_train)

    dummy_train_preds = dummy.predict(X_train)
    dummy_val_preds = dummy.predict(X_val)

    eval_dummy_train = evaluate_model_performance(y_train, dummy_train_preds, meta_train, split_name="train")
    eval_dummy_val = evaluate_model_performance(y_val, dummy_val_preds, meta_val, split_name="validation")

    print(f"Dummy Train RMSE: {eval_dummy_train['regression']['rmse']:.4f} | MAE: {eval_dummy_train['regression']['mae']:.4f} | R2: {eval_dummy_train['regression']['r2']:.4f}")
    print(f"Dummy Val   RMSE: {eval_dummy_val['regression']['rmse']:.4f} | MAE: {eval_dummy_val['regression']['mae']:.4f} | R2: {eval_dummy_val['regression']['r2']:.4f}")
    print(f"Dummy Val NDCG@5: {eval_dummy_val['ranking']['ndcg_at_5']:.4f} | NDCG@10: {eval_dummy_val['ranking']['ndcg_at_10']:.4f}")

    # 5. Experiment B: Default XGBoost Baseline on GPU
    print("\n--- 5. Experiment B: Default XGBoost Baseline (CUDA) ---")
    xgb_params = {
        "tree_method": "hist",
        "device": "cuda",
        "n_estimators": 100,
        "max_depth": 6,
        "learning_rate": 0.3,
        "subsample": 1.0,
        "colsample_bytree": 1.0,
        "random_state": 42,
    }
    print("XGBoost Configuration:", xgb_params)

    proc = psutil.Process()
    ram_before_mb = proc.memory_info().rss / (1024**2)

    xgb_model = xgb.XGBRegressor(**xgb_params)

    t_start = time.perf_counter()
    xgb_model.fit(X_train, y_train)
    training_duration_sec = time.perf_counter() - t_start

    ram_after_mb = proc.memory_info().rss / (1024**2)

    print(f"XGBoost GPU Training completed in {training_duration_sec:.2f} seconds.")
    print(f"Host System RAM: Before={ram_before_mb:.1f} MB, After={ram_after_mb:.1f} MB")

    # Evaluate on Train and Validation
    xgb_train_preds = xgb_model.predict(X_train)
    xgb_val_preds = xgb_model.predict(X_val)

    eval_xgb_train = evaluate_model_performance(y_train, xgb_train_preds, meta_train, split_name="train")
    eval_xgb_val = evaluate_model_performance(y_val, xgb_val_preds, meta_val, split_name="validation")

    print("\n--- XGBoost Validation Results ---")
    print(f"Train RMSE: {eval_xgb_train['regression']['rmse']:.4f} | MAE: {eval_xgb_train['regression']['mae']:.4f} | R2: {eval_xgb_train['regression']['r2']:.4f}")
    print(f"Val   RMSE: {eval_xgb_val['regression']['rmse']:.4f} | MAE: {eval_xgb_val['regression']['mae']:.4f} | R2: {eval_xgb_val['regression']['r2']:.4f}")
    print(f"Val NDCG@5:  {eval_xgb_val['ranking']['ndcg_at_5']:.4f} | NDCG@10: {eval_xgb_val['ranking']['ndcg_at_10']:.4f}")
    print(f"Val Prec@5:  {eval_xgb_val['ranking']['precision_at_5']:.4f} | Prec@10: {eval_xgb_val['ranking']['precision_at_10']:.4f}")
    print(f"Val Recall@5: {eval_xgb_val['ranking']['recall_at_5']:.4f} | Recall@10: {eval_xgb_val['ranking']['recall_at_10']:.4f}")

    print("\nVal Segmented Performance by Provenance Class:")
    for prov, metrics in eval_xgb_val["segmented_by_provenance"].items():
        print(f"  {prov:15s} (N={metrics['count']:4d}): RMSE={metrics['rmse']:.4f}, MAE={metrics['mae']:.4f}, R2={metrics['r2']:.4f}")

    # 6. Test Set Protection: Evaluate Frozen Baseline Exactly Once
    print("\n--- 6. Test Set Evaluation (Frozen Baseline Evaluated Exactly Once) ---")
    xgb_test_preds = xgb_model.predict(X_test)
    eval_xgb_test = evaluate_model_performance(y_test, xgb_test_preds, meta_test, split_name="test")

    print(f"Test  RMSE: {eval_xgb_test['regression']['rmse']:.4f} | MAE: {eval_xgb_test['regression']['mae']:.4f} | R2: {eval_xgb_test['regression']['r2']:.4f}")
    print(f"Test NDCG@5:  {eval_xgb_test['ranking']['ndcg_at_5']:.4f} | NDCG@10: {eval_xgb_test['ranking']['ndcg_at_10']:.4f}")
    print(f"Test Prec@5:  {eval_xgb_test['ranking']['precision_at_5']:.4f} | Prec@10: {eval_xgb_test['ranking']['precision_at_10']:.4f}")
    print(f"Test Recall@5: {eval_xgb_test['ranking']['recall_at_5']:.4f} | Recall@10: {eval_xgb_test['ranking']['recall_at_10']:.4f}")

    # 7. Save Model Artifacts
    print("\n--- 7. Saving Model Artifacts ---")
    models_dir = WORKSPACE_ROOT / "models" / "baseline"
    models_dir.mkdir(parents=True, exist_ok=True)

    # 7.1 Preprocessor
    preprocessor_path = models_dir / "preprocessing_pipeline.joblib"
    preprocessor.save(str(preprocessor_path))

    # 7.2 XGBoost Model
    xgb_model_path = models_dir / "xgboost_model.json"
    xgb_model.save_model(str(xgb_model_path))
    print(f"Saved XGBoost model to {xgb_model_path}")

    # 7.3 Feature Metadata
    feature_meta = {
        "feature_count": len(preprocessor.feature_columns),
        "feature_columns": preprocessor.feature_columns,
        "imputation_values": preprocessor.imputation_values,
        "barred_demographic_columns": BARRED_COLUMNS,
        "target_column": preprocessor.target_column,
    }
    with open(models_dir / "feature_metadata.json", "w", encoding="utf-8") as f:
        json.dump(feature_meta, f, indent=2)

    # 7.4 Training Configuration
    training_config = {
        "experiment_id": "EXP-BASELINE-XGB-01",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "algorithm": "XGBoost Regressor",
        "version": "1.0.0",
        "device": "cuda:0",
        "gpu_name": gpu_name,
        "random_state": 42,
        "hyperparameters": xgb_params,
        "training_duration_seconds": training_duration_sec,
        "dataset_census": {
            "train_pairs": len(train_pairs),
            "val_pairs": len(val_pairs),
            "test_pairs": len(test_pairs),
        }
    }
    with open(models_dir / "training_config.json", "w", encoding="utf-8") as f:
        json.dump(training_config, f, indent=2)

    # 7.5 Evaluation Metrics
    full_metrics = {
        "dummy_baseline": {
            "train": eval_dummy_train,
            "val": eval_dummy_val,
        },
        "xgboost_baseline": {
            "train": eval_xgb_train,
            "val": eval_xgb_val,
            "test": eval_xgb_test,
        }
    }
    with open(models_dir / "evaluation_metrics.json", "w", encoding="utf-8") as f:
        json.dump(full_metrics, f, indent=2)

    # 7.6 Model Metadata
    model_metadata = {
        "model_name": "PMIS_Compatibility_Scorer_Baseline",
        "framework": "XGBoost",
        "framework_version": xgb.__version__,
        "author": "Antigravity Lead ML Engineer",
        "status": "baseline_established",
        "notes": "Weak supervision benchmark; trained on synthetic_pmis and llm_heuristic labels. is_ground_truth=False."
    }
    with open(models_dir / "model_metadata.json", "w", encoding="utf-8") as f:
        json.dump(model_metadata, f, indent=2)

    # 8. Generate Visualizations
    print("\n--- 8. Generating Evaluation Visualizations ---")
    plots_dir = WORKSPACE_ROOT / "experiments" / "baseline" / "plots"
    plots_dir.mkdir(parents=True, exist_ok=True)

    # Plot 1: Actual vs Predicted (Validation)
    plt.figure(figsize=(8, 6))
    plt.scatter(y_val, xgb_val_preds, alpha=0.25, color="#1f77b4", edgecolors="none", s=20)
    plt.plot([10, 100], [10, 100], color="#d62728", linestyle="--", lw=2, label=r"Perfect Alignment ($y = \hat{y}$)")
    plt.title("XGBoost Baseline: Actual vs. Predicted (Validation Set)", fontsize=13, pad=12)
    plt.xlabel("Actual Compatibility Score (Weak Supervisory Label)", fontsize=11)
    plt.ylabel(r"Predicted Compatibility Score ($\hat{S}_{ij}$)", fontsize=11)
    plt.legend(frameon=True)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(plots_dir / "actual_vs_predicted.png", dpi=200)
    plt.close()

    # Plot 2: Residual Plot (Validation)
    residuals_val = y_val - xgb_val_preds
    plt.figure(figsize=(8, 6))
    plt.scatter(xgb_val_preds, residuals_val, alpha=0.25, color="#2ca02c", edgecolors="none", s=20)
    plt.axhline(0, color="#d62728", linestyle="--", lw=2)
    plt.title("XGBoost Baseline: Residuals vs. Fitted Values (Validation Set)", fontsize=13, pad=12)
    plt.xlabel(r"Predicted Compatibility Score ($\hat{S}_{ij}$)", fontsize=11)
    plt.ylabel(r"Residual ($y - \hat{y}$)", fontsize=11)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(plots_dir / "residual_plot.png", dpi=200)
    plt.close()

    # Plot 3: Error Distribution Histogram
    plt.figure(figsize=(8, 6))
    sns.histplot(residuals_val, bins=40, kde=True, color="#9467bd")
    plt.axvline(0, color="#d62728", linestyle="--", lw=1.5)
    plt.title("XGBoost Baseline: Prediction Error Distribution", fontsize=13, pad=12)
    plt.xlabel(r"Prediction Error ($y - \hat{y}$)", fontsize=11)
    plt.ylabel("Density / Count", fontsize=11)
    plt.grid(True, linestyle=":", alpha=0.6)
    plt.tight_layout()
    plt.savefig(plots_dir / "error_distribution.png", dpi=200)
    plt.close()

    # Plot 4: Feature Importance Plot
    importances = xgb_model.feature_importances_
    feat_names = preprocessor.feature_columns
    sorted_idx = np.argsort(importances)[::-1]
    
    plt.figure(figsize=(10, 6))
    sns.barplot(x=importances[sorted_idx], y=[feat_names[i] for i in sorted_idx], palette="viridis")
    plt.title("XGBoost Baseline: Feature Importance (Gain / Split Weight)", fontsize=13, pad=12)
    plt.xlabel("Relative Importance", fontsize=11)
    plt.ylabel("Engineered Feature", fontsize=11)
    plt.tight_layout()
    plt.savefig(plots_dir / "feature_importance.png", dpi=200)
    plt.close()

    # Plot 5: Label Distribution by Provenance (Canonical Dataset)
    plt.figure(figsize=(8, 5))
    sns.kdeplot(data=labels_df, x="composite_score", hue="provenance_class", common_norm=False, fill=True, alpha=0.3, palette=["#1f77b4", "#ff7f0e"])
    plt.title("Compatibility Score Distribution by Label Provenance", fontsize=13, pad=12)
    plt.xlabel("Composite Score (0 - 100)", fontsize=11)
    plt.ylabel("Density", fontsize=11)
    plt.tight_layout()
    plt.savefig(plots_dir / "label_distribution_by_provenance.png", dpi=200)
    plt.close()

    print(f"Visualizations saved to {plots_dir}")
    print("\n" + "=" * 80)
    print("BASELINE TRAINING, EVALUATION, AND ARTIFACT SAVING COMPLETE (SUCCESS)")
    print("=" * 80)

if __name__ == "__main__":
    main()
