import { CpuIcon } from './ui/Icons';
import { KpiCard, PageHeader } from './ui/Primitives';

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
    <div className="stack">
      <PageHeader
        title="EXP-09 CatBoost Ranker & SHAP Explainability"
        badge={<span className="badge badge-info">Model Governance &amp; Evaluation Artifacts</span>}
        subtitle={
          <span>
            Static benchmark report for the deployed compatibility scoring artifact (
            <code>EXP-09-LLM-WEIGHT-025</code>).
          </span>
        }
      />

      <div className="alert alert-warning" role="note">
        <span>
          <strong>Advisory Score &amp; Weak-Supervision Caveat:</strong> The ML model acts strictly as an
          advisory compatibility predictor evaluating the 12 approved non-demographic features. It is{' '}
          <strong>NOT</strong> a probability of selection, does <strong>NOT</strong> promise allocation,
          and does <strong>NOT</strong> override statutory category reservations. Evaluation data consists
          100% of weak-supervision labels (71.7% synthetic rubric + 28.3% LLM heuristic; 0% human ground
          truth) and must not be claimed as real-world human accuracy.
        </span>
      </div>

      <div className="card-grid">
        <KpiCard
          tone="navy"
          label="Model Family"
          icon={<CpuIcon size={17} />}
          value="CatBoost Regressor"
          meta="EXP-09 (w_LLM = 0.25) • 12 non-demographic features"
        />
        <KpiCard
          tone="blue"
          label="Holdout Metrics (N = 5,332)"
          value="R²: 0.9592"
          meta="RMSE: 3.8733 • Cand NDCG@5: 0.9933 (Synthetic/LLM)"
        />
        <KpiCard
          tone="success"
          label="Model & Preprocessor Integrity"
          value="SHA-256 Verified"
          meta="Protected canonical training splits & artifacts unchanged"
        />
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0, marginBottom: '0.9rem' }}>Protected Artifact Checksums</h3>
        <div className="auth-grid-2" style={{ fontSize: '0.86rem' }}>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 700, display: 'block' }}>
              MODEL SHA-256 CHECKSUM
            </span>
            <code style={{ wordBreak: 'break-all', display: 'inline-block', marginTop: '0.25rem' }}>
              f2f3c88ff920851dbe133a60b1a48ce50b1b40744d83666fe08396bd7f94cdb9
            </code>
          </div>
          <div>
            <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 700, display: 'block' }}>
              PREPROCESSOR SHA-256 CHECKSUM
            </span>
            <code style={{ wordBreak: 'break-all', display: 'inline-block', marginTop: '0.25rem' }}>
              00481da4905c7151cb3535bc24bbfa3e49b78f043667a6d9881d34597e4fd32c
            </code>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 style={{ marginTop: 0, marginBottom: '0.45rem' }}>
          SHAP Global Feature Importance (Offline M5.3 Audit)
        </h3>
        <p className="muted" style={{ fontSize: '0.875rem', marginBottom: '1.15rem' }}>
          Values below are offline global normalized importance shares from{' '}
          <code>experiments/explainability/M5_3/shap_global_importance.csv</code>. SHAP values measure
          model feature contributions, <strong>not</strong> causal proof or legal justification for
          selection. Demographic attributes (social category, gender, PwD, income) are excluded from the
          model input contract.
        </p>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '0.95rem' }}>
          {shapFeatures.map((feat) => (
            <div key={feat.name}>
              <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem', fontSize: '0.86rem' }}>
                <span>
                  <code>{feat.name}</code> — {feat.label}
                </span>
                <strong>
                  {feat.pct.toFixed(1)}% (mean |SHAP| {feat.meanAbs})
                </strong>
              </div>
              <div className="progress-bar-bg">
                <div className="progress-bar-fill" style={{ width: `${feat.pct}%` }} />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
