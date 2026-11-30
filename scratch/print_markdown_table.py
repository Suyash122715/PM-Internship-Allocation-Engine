import json

with open("experiments/final_models/consolidated_experiment_comparison.json", "r", encoding="utf-8") as f:
    data = json.load(f)

print("=== CANONICAL VALIDATION LEADERBOARD (SPLIT A) ===")
print("| Exp ID | Model Family | Val RMSE | Val MAE | Val R2 | Cand NDCG@5 | Int NDCG@5 | Synth RMSE | LLM RMSE | Single Lat (us) | Batch50 (ms) | Range Min-Max | Violations |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
for k, v in data["canonical_validation_leaderboard"].items():
    rm = v.get("regression_metrics", {})
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    prov = v.get("provenance_breakdown", {})
    lat = v.get("cpu_inference_latency", {})
    pca = v.get("prediction_contract_audit", {})
    
    r_rmse = f"{rm.get('overall_val_rmse'):.4f}" if isinstance(rm.get('overall_val_rmse'), (int, float)) else str(rm.get('overall_val_rmse'))
    r_mae = f"{rm.get('overall_val_mae'):.4f}" if isinstance(rm.get('overall_val_mae'), (int, float)) else str(rm.get('overall_val_mae'))
    r_r2 = f"{rm.get('overall_val_r2'):.4f}" if isinstance(rm.get('overall_val_r2'), (int, float)) else str(rm.get('overall_val_r2'))
    c_ndcg = f"{cr.get('ndcg_at_5'):.6f}" if isinstance(cr.get('ndcg_at_5'), (int, float)) else str(cr.get('ndcg_at_5'))
    i_ndcg = f"{ir.get('ndcg_at_5'):.6f}" if isinstance(ir.get('ndcg_at_5'), (int, float)) else str(ir.get('ndcg_at_5'))
    s_rmse = f"{prov.get('synthetic_pmis', {}).get('rmse'):.4f}" if isinstance(prov.get('synthetic_pmis', {}).get('rmse'), (int, float)) else str(prov.get('synthetic_pmis', {}).get('rmse'))
    l_rmse = f"{prov.get('llm_heuristic', {}).get('rmse'):.4f}" if isinstance(prov.get('llm_heuristic', {}).get('rmse'), (int, float)) else str(prov.get('llm_heuristic', {}).get('rmse'))
    s_lat = f"{lat.get('profile_1_single_pair_us'):.1f}" if isinstance(lat.get('profile_1_single_pair_us'), (int, float)) else str(lat.get('profile_1_single_pair_us'))
    b_lat = f"{lat.get('profile_2_candidate_batch50_ms'):.2f}" if isinstance(lat.get('profile_2_candidate_batch50_ms'), (int, float)) else str(lat.get('profile_2_candidate_batch50_ms'))
    p_range = f"[{pca.get('pred_min')}, {pca.get('pred_max')}]" if pca.get('pred_min') is not None else "N/A"
    p_viol = str(pca.get('violations_outside_0_100_count'))
    
    print(f"| {k} | {v.get('model_family')} | {r_rmse} | {r_mae} | {r_r2} | {c_ndcg} | {i_ndcg} | {s_rmse} | {l_rmse} | {s_lat} | {b_lat} | {p_range} | {p_viol} |")

print("\n=== SUPPLEMENTARY SPLIT DIAGNOSTICS (SPLITS B & C) ===")
print("| Exp ID | Split | Model Family | Val RMSE | Val MAE | Val R2 | Cand NDCG@5 | Int NDCG@5 | Synth RMSE | LLM RMSE | Single Lat (us) | Batch50 (ms) |")
print("|---|---|---|---|---|---|---|---|---|---|---|---|")
for k, v in data["supplementary_split_diagnostics"].items():
    rm = v.get("regression_metrics", {})
    cr = v.get("candidate_ranking_metrics", {})
    ir = v.get("internship_ranking_metrics", {})
    prov = v.get("provenance_breakdown", {})
    lat = v.get("cpu_inference_latency", {})
    ds = v.get("dataset_split", {})
    
    r_rmse = f"{rm.get('overall_val_rmse'):.4f}" if isinstance(rm.get('overall_val_rmse'), (int, float)) else str(rm.get('overall_val_rmse'))
    r_mae = f"{rm.get('overall_val_mae'):.4f}" if isinstance(rm.get('overall_val_mae'), (int, float)) else str(rm.get('overall_val_mae'))
    r_r2 = f"{rm.get('overall_val_r2'):.4f}" if isinstance(rm.get('overall_val_r2'), (int, float)) else str(rm.get('overall_val_r2'))
    c_ndcg = f"{cr.get('ndcg_at_5'):.6f}" if isinstance(cr.get('ndcg_at_5'), (int, float)) else str(cr.get('ndcg_at_5'))
    i_ndcg = f"{ir.get('ndcg_at_5'):.6f}" if isinstance(ir.get('ndcg_at_5'), (int, float)) else str(ir.get('ndcg_at_5'))
    s_rmse = f"{prov.get('synthetic_pmis', {}).get('rmse'):.4f}" if isinstance(prov.get('synthetic_pmis', {}).get('rmse'), (int, float)) else str(prov.get('synthetic_pmis', {}).get('rmse'))
    l_rmse = f"{prov.get('llm_heuristic', {}).get('rmse'):.4f}" if isinstance(prov.get('llm_heuristic', {}).get('rmse'), (int, float)) else str(prov.get('llm_heuristic', {}).get('rmse'))
    s_lat = f"{lat.get('profile_1_single_pair_us'):.1f}" if isinstance(lat.get('profile_1_single_pair_us'), (int, float)) else str(lat.get('profile_1_single_pair_us'))
    b_lat = f"{lat.get('profile_2_candidate_batch50_ms'):.2f}" if isinstance(lat.get('profile_2_candidate_batch50_ms'), (int, float)) else str(lat.get('profile_2_candidate_batch50_ms'))
    
    print(f"| {k} | {ds.get('split_name')} | {v.get('model_family')} | {r_rmse} | {r_mae} | {r_r2} | {c_ndcg} | {i_ndcg} | {s_rmse} | {l_rmse} | {s_lat} | {b_lat} |")
