import sys
import os
sys.path.insert(0, os.path.abspath("."))

import pandas as pd
import numpy as np
import joblib

# Load datasets (Strictly Train and Val - DO NOT ACCESS TEST)
train_pairs = pd.read_parquet("data/processed/canonical/splits/train_pairs.parquet")
val_pairs = pd.read_parquet("data/processed/canonical/splits/val_pairs.parquet")
candidates = pd.read_parquet("data/processed/canonical/candidates.parquet")
internships = pd.read_parquet("data/processed/canonical/internships.parquet")

print("=" * 80)
print(f"Train pairs count: {len(train_pairs):,}")
print(f"Val pairs count:   {len(val_pairs):,}")
print("=" * 80)

# Check pairs columns
print("\nTrain pairs columns:", list(train_pairs.columns))

# Load preprocessor
prep = joblib.load("experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib")
X_train, y_train, meta_train = prep.transform(train_pairs, candidates, internships)
X_val, y_val, meta_val = prep.transform(val_pairs, candidates, internships)

print("\n--- 12 FEATURES SUMMARY IN TRAINING MATRIX (N=24,545) ---")
for col in prep.feature_columns:
    s = X_train[col]
    print(f"{col:25s} | dtype: {s.dtype} | min: {s.min():8.3f} | max: {s.max():8.3f} | mean: {s.mean():8.3f} | median: {s.median():8.3f} | nulls: {s.isna().sum()}")

print("\n--- IS_EDUCATION_ELIGIBLE IN TRAIN ---")
print(X_train["is_education_eligible"].value_counts(dropna=False))
print(X_train["is_education_eligible"].value_counts(normalize=True) * 100)

print("\n--- IS_EDUCATION_ELIGIBLE IN VAL ---")
print(X_val["is_education_eligible"].value_counts(dropna=False))
print(X_val["is_education_eligible"].value_counts(normalize=True) * 100)

print("\n--- EDUCATION_TIER_DELTA IN TRAIN ---")
print(X_train["education_tier_delta"].value_counts(dropna=False).sort_index())
print(X_train["education_tier_delta"].value_counts(normalize=True).sort_index() * 100)

print("\n--- EDUCATION_TIER_DELTA IN VAL ---")
print(X_val["education_tier_delta"].value_counts(dropna=False).sort_index())

print("\n--- EXPERIENCE_MONTHS IN TRAIN ---")
print(X_train["experience_months"].describe(percentiles=[0.25, 0.5, 0.75, 0.9, 0.95, 0.99]))
print(f"Count > 36 months in train: {(X_train['experience_months'] > 36).sum()} ({(X_train['experience_months'] > 36).mean()*100:.2f}%)")
print(f"Max experience in train: {X_train['experience_months'].max()}")

print("\n--- EXPERIENCE_MONTHS IN CANDIDATES TABLE ---")
print(candidates["experience_months"].describe(percentiles=[0.25, 0.5, 0.75, 0.9, 0.95, 0.99]))
print(f"Candidates with > 36 months: {(candidates['experience_months'] > 36).sum()} ({(candidates['experience_months'] > 36).mean()*100:.2f}%)")

print("\n--- LOCATION_DISTANCE_KM IN TRAIN ---")
print(X_train["location_distance_km"].describe(percentiles=[0.25, 0.5, 0.75, 0.9, 0.95, 0.99]))
print("Location distance value counts in train:")
print(X_train["location_distance_km"].value_counts().head(10))

print("\n--- PROVENANCE BREAKDOWN OF IS_EDUCATION_ELIGIBLE IN TRAIN ---")
df_t = X_train.copy()
df_t["source_phase"] = train_pairs["source_phase"].values
print(pd.crosstab(df_t["source_phase"], df_t["is_education_eligible"], margins=True))

print("\n--- PROVENANCE BREAKDOWN OF EDUCATION_TIER_DELTA IN TRAIN ---")
print(pd.crosstab(df_t["source_phase"], df_t["education_tier_delta"], margins=True))
