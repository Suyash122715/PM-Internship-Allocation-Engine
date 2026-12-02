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
    <div className="landing-view">
      <header className="topbar">
        <div className="topbar-brand">
          <span className="emblem-pill">PMIS ENGINE • DEMO</span>
          <strong>PM Internship Scheme (PMIS)</strong>
        </div>
        <div className="topbar-user">
          <button type="button" className="btn btn-outline" onClick={onNavigateCompanyRegister}>
            Company Registration Preview
          </button>
          <button type="button" className="btn btn-secondary" onClick={onNavigateStudentRegister}>
            Student Register Preview
          </button>
          <button type="button" className="btn btn-primary" onClick={onNavigateLogin}>
            Sign In
          </button>
        </div>
      </header>

      <main className="main-content" style={{ maxWidth: '1200px', margin: '0 auto', padding: '2rem 1.5rem' }}>
        <section className="hero-banner">
          <span className="badge badge-info" style={{ background: 'rgba(255,255,255,0.2)', color: '#fff', border: 'none', marginBottom: '1rem' }}>
            Centralized Allocation Engine Prototype • SIH25033
          </span>
          <h1 className="hero-headline">Find the Right Internship.<br />Build Your Future.</h1>
          <p className="hero-sub">
            A centralized allocation engine prototype combining statutory eligibility checks, advisory compatibility scoring, and preference-based Deferred Acceptance.
          </p>
          <div className="hero-actions">
            <button type="button" className="btn btn-primary" onClick={onNavigateStudentRegister} style={{ fontSize: '1rem', padding: '0.75rem 1.5rem' }}>
              Start Student Registration (Preview) →
            </button>
            <button type="button" className="btn btn-secondary" onClick={onNavigateLogin} style={{ fontSize: '1rem', padding: '0.75rem 1.5rem', background: 'rgba(255,255,255,0.15)', color: '#fff', borderColor: 'rgba(255,255,255,0.4)' }}>
              Portal Sign In
            </button>
          </div>
        </section>

        <section style={{ marginBottom: '3rem' }}>
          <div style={{ textAlign: 'center', marginBottom: '2rem' }}>
            <h2 style={{ color: 'var(--navy)', fontSize: '1.65rem', marginBottom: '0.5rem' }}>Transparent Three-Step Journey</h2>
            <p className="muted" style={{ maxWidth: '640px', margin: '0 auto' }}>
              How centralized matching evaluates stated candidate preferences and configured quota rules.
            </p>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1.5rem' }}>
            <div className="card" style={{ borderTop: '4px solid var(--blue)', padding: '1.75rem' }}>
              <div style={{ width: '40px', height: '40px', borderRadius: '50%', background: 'var(--blue-light)', color: 'var(--blue)', fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: '1rem', fontSize: '1.1rem' }}>1</div>
              <h3 style={{ color: 'var(--navy)', marginBottom: '0.5rem' }}>Complete Profile &amp; Skills</h3>
              <p className="muted">
                Provide educational qualifications, coursework skills, and district domicile details used for statutory eligibility checks.
              </p>
            </div>

            <div className="card" style={{ borderTop: '4px solid var(--teal)', padding: '1.75rem' }}>
              <div style={{ width: '40px', height: '40px', borderRadius: '50%', background: 'var(--teal-light)', color: 'var(--teal)', fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: '1rem', fontSize: '1.1rem' }}>2</div>
              <h3 style={{ color: 'var(--navy)', marginBottom: '0.5rem' }}>Rank Preferences (1 to 5)</h3>
              <p className="muted">
                Browse internship openings and submit up to 5 ranked choices. Preference rank does not alter employer priority scores.
              </p>
            </div>

            <div className="card" style={{ borderTop: '4px solid var(--navy)', padding: '1.75rem' }}>
              <div style={{ width: '40px', height: '40px', borderRadius: '50%', background: '#f3e8ff', color: '#7e22ce', fontWeight: 700, display: 'flex', alignItems: 'center', justifyContent: 'center', marginBottom: '1rem', fontSize: '1.1rem' }}>3</div>
              <h3 style={{ color: 'var(--navy)', marginBottom: '0.5rem' }}>Central Allocation</h3>
              <p className="muted">
                Deferred Acceptance allocation enforces configured vertical social-category quotas (GEN/SC/ST/OBC_NCL/EWS) with run-level validation and candidate explanations.
              </p>
            </div>
          </div>
        </section>

        <section className="card" style={{ background: '#fff', padding: '2rem', borderLeft: '5px solid var(--teal)' }}>
          <h3 style={{ color: 'var(--navy)', marginBottom: '0.5rem' }}>Important Policy &amp; System Scope Disclaimers</h3>
          <ul style={{ marginLeft: '1.25rem', color: 'var(--text)', fontSize: '0.9rem', display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
            <li><strong>Eligibility vs. Compatibility:</strong> Statutory eligibility checks (degree, age, family income/employment) are strictly separate from ML compatibility predictions.</li>
            <li><strong>Advisory ML Scores:</strong> Compatibility scores are advisory predictions, NOT selection probabilities, and do NOT guarantee allocation or override quotas.</li>
            <li><strong>Statutory Reservation Scope:</strong> Vertical social-category quotas (GEN, OBC_NCL, SC, ST, EWS) are operationalized. Horizontal reservations (Women, PwD) remain deferred and are not operationalized.</li>
            <li><strong>Current Backend Scope:</strong> Public registration and catalog CRUD endpoints are pending backend implementation; use Portal Sign In with admin-issued credentials to access live allocation APIs.</li>
          </ul>
        </section>
      </main>
    </div>
  );
}
