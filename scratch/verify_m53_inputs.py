import os
import hashlib
import json

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

print("Inspecting EXP-09 and EXP-03 directories...")

exp09_dir = "experiments/final_models/EXP-09-LLM-WEIGHT-025"
exp03_dir = "experiments/final_models/EXP-03-CATBOOST-REG"

print(f"EXP-09 directory exists ({exp09_dir}):", os.path.exists(exp09_dir))
print(f"EXP-03 directory exists ({exp03_dir}):", os.path.exists(exp03_dir))

exp09_model = os.path.join(exp09_dir, "model.cbm")
exp09_prep = os.path.join(exp09_dir, "preprocessor.joblib")
exp09_cfg = os.path.join(exp09_dir, "config.json")
exp09_met = os.path.join(exp09_dir, "metrics.json")

exp03_model = os.path.join(exp03_dir, "model.cbm")
exp03_prep = os.path.join(exp03_dir, "preprocessor.joblib")
exp03_cfg = os.path.join(exp03_dir, "config.json")
exp03_met = os.path.join(exp03_dir, "metrics.json")

print("\n--- EXP-09 Artifacts & Hashes ---")
for path in [exp09_model, exp09_prep, exp09_cfg, exp09_met]:
    if os.path.exists(path):
        print(f"{os.path.basename(path)}: {get_sha256(path)} ({os.path.getsize(path)} bytes)")
    else:
        print(f"{os.path.basename(path)}: MISSING")

print("\n--- EXP-03 Artifacts & Hashes ---")
for path in [exp03_model, exp03_prep, exp03_cfg, exp03_met]:
    if os.path.exists(path):
        print(f"{os.path.basename(path)}: {get_sha256(path)} ({os.path.getsize(path)} bytes)")
    else:
        print(f"{os.path.basename(path)}: MISSING")

# Check config details
with open(exp09_cfg, "r") as f:
    c9 = json.load(f)
with open(exp03_cfg, "r") as f:
    c3 = json.load(f)

print("\n--- Configuration Verification ---")
print("EXP-09 Model Family:", c9.get("model_family"))
print("EXP-09 Sample Weights:", c9.get("sample_weights"))
print("EXP-09 Features count:", len(c9.get("features", [])))
print("EXP-09 Features:", c9.get("features"))

print("\nEXP-03 Model Family:", c3.get("model_family"))
print("EXP-03 Sample Weights:", c3.get("sample_weights"))
print("EXP-03 Features count:", len(c3.get("features", [])))
print("EXP-03 Features:", c3.get("features"))

# Check Canonical Validation partition
val_path = "data/processed/canonical/splits/val_pairs.parquet"
print("\n--- Data Verification ---")
print("Val pairs exists:", os.path.exists(val_path))
print("Val pairs hash:", get_sha256(val_path), f"({os.path.getsize(val_path)} bytes)")
