import json
import os

exp_dirs = [
    ("EXP-01", "EXP-01-XGB-BASELINE"),
    ("EXP-02", "EXP-02-LGBM-REG"),
    ("EXP-03", "EXP-03-CATBOOST-REG"),
    ("EXP-04a", "EXP-04a-LAMBDAMART-CAND"),
    ("EXP-04b", "EXP-04b-LAMBDAMART-INT"),
    ("EXP-05", "EXP-05-CATBOOST-HUBER"),
    ("EXP-06", "EXP-06-SYNTHETIC-ONLY"),
    ("EXP-07", "EXP-07-LLM-ONLY"),
    ("EXP-08", "EXP-08-LLM-WEIGHT-050"),
    ("EXP-09", "EXP-09-LLM-WEIGHT-025"),
    ("EXP-10", "EXP-10-INTERNSHIP-DISJOINT"),
    ("EXP-11", "EXP-11-BLOCK-DISJOINT"),
]

for exp_id, folder in exp_dirs:
    met_path = os.path.join("experiments/final_models", folder, "metrics.json")
    with open(met_path, "r", encoding="utf-8") as f:
        met = json.load(f)
    print(f"=== {exp_id} ({folder}) ===")
    print("Top-level keys:", list(met.keys()))
    if "summary" in met:
        print("  Summary:", met["summary"])
    elif "val_metrics" in met and "summary" in met["val_metrics"]:
        print("  Val summary:", met["val_metrics"]["summary"])
    if "val_metrics" in met:
        vm = met["val_metrics"]
        print("  Val metrics keys:", list(vm.keys()))
        if "regression" in vm:
            print("    Regression:", vm["regression"])
        if "candidate_ranking" in vm:
            print("    Cand ranking:", vm["candidate_ranking"])
        if "internship_ranking" in vm:
            print("    Int ranking:", vm["internship_ranking"])
        if "provenance_breakdown" in vm:
            print("    Provenance:", vm["provenance_breakdown"])
    if "latency" in met:
        print("  Latency:", met["latency"])
    print()
