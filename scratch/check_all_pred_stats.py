import os
import pandas as pd

all_folders = [
    "EXP-01-XGB-BASELINE",
    "EXP-02-LGBM-REG",
    "EXP-03-CATBOOST-REG",
    "EXP-04a-LAMBDAMART-CAND",
    "EXP-04b-LAMBDAMART-INT",
    "EXP-05-CATBOOST-HUBER",
    "EXP-06-SYNTHETIC-ONLY",
    "EXP-07-LLM-ONLY",
    "EXP-08-LLM-WEIGHT-050",
    "EXP-09-LLM-WEIGHT-025",
    "EXP-10-INTERNSHIP-DISJOINT",
    "EXP-11-BLOCK-DISJOINT"
]

print("Prediction stats across all 12 experiments:")
for fld in all_folders:
    pred_path = os.path.join("experiments/final_models", fld, "val_predictions.parquet")
    if os.path.exists(pred_path):
        df = pd.read_parquet(pred_path)
        pred_col = [c for c in df.columns if "pred" in c or "margin" in c or "score" in c and c not in ["composite_score", "pair_id", "candidate_id", "internship_id", "pair_type", "provenance_class"]][0]
        p_min = df[pred_col].min()
        p_max = df[pred_col].max()
        viol = ((df[pred_col] < 0) | (df[pred_col] > 100)).sum()
        print(f"[{fld}]: col={pred_col}, min={p_min:.4f}, max={p_max:.4f}, violations={viol}/{len(df)} ({viol/len(df)*100:.2f}%)")
