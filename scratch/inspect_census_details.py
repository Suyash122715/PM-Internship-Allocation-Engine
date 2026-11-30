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
    print(f"=== {exp_id} ===")
    qc = met.get("query_census") or {}
    cand_qc = qc.get("candidate_query_census")
    int_qc = qc.get("internship_query_census")
    if not cand_qc and not int_qc:
        # Check in val_metrics
        vm = met.get("val_metrics", {})
        cand_qc = vm.get("candidate_ranking", {})
        int_qc = vm.get("internship_ranking", {})
        print("  From val_metrics candidate_ranking:", {
            k: cand_qc.get(k) for k in [
                "evaluated_candidates_count", "candidates_with_gte_5_pairs", "singleton_queries", "multi_item_queries"
            ] if k in cand_qc
        })
        print("  From val_metrics internship_ranking:", {
            k: int_qc.get(k) for k in [
                "evaluated_internships_count", "internships_with_gte_5_pairs", "singleton_queries", "multi_item_queries"
            ] if k in int_qc
        })
    else:
        print("  Query Census candidate:", cand_qc)
        print("  Query Census internship:", int_qc)
        
    # Check if there is training query census or group stats in config or metrics
    cfg_path = os.path.join("experiments/final_models", folder, "config.json")
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    if "query_census" in cfg:
        print("  Config query census:", cfg["query_census"])
    if "group_stats" in cfg or "group_stats" in met:
        print("  Group stats:", cfg.get("group_stats") or met.get("group_stats"))
    print()
