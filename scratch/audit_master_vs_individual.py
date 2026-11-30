import json
import os

with open("experiments/final_models/master_experiment_comparison.json", "r", encoding="utf-8") as f:
    master = json.load(f)

exp_map = {
    "EXP-01": "EXP-01-XGB-BASELINE",
    "EXP-02": "EXP-02-LGBM-REG",
    "EXP-03": "EXP-03-CATBOOST-REG",
    "EXP-04a": "EXP-04a-LAMBDAMART-CAND",
    "EXP-04b": "EXP-04b-LAMBDAMART-INT",
    "EXP-05": "EXP-05-CATBOOST-HUBER",
    "EXP-06": "EXP-06-SYNTHETIC-ONLY",
    "EXP-07": "EXP-07-LLM-ONLY",
    "EXP-08": "EXP-08-LLM-WEIGHT-050",
    "EXP-09": "EXP-09-LLM-WEIGHT-025",
    "EXP-10": "EXP-10-INTERNSHIP-DISJOINT",
    "EXP-11": "EXP-11-BLOCK-DISJOINT",
}

print("Auditing master_experiment_comparison.json vs individual metrics.json and config.json...\n")

for exp_id, folder in exp_map.items():
    if exp_id not in master:
        print(f"[MISSING IN MASTER] {exp_id}")
        continue
    
    m_entry = master[exp_id]
    cfg_path = os.path.join("experiments/final_models", folder, "config.json")
    met_path = os.path.join("experiments/final_models", folder, "metrics.json")
    
    with open(cfg_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    with open(met_path, "r", encoding="utf-8") as f:
        met = json.load(f)
        
    # Check key numerical metrics
    vm = met.get("val_metrics", {})
    reg = vm.get("regression", {})
    cr = vm.get("candidate_ranking", {})
    ir = vm.get("internship_ranking", {})
    prov = vm.get("provenance_breakdown", {})
    summary = met.get("summary", {})
    
    # 1. RMSE
    val_rmse = reg.get("rmse")
    m_val_rmse = m_entry.get("val_rmse")
    
    # 2. Candidate NDCG@5
    cand_ndcg = cr.get("ndcg_at_5")
    m_cand_ndcg = m_entry.get("cand_ndcg_at_5")
    
    # 3. Internship NDCG@5
    int_ndcg = ir.get("ndcg_at_5")
    m_int_ndcg = m_entry.get("int_ndcg_at_5")
    
    # 4. Synth RMSE
    synth_rmse = prov.get("synthetic_pmis", {}).get("rmse")
    m_synth_rmse = m_entry.get("synth_rmse")
    
    # 5. LLM RMSE
    llm_rmse = prov.get("llm_heuristic", {}).get("rmse")
    m_llm_rmse = m_entry.get("llm_rmse")
    
    diffs = []
    if val_rmse is not None and m_val_rmse is not None:
        if isinstance(m_val_rmse, (int, float)):
            if abs(val_rmse - m_val_rmse) > 1e-6:
                diffs.append(f"val_rmse: {val_rmse} vs {m_val_rmse}")
    if cand_ndcg is not None and m_cand_ndcg is not None:
        if abs(cand_ndcg - m_cand_ndcg) > 1e-6:
            diffs.append(f"cand_ndcg_at_5: {cand_ndcg} vs {m_cand_ndcg}")
    if int_ndcg is not None and m_int_ndcg is not None:
        if abs(int_ndcg - m_int_ndcg) > 1e-6:
            diffs.append(f"int_ndcg_at_5: {int_ndcg} vs {m_int_ndcg}")
    if synth_rmse is not None and m_synth_rmse is not None:
        if isinstance(m_synth_rmse, (int, float)):
            if abs(synth_rmse - m_synth_rmse) > 1e-6:
                diffs.append(f"synth_rmse: {synth_rmse} vs {m_synth_rmse}")
    if llm_rmse is not None and m_llm_rmse is not None:
        if isinstance(m_llm_rmse, (int, float)):
            if abs(llm_rmse - m_llm_rmse) > 1e-6:
                diffs.append(f"llm_rmse: {llm_rmse} vs {m_llm_rmse}")
                
    if diffs:
        print(f"[{exp_id}] MISMATCHES FOUND:")
        for d in diffs:
            print(f"  - {d}")
    else:
        print(f"[{exp_id}] OK - perfect match across core metrics.")

print("\nAudit completed.")
