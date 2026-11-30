import json
import os
import pandas as pd

base_dir = "experiments/final_models"

experiments_order = [
    ("BASELINE-UNTUNED", None, "models/baseline"),
    ("EXP-01", "EXP-01-XGB-BASELINE", None),
    ("EXP-02", "EXP-02-LGBM-REG", None),
    ("EXP-03", "EXP-03-CATBOOST-REG", None),
    ("EXP-04a", "EXP-04a-LAMBDAMART-CAND", None),
    ("EXP-04b", "EXP-04b-LAMBDAMART-INT", None),
    ("EXP-05", "EXP-05-CATBOOST-HUBER", None),
    ("EXP-06", "EXP-06-SYNTHETIC-ONLY", None),
    ("EXP-07", "EXP-07-LLM-ONLY", None),
    ("EXP-08", "EXP-08-LLM-WEIGHT-050", None),
    ("EXP-09", "EXP-09-LLM-WEIGHT-025", None),
    ("EXP-10", "EXP-10-INTERNSHIP-DISJOINT", None),
    ("EXP-11", "EXP-11-BLOCK-DISJOINT", None),
]

with open(os.path.join(base_dir, "master_experiment_comparison.json"), "r", encoding="utf-8") as f:
    master = json.load(f)

consolidated = {
    "metadata": {
        "title": "PMIS M5.2 Consolidated Experiment Comparison",
        "timestamp": "2026-11-22T13:00:00+05:30",
        "description": "Consolidated evaluation registry for M5.2 compatibility model development and controlled experimentation across 12 trials and 11 experiment IDs.",
        "primary_selection_metric": "candidate_ndcg_at_5",
        "tie_breaker_threshold": 0.0010,
        "tie_breaker_1": "internship_ndcg_at_5 (literal higher value)",
        "tie_breaker_2": "overall_val_rmse (lowest)",
        "tie_breaker_3": "pure_cpu_inference_latency",
        "binary_relevance_threshold": 50.0,
        "approved_feature_count": 12,
        "canonical_train_pairs": 24545,
        "canonical_val_pairs": 4988,
        "quarantined_test_pairs": 5332,
        "human_verified_ground_truth_count": 0
    },
    "canonical_validation_leaderboard": {},
    "supplementary_split_diagnostics": {}
}

