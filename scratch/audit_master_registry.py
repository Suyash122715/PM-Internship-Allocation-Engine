import os
import json

reg_path = "experiments/final_models/master_experiment_comparison.json"
with open(reg_path, "r", encoding="utf-8") as f:
    master = json.load(f)

print(f"Master registry contains {len(master)} entries:\n")
for exp_id, data in master.items():
    print(f"[{exp_id}] {data.get('experiment_name')}")
    print(f"  Model Family: {data.get('model_family')}")
    print(f"  Split: {data.get('split_type', 'canonical_random_hash')}")
    print(f"  Train/Val Sizes: {data.get('train_pair_count')} / {data.get('val_pair_count')}")
    print(f"  Val RMSE: {data.get('overall_val_rmse')}")
    print(f"  Cand NDCG@5: {data.get('candidate_ndcg_at_5')}")
    print(f"  Int NDCG@5: {data.get('internship_ndcg_at_5')}")
    print(f"  Synth RMSE: {data.get('synthetic_val_rmse')}")
    print(f"  LLM RMSE: {data.get('llm_val_rmse')}")
    print(f"  Latency batch 50: {data.get('cpu_latency_batch_50_ms')} ms")
    print()
