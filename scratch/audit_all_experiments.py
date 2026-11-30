import json
import os
import glob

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

base_dir = "experiments/final_models"

for exp_id, folder in exp_dirs:
    dir_path = os.path.join(base_dir, folder)
    cfg_path = os.path.join(dir_path, "config.json")
    met_path = os.path.join(dir_path, "metrics.json")
    
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    with open(met_path, "r", encoding="utf-8") as f:
        met = json.load(f)
        
    print(f"==================== {exp_id} ({folder}) ====================")
    print("Model Family:", cfg.get("model_family"))
    print("Features:", len(cfg.get("features", [])), cfg.get("features"))
    print("Loss:", cfg.get("loss_function") or cfg.get("objective"))
    print("Hyperparameters:", cfg.get("hyperparameters"))
    print("Split Type:", cfg.get("split_type"))
    print("Weights:", cfg.get("sample_weights"))
    
    # Print key metrics
    print("\nMetrics summary:")
    print("  Overall Val RMSE:", met.get("overall_val_rmse"))
    print("  Overall Val MAE:", met.get("overall_val_mae"))
    print("  Overall Val R2:", met.get("overall_val_r2"))
    print("  Cand NDCG@5:", met.get("candidate_ndcg_at_5"))
    print("  Cand NDCG@10:", met.get("candidate_ndcg_at_10"))
    print("  Int NDCG@5:", met.get("internship_ndcg_at_5"))
    print("  Int NDCG@10:", met.get("internship_ndcg_at_10"))
    print("  Rich Cand NDCG@5:", met.get("candidate_rich_ndcg_at_5") or met.get("rich_candidate_ndcg_at_5"))
    print("  Rich Int NDCG@5:", met.get("internship_rich_ndcg_at_5") or met.get("rich_internship_ndcg_at_5"))
    print("  Cand P@5:", met.get("candidate_precision_at_5"))
    print("  Cand R@5:", met.get("candidate_recall_at_5"))
    print("  Int P@5:", met.get("internship_precision_at_5"))
    print("  Int R@5:", met.get("internship_recall_at_5"))
    print("  Cand Spearman Rho:", met.get("candidate_spearman_rho"))
    print("  Int Spearman Rho:", met.get("internship_spearman_rho"))
    print("  Synth RMSE:", met.get("synthetic_val_rmse"))
    print("  LLM RMSE:", met.get("llm_val_rmse"))
    print("  Latency Single (us):", met.get("cpu_latency_single_us"))
    print("  Latency Batch 50 (ms):", met.get("cpu_latency_batch_50_ms"))
    print("  Training Duration (s):", met.get("training_duration_seconds"))
    print("  Pred Range:", met.get("pred_min"), "to", met.get("pred_max"))
    print("  Pred Violations [0, 100]:", met.get("pred_violations_outside_0_100"))
    print("  Candidate Query Census:", met.get("candidate_query_census") or {
        "total": met.get("candidate_queries_total"),
        "singleton": met.get("candidate_queries_singleton"),
        "multi": met.get("candidate_queries_multi"),
        "rich": met.get("candidate_queries_rich_ge_5")
    })
    print("  Internship Query Census:", met.get("internship_query_census") or {
        "total": met.get("internship_queries_total"),
        "singleton": met.get("internship_queries_singleton"),
        "multi": met.get("internship_queries_multi"),
        "rich": met.get("internship_queries_rich_ge_5")
    })
    print()
