import React, { useState } from 'react';

interface StudentRegistrationViewProps {
  onNavigateLogin: () => void;
  onNavigateHome: () => void;
}

export function StudentRegistrationView({
  onNavigateLogin,
  onNavigateHome,
}: StudentRegistrationViewProps) {
  const [fullName, setFullName] = useState('');
  const [mobile, setMobile] = useState('');
  const [email, setEmail] = useState('');
  const [category, setCategory] = useState('GEN');
  const [district, setDistrict] = useState('');
  const [previewOpened, setPreviewOpened] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPreviewOpened(true);
  };

  return (
    <div className="registration-shell" style={{ padding: '2rem 1.5rem', maxWidth: '720px', margin: '0 auto' }}>
      <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem' }}>
        <button type="button" className="btn btn-secondary btn-small" onClick={onNavigateHome}>
          ← Back to PMIS Home
        </button>
        <button type="button" className="btn btn-outline btn-small" onClick={onNavigateLogin}>
          Existing User Sign In
        </button>
      </header>

      <div className="card" style={{ padding: '2rem' }}>
        <div style={{ marginBottom: '1.5rem' }}>
          <span className="badge badge-simulated">UI PREVIEW ONLY • API NOT IMPLEMENTED</span>
          <h2 style={{ color: 'var(--navy)', margin: '0.5rem 0 0.25rem' }}>Candidate Registration Preview</h2>
          <p className="muted">
            Preview of planned student onboarding fields for PMIS (SIH25033).
          </p>
        </div>

        <div className="alert alert-warning" role="note" style={{ marginBottom: '1.25rem' }}>
          <strong>Unavailable in Current Backend:</strong> Direct candidate self-registration (
          <code>POST /api/v1/students/register</code>) is not implemented in the FastAPI backend.
          No account is created from this preview form. Use <strong>Sign In</strong> with an admin-issued JWT to access live endpoints.
        </div>

        {previewOpened ? (
          <div className="alert alert-warning" role="alert">
            <h4 style={{ margin: '0 0 0.5rem' }}>Registration Not Sent (Backend API Unavailable)</h4>
            <p style={{ margin: 0 }}>
              Direct candidate self-registration endpoint is pending backend route implementation.
              No student record was created or persisted. Please sign in with credentials issued via{' '}
              <code>POST /api/v1/auth/token</code>.
            </p>
            <div style={{ marginTop: '1rem', display: 'flex', gap: '0.5rem' }}>
              <button type="button" className="btn btn-primary" onClick={onNavigateLogin}>
                Proceed to Sign In →
              </button>
              <button type="button" className="btn btn-outline" onClick={() => setPreviewOpened(false)}>
                Edit Form Preview
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="stu-name" className="label">Full Name</label>
              <input
                id="stu-name"
                type="text"
                className="input"
                placeholder="e.g. DEMO-SYNTHETIC Candidate Name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1rem' }}>
              <div className="form-group">
                <label htmlFor="stu-mobile" className="label">Mobile Number</label>
                <input
                  id="stu-mobile"
                  type="text"
                  className="input"
                  placeholder="Optional preview input"
                  value={mobile}
                  onChange={(e) => setMobile(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label htmlFor="stu-email" className="label">Email Address</label>
                <input
                  id="stu-email"
                  type="email"
                  className="input"
                  placeholder="candidate@example.edu"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1rem' }}>
              <div className="form-group">
                <label htmlFor="stu-category" className="label">Vertical Social Category</label>
                <select
                  id="stu-category"
                  className="input"
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                >
                  <option value="GEN">Unreserved / General (GEN)</option>
                  <option value="EWS">Economically Weaker Section (EWS)</option>
                  <option value="OBC_NCL">OBC-NCL (Non-Creamy Layer)</option>
                  <option value="SC">Scheduled Caste (SC)</option>
                  <option value="ST">Scheduled Tribe (ST)</option>
                </select>
                <span className="muted" style={{ fontSize: '0.8rem' }}>
                  Subject to configured vertical quota rules (no Aadhaar integration in this release).
                </span>
              </div>
              <div className="form-group">
                <label htmlFor="stu-district" className="label">Home District &amp; State</label>
                <input
                  id="stu-district"
                  type="text"
                  className="input"
                  placeholder="District, State"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                />
              </div>
            </div>

            <div className="alert alert-info" style={{ fontSize: '0.85rem' }}>
              <strong>Reservation Scope:</strong> Vertical social category quotas (GEN/SC/ST/OBC_NCL/EWS) are operationalized. Horizontal reservations (Women, PwD) remain deferred and not operationalized in this engine build.
            </div>

            <button type="submit" className="btn btn-secondary" style={{ width: '100%', padding: '0.75rem', marginTop: '0.5rem' }}>
              Inspect Registration API Status (Preview Only) →
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
