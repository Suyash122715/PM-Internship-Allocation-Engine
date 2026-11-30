import os
import sys
sys.path.insert(0, os.path.abspath("."))

import pandas as pd
import numpy as np

test_path = "data/processed/canonical/splits/test_pairs.parquet"
df_test = pd.read_parquet(test_path)

print("Test dataset loaded successfully!")
print("Shape:", df_test.shape)
print("Columns:", list(df_test.columns))
print("Unique candidates:", df_test["candidate_id"].nunique())
print("Unique internships:", df_test["internship_id"].nunique())
print("Unique pair_id:", df_test["pair_id"].nunique())
print("Duplicates in pair_id:", df_test["pair_id"].duplicated().sum())

# Provenance breakdown
if "provenance_class" in df_test.columns:
    print("\nProvenance breakdown:")
    print(df_test["provenance_class"].value_counts())

# Check candidate disjointness from train and val
canonical_dir = "data/processed/canonical"
train_pairs = pd.read_parquet(os.path.join(canonical_dir, "splits", "train_pairs.parquet"))
val_pairs = pd.read_parquet(os.path.join(canonical_dir, "splits", "val_pairs.parquet"))

train_cands = set(train_pairs["candidate_id"].unique())
val_cands = set(val_pairs["candidate_id"].unique())
test_cands = set(df_test["candidate_id"].unique())

print("\n--- Disjointness Audit ---")
print(f"Train candidates: {len(train_cands)}")
print(f"Val candidates: {len(val_cands)}")
print(f"Test candidates: {len(test_cands)}")
print(f"Train ∩ Test candidates: {len(train_cands.intersection(test_cands))}")
print(f"Val ∩ Test candidates: {len(val_cands.intersection(test_cands))}")
assert len(train_cands.intersection(test_cands)) == 0, "Candidate leakage between Train and Test!"
assert len(val_cands.intersection(test_cands)) == 0, "Candidate leakage between Val and Test!"
print("Candidate disjointness strictly confirmed (0 overlap)!")
