import json

with open("experiments/final_models/master_experiment_comparison.json", "r", encoding="utf-8") as f:
    master = json.load(f)

for k, v in master.items():
    print(f"Key: {k}")
    print("Subkeys:", list(v.keys()))
    break
