interface LandingViewProps {
  onNavigateLogin: () => void;
  onNavigateStudentRegister: () => void;
  onNavigateCompanyRegister: () => void;
}

export function LandingView({
  onNavigateLogin,
  onNavigateStudentRegister,
  onNavigateCompanyRegister,
}: LandingViewProps) {
  return (
    <div className="login-page">
      <div className="card" style={{ width: '100%', maxWidth: 820, padding: '2rem' }}>
        <div className="brand" style={{ justifyContent: 'space-between', marginBottom: '1rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span className="emblem-pill">PMIS ENGINE</span>
            <h1 style={{ fontSize: '1.5rem', margin: 0, color: 'var(--navy)' }}>
              PM Internship Scheme Allocation Portal
            </h1>
          </div>
          <span className="badge badge-eligible">LIVE API</span>
        </div>

        <p className="muted" style={{ marginBottom: '1.5rem' }}>
          Deterministic statutory eligibility verification, quota-preserving Gale-Shapley / Deferred
          Acceptance matching, and auditable ML compatibility scoring (`EXP-09`).
        </p>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))',
            gap: '1rem',
            marginBottom: '1.5rem',
          }}
        >
          <div className="panel" style={{ padding: '1.1rem' }}>
            <h2 style={{ fontSize: '1rem', marginTop: 0, color: 'var(--navy)' }}>
              Candidate Registration
            </h2>
            <p className="muted" style={{ fontSize: '0.88rem' }}>
              Create an <strong>APPLICANT</strong> account with academic credentials and complete
              statutory onboarding inside the Student Portal.
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onNavigateStudentRegister}
            >
              Student Registration
            </button>
          </div>

          <div className="panel" style={{ padding: '1.1rem' }}>
            <h2 style={{ fontSize: '1rem', marginTop: 0, color: 'var(--navy)' }}>
              Company Registration
            </h2>
            <p className="muted" style={{ fontSize: '0.88rem' }}>
              Register an industry organization and <strong>EMPLOYER</strong> account (subject to
              Scheme Admin approval before posting internships).
            </p>
            <button
              type="button"
              className="btn btn-primary"
              onClick={onNavigateCompanyRegister}
            >
              Company Registration
            </button>
          </div>

          <div className="panel" style={{ padding: '1.1rem' }}>
            <h2 style={{ fontSize: '1rem', marginTop: 0, color: 'var(--navy)' }}>
              Registered &amp; Admin Sign In
            </h2>
            <p className="muted" style={{ fontSize: '0.88rem' }}>
              Sign in with Email &amp; Password (candidates/companies), Signed Bearer JWT, or
              Admin API Key.
            </p>
            <button type="button" className="btn btn-secondary" onClick={onNavigateLogin}>
              Sign In
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