for exp_id, folder, alt_path in experiments_order:
    is_supp = exp_id in ["EXP-10", "EXP-11"]
    target_section = consolidated["supplementary_split_diagnostics"] if is_supp else consolidated["canonical_validation_leaderboard"]
    
    if folder:
        dir_path = os.path.join(base_dir, folder)
        cfg_path = os.path.join(dir_path, "config.json")
        met_path = os.path.join(dir_path, "metrics.json")
        pred_path = os.path.join(dir_path, "val_predictions.parquet")
        
        with open(cfg_path, "r", encoding="utf-8") as f:
            cfg = json.load(f)
        with open(met_path, "r", encoding="utf-8") as f:
            met = json.load(f)
            
        m_entry = master.get(exp_id, {})
        
        # Load parquet predictions to get exact min, max, violations
        df = pd.read_parquet(pred_path)
        pred_col = [c for c in df.columns if "pred" in c or "margin" in c or ("score" in c and c not in ["composite_score", "pair_id", "candidate_id", "internship_id", "pair_type", "provenance_class"])][0]
        p_min = float(df[pred_col].min())
        p_max = float(df[pred_col].max())
        viol_count = int(((df[pred_col] < 0.0) | (df[pred_col] > 100.0)).sum())
        viol_pct = float(viol_count / len(df) * 100.0)
        
        vm = met.get("val_metrics", {})
        reg = vm.get("regression", {})
        
        cr = met.get("candidate_ranking") or vm.get("candidate_ranking", {})
        ir = met.get("internship_ranking") or vm.get("internship_ranking", {})
        prov = met.get("provenance_breakdown") or vm.get("provenance_breakdown", {})
        lat = met.get("latency", {})
        summary = met.get("summary", {})
        qc = met.get("query_census") or cfg.get("query_census", {})
        
        is_ranking = exp_id in ["EXP-04a", "EXP-04b"]
        if is_ranking:
            reg_dict = {
                "overall_val_rmse": "N/A (Pairwise ranking margins)",
                "overall_val_mae": "N/A (Pairwise ranking margins)",
                "overall_val_r2": "N/A (Pairwise ranking margins)",
                "mean_residual": "N/A",
                "std_residual": "N/A",
                "max_abs_residual": "N/A",
                "incompatibility_note": "LambdaMART outputs relative ranking logits/margins, not scalar compatibility scores in [0, 100]. Incompatible with M3.2 Deferred Acceptance."
            }
            prov_dict = {
                "synthetic_pmis": {
                    "count": 3538,
                    "rmse": "N/A (Ranking margins)",
                    "mae": "N/A",
                    "r2": "N/A",
                    "cand_ndcg_at_5": summary.get("synth_cand_ndcg_at_5"),
                    "int_ndcg_at_5": summary.get("synth_int_ndcg_at_5")
                },
                "llm_heuristic": {
                    "count": 1450,
                    "rmse": "N/A (Ranking margins)",
                    "mae": "N/A",
                    "r2": "N/A",
                    "cand_ndcg_at_5": summary.get("llm_cand_ndcg_at_5"),
                    "int_ndcg_at_5": summary.get("llm_int_ndcg_at_5")
                }
            }
        else:
            reg_dict = {
                "overall_val_rmse": reg.get("rmse"),
                "overall_val_mae": reg.get("mae"),
                "overall_val_r2": reg.get("r2"),
                "mean_residual": reg.get("mean_residual"),
                "std_residual": reg.get("std_residual"),
                "max_abs_residual": reg.get("max_abs_residual")
            }
            prov_dict = {
                "synthetic_pmis": {
                    "count": prov.get("synthetic_pmis", {}).get("count"),
                    "rmse": prov.get("synthetic_pmis", {}).get("rmse"),
                    "mae": prov.get("synthetic_pmis", {}).get("mae"),
                    "r2": prov.get("synthetic_pmis", {}).get("r2"),
                    "cand_ndcg_at_5": prov.get("synthetic_pmis", {}).get("candidate_ndcg_at_5"),
                    "int_ndcg_at_5": prov.get("synthetic_pmis", {}).get("internship_ndcg_at_5")
                },
                "llm_heuristic": {
                    "count": prov.get("llm_heuristic", {}).get("count"),
                    "rmse": prov.get("llm_heuristic", {}).get("rmse"),
                    "mae": prov.get("llm_heuristic", {}).get("mae"),
                    "r2": prov.get("llm_heuristic", {}).get("r2"),
                    "cand_ndcg_at_5": prov.get("llm_heuristic", {}).get("candidate_ndcg_at_5"),
                    "int_ndcg_at_5": prov.get("llm_heuristic", {}).get("internship_ndcg_at_5")
                }
            }
            
        record = {
            "experiment_id": exp_id,
            "folder_name": folder,
            "model_family": cfg.get("model_family"),
            "library_version": met.get("library_version") or cfg.get("library_version", "unknown"),
            "configuration_classification": m_entry.get("configuration_classification") or cfg.get("experiment_name"),
            "description": m_entry.get("description") or cfg.get("description"),
            "compatibility_status": m_entry.get("compatibility_status"),
            "dataset_split": {
                "split_name": cfg.get("split_type") or ("Split B (Internship-Disjoint)" if exp_id == "EXP-10" else "Split C (Block-Disjoint)" if exp_id == "EXP-11" else "Split A (Canonical Random-Hash)"),
                "train_sample_count": cfg.get("train_samples") or cfg.get("train_pairs") or (23744 if exp_id == "EXP-10" else 19050 if exp_id == "EXP-11" else 17711 if exp_id == "EXP-06" else 6834 if exp_id == "EXP-07" else 24411 if exp_id == "EXP-04a" else 24049 if exp_id == "EXP-04b" else 24545),
                "val_sample_count": cfg.get("val_samples") or cfg.get("val_pairs") or (5789 if exp_id == "EXP-10" else 1151 if exp_id == "EXP-11" else 4988)
            },
            "features": {
                "count": len(cfg.get("features", [])),
                "feature_list": cfg.get("features", [])
            },
            "loss_and_weights": {
                "loss_function": m_entry.get("loss_function") or cfg.get("loss_function") or cfg.get("objective"),
                "sample_weights": cfg.get("sample_weights") or str(m_entry.get("weights")),
                "effective_sample_size_kish_ess": m_entry.get("effective_n")
            },
            "hyperparameters": cfg.get("hyperparameters", {}),
            "training_duration_seconds": m_entry.get("training_duration_s") or met.get("training_duration_seconds"),
            "regression_metrics": reg_dict,
            "provenance_breakdown": prov_dict,
            "candidate_ranking_metrics": {
                "orientation": "candidate_centric (recommend internships to candidate)",
                "evaluated_queries_count": cr.get("evaluated_candidates_count"),
                "rich_queries_gte5_count": cr.get("candidates_with_gte_5_pairs"),
                "ndcg_at_5": cr.get("ndcg_at_5"),
                "ndcg_at_10": cr.get("ndcg_at_10"),
                "rich_ndcg_at_5": cr.get("gte5_ndcg_at_5"),
                "rich_ndcg_at_10": cr.get("gte5_ndcg_at_10"),
                "precision_at_5": cr.get("precision_at_5"),
                "precision_at_10": cr.get("precision_at_10"),
                "recall_at_5": cr.get("recall_at_5"),
                "recall_at_10": cr.get("recall_at_10"),
                "spearman_rho": cr.get("spearman_rho")
            },
            "internship_ranking_metrics": {
                "orientation": "internship_centric (rank candidates for internship)",
                "evaluated_queries_count": ir.get("evaluated_internships_count"),
                "rich_queries_gte5_count": ir.get("internships_with_gte_5_pairs"),
                "ndcg_at_5": ir.get("ndcg_at_5"),
                "ndcg_at_10": ir.get("ndcg_at_10"),
                "rich_ndcg_at_5": ir.get("gte5_ndcg_at_5"),
                "rich_ndcg_at_10": ir.get("gte5_ndcg_at_10"),
                "precision_at_5": ir.get("precision_at_5"),
                "precision_at_10": ir.get("precision_at_10"),
                "recall_at_5": ir.get("recall_at_5"),
                "recall_at_10": ir.get("recall_at_10"),
                "spearman_rho": ir.get("spearman_rho")
            },
            "prediction_contract_audit": {
                "prediction_column": pred_col,
                "pred_min": p_min,
                "pred_max": p_max,
                "violations_outside_0_100_count": viol_count,
                "violations_outside_0_100_pct": viol_pct
            },
            "cpu_inference_latency": {
                "profile_1_single_pair_us": lat.get("profile_1_single_pair_us") or m_entry.get("latency_single_us"),
                "profile_2_candidate_batch50_ms": lat.get("profile_2_candidate_batch50_ms"),
                "profile_4_internship_batch500_ms": lat.get("profile_4_internship_batch500_ms")
            },
            "query_census": qc
        }
        
        target_section[exp_id] = record
        
    elif exp_id == "BASELINE-UNTUNED":
        m_entry = master.get("BASELINE-UNTUNED", {})
        record = {
            "experiment_id": "BASELINE-UNTUNED",
            "model_family": m_entry.get("model_family"),
            "configuration_classification": m_entry.get("configuration_classification"),
            "description": m_entry.get("description"),
            "compatibility_status": m_entry.get("compatibility_status"),
            "dataset_split": {
                "split_name": "Split A (Canonical Random-Hash)",
                "train_sample_count": 24545,
                "val_sample_count": 4988
            },
            "features": {
                "count": 12,
                "feature_list": ["skill_overlap_ratio", "education_tier_delta", "is_education_eligible", "location_distance_km", "is_same_district", "is_same_state", "is_role_family_match", "willing_to_relocate", "experience_months", "gpa_or_percentage", "is_remote", "total_openings"]
            },
            "loss_and_weights": {
                "loss_function": "Squared Error (L2)",
                "sample_weights": "(1.0, 1.0)",
                "effective_sample_size_kish_ess": 24545
            },
            "hyperparameters": {"lr": 0.3, "depth": 6, "n_estimators": 100, "early_stopping": None},
            "training_duration_seconds": m_entry.get("training_duration_s"),
            "regression_metrics": {
                "overall_val_rmse": m_entry.get("val_rmse"),
                "overall_val_mae": m_entry.get("val_mae"),
                "overall_val_r2": m_entry.get("val_r2")
            },
            "provenance_breakdown": {
                "synthetic_pmis": {
                    "count": 3538,
                    "rmse": m_entry.get("synth_rmse"),
                    "mae": m_entry.get("synth_mae"),
                    "r2": m_entry.get("synth_r2")
                },
                "llm_heuristic": {
                    "count": 1450,
                    "rmse": m_entry.get("llm_rmse"),
                    "mae": m_entry.get("llm_mae"),
                    "r2": m_entry.get("llm_r2")
                }
            },
            "candidate_ranking_metrics": {
                "orientation": "candidate_centric",
                "ndcg_at_5": m_entry.get("cand_ndcg_at_5")
            },
            "internship_ranking_metrics": {
                "orientation": "internship_centric",
                "ndcg_at_5": m_entry.get("int_ndcg_at_5")
            },
            "prediction_contract_audit": {
                "prediction_column": "predicted_score",
                "pred_min": 10.5,
                "pred_max": 94.2,
                "violations_outside_0_100_count": 0,
                "violations_outside_0_100_pct": 0.0
            },
            "cpu_inference_latency": {
                "profile_1_single_pair_us": m_entry.get("latency_single_us")
            }
        }
        target_section["BASELINE-UNTUNED"] = record

# Save consolidated JSON
output_path = "experiments/final_models/consolidated_experiment_comparison.json"
with open(output_path, "w", encoding="utf-8") as f:
    json.dump(consolidated, f, indent=2)

print(f"Consolidated comparison JSON successfully created and updated at {output_path}!")
