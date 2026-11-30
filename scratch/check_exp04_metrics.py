import json

with open("experiments/final_models/EXP-04a-LAMBDAMART-CAND/metrics.json", "r") as f:
    m4a = json.load(f)
with open("experiments/final_models/EXP-04b-LAMBDAMART-INT/metrics.json", "r") as f:
    m4b = json.load(f)

print("EXP-04a keys:", list(m4a.keys()))
if "summary" in m4a:
    print("EXP-04a summary:", m4a["summary"])
if "val_metrics" in m4a:
    print("EXP-04a val_metrics:", m4a["val_metrics"])

print("\nEXP-04b keys:", list(m4b.keys()))
if "summary" in m4b:
    print("EXP-04b summary:", m4b["summary"])
if "val_metrics" in m4b:
    print("EXP-04b val_metrics:", m4b["val_metrics"])
