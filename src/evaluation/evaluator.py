"""
PMIS Comprehensive Model Evaluator
==================================
Calculates regression metrics, candidate-wise ranking metrics,
residual statistics, and segmented error analyses across provenance classes and pair types.
"""

from typing import Dict, Any, List
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from src.evaluation.ranking_metrics import evaluate_candidate_rankings

def evaluate_model_performance(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    meta_df: pd.DataFrame,
    split_name: str = "validation"
) -> Dict[str, Any]:
    """
    Computes regression metrics, ranking metrics, and segmented error breakdown.
    """
    # 1. Pointwise Regression Metrics
    mae = float(mean_absolute_error(y_true, y_pred))
    mse = float(mean_squared_error(y_true, y_pred))
    rmse = float(np.sqrt(mse))
    r2 = float(r2_score(y_true, y_pred))

    residuals = y_true - y_pred

    results: Dict[str, Any] = {
        "split": split_name,
        "sample_count": len(y_true),
        "regression": {
            "mae": mae,
            "mse": mse,
            "rmse": rmse,
            "r2": r2,
            "mean_residual": float(np.mean(residuals)),
            "std_residual": float(np.std(residuals)),
            "max_error": float(np.max(np.abs(residuals))),
        }
    }

    # 2. Candidate-Wise Ranking Metrics
    ranking_metrics = evaluate_candidate_rankings(
        meta_df=meta_df,
        predictions=y_pred,
        relevance_threshold=50.0,
        k_list=[5, 10]
    )
    results["ranking"] = ranking_metrics

    # 3. Segmented Analysis by Provenance Class
    df_eval = meta_df.copy()
    df_eval["y_true"] = y_true
    df_eval["y_pred"] = y_pred
    df_eval["abs_error"] = np.abs(residuals)

    provenance_breakdown = {}
    if "provenance_class" in df_eval.columns:
        for prov, grp in df_eval.groupby("provenance_class"):
            provenance_breakdown[prov] = {
                "count": len(grp),
                "mae": float(mean_absolute_error(grp["y_true"], grp["y_pred"])),
                "rmse": float(np.sqrt(mean_squared_error(grp["y_true"], grp["y_pred"]))),
                "r2": float(r2_score(grp["y_true"], grp["y_pred"])) if len(grp) > 1 else 0.0,
            }
    results["segmented_by_provenance"] = provenance_breakdown

    # 4. Segmented Analysis by Pair Type
    pair_type_breakdown = {}
    if "pair_type" in df_eval.columns:
        for pt, grp in df_eval.groupby("pair_type"):
            pair_type_breakdown[pt] = {
                "count": len(grp),
                "mae": float(mean_absolute_error(grp["y_true"], grp["y_pred"])),
                "rmse": float(np.sqrt(mean_squared_error(grp["y_true"], grp["y_pred"]))),
                "mean_true": float(grp["y_true"].mean()),
                "mean_pred": float(grp["y_pred"].mean()),
            }
    results["segmented_by_pair_type"] = pair_type_breakdown

    return results
