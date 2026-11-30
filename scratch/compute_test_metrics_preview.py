import os
import sys
sys.path.insert(0, os.path.abspath("."))

import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from catboost import CatBoostRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from scipy.stats import spearmanr
from src.evaluation.ranking_metrics import evaluate_candidate_rankings, evaluate_internship_rankings

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
splits_dir = canonical_dir / "splits"

cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
int_df = pd.read_parquet(canonical_dir / "internships.parquet")
labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
test_pairs = pd.read_parquet(splits_dir / "test_pairs.parquet")

exp09_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
model09 = CatBoostRegressor()
model09.load_model(str(exp09_dir / "model.cbm"))
prep09 = joblib.load(exp09_dir / "preprocessor.joblib")

X_test_df, y_test, meta_test = prep09.transform(test_pairs, cand_df, int_df, labels_df)
preds_09 = model09.predict(X_test_df)
clipped_preds_09 = np.clip(preds_09, 0.0, 100.0)

residuals = y_test - preds_09
rmse = float(np.sqrt(mean_squared_error(y_test, preds_09)))
mae = float(mean_absolute_error(y_test, preds_09))
r2 = float(r2_score(y_test, preds_09))

print("=== EXP-09 TEST REGRESSION METRICS ===")
print(f"Overall Test RMSE: {rmse:.4f}")
print(f"Overall Test MAE:  {mae:.4f}")
print(f"Overall Test R2:   {r2:.4f}")
print(f"Mean residual:     {float(np.mean(residuals)):.4f}")
print(f"Std residual:      {float(np.std(residuals)):.4f}")
print(f"Max abs error:     {float(np.max(np.abs(residuals))):.4f}")

# Rankings
meta_eval = meta_test.copy()
meta_eval["composite_score"] = y_test
meta_eval["predicted_score"] = preds_09

cand_rank = evaluate_candidate_rankings(meta_eval, preds_09, relevance_threshold=50.0, k_list=[5, 10], seed=42)
int_rank = evaluate_internship_rankings(meta_eval, preds_09, relevance_threshold=50.0, k_list=[5, 10], seed=42)

# Spearman correlations across multi-item queries
cand_rhos = []
for cid, grp in meta_eval.groupby("candidate_id"):
    if len(grp) >= 2 and np.std(grp["composite_score"]) > 0 and np.std(grp["predicted_score"]) > 0:
        rho, _ = spearmanr(grp["composite_score"], grp["predicted_score"])
        if not np.isnan(rho):
            cand_rhos.append(rho)

int_rhos = []
for iid, grp in meta_eval.groupby("internship_id"):
    if len(grp) >= 2 and np.std(grp["composite_score"]) > 0 and np.std(grp["predicted_score"]) > 0:
        rho, _ = spearmanr(grp["composite_score"], grp["predicted_score"])
        if not np.isnan(rho):
            int_rhos.append(rho)

cand_mean_rho = float(np.mean(cand_rhos)) if cand_rhos else 0.0
int_mean_rho = float(np.mean(int_rhos)) if int_rhos else 0.0

print("\n=== EXP-09 TEST RANKING METRICS ===")
print("Candidate-Centric Ranking:")
for k, v in cand_rank.items():
    print(f"  {k}: {v}")
print(f"  mean_spearman_rho: {cand_mean_rho:.4f}")

print("\nInternship-Centric Ranking:")
for k, v in int_rank.items():
    print(f"  {k}: {v}")
print(f"  mean_spearman_rho: {int_mean_rho:.4f}")

# Provenance metrics
print("\n=== EXP-09 TEST PROVENANCE BREAKDOWN ===")
for prov, grp in meta_eval.groupby("provenance_class"):
    p_true = grp["composite_score"].values
    p_pred = grp["predicted_score"].values
    p_rmse = float(np.sqrt(mean_squared_error(p_true, p_pred)))
    p_mae = float(mean_absolute_error(p_true, p_pred))
    p_r2 = float(r2_score(p_true, p_pred)) if len(grp) > 1 and np.std(p_true) > 0 else 0.0
    p_cand = evaluate_candidate_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    p_int = evaluate_internship_rankings(grp, p_pred, relevance_threshold=50.0, k_list=[5, 10], seed=42)
    print(f"[{prov}] (N={len(grp)}):")
    print(f"  RMSE: {p_rmse:.4f} | MAE: {p_mae:.4f} | R2: {p_r2:.4f}")
    print(f"  Cand NDCG@5: {p_cand.get('ndcg_at_5'):.6f} | Int NDCG@5: {p_int.get('ndcg_at_5'):.6f}")
