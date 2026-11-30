import json
import os

with open("experiments/final_models/master_experiment_comparison.json", "r", encoding="utf-8") as f:
    master = json.load(f)

print(f"Total entries in master_experiment_comparison.json: {len(master)}\n")

for exp_id, entry in master.items():
    print(f"=== {exp_id} ===")
    for k, v in entry.items():
        print(f"  {k}: {v}")
    print()
