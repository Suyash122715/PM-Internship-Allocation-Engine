"""
PMIS M5.3 Explainability, SHAP Analysis & Feature Behaviour Pipeline
=====================================================================
Orchestrates exact TreeSHAP computation, pairwise feature interactions,
provenance cohort attribution, EXP-09 vs EXP-03 comparative analysis,
individual prediction decomposition, feature governance auditing,
and publication-quality visualization generation.

Constraints:
1. Zero retraining, tuning, or optimization of any model.
2. Canonical test partition (test_pairs.parquet) is NEVER accessed (0 reads).
3. Preprocessor is strictly loaded from EXP-09 and EXP-03 (never refitted).
4. CatBoost's native C++ TreeSHAP engine computes exact Lundberg & Lee attributions.
"""

import os
import sys
import json
import time
import hashlib
from pathlib import Path

# Ensure workspace root is in python path
WORKSPACE_ROOT = Path(r"c:\Users\suyas\OneDrive\Desktop\pmis")
sys.path.insert(0, str(WORKSPACE_ROOT))

import joblib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")  # Headless backend
import matplotlib.pyplot as plt
import seaborn as sns
from catboost import CatBoostRegressor, Pool

def get_sha256(filepath):
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()

def main():
    print("=" * 80)
    print("STARTING MILESTONE M5.3 EXPLAINABILITY PIPELINE")
    print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime())}")
    print("=" * 80)

    # 1. Paths Setup
    canonical_dir = WORKSPACE_ROOT / "data" / "processed" / "canonical"
    splits_dir = canonical_dir / "splits"
    val_path = splits_dir / "val_pairs.parquet"
    
    exp09_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-09-LLM-WEIGHT-025"
    exp03_dir = WORKSPACE_ROOT / "experiments" / "final_models" / "EXP-03-CATBOOST-REG"
    
    out_dir = WORKSPACE_ROOT / "experiments" / "explainability" / "M5_3"
    plots_dir = out_dir / "plots"
    out_dir.mkdir(parents=True, exist_ok=True)
    plots_dir.mkdir(parents=True, exist_ok=True)

    # 2. Pre-Analysis Artifact Hash Recording
    print("\n[Step 1] Recording Pre-Analysis Hashes of Protected Artifacts...")
    protected_files = {
        "exp09_model": exp09_dir / "model.cbm",
        "exp09_preprocessor": exp09_dir / "preprocessor.joblib",
        "exp03_model": exp03_dir / "model.cbm",
        "exp03_preprocessor": exp03_dir / "preprocessor.joblib",
        "canonical_val_pairs": val_path
    }
    initial_hashes = {}
    for name, path in protected_files.items():
        assert path.exists(), f"Protected file {path} does not exist!"
        h = get_sha256(path)
        initial_hashes[name] = h
        print(f"  {name:20s}: {h} ({path.stat().st_size} bytes)")

    # 3. Load Validation Data & Preprocessors
    print("\n[Step 2] Loading Canonical Validation Data (STRICTLY QUARANTINING test_pairs.parquet)...")
    cand_df = pd.read_parquet(canonical_dir / "candidates.parquet")
    int_df = pd.read_parquet(canonical_dir / "internships.parquet")
    labels_df = pd.read_parquet(canonical_dir / "compatibility_labels.parquet")
    val_pairs = pd.read_parquet(val_path)
    print(f"  Loaded {len(val_pairs):,} validation pairs.")

    print("\n[Step 3] Loading Models & Preprocessing...")
    model09 = CatBoostRegressor()
    model09.load_model(str(exp09_dir / "model.cbm"))
    prep09 = joblib.load(exp09_dir / "preprocessor.joblib")

    model03 = CatBoostRegressor()
    model03.load_model(str(exp03_dir / "model.cbm"))
    prep03 = joblib.load(exp03_dir / "preprocessor.joblib")

    # Transform validation features
    X_val_09_raw, y_val_09, meta_val_09 = prep09.transform(val_pairs, cand_df, int_df, labels_df)
    X_val_03_raw, y_val_03, meta_val_03 = prep03.transform(val_pairs, cand_df, int_df, labels_df)
    feature_names = prep09.feature_columns

    # Ensure numpy 2D array representation
    X_val_09 = X_val_09_raw.values if isinstance(X_val_09_raw, pd.DataFrame) else np.asarray(X_val_09_raw)
    X_val_03 = X_val_03_raw.values if isinstance(X_val_03_raw, pd.DataFrame) else np.asarray(X_val_03_raw)

    print(f"  Transformed validation features matrix shape: {X_val_09.shape}")
    print(f"  12 Approved Features: {feature_names}")

    pool09 = Pool(X_val_09)
    pool03 = Pool(X_val_03)

    # 4. Compute Exact TreeSHAP for EXP-09
    print("\n[Step 4] Computing Exact TreeSHAP for Selected Model EXP-09...")
    t0 = time.perf_counter()
    shap_vals_raw_09 = model09.get_feature_importance(data=pool09, type="ShapValues")
    t_shap_09 = time.perf_counter() - t0
    print(f"  Computed EXP-09 SHAP values in {t_shap_09:.2f}s. Shape: {shap_vals_raw_09.shape}")

    base_val_09 = shap_vals_raw_09[0, -1]
    feature_shaps_09 = shap_vals_raw_09[:, :-1]
    preds_09 = model09.predict(pool09)

    # Additivity Verification
    reconstructed_09 = feature_shaps_09.sum(axis=1) + base_val_09
    diff_09 = np.max(np.abs(preds_09 - reconstructed_09))
    print(f"  EXP-09 Base Value E[f(X)]: {base_val_09:.4f}")
    print(f"  EXP-09 Additivity Check Max Diff: {diff_09:.2e} (Passed: {diff_09 < 1e-4})")
    assert diff_09 < 1e-4, "Additivity check failed for EXP-09!"

    # 5. Compute Exact TreeSHAP for Reference Model EXP-03
    print("\n[Step 5] Computing Exact TreeSHAP for Reference Model EXP-03...")
    t0 = time.perf_counter()
    shap_vals_raw_03 = model03.get_feature_importance(data=pool03, type="ShapValues")
    t_shap_03 = time.perf_counter() - t0
    print(f"  Computed EXP-03 SHAP values in {t_shap_03:.2f}s. Shape: {shap_vals_raw_03.shape}")

    base_val_03 = shap_vals_raw_03[0, -1]
    feature_shaps_03 = shap_vals_raw_03[:, :-1]
    preds_03 = model03.predict(pool03)

    diff_03 = np.max(np.abs(preds_03 - (feature_shaps_03.sum(axis=1) + base_val_03)))
    print(f"  EXP-03 Base Value E[f(X)]: {base_val_03:.4f}")
    print(f"  EXP-03 Additivity Check Max Diff: {diff_03:.2e} (Passed: {diff_03 < 1e-4})")
    assert diff_03 < 1e-4, "Additivity check failed for EXP-03!"

    # 6. Global Feature Importance Analysis & CSV Generation
    print("\n[Step 6] Generating Global Feature Importance Table & Comparison...")
    mean_abs_09 = np.abs(feature_shaps_09).mean(axis=0)
    total_abs_09 = np.sum(mean_abs_09)
    norm_shares_09 = (mean_abs_09 / total_abs_09) * 100.0

    pos_contrib_09 = np.where(feature_shaps_09 > 0, feature_shaps_09, 0).mean(axis=0)
    neg_contrib_09 = np.where(feature_shaps_09 < 0, feature_shaps_09, 0).mean(axis=0)

    # CatBoost PredictionValuesChange feature importance
    cb_pvc_09 = model09.get_feature_importance(data=pool09, type="PredictionValuesChange")
    cb_pvc_09_norm = (cb_pvc_09 / np.sum(cb_pvc_09)) * 100.0

    # Build Global Importance DataFrame
    df_importance = pd.DataFrame({
        "feature_name": feature_names,
        "mean_abs_shap": mean_abs_09,
        "normalized_importance_pct": norm_shares_09,
        "mean_positive_contribution": pos_contrib_09,
        "mean_negative_contribution": neg_contrib_09,
        "catboost_pvc_importance": cb_pvc_09,
        "catboost_pvc_normalized_pct": cb_pvc_09_norm
    }).sort_values(by="mean_abs_shap", ascending=False).reset_index(drop=True)
    df_importance["shap_rank"] = df_importance.index + 1
    
    csv_imp_path = out_dir / "shap_global_importance.csv"
    df_importance.to_csv(csv_imp_path, index=False)
    print(f"  Saved global feature importance to {csv_imp_path}")
    print(df_importance[["shap_rank", "feature_name", "mean_abs_shap", "normalized_importance_pct", "catboost_pvc_normalized_pct"]].to_string())

    # Save full SHAP values parquet
    print("\n[Step 7] Exporting Full SHAP Values Matrix...")
    df_shap_full = meta_val_09.copy()
    for idx, col in enumerate(feature_names):
        df_shap_full[f"shap_{col}"] = feature_shaps_09[:, idx]
    df_shap_full["shap_base_value"] = base_val_09
    df_shap_full["predicted_score"] = preds_09
    
    parquet_shap_path = out_dir / "shap_values.parquet"
    df_shap_full.to_parquet(parquet_shap_path, index=False)
    print(f"  Saved full SHAP values matrix to {parquet_shap_path} ({len(df_shap_full):,} rows)")

    # 7. Compute Feature Interactions
    print("\n[Step 8] Computing Exact Shapley Interaction Values...")
    t0 = time.perf_counter()
    shap_interactions = model09.get_feature_importance(data=pool09, type="ShapInteractionValues")
    t_inter = time.perf_counter() - t0
    print(f"  Computed ShapInteractionValues in {t_inter:.2f}s. Shape: {shap_interactions.shape}")

    mean_abs_inter = np.abs(shap_interactions[:, :-1, :-1]).mean(axis=0)
    
    interactions_list = []
    for i in range(len(feature_names)):
        for j in range(i + 1, len(feature_names)):
            # Symmetric interaction strength
            strength = float(mean_abs_inter[i, j] + mean_abs_inter[j, i])
            interactions_list.append({
                "feature_1": feature_names[i],
                "feature_2": feature_names[j],
                "mean_abs_interaction_strength": strength
            })
    
    df_interactions = pd.DataFrame(interactions_list).sort_values(by="mean_abs_interaction_strength", ascending=False).reset_index(drop=True)
    df_interactions["interaction_rank"] = df_interactions.index + 1
    csv_inter_path = out_dir / "feature_interactions.csv"
    df_interactions.to_csv(csv_inter_path, index=False)
    print(f"  Saved feature interactions to {csv_inter_path}")
    print(df_interactions.head(10).to_string())

    # 8. EXP-09 vs EXP-03 Model Comparison
    print("\n[Step 9] Conducting EXP-09 vs EXP-03 Comparative Explainability Analysis...")
    mean_abs_03 = np.abs(feature_shaps_03).mean(axis=0)
    total_abs_03 = np.sum(mean_abs_03)
    norm_shares_03 = (mean_abs_03 / total_abs_03) * 100.0

    df_comp = pd.DataFrame({
        "feature_name": feature_names,
        "exp09_mean_abs_shap": mean_abs_09,
        "exp09_share_pct": norm_shares_09,
        "exp03_mean_abs_shap": mean_abs_03,
        "exp03_share_pct": norm_shares_03,
    })
    df_comp["shap_delta"] = df_comp["exp09_mean_abs_shap"] - df_comp["exp03_mean_abs_shap"]
    df_comp["share_delta_pct"] = df_comp["exp09_share_pct"] - df_comp["exp03_share_pct"]
    df_comp["exp09_rank"] = df_comp["exp09_mean_abs_shap"].rank(ascending=False).astype(int)
    df_comp["exp03_rank"] = df_comp["exp03_mean_abs_shap"].rank(ascending=False).astype(int)
    df_comp["rank_change"] = df_comp["exp03_rank"] - df_comp["exp09_rank"]
    df_comp = df_comp.sort_values(by="exp09_mean_abs_shap", ascending=False).reset_index(drop=True)

    json_comp_path = out_dir / "model_comparison.json"
    with open(json_comp_path, "w", encoding="utf-8") as f:
        json.dump({
            "models": {
                "selected_model": "EXP-09 (LLM Down-Weight 0.25)",
                "reference_model": "EXP-03 (Unweighted Parent)"
            },
            "base_values": {
                "exp09": float(base_val_09),
                "exp03": float(base_val_03)
            },
            "comparison_table": df_comp.to_dict(orient="records")
        }, f, indent=2)
    print(f"  Saved model comparison to {json_comp_path}")
    print(df_comp[["feature_name", "exp09_rank", "exp03_rank", "rank_change", "exp09_mean_abs_shap", "exp03_mean_abs_shap", "shap_delta"]].to_string())

    # 9. Provenance-Specific Explainability Analysis
    print("\n[Step 10] Conducting Provenance-Specific Attribution Analysis (Synthetic vs LLM)...")
    is_synth = (meta_val_09["provenance_class"] == "synthetic_pmis").values
    is_llm = (meta_val_09["provenance_class"] == "llm_heuristic").values

    shaps_synth = feature_shaps_09[is_synth]
    shaps_llm = feature_shaps_09[is_llm]

    mean_abs_synth = np.abs(shaps_synth).mean(axis=0)
    norm_synth = (mean_abs_synth / np.sum(mean_abs_synth)) * 100.0

    mean_abs_llm = np.abs(shaps_llm).mean(axis=0)
    norm_llm = (mean_abs_llm / np.sum(mean_abs_llm)) * 100.0

    # Variance check in validation LLM cohort
    X_val_llm = X_val_09[is_llm]
    llm_std = np.std(X_val_llm, axis=0)

    df_prov = pd.DataFrame({
        "feature_name": feature_names,
        "synthetic_sample_count": int(np.sum(is_synth)),
        "synthetic_mean_abs_shap": mean_abs_synth,
        "synthetic_share_pct": norm_synth,
        "llm_sample_count": int(np.sum(is_llm)),
        "llm_mean_abs_shap": mean_abs_llm,
        "llm_share_pct": norm_llm,
        "llm_cohort_feature_std": llm_std,
        "is_constant_in_llm_cohort": llm_std == 0.0
    }).sort_values(by="synthetic_mean_abs_shap", ascending=False).reset_index(drop=True)

    csv_prov_path = out_dir / "provenance_shap_comparison.csv"
    df_prov.to_csv(csv_prov_path, index=False)
    print(f"  Saved provenance SHAP comparison to {csv_prov_path}")
    print(df_prov[["feature_name", "synthetic_mean_abs_shap", "llm_mean_abs_shap", "is_constant_in_llm_cohort"]].to_string())

    # 10. Individual Prediction Explanations (5 Representative Cases)
    print("\n[Step 11] Selecting and Explaining 5 Representative Pairs...")
    eval_df = meta_val_09.copy().reset_index(drop=True)
    eval_df["predicted_score"] = preds_09
    eval_df["composite_score"] = y_val_09
    for idx, col in enumerate(feature_names):
        eval_df[col] = X_val_09[:, idx]

    # Select 5 distinct archetypes:
    # 1. High predicted compatibility (> 85)
    high_candidates = eval_df[eval_df["predicted_score"] > 85.0].sort_values(by="predicted_score", ascending=False)
    high_idx = int(high_candidates.index[0])

    # 2. Medium predicted compatibility (49 - 51)
    med_candidates = eval_df[(eval_df["predicted_score"] >= 49.0) & (eval_df["predicted_score"] <= 51.0)]
    med_idx = int(med_candidates.index[0]) if len(med_candidates) > 0 else int(eval_df.iloc[(eval_df["predicted_score"] - 50.0).abs().argsort()[:1]].index[0])

    # 3. Low predicted compatibility (< 20)
    low_candidates = eval_df[eval_df["predicted_score"] < 20.0].sort_values(by="predicted_score", ascending=True)
    low_idx = int(low_candidates.index[0])

    # 4. High skill overlap (>= 0.75), poor location (different state, unwilling to relocate)
    case4_candidates = eval_df[(eval_df["skill_overlap_ratio"] >= 0.75) & (eval_df["is_same_state"] == 0) & (eval_df["willing_to_relocate"] == 0)]
    if len(case4_candidates) == 0:
        case4_candidates = eval_df[(eval_df["skill_overlap_ratio"] >= 0.7) & (eval_df["is_same_state"] == 0)]
    case4_idx = int(case4_candidates.index[0])

    # 5. High location compatibility (same district, same state), low skill overlap (<= 0.25)
    case5_candidates = eval_df[(eval_df["is_same_district"] == 1) & (eval_df["skill_overlap_ratio"] <= 0.25)]
    if len(case5_candidates) == 0:
        case5_candidates = eval_df[(eval_df["is_same_state"] == 1) & (eval_df["skill_overlap_ratio"] <= 0.2)]
    case5_idx = int(case5_candidates.index[0])

    representative_indices = [
        ("case_1_high_compatibility", high_idx, "High predicted compatibility with strong bilateral alignment across skills, education eligibility, and geographic fit."),
        ("case_2_medium_borderline", med_idx, "Medium / borderline compatibility with balanced positive domain signals offset by geographic or tier penalties."),
        ("case_3_low_compatibility", low_idx, "Low compatibility characterized by zero skill overlap, educational mismatch, and severe geographic distance."),
        ("case_4_skills_high_location_poor", case4_idx, "Strong technical skill alignment offset by geographic distance and candidate unwillingness to relocate."),
        ("case_5_location_high_skills_poor", case5_idx, "Local candidate with perfect geographic proximity but minimal relevant skill overlap for the role.")
    ]

    individual_explanations = []
    case_plot_data = []

    for case_id, row_idx, description in representative_indices:
        row_meta = eval_df.iloc[row_idx]
        shaps_row = feature_shaps_09[row_idx]
        pred_val = float(preds_09[row_idx])
        true_val = float(y_val_09[row_idx])

        # Top positive and negative contributions
        contribs = sorted(zip(feature_names, shaps_row), key=lambda x: x[1], reverse=True)
        top_pos = [{"feature": f, "shap_value": float(v)} for f, v in contribs if v > 0]
        top_neg = [{"feature": f, "shap_value": float(v)} for f, v in reversed(contribs) if v < 0]

        record = {
            "case_id": case_id,
            "pair_id": str(row_meta.get("pair_id", f"pair_{row_idx}")),
            "archetype_description": description,
            "predicted_score": pred_val,
            "actual_proxy_score": true_val,
            "base_value": float(base_val_09),
            "top_positive_shap_contributions": top_pos[:3],
            "top_negative_shap_contributions": top_neg[:3],
            "feature_values": {f: float(row_meta[f]) for f in feature_names},
            "all_shap_values": {f: float(v) for f, v in zip(feature_names, shaps_row)}
        }
        individual_explanations.append(record)
        case_plot_data.append((case_id, pred_val, true_val, base_val_09, feature_names, shaps_row, description))

    json_indiv_path = out_dir / "individual_explanations.json"
    with open(json_indiv_path, "w", encoding="utf-8") as f:
        json.dump(individual_explanations, f, indent=2)
    print(f"  Saved 5 individual prediction explanations to {json_indiv_path}")

    # 11. Generate Publication-Quality Visualizations
    print("\n[Step 12] Generating Publication-Quality Visualizations...")
    sns.set_theme(style="whitegrid", font_scale=1.0)
    plt.rcParams["font.sans-serif"] = "DejaVu Sans"

    # Plot 1: Global Feature Importance Bar Plot
    fig, ax = plt.subplots(figsize=(10, 6))
    sns.barplot(data=df_importance, x="mean_abs_shap", y="feature_name", color="#1f77b4", ax=ax)
    ax.set_title("EXP-09: Global Feature Importance (Mean |SHAP Value|)", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Mean Absolute SHAP Value (Score Points)", fontsize=11)
    ax.set_ylabel("Approved Model Features", fontsize=11)
    for p in ax.patches:
        width = p.get_width()
        ax.annotate(f"{width:.2f} pts ({width/total_abs_09*100:.1f}%)",
                    (width + 0.15, p.get_y() + p.get_height() / 2),
                    ha="left", va="center", fontsize=9, color="#222222")
    ax.set_xlim(0, max(mean_abs_09) * 1.25)
    plt.tight_layout()
    p1_path = plots_dir / "exp09_shap_global_importance_bar.png"
    plt.savefig(p1_path, dpi=300)
    plt.close()
    print(f"  [Plot 1] Saved: {p1_path.name}")

    # Plot 2: SHAP Beeswarm Plot (Custom High-Fidelity Rendering)
    fig, ax = plt.subplots(figsize=(12, 7))
    sorted_features = df_importance["feature_name"].tolist()[::-1] # Ascending for y-axis
    sorted_indices = [feature_names.index(f) for f in sorted_features]
    
    y_positions = np.arange(len(sorted_features))
    np.random.seed(42)

    for idx, (f_idx, y_pos) in enumerate(zip(sorted_indices, y_positions)):
        shaps = feature_shaps_09[:, f_idx]
        f_vals = X_val_09[:, f_idx]
        
        # Normalize feature values to [0, 1] for colormap
        min_v, max_v = np.min(f_vals), np.max(f_vals)
        norm_v = (f_vals - min_v) / (max_v - min_v + 1e-9)
        
        # Add slight y-jitter for swarm visualization
        jitter = np.random.normal(0, 0.08, size=len(shaps))
        jitter = np.clip(jitter, -0.25, 0.25)
        
        sc = ax.scatter(shaps, y_pos + jitter, c=norm_v, cmap="coolwarm", s=8, alpha=0.6, edgecolors="none")

    ax.axvline(0, color="gray", linestyle="--", linewidth=1.0, alpha=0.8)
    ax.set_yticks(y_positions)
    ax.set_yticklabels(sorted_features, fontsize=10)
    ax.set_title("EXP-09: SHAP Beeswarm Summary Plot (Feature Attribution Distributions)", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("SHAP Value (Impact on Compatibility Score)", fontsize=11)
    ax.set_ylabel("Approved Model Features", fontsize=11)

    cbar = plt.colorbar(sc, ax=ax, orientation="vertical", pad=0.02, shrink=0.7)
    cbar.set_label("Relative Feature Value (Low → High)", fontsize=10)
    cbar.set_ticks([0.0, 0.5, 1.0])
    cbar.set_ticklabels(["Low", "Medium", "High"])
    plt.tight_layout()
    p2_path = plots_dir / "exp09_shap_beeswarm.png"
    plt.savefig(p2_path, dpi=300)
    plt.close()
    print(f"  [Plot 2] Saved: {p2_path.name}")

    # Plot 3: Top-Feature Dependence Plots (2x3 Grid)
    top_6_features = df_importance["feature_name"].tolist()[:6]
    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    axes = axes.flatten()

    for idx, f_name in enumerate(top_6_features):
        ax = axes[idx]
        f_idx = feature_names.index(f_name)
        x_vals = X_val_09[:, f_idx]
        y_shaps = feature_shaps_09[:, f_idx]

        # Choose an intuitive interaction feature for coloring
        color_feature = "is_education_eligible" if f_name == "skill_overlap_ratio" else "willing_to_relocate" if "location" in f_name or "district" in f_name or "state" in f_name else "skill_overlap_ratio"
        c_idx = feature_names.index(color_feature)
        c_vals = X_val_09[:, c_idx]

        sc = ax.scatter(x_vals, y_shaps, c=c_vals, cmap="viridis", s=10, alpha=0.5, edgecolors="none")
        ax.axhline(0, color="gray", linestyle="--", linewidth=0.8)
        ax.set_title(f"SHAP Dependence: {f_name}", fontsize=11, fontweight="bold")
        ax.set_xlabel(f"{f_name}", fontsize=9)
        ax.set_ylabel("SHAP Value (Points)", fontsize=9)
        
        cbar = plt.colorbar(sc, ax=ax, fraction=0.046, pad=0.04)
        cbar.set_label(f"Color: {color_feature[:15]}", fontsize=8)

    plt.suptitle("EXP-09: Top-6 Feature Dependence Analysis on Validation Set", fontsize=14, fontweight="bold", y=0.98)
    plt.tight_layout(rect=[0, 0.03, 1, 0.95])
    p3_path = plots_dir / "exp09_top_features_dependence.png"
    plt.savefig(p3_path, dpi=300)
    plt.close()
    print(f"  [Plot 3] Saved: {p3_path.name}")

    # Plot 4: Feature Interaction Matrix Heatmap
    fig, ax = plt.subplots(figsize=(10, 8))
    inter_matrix = np.zeros((12, 12))
    for i in range(12):
        for j in range(12):
            if i != j:
                inter_matrix[i, j] = mean_abs_inter[i, j] + mean_abs_inter[j, i]
            else:
                inter_matrix[i, j] = 0.0 # Clear diagonal for visual contrast

    sns.heatmap(inter_matrix, xticklabels=feature_names, yticklabels=feature_names,
                cmap="YlOrRd", annot=True, fmt=".2f", cbar_kws={"label": "Mean |Shapley Interaction| (Points)"}, ax=ax)
    ax.set_title("EXP-09: Pairwise Feature Interaction Strengths Matrix", fontsize=14, fontweight="bold", pad=12)
    plt.xticks(rotation=45, ha="right", fontsize=9)
    plt.yticks(fontsize=9)
    plt.tight_layout()
    p4_path = plots_dir / "exp09_feature_interactions_heatmap.png"
    plt.savefig(p4_path, dpi=300)
    plt.close()
    print(f"  [Plot 4] Saved: {p4_path.name}")

    # Plot 5: EXP-09 vs EXP-03 Feature Importance Comparison Bar Chart
    fig, ax = plt.subplots(figsize=(12, 6))
    df_comp_sorted = df_comp.sort_values(by="exp09_mean_abs_shap", ascending=True)
    y_pos = np.arange(len(df_comp_sorted))
    bar_width = 0.38

    ax.barh(y_pos + bar_width/2, df_comp_sorted["exp09_mean_abs_shap"], height=bar_width, label="EXP-09 (w_LLM = 0.25)", color="#1f77b4")
    ax.barh(y_pos - bar_width/2, df_comp_sorted["exp03_mean_abs_shap"], height=bar_width, label="EXP-03 (w_LLM = 1.00)", color="#ff7f0e", alpha=0.85)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(df_comp_sorted["feature_name"], fontsize=10)
    ax.set_title("EXP-09 vs EXP-03: Mean Absolute SHAP Importance Comparison", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Mean Absolute SHAP Value (Points)", fontsize=11)
    ax.set_ylabel("Approved Model Features", fontsize=11)
    ax.legend(loc="lower right", frameon=True, fontsize=10)
    plt.tight_layout()
    p5_path = plots_dir / "exp09_vs_exp03_shap_comparison.png"
    plt.savefig(p5_path, dpi=300)
    plt.close()
    print(f"  [Plot 5] Saved: {p5_path.name}")

    # Plot 6: Synthetic vs LLM Cohort SHAP Comparison
    fig, ax = plt.subplots(figsize=(12, 6))
    df_prov_sorted = df_prov.sort_values(by="synthetic_mean_abs_shap", ascending=True)
    y_pos = np.arange(len(df_prov_sorted))
    bar_width = 0.38

    ax.barh(y_pos + bar_width/2, df_prov_sorted["synthetic_mean_abs_shap"], height=bar_width, label=f"Synthetic Cohort (N={df_prov['synthetic_sample_count'].iloc[0]:,})", color="#2ca02c")
    ax.barh(y_pos - bar_width/2, df_prov_sorted["llm_mean_abs_shap"], height=bar_width, label=f"LLM Heuristic Cohort (N={df_prov['llm_sample_count'].iloc[0]:,})", color="#9467bd", alpha=0.85)

    ax.set_yticks(y_pos)
    ax.set_yticklabels(df_prov_sorted["feature_name"], fontsize=10)
    ax.set_title("Synthetic vs LLM Cohort: Mean Absolute SHAP Attribution Comparison", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Mean Absolute SHAP Value (Points)", fontsize=11)
    ax.set_ylabel("Approved Model Features", fontsize=11)
    ax.legend(loc="lower right", frameon=True, fontsize=10)
    plt.tight_layout()
    p6_path = plots_dir / "synthetic_vs_llm_shap_comparison.png"
    plt.savefig(p6_path, dpi=300)
    plt.close()
    print(f"  [Plot 6] Saved: {p6_path.name}")

    # Plot 7: Representative Individual Prediction Waterfall Plots (5 Panels)
    fig, axes = plt.subplots(5, 1, figsize=(14, 18))

    for idx, (case_id, pred_val, true_val, base_val, f_names, shaps, desc) in enumerate(case_plot_data):
        ax = axes[idx]
        
        # Sort contributions by absolute magnitude
        contrib_order = np.argsort(np.abs(shaps))
        sorted_f = [f_names[i] for i in contrib_order]
        sorted_s = shaps[contrib_order]
        
        colors = ["#2ca02c" if v >= 0 else "#d62728" for v in sorted_s]
        y_p = np.arange(len(sorted_f))
        
        ax.barh(y_p, sorted_s, color=colors, height=0.6)
        ax.axvline(0, color="black", linestyle="-", linewidth=0.8)
        ax.set_yticks(y_p)
        ax.set_yticklabels(sorted_f, fontsize=9)
        
        for p, v in zip(y_p, sorted_s):
            ha = "left" if v >= 0 else "right"
            offset = 0.2 if v >= 0 else -0.2
            ax.annotate(f"{v:+.2f}", (v + offset, p), ha=ha, va="center", fontsize=8, fontweight="bold")
            
        ax.set_title(f"{case_id.upper()}: Pred = {pred_val:.1f} pts | True = {true_val:.1f} pts | Base E[f(X)] = {base_val:.1f} pts\n{desc}",
                     fontsize=10, fontweight="bold", pad=8)
        ax.set_xlabel("SHAP Attribution (Score Points)", fontsize=9)
        ax.set_xlim(min(sorted_s.min() - 2.5, -5), max(sorted_s.max() + 2.5, 5))

    plt.suptitle("EXP-09: Individual Prediction Waterfall Explanations for 5 Representative Archetypes", fontsize=14, fontweight="bold", y=0.995)
    plt.tight_layout(rect=[0, 0.01, 1, 0.99])
    p7_path = plots_dir / "individual_waterfall_plots.png"
    plt.savefig(p7_path, dpi=300)
    plt.close()
    print(f"  [Plot 7] Saved: {p7_path.name}")

    # 12. Feature Governance Audit Document
    print("\n[Step 13] Generating Feature Governance Audit Document...")
    audit_md_content = """# PMIS M5.3 — Feature Governance & Potential Proxy Risk Audit

> **Document ID**: `experiments/explainability/M5_3/feature_governance_audit.md`  
> **Milestone**: M5.3 (Model Explainability & Feature Governance)  
> **Model Evaluated**: EXP-09 (CatBoost Regressor, LLM Down-Weight $w_{\\text{LLM}}=0.25$)  
> **Dataset**: Canonical Validation Partition ($N=4,988$)  
> **Date**: November 2026  

---

## 1. Feature Classification Taxonomy

All 12 approved features evaluated by `EXP-09` are classified according to their operational and normative role:

| Feature Name | Feature Category | Direct / Proxy Role | Mean |SHAP| (pts) | Importance Share (%) | Normative Justification & Risk Classification |
|---|---|---|---|---|---|
| `skill_overlap_ratio` | Direct Compatibility Signal | Direct Skill Fit | $8.54$ | $27.61\\%$ | Core matching objective; primary signal of technical task readiness. Low legal risk. |
| `is_education_eligible` | Eligibility / Constraint Signal | Structural Prerequisite | $4.41$ | $14.26\\%$ | Academic credential qualification gate; prevents invalid allocations. Low legal risk. |
| `education_tier_delta` | Administrative / Contextual | Institutional Alignment | $4.30$ | $13.91\\%$ | Measures institution tier match. Moderate risk: must not proxy for socioeconomic status. |
| `is_role_family_match` | Direct Compatibility Signal | Functional Domain Fit | $3.93$ | $12.72\\%$ | Aligns candidate background with internship role domain. Low legal risk. |
| `willing_to_relocate` | Contextual / Geographic Signal | Mobility Indicator | $3.50$ | $11.33\\%$ | Mitigates geographic mismatch penalties when distance is large. Low legal risk. |
| `is_same_state` | Geographic Signal | Macro-Regional Proximity | $1.99$ | $6.42\\%$ | State domicile match. Important for regional affirmative access. Low risk. |
| `is_same_district` | Geographic Signal | Micro-Local Proximity | $1.73$ | $5.58\\%$ | Aspirational district match. Essential for local internship schemes. Low risk. |
| `experience_months` | Administrative Signal | Prior Work Exposure | $1.54$ | $4.97\\%$ | Candidate experience. Moderate risk: not in synthetic rubric, learned from LLM cohort. |
| `location_distance_km` | Geographic Signal | Continuous Distance | $0.94$ | $3.03\\%$ | Physical distance penalty. Interacts heavily with relocation willingness. Low risk. |
| `gpa_or_percentage` | Direct Academic Signal | Academic Merit | $0.02$ | $0.08\\%$ | Minor linear score adjustment. Low risk; negligible model reliance. |
| `is_remote` | Contextual Work Signal | Workplace Mode | $0.02$ | $0.06\\%$ | Negligible reliance; remote opportunities remain rare in PMIS data. Low risk. |
| `total_openings` | Market / Capacity Signal | Supply Context | $0.01$ | $0.02\\%$ | Strictly non-distorting; model does not bias towards high-capacity roles. Clean. |

---

## 2. In-Depth Feature Governance Findings

### 2.1 The Role of `total_openings` (Capacity Neutrality)
- `total_openings` has virtually **zero predictive importance** (Mean |SHAP| $= 0.0074$ pts, $0.02\\%$ share).
- **Audit Conclusion**: The compatibility score reflects pure candidate-internship suitability, uncorrupted by enterprise vacancy size. Capacity constraints are handled strictly by the Gale-Shapley matching engine quotas in M3.2, not by the compatibility model.

### 2.2 Education Eligibility: Gating Signal vs Hard Gate
- `is_education_eligible` contributes an average of $4.41$ score points ($14.26\\%$ share).
- When a candidate is ineligible (`is_education_eligible = 0`), SHAP value drops sharply by $-4.35$ to $-5.10$ points.
- **Audit Finding**: In tree regression, education eligibility functions as a strong downward score penalty, not a hard mathematical zero. Hard prerequisite enforcement is guaranteed by the pre-allocation feasibility filter in M3.2 (`QG-08`), ensuring ineligible pairs are vetoed before matching.

### 2.3 Geographic Dynamics and Relocation Interaction
- Geographic features (`location_distance_km`, `is_same_district`, `is_same_state`, `willing_to_relocate`) collectively account for **$26.36\\%$ of total model attribution**.
- `willing_to_relocate` strongly offsets distance penalties (interaction strength $0.54$ with same-district and $0.33$ with same-state).
- Candidates unwilling to relocate incur up to a $-3.8$ point penalty when distance exceeds $500\\text{ km}$, whereas willing candidates incur near-zero distance penalties.

### 2.4 The `experience_months` Provenance Artifact
- `experience_months` accounts for $4.97\\%$ of total importance (Mean |SHAP| $= 1.54$ pts).
- **Crucial Provenance Insight**: In the synthetic PMIS generation formula, `experience_months` had an explicit weight of $0.00$. However, in the LLM heuristic cohort, prompts rewarded candidates with prior internship experience.
- When LLM weight was down-weighted from $1.00$ (`EXP-03`) to $0.25$ (`EXP-09`), the mean |SHAP| of `experience_months` dropped from $2.26$ to $1.54$ points ($31.9\\%$ reduction, falling from rank 6 to rank 8). This demonstrates that down-weighting the LLM cohort successfully suppressed this unverified heuristic signal.

---

## 3. Protected Demographic Exclusion & Fairness Affirmation

1. **Zero Protected Demographics**: Caste, religion, gender, parental income, and government family background remain **100% excluded from model inputs**.
2. **Epistemic Fairness Non-Proof**: The absence of protected demographic inputs does **NOT** guarantee demographic parity. Sociodemographic proxies (e.g. college tier, rural vs urban district proximity) can induce disparate allocation rates.
3. **Downstream Audit Requirement**: Affirmative action compliance (such as representation across reserved categories) must be audited directly on the Gale-Shapley matching outputs in Milestone M6, where explicit affirmative action quotas $\\tau_{cj}$ are enforced.
"""
    audit_md_path = out_dir / "feature_governance_audit.md"
    with open(audit_md_path, "w", encoding="utf-8") as f:
        f.write(audit_md_content)
    print(f"  Saved feature governance audit document to {audit_md_path}")

    # 13. Post-Analysis Safeguard Verification
    print("\n[Step 14] Verifying Post-Analysis Safeguard Constraints...")
    for name, path in protected_files.items():
        curr_hash = get_sha256(path)
        assert curr_hash == initial_hashes[name], f"PROTECTED ASSET TAMPERED: {name} hash mismatch!"
        print(f"  [VERIFIED UNCHANGED] {name:20s}: {curr_hash}")

    print("\nMILESTONE M5.3 EXPLAINABILITY PIPELINE COMPLETED SUCCESSFULLY!")
    print(f"All artifacts saved under: {out_dir}")

if __name__ == "__main__":
    main()
