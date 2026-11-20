"""
Audit 4: Inference Parity Smoke Test
===================================
Verifies that the serialized preprocessing pipeline and XGBoost model
can ingest previously unseen candidate-internship pair records and output valid predictions.
"""

import sys
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import pandas as pd
import numpy as np
import xgboost as xgb
import joblib

from src.preprocessing.preprocessor import PMISPreprocessor

def test_inference_parity():
    print("=== INFERENCE PARITY VERIFICATION ===")

    # 1. Load serialized artifacts
    models_dir = ROOT / "models" / "baseline"
    prep_path = models_dir / "preprocessing_pipeline.joblib"
    model_path = models_dir / "xgboost_model.json"
    meta_path = models_dir / "feature_metadata.json"

    assert prep_path.exists(), f"Missing {prep_path}"
    assert model_path.exists(), f"Missing {model_path}"
    assert meta_path.exists(), f"Missing {meta_path}"

    with open(meta_path, "r", encoding="utf-8") as f:
        feature_metadata = json.load(f)

    preprocessor = PMISPreprocessor.load(str(prep_path))
    model = xgb.XGBRegressor()
    model.load_model(str(model_path))

    # 2. Construct mock unseen candidate and internship inputs
    unseen_candidates = pd.DataFrame([
        {
            "candidate_id": "cand_unseen_01",
            "experience_months": 8,
            "gpa_or_percentage": np.nan,  # Test missing-value imputation
            "willing_to_relocate": True,
        },
        {
            "candidate_id": "cand_unseen_02",
            "experience_months": 0,
            "gpa_or_percentage": 78.5,
            "willing_to_relocate": False,
        }
    ])

    unseen_internships = pd.DataFrame([
        {
            "internship_id": "int_unseen_01",
            "is_remote": False,
            "total_openings": 2,
        },
        {
            "internship_id": "int_unseen_02",
            "is_remote": True,
            "total_openings": 5,
        }
    ])

    unseen_pairs = pd.DataFrame([
        {
            "pair_id": "pair_unseen_01",
            "candidate_id": "cand_unseen_01",
            "internship_id": "int_unseen_01",
            "skill_overlap_ratio": 0.75,
            "education_tier_delta": 0,
            "is_education_eligible": True,
            "location_distance_km": 15.0,
            "is_same_district": True,
            "is_same_state": True,
            "is_role_family_match": True,
        },
        {
            "pair_id": "pair_unseen_02",
            "candidate_id": "cand_unseen_02",
            "internship_id": "int_unseen_02",
            "skill_overlap_ratio": 0.10,
            "education_tier_delta": -1,
            "is_education_eligible": False,
            "location_distance_km": 450.0,
            "is_same_district": False,
            "is_same_state": False,
            "is_role_family_match": False,
        }
    ])

    # 3. Transform inputs
    X_inf, y_inf, meta_inf = preprocessor.transform(unseen_pairs, unseen_candidates, unseen_internships)

    print(f"Transformed Features Shape: {X_inf.shape}")
    print("Features extracted:", list(X_inf.columns))

    # Checks
    assert list(X_inf.columns) == feature_metadata["feature_columns"], "Feature column ordering mismatch!"
    assert not X_inf.isnull().any().any(), "Transformed feature matrix contains unexpected nulls!"
    assert X_inf.loc[0, "gpa_or_percentage"] == feature_metadata["imputation_values"]["gpa_or_percentage"], "Imputation mismatch!"
    print("[PASS] Schema, ordering, and imputation checks verified.")

    # 4. Predict
    preds = model.predict(X_inf)
    print("Predictions on unseen pairs:")
    print(f"  Pair 1 (High affinity): Predicted Score = {preds[0]:.2f}")
    print(f"  Pair 2 (Low affinity):  Predicted Score = {preds[1]:.2f}")

    assert 0.0 <= preds[0] <= 100.0, "Prediction outside [0, 100] bounds!"
    assert 0.0 <= preds[1] <= 100.0, "Prediction outside [0, 100] bounds!"
    assert preds[0] > preds[1], "High affinity pair should score higher than low affinity pair!"
    print("[PASS] Predictions verified within bounds [0, 100] and monotonically consistent.")

if __name__ == "__main__":
    test_inference_parity()
