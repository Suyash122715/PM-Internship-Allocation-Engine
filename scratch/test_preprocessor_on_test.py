import os
import sys
sys.path.insert(0, os.path.abspath("."))

import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from catboost import CatBoostRegressor, Pool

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

print("Transforming test data through EXP-09 preprocessor...")
X_test_df, y_test, meta_test = prep09.transform(test_pairs, cand_df, int_df, labels_df)

print(f"X_test shape: {X_test_df.shape}, y_test shape: {y_test.shape}, meta_test shape: {meta_test.shape}")
print(f"Features: {prep09.feature_columns}")
print(f"Nulls in X_test: {X_test_df.isna().sum().to_dict()}")
print(f"Nulls in y_test: {np.isnan(y_test).sum()}")

# Predict
preds_raw = model09.predict(X_test_df)
print("\nPredictions summary:")
print(f"Min raw prediction: {preds_raw.min():.4f}")
print(f"Max raw prediction: {preds_raw.max():.4f}")
print(f"Mean raw prediction: {preds_raw.mean():.4f}")
print(f"Std raw prediction: {preds_raw.std():.4f}")
violations = ((preds_raw < 0.0) | (preds_raw > 100.0)).sum()
print(f"Violations outside [0, 100]: {violations} ({violations / len(preds_raw) * 100:.2f}%)")

# Provenance breakdown in test set
if "provenance_class" in meta_test.columns:
    print("\nProvenance in meta_test:")
    print(meta_test["provenance_class"].value_counts())
