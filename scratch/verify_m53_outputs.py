import os
import json
import pandas as pd

base = "experiments/explainability/M5_3"
print(f"Inspecting outputs in {base}...")

files = sorted(os.listdir(base))
print(f"Top-level files/dirs ({len(files)}): {files}")

# 1. shap_global_importance.csv
df_imp = pd.read_csv(os.path.join(base, "shap_global_importance.csv"))
print("\n--- SHAP Global Importance (12 features) ---")
print(df_imp.to_string())

# 2. feature_interactions.csv
df_int = pd.read_csv(os.path.join(base, "feature_interactions.csv"))
print(f"\n--- Feature Interactions ({len(df_int)} pairs) ---")
print(df_int.head(10).to_string())

# 3. model_comparison.json
with open(os.path.join(base, "model_comparison.json")) as f:
    mod_comp = json.load(f)
print("\n--- Model Comparison Summary ---")
print(f"Base Values: EXP-09 = {mod_comp['base_values']['exp09']:.4f}, EXP-03 = {mod_comp['base_values']['exp03']:.4f}")
print(pd.DataFrame(mod_comp["comparison_table"])[["feature_name", "exp09_rank", "exp03_rank", "exp09_mean_abs_shap", "exp03_mean_abs_shap", "shap_delta"]].to_string())

# 4. provenance_shap_comparison.csv
df_prov = pd.read_csv(os.path.join(base, "provenance_shap_comparison.csv"))
print("\n--- Provenance SHAP Comparison ---")
print(df_prov.to_string())

# 5. individual_explanations.json
with open(os.path.join(base, "individual_explanations.json")) as f:
    indiv = json.load(f)
print(f"\n--- Individual Explanations ({len(indiv)} cases) ---")
for c in indiv:
    print(f"[{c['case_id']}] Pred: {c['predicted_score']:.2f} | True: {c['actual_proxy_score']:.2f}")
    print(f"  Top positive: {[p['feature'] + ': +' + str(round(p['shap_value'], 2)) for p in c['top_positive_shap_contributions']]}")
    print(f"  Top negative: {[p['feature'] + ': ' + str(round(p['shap_value'], 2)) for p in c['top_negative_shap_contributions']]}")

# 6. Check plots
plots_dir = os.path.join(base, "plots")
plots = sorted(os.listdir(plots_dir))
print(f"\n--- Plots Generated ({len(plots)}) ---")
for p in plots:
    size = os.path.getsize(os.path.join(plots_dir, p))
    print(f"  {p} ({size:,} bytes)")
