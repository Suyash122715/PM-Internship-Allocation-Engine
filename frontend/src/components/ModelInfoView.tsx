export function ModelInfoView() {
  const shapFeatures = [
    { name: 'skill_overlap_ratio', label: 'Skill Overlap Ratio (Required vs Candidate Skills)', pct: 27.6, meanAbs: '8.54' },
    { name: 'is_education_eligible', label: 'Education Tier Floor Satisfied', pct: 14.3, meanAbs: '4.41' },
    { name: 'education_tier_delta', label: 'Education Tier Margin Above Minimum', pct: 13.9, meanAbs: '4.30' },
    { name: 'is_role_family_match', label: 'Role Family Alignment', pct: 12.7, meanAbs: '3.93' },
    { name: 'willing_to_relocate', label: 'Willingness to Relocate', pct: 11.3, meanAbs: '3.50' },
    { name: 'is_same_state', label: 'Same State Domicile Indicator', pct: 6.4, meanAbs: '1.99' },
    { name: 'is_same_district', label: 'Same District Domicile Indicator', pct: 5.6, meanAbs: '1.73' },
    { name: 'experience_months', label: 'Practical Experience (Months)', pct: 5.0, meanAbs: '1.54' },
    { name: 'location_distance_km', label: 'Geographic Distance (km)', pct: 3.0, meanAbs: '0.94' },
  ];

  return (
    <div className="panel" style={{ maxWidth: '1000px', margin: '0 auto' }}>
      <div style={{ marginBottom: '1.5rem' }}>
        <span className="badge badge-info">Model Governance &amp; Evaluation Artifacts</span>
        <h2 style={{ color: 'var(--navy)', margin: '0.5rem 0 0.25rem' }}>EXP-09 CatBoost Ranker &amp; SHAP Explainability</h2>
        <p className="muted">
          Static benchmark report for the deployed compatibility scoring artifact (<code>EXP-09-LLM-WEIGHT-025</code>).
        </p>
      </div>

      <div className="alert alert-warning" style={{ marginBottom: '1.5rem' }}>
        <strong>Advisory Score &amp; Weak-Supervision Caveat:</strong> The ML model acts strictly as an advisory compatibility predictor evaluating the 12 approved non-demographic features. It is <strong>NOT</strong> a probability of selection, does <strong>NOT</strong> promise allocation, and does <strong>NOT</strong> override statutory category reservations. Evaluation data consists 100% of weak-supervision labels (71.7% synthetic rubric + 28.3% LLM heuristic; 0% human ground truth) and must not be claimed as real-world human accuracy.
      </div>

      <div className="card" style={{ padding: '1.5rem', marginBottom: '1.5rem' }}>
        <h3 style={{ color: 'var(--navy)', marginBottom: '1rem' }}>Protected Artifact Integrity &amp; Holdout Test Metrics (N = 5,332)</h3>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1rem', fontSize: '0.875rem' }}>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>MODEL FAMILY</span>
            <strong>CatBoost Regressor (EXP-09, w_LLM = 0.25)</strong>
          </div>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>MODEL SHA-256 CHECKSUM</span>
            <code style={{ fontSize: '0.75rem', wordBreak: 'break-all' }}>
              f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9
            </code>
          </div>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>PREPROCESSOR SHA-256 CHECKSUM</span>
            <code style={{ fontSize: '0.75rem', wordBreak: 'break-all' }}>
              00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c
            </code>
          </div>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>HOLDOUT TEST METRICS (SYNTHETIC/LLM)</span>
            <strong>RMSE: 3.8733 • R²: 0.9592 • Cand NDCG@5: 0.9933</strong>
          </div>
        </div>
      </div>

      <div className="card" style={{ padding: '1.5rem' }}>
        <h3 style={{ color: 'var(--navy)', marginBottom: '0.5rem' }}>SHAP Global Feature Importance (Offline M5.3 Audit)</h3>
        <p className="muted" style={{ fontSize: '0.875rem', marginBottom: '1rem' }}>
          Values below are offline global normalized importance shares from <code>experiments/explainability/M5_3/shap_global_importance.csv</code>. SHAP values measure model feature contributions, <strong>not</strong> causal proof or legal justification for selection. Demographic attributes (social category, gender, PwD, income) are excluded from the model input contract.
        </p>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
          {shapFeatures.map((feat) => (
            <div key={feat.name}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem' }}>
                <span>
                  <code>{feat.name}</code> — {feat.label}
                </span>
                <strong>{feat.pct.toFixed(1)}% (mean |SHAP| {feat.meanAbs})</strong>
              </div>
              <div className="progress-bar-bg">
                <div className="progress-bar-fill" style={{ width: `${feat.pct}%` }}></div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
