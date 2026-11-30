import hashlib
import pathlib

files = [
    "experiments/final_models/EXP-09-LLM-WEIGHT-025/model.cbm",
    "experiments/final_models/EXP-09-LLM-WEIGHT-025/preprocessor.joblib",
    "experiments/final_models/EXP-03-CATBOOST-REG/model.cbm",
    "experiments/final_models/EXP-03-CATBOOST-REG/preprocessor.joblib",
    "data/processed/canonical/splits/test_pairs.parquet",
    "data/processed/canonical/splits/val_pairs.parquet",
    "data/processed/canonical/splits/train_pairs.parquet",
]

for f in files:
    p = pathlib.Path(f)
    h = hashlib.sha256(open(p, "rb").read()).hexdigest()
    print(f"{f}: {h} ({p.stat().st_size} bytes)")
