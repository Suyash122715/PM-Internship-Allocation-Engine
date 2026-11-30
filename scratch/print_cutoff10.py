import json

with open("experiments/final_models/consolidated_experiment_comparison.json", "r", encoding="utf-8") as f:
    data = json.load(f)

print("=== CUTOFF @10 METRICS ===")
print("| Exp ID | Cand NDCG@10 | Cand Rich NDCG@10 | Cand P@10 | Cand R@10 | Int NDCG@10 | Int Rich NDCG@10 | Int P@10 | Int R@10 |")
print("|---|---|---|---|---|---|---|---|---|")
for k, v in list(data["canonical_validation_leaderboard"].items()) + list(data["supplementary_split_diagnostics"].items()):
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    
    c10 = f"{cr.get('ndcg_at_10'):.6f}" if isinstance(cr.get('ndcg_at_10'), (int, float)) else "N/A"
    cr10 = f"{cr.get('rich_ndcg_at_10'):.6f}" if isinstance(cr.get('rich_ndcg_at_10'), (int, float)) else "N/A"
    cp10 = f"{cr.get('precision_at_10'):.4f}" if isinstance(cr.get('precision_at_10'), (int, float)) else "N/A"
    cr_rec10 = f"{cr.get('recall_at_10'):.4f}" if isinstance(cr.get('recall_at_10'), (int, float)) else "N/A"
    
    i10 = f"{ir.get('ndcg_at_10'):.6f}" if isinstance(ir.get('ndcg_at_10'), (int, float)) else "N/A"
    ir10 = f"{ir.get('rich_ndcg_at_10'):.6f}" if isinstance(ir.get('rich_ndcg_at_10'), (int, float)) else "N/A"
    ip10 = f"{ir.get('precision_at_10'):.4f}" if isinstance(ir.get('precision_at_10'), (int, float)) else "N/A"
    ir_rec10 = f"{ir.get('recall_at_10'):.4f}" if isinstance(ir.get('recall_at_10'), (int, float)) else "N/A"
    
    print(f"| {k} | {c10} | {cr10} | {cp10} | {cr_rec10} | {i10} | {ir10} | {ip10} | {ir_rec10} |")
