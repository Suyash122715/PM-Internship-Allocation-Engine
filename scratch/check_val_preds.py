import os
import pandas as pd

folders = ["EXP-01-XGB-BASELINE", "EXP-02-LGBM-REG", "EXP-03-CATBOOST-REG", "EXP-05-CATBOOST-HUBER"]
for fld in folders:
    pred_path = os.path.join("experiments/final_models", fld, "val_predictions.parquet")
    if os.path.exists(pred_path):
        df = pd.read_parquet(pred_path)
        print(f"[{fld}] columns:", list(df.columns))
        pred_col = [c for c in df.columns if "pred" in c][0]
        p_min = df[pred_col].min()
        p_max = df[pred_col].max()
        viol = ((df[pred_col] < 0) | (df[pred_col] > 100)).sum()
        print(f"  {pred_col}: min={p_min}, max={p_max}, violations={viol}/{len(df)} ({viol/len(df)*100:.2f}%)")
