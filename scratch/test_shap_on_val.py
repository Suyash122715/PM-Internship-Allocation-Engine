import os
import sys
sys.path.insert(0, os.path.abspath("."))

import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from catboost import CatBoostRegressor, Pool

print("Testing CatBoost native TreeSHAP on Canonical Validation Data...")

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
splits_dir = canonical_dir / "splits"

# 1. Load Canonical Data
cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
int_df = pd.read_parquet(canonical_dir / "internships.parquet")
labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

print(f"Validation pairs loaded: {len(val_pairs):,}")

# 2. Load EXP-09 Model & Preprocessor
exp09_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
model09 = CatBoostRegressor()
model09.load_model(str(exp09_dir / "model.cbm"))
preprocessor = joblib.load(exp09_dir / "preprocessor.joblib")

# 3. Transform validation pairs using the preprocessor
X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)
print(f"X_val shape: {X_val.shape}, y_val shape: {y_val.shape}")
print(f"Features ({len(preprocessor.feature_columns)}): {preprocessor.feature_columns}")

pool09 = Pool(X_val)

# 4. Compute SHAP Values
shap_vals = model09.get_feature_importance(data=pool09, type="ShapValues")
print("SHAP values computed successfully!")
print("SHAP array shape:", shap_vals.shape)

base_value = shap_vals[0, -1]
feature_shaps = shap_vals[:, :-1]
print(f"Base value (expected value E[f(x)]): {base_value:.4f}")

mean_abs_shaps = np.abs(feature_shaps).mean(axis=0)
print("\nMean absolute SHAP per feature (EXP-09):")
for f_name, m_abs in sorted(zip(preprocessor.feature_columns, mean_abs_shaps), key=lambda x: x[1], reverse=True):
    print(f"  {f_name:25s}: {m_abs:.4f}")

preds = model09.predict(pool09)
reconstructed = feature_shaps.sum(axis=1) + base_value
max_diff = np.max(np.abs(preds - reconstructed))
print("\nMax discrepancy between model prediction and sum(SHAP) + base_value:", max_diff)
assert max_diff < 1e-4, f"Reconstruction failed! max_diff={max_diff}"
print("EXACT additivity property verified: sum(SHAP) + E[f(x)] == f(x)!")
