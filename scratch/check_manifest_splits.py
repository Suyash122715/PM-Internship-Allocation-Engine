import json

with open("data/processed/canonical/manifests/canonical_manifest.json", "r", encoding="utf-8") as f:
    m = json.load(f)

print("Keys in manifest:", list(m.keys()))
if "splits" in m:
    print("Splits in manifest:", list(m["splits"].keys()))
