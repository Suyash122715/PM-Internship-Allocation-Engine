import os
import sys
sys.path.insert(0, os.path.abspath("."))

import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from catboost import CatBoostRegressor
from sklearn.metrics import mean_squared_error, mean_absolute_error, r2_score
from src.evaluation.ranking_metrics import evaluate_candidate_rankings, evaluate_internship_rankings

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
splits_dir = canonical_dir / "splits"

cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
int_df = pd.read_parquet(canonical_dir / "internships.parquet")
labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
test_pairs = pd.read_parquet(splits_dir / "test_pairs.parquet")

exp03_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-03-CATBOOST-REG"
model03 = CatBoostRegressor()
model03.load_model(str(exp03_dir / "model.cbm"))
prep03 = joblib.load(exp03_dir / "preprocessor.joblib")

X_test_df, y_test, meta_test = prep03.transform(test_pairs, cand_df, int_df, labels_df)
preds_03 = model03.predict(X_test_df)

rmse = float(np.sqrt(mean_squared_error(y_test, preds_03)))
mae = float(mean_absolute_error(y_test, preds_03))
r2 = float(r2_score(y_test, preds_03))

meta_eval = meta_test.copy()
meta_eval["composite_score"] = y_test
meta_eval["predicted_score"] = preds_03

cand_rank = evaluate_candidate_rankings(meta_eval, preds_03, relevance_threshold=50.0, k_list=[5, 10], seed=42)
int_rank = evaluate_internship_rankings(meta_eval, preds_03, relevance_threshold=50.0, k_list=[5, 10], seed=42)

print("=== EXP-03 TEST METRICS ===")
print(f"Overall Test RMSE: {rmse:.4f}")
print(f"Overall Test MAE:  {mae:.4f}")
print(f"Overall Test R2:   {r2:.4f}")
print(f"Cand NDCG@5:       {cand_rank.get('ndcg_at_5'):.6f}")
print(f"Int NDCG@5:        {int_rank.get('ndcg_at_5'):.6f}")
print(f"Pred Min:          {preds_03.min():.4f}")
print(f"Pred Max:          {preds_03.max():.4f}")

# Provenance
for prov, grp in meta_eval.groupby("provenance_class"):
    p_true = grp["composite_score"].values
    p_pred = grp["predicted_score"].values
    p_rmse = float(np.sqrt(mean_squared_error(p_true, p_pred)))
    print(f"[{prov}] RMSE: {p_rmse:.4f}")
