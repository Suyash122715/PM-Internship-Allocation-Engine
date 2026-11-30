import os
import sys
sys.path.insert(0, os.path.abspath("."))

import joblib
import pandas as pd
import numpy as np
from pathlib import Path
from catboost import CatBoostRegressor, Pool
import time

print("Testing CatBoost native ShapInteractionValues on Canonical Validation Data...")

WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
splits_dir = canonical_dir / "splits"

cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
int_df = pd.read_parquet(canonical_dir / "internships.parquet")
labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
val_pairs = pd.read_parquet(splits_dir / "val_pairs.parquet")

exp09_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
model09 = CatBoostRegressor()
model09.load_model(str(exp09_dir / "model.cbm"))
preprocessor = joblib.load(exp09_dir / "preprocessor.joblib")

X_val, y_val, meta_val = preprocessor.transform(val_pairs, cand_df, int_df, labels_df)
pool09 = Pool(X_val)

t0 = time.perf_counter()
shap_interactions = model09.get_feature_importance(data=pool09, type="ShapInteractionValues")
t_diff = time.perf_counter() - t0
print(f"ShapInteractionValues computed in {t_diff:.2f}s! Shape: {shap_interactions.shape}")

# Feature names (12 features)
feature_names = preprocessor.feature_columns

# The shape is (4988, 13, 13) where 13th is base value
# Interaction matrix between features i and j is:
# mean absolute interaction across samples:
mean_abs_interactions = np.abs(shap_interactions[:, :-1, :-1]).mean(axis=0)

# Diagonal is the main effect (after removing interactions), off-diagonals are interaction effects
# Note: In Lundberg et al., total interaction effect between i and j is 2 * mean_abs_interaction[i, j]
print("\nTop 10 Feature Interactions by Mean Absolute Interaction Strength (off-diagonal):")
interactions_list = []
for i in range(len(feature_names)):
    for j in range(i + 1, len(feature_names)):
        val = mean_abs_interactions[i, j] + mean_abs_interactions[j, i] # symmetric interaction
        interactions_list.append((feature_names[i], feature_names[j], val))

interactions_list.sort(key=lambda x: x[2], reverse=True)
for f1, f2, val in interactions_list[:10]:
    print(f"  {f1:25s} x {f2:25s}: {val:.4f}")
