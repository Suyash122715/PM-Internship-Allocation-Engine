"""
PMIS Feature Preprocessing Pipeline
===================================
Prepares candidate-internship pair features for machine learning models.
Strictly excludes target leakage, identifiers, and protected demographic attributes.
Ensures identical transformations between training and inference.
"""

import os
from typing import Dict, List, Optional, Tuple, Any
import numpy as np
import pandas as pd
import joblib

# Approved feature columns (strictly merit, logistics, and opening requirements)
APPROVED_FEATURE_COLUMNS = [
    "skill_overlap_ratio",      # Technical skill overlap ratio (float)
    "education_tier_delta",     # Education tier difference (int)
    "is_education_eligible",    # Meets minimum education tier floor (0/1)
    "location_distance_km",     # Commute / geodesic distance in km (float)
    "is_same_district",         # Local commute match (0/1)
    "is_same_state",            # State / regional match (0/1)
    "is_role_family_match",     # Role preference alignment (0/1)
    "willing_to_relocate",      # Relocation willingness (0/1)
    "experience_months",        # Candidate practical experience in months (int)
    "gpa_or_percentage",        # Academic performance score (float)
    "is_remote",                # Remote internship flag (0/1)
    "total_openings",           # Opening seat capacity (int)
]

# Explicitly barred demographic / affirmative action / identifier columns
BARRED_COLUMNS = [
    "social_category",
    "gender",
    "pwd_status",
    "pwd_type",
    "annual_family_income_inr",
    "govt_job_family_member",
    "rural_background",
    "is_aspirational_district",
    "candidate_id",
    "internship_id",
    "pair_id",
    "legacy_pair_id",
    "legacy_profile_id",
    "legacy_job_id",
    "full_name",
    "date_of_birth",
    "age",
    "source_phase",
    "pair_type",
    "split_assignment",
    "sampling_weight",
]

TARGET_COLUMN = "composite_score"

class PMISPreprocessor:
    def __init__(self):
        self.feature_columns = list(APPROVED_FEATURE_COLUMNS)
        self.target_column = TARGET_COLUMN
        self.imputation_values: Dict[str, float] = {}
        self.is_fitted = False
        self.version = "1.0.0"

    def fit(self, pairs_df: pd.DataFrame, candidates_df: pd.DataFrame, internships_df: pd.DataFrame) -> "PMISPreprocessor":
        """
        Fit preprocessing statistics strictly on training data.
        """
        # Merge pairs with candidates and internships
        merged = pairs_df[["candidate_id", "internship_id"]].merge(
            candidates_df[["candidate_id", "gpa_or_percentage"]],
            on="candidate_id",
            how="left"
        )
        
        # Compute median GPA strictly from training cohort
        median_gpa = float(merged["gpa_or_percentage"].median())
        self.imputation_values["gpa_or_percentage"] = median_gpa if not np.isnan(median_gpa) else 65.0
        
        self.is_fitted = True
        return self

    def transform(
        self,
        pairs_df: pd.DataFrame,
        candidates_df: pd.DataFrame,
        internships_df: pd.DataFrame,
        labels_df: Optional[pd.DataFrame] = None
    ) -> Tuple[pd.DataFrame, Optional[np.ndarray], pd.DataFrame]:
        """
        Transform pair data into feature matrix X, target y (if labels provided),
        and metadata df (containing candidate_id, internship_id, pair_id for evaluation/ranking).
        """
        if not self.is_fitted:
            raise RuntimeError("Preprocessor must be fitted before calling transform!")

        # Step 1: Merge pairs with candidate profile attributes
        cand_subset = candidates_df[[
            "candidate_id",
            "experience_months",
            "gpa_or_percentage",
            "willing_to_relocate",
        ]].copy()
        
        # Step 2: Merge pairs with internship listing attributes
        int_subset = internships_df[[
            "internship_id",
            "is_remote",
            "total_openings",
        ]].copy()

        # Step 3: Base join on candidate_id and internship_id
        df = pairs_df.merge(cand_subset, on="candidate_id", how="left")
        df = df.merge(int_subset, on="internship_id", how="left")

        # Step 4: Handle imputation
        df["gpa_or_percentage"] = df["gpa_or_percentage"].fillna(self.imputation_values["gpa_or_percentage"])

        # Step 5: Convert boolean features to integers
        bool_cols = [
            "is_education_eligible",
            "is_same_district",
            "is_same_state",
            "is_role_family_match",
            "willing_to_relocate",
            "is_remote",
        ]
        for col in bool_cols:
            if col in df.columns:
                df[col] = df[col].astype(np.float32)

        # Step 6: Cast numeric types consistently
        df["skill_overlap_ratio"] = df["skill_overlap_ratio"].astype(np.float32)
        df["education_tier_delta"] = df["education_tier_delta"].astype(np.float32)
        df["location_distance_km"] = df["location_distance_km"].astype(np.float32)
        df["experience_months"] = df["experience_months"].astype(np.float32)
        df["gpa_or_percentage"] = df["gpa_or_percentage"].astype(np.float32)
        df["total_openings"] = df["total_openings"].astype(np.float32)

        # Extract features matrix
        X = df[self.feature_columns].copy()

        # Extract metadata for ranking and audit
        meta_cols = ["pair_id", "candidate_id", "internship_id"]
        if "pair_type" in df.columns:
            meta_cols.append("pair_type")
        meta = df[meta_cols].copy()

        # Extract target if labels_df is provided
        y = None
        if labels_df is not None:
            lbl_subset = labels_df[["pair_id", self.target_column, "provenance_class"]].copy()
            df_lbl = df.merge(lbl_subset, on="pair_id", how="left")
            y = df_lbl[self.target_column].values.astype(np.float32)
            meta["provenance_class"] = df_lbl["provenance_class"].values
            meta[self.target_column] = y

        return X, y, meta

    def fit_transform(
        self,
        pairs_df: pd.DataFrame,
        candidates_df: pd.DataFrame,
        internships_df: pd.DataFrame,
        labels_df: pd.DataFrame
    ) -> Tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
        self.fit(pairs_df, candidates_df, internships_df)
        return self.transform(pairs_df, candidates_df, internships_df, labels_df)

    def save(self, filepath: str) -> None:
        state = {
            "feature_columns": self.feature_columns,
            "target_column": self.target_column,
            "imputation_values": self.imputation_values,
            "is_fitted": self.is_fitted,
            "version": self.version,
            "barred_columns": BARRED_COLUMNS,
        }
        joblib.dump(state, filepath)
        print(f"Saved preprocessor state to {filepath}")

    @classmethod
    def load(cls, filepath: str) -> "PMISPreprocessor":
        state = joblib.load(filepath)
        instance = cls()
        instance.feature_columns = state["feature_columns"]
        instance.target_column = state["target_column"]
        instance.imputation_values = state["imputation_values"]
        instance.is_fitted = state["is_fitted"]
        instance.version = state.get("version", "1.0.0")
        return instance
