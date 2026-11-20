"""
Audit 2 & 3: Provenance and Feature Behavior Analysis
====================================================
Forensic analysis of target generation, feature distributions,
residual errors across feature strata, and location distance dominance.
"""

import sys
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd
import numpy as np
import xgboost as xgb
import joblib

def run_feature_and_provenance_audit():
    print("=== PROVENANCE & FEATURE BEHAVIOR AUDIT ===")

    # 1. Load canonical data
    val_pairs = pd.read_parquet(ROOT / "data" / "processed" / "canonical" / "splits" / "val_pairs.parquet")
    cand_df = pd.read_parquet(ROOT / "data" / "processed" / "canonical" / "candidates.parquet")
    int_df = pd.read_parquet(ROOT / "data" / "processed" / "canonical" / "internships.parquet")
    labels = pd.read_parquet(ROOT / "data" / "processed" / "canonical" / "compatibility_labels.parquet")

    # Load baseline model and preprocessor
    models_dir = ROOT / "models" / "baseline"
    prep = joblib.load(models_dir / "preprocessing_pipeline.joblib")
    model = xgb.XGBRegressor()
    model.load_model(str(models_dir / "xgboost_model.json"))

    from src.preprocessing.preprocessor import PMISPreprocessor
    preprocessor = PMISPreprocessor.load(str(models_dir / "preprocessing_pipeline.joblib"))
    X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels)

    preds = model.predict(X_val)
    residuals = y_val - preds
    abs_errors = np.abs(residuals)

    df = meta_val.copy()
    for col in X_val.columns:
        df[col] = X_val[col].values
    df["y_true"] = y_val
    df["y_pred"] = preds
    df["residual"] = residuals
    df["abs_error"] = abs_errors

    # 2. Residuals by Location Distance Ranges
    print("\n--- Residuals by location_distance_km ---")
    bins_dist = [-1, 10, 100, 300, 500]
    df["dist_bin"] = pd.cut(df["location_distance_km"], bins=bins_dist)
    dist_stats = df.groupby("dist_bin", observed=True).agg(
        count=("residual", "count"),
        mean_residual=("residual", "mean"),
        mae=("abs_error", "mean"),
        rmse=("residual", lambda x: np.sqrt(np.mean(x**2)))
    )
    print(dist_stats)

    # 3. Residuals by Provenance Class
    print("\n--- Residuals by Provenance Class ---")
    prov_stats = df.groupby("provenance_class").agg(
        count=("residual", "count"),
        mean_y_true=("y_true", "mean"),
        std_y_true=("y_true", "std"),
        mean_y_pred=("y_pred", "mean"),
        mae=("abs_error", "mean"),
        rmse=("residual", lambda x: np.sqrt(np.mean(x**2)))
    )
    print(prov_stats)

    # 4. Correlation Analysis within each Provenance
    print("\n--- Feature Correlations with Target within Provenance Groups ---")
    corrs = {}
    for prov in ["synthetic_pmis", "llm_heuristic"]:
        sub = df[df["provenance_class"] == prov]
        c_series = sub[list(X_val.columns) + ["y_true"]].corr()["y_true"].drop("y_true")
        corrs[prov] = c_series.to_dict()
        print(f"\nProvenance: {prov}")
        for k, v in sorted(c_series.items(), key=lambda x: abs(x[1]) if not np.isnan(x[1]) else -1, reverse=True):
            print(f"  {k:25s}: {v:.4f}")

    # 5. Save audit metrics json
    audit_results = {
        "residuals_by_distance": dist_stats.to_dict(orient="index"),
        "residuals_by_provenance": prov_stats.to_dict(orient="index"),
        "correlations_by_provenance": corrs,
    }
    
    out_dir = ROOT / "experiments" / "baseline_audit"
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "audit_metrics.json", "w", encoding="utf-8") as f:
        # Convert any tuple keys or numpy types to string/float
        def sanitize(obj):
            if isinstance(obj, dict):
                return {str(k): sanitize(v) for k, v in obj.items()}
            elif isinstance(obj, (np.floating, float)):
                return float(obj)
            elif isinstance(obj, (np.integer, int)):
                return int(obj)
            elif isinstance(obj, (list, tuple)):
                return [sanitize(v) for v in obj]
            return obj
        json.dump(sanitize(audit_results), f, indent=2)
    print(f"\nSaved audit summary to {out_dir / 'audit_metrics.json'}")

if __name__ == "__main__":
    run_feature_and_provenance_audit()
