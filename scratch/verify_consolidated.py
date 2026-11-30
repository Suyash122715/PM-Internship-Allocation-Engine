import json

with open("experiments/final_models/consolidated_experiment_comparison.json", "r", encoding="utf-8") as f:
    data = json.load(f)

print("Canonical leaderboard entries:")
for k, v in data["canonical_validation_leaderboard"].items():
    rm = v.get("regression_metrics", {})
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    prov = v.get("provenance_breakdown", {})
    print(f"  {k}: RMSE={rm.get('overall_val_rmse')}, Cand NDCG@5={cr.get('ndcg_at_5')}, Int NDCG@5={ir.get('ndcg_at_5')}, Synth RMSE={prov.get('synthetic_pmis', {}).get('rmse')}, LLM RMSE={prov.get('llm_heuristic', {}).get('rmse')}")

print("\nSupplementary split diagnostics entries:")
for k, v in data["supplementary_split_diagnostics"].items():
    rm = v.get("regression_metrics", {})
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    prov = v.get("provenance_breakdown", {})
    print(f"  {k}: RMSE={rm.get('overall_val_rmse')}, Cand NDCG@5={cr.get('ndcg_at_5')}, Int NDCG@5={ir.get('ndcg_at_5')}, Synth RMSE={prov.get('synthetic_pmis', {}).get('rmse')}, LLM RMSE={prov.get('llm_heuristic', {}).get('rmse')}")
