import json

with open("experiments/final_models/EXP-03-CATBOOST-REG/metrics.json", "r", encoding="utf-8") as f:
    m = json.load(f)

print("Keys in EXP-03 metrics.json:")
for k, v in m.items():
    if isinstance(v, dict):
        print(f"  {k} (dict with {len(v)} keys): {list(v.keys())[:5]}")
    else:
        print(f"  {k}: {v}")
