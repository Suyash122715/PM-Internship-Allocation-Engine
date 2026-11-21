import json

with open("experiments/final_models/master_experiment_comparison.json") as f:
    master = json.load(f)

for exp_id in ["EXP-01", "EXP-02", "EXP-03"]:
    d = master[exp_id]
    print(exp_id, d["model_family"])
    print("  Candidate NDCG@5: ", f"{d['cand_ndcg_at_5']:.8f}", d["cand_ndcg_at_5"])
    print("  Internship NDCG@5:", f"{d['int_ndcg_at_5']:.8f}", d["int_ndcg_at_5"])
    print("  Val RMSE:         ", f"{d['val_rmse']:.8f}", d["val_rmse"])
    print("  Latency Single us:", d["latency_single_us"])
