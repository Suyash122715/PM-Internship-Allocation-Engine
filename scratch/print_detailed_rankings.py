import json

with open("experiments/final_models/consolidated_experiment_comparison.json", "r", encoding="utf-8") as f:
    data = json.load(f)

print("=== DETAILED RANKING METRICS: CANONICAL LEADERBOARD ===")
print("| Exp ID | Cand NDCG@5 | Cand Rich NDCG@5 | Cand P@5 | Cand R@5 | Cand Rho | Int NDCG@5 | Int Rich NDCG@5 | Int P@5 | Int R@5 | Int Rho |")
print("|---|---|---|---|---|---|---|---|---|---|---|")

for k, v in data["canonical_validation_leaderboard"].items():
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    
    c5 = f"{cr.get('ndcg_at_5'):.6f}" if isinstance(cr.get('ndcg_at_5'), (int, float)) else "N/A"
    cr5 = f"{cr.get('rich_ndcg_at_5'):.6f}" if isinstance(cr.get('rich_ndcg_at_5'), (int, float)) else "N/A"
    cp5 = f"{cr.get('precision_at_5'):.4f}" if isinstance(cr.get('precision_at_5'), (int, float)) else "N/A"
    cr_rec5 = f"{cr.get('recall_at_5'):.4f}" if isinstance(cr.get('recall_at_5'), (int, float)) else "N/A"
    crho = f"{cr.get('spearman_rho'):.4f}" if isinstance(cr.get('spearman_rho'), (int, float)) else "N/A"
    
    i5 = f"{ir.get('ndcg_at_5'):.6f}" if isinstance(ir.get('ndcg_at_5'), (int, float)) else "N/A"
    ir5 = f"{ir.get('rich_ndcg_at_5'):.6f}" if isinstance(ir.get('rich_ndcg_at_5'), (int, float)) else "N/A"
    ip5 = f"{ir.get('precision_at_5'):.4f}" if isinstance(ir.get('precision_at_5'), (int, float)) else "N/A"
    ir_rec5 = f"{ir.get('recall_at_5'):.4f}" if isinstance(ir.get('recall_at_5'), (int, float)) else "N/A"
    irho = f"{ir.get('spearman_rho'):.4f}" if isinstance(ir.get('spearman_rho'), (int, float)) else "N/A"
    
    print(f"| {k} | {c5} | {cr5} | {cp5} | {cr_rec5} | {crho} | {i5} | {ir5} | {ip5} | {ir_rec5} | {irho} |")

print("\n=== DETAILED RANKING METRICS: SUPPLEMENTARY SPLIT DIAGNOSTICS ===")
print("| Exp ID | Cand NDCG@5 | Cand Rich NDCG@5 | Cand P@5 | Cand R@5 | Cand Rho | Int NDCG@5 | Int Rich NDCG@5 | Int P@5 | Int R@5 | Int Rho |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for k, v in data["supplementary_split_diagnostics"].items():
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    
    c5 = f"{cr.get('ndcg_at_5'):.6f}" if isinstance(cr.get('ndcg_at_5'), (int, float)) else "N/A"
    cr5 = f"{cr.get('rich_ndcg_at_5'):.6f}" if isinstance(cr.get('rich_ndcg_at_5'), (int, float)) else "N/A"
    cp5 = f"{cr.get('precision_at_5'):.4f}" if isinstance(cr.get('precision_at_5'), (int, float)) else "N/A"
    cr_rec5 = f"{cr.get('recall_at_5'):.4f}" if isinstance(cr.get('recall_at_5'), (int, float)) else "N/A"
    crho = f"{cr.get('spearman_rho'):.4f}" if isinstance(cr.get('spearman_rho'), (int, float)) else "N/A"
    
    i5 = f"{ir.get('ndcg_at_5'):.6f}" if isinstance(ir.get('ndcg_at_5'), (int, float)) else "N/A"
    ir5 = f"{ir.get('rich_ndcg_at_5'):.6f}" if isinstance(ir.get('rich_ndcg_at_5'), (int, float)) else "N/A"
    ip5 = f"{ir.get('precision_at_5'):.4f}" if isinstance(ir.get('precision_at_5'), (int, float)) else "N/A"
    ir_rec5 = f"{ir.get('recall_at_5'):.4f}" if isinstance(ir.get('recall_at_5'), (int, float)) else "N/A"
    irho = f"{ir.get('spearman_rho'):.4f}" if isinstance(ir.get('spearman_rho'), (int, float)) else "N/A"
    
    print(f"| {k} | {c5} | {cr5} | {cp5} | {cr_rec5} | {crho} | {i5} | {ir5} | {ip5} | {ir_rec5} | {irho} |")
