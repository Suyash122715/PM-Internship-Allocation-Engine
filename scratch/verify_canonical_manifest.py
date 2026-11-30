import os
import hashlib
import json

manifest_path = "data/processed/canonical/manifests/canonical_manifest.json"
with open(manifest_path, "r", encoding="utf-8") as f:
    manifest = json.load(f)

print("Checking canonical table hashes against manifest...")
all_match = True
for entry in manifest.get("tables", []):
    name = entry.get("table_name")
    exp_hash = entry.get("sha256")
    file_path = os.path.join("data/processed/canonical", f"{name}.parquet")
    if os.path.exists(file_path):
        with open(file_path, "rb") as f:
            obs_hash = hashlib.sha256(f.read()).hexdigest()
        if obs_hash != exp_hash:
            print(f"  [MISMATCH] {name}: expected {exp_hash[:12]}..., got {obs_hash[:12]}...")
            all_match = False
        else:
            print(f"  [OK] {name}: {obs_hash[:12]}...")
    else:
        print(f"  [MISSING] {name}")
        all_match = False

if all_match:
    print("\nAll canonical tables verified intact!")
else:
    print("\nCanonical table integrity check failed!")
