import React, { useState } from 'react';

interface CompanyRegistrationViewProps {
  onNavigateLogin: () => void;
  onNavigateHome: () => void;
}

export function CompanyRegistrationView({
  onNavigateLogin,
  onNavigateHome,
}: CompanyRegistrationViewProps) {
  const [companyName, setCompanyName] = useState('');
  const [cin, setCin] = useState('');
  const [sector, setSector] = useState('IT & Software');
  const [officialEmail, setOfficialEmail] = useState('');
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
          <h2 style={{ color: 'var(--navy)', margin: '0.5rem 0 0.25rem' }}>Partner Company Registration Preview</h2>
          <p className="muted">
            Preview of planned enterprise onboarding fields for PMIS (SIH25033).
          </p>
        </div>

        <div className="alert alert-warning" role="note" style={{ marginBottom: '1.25rem' }}>
          <strong>Unavailable in Current Backend:</strong> Employer self-service registration is not implemented in the FastAPI backend.
          Use <strong>Sign In</strong> with an admin-issued <code>EMPLOYER</code> JWT scoped to your <code>organization_id</code>.
        </div>

        {previewOpened ? (
          <div className="alert alert-warning" role="alert">
            <h4 style={{ margin: '0 0 0.5rem' }}>Enterprise Registration Not Sent (Backend API Unavailable)</h4>
            <p style={{ margin: 0 }}>
              Employer self-service registration endpoint is pending backend route implementation.
              No organization account was created or verified.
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
              <label htmlFor="comp-name" className="label">Corporate Entity Name</label>
              <input
                id="comp-name"
                type="text"
                className="input"
                placeholder="e.g. Demo Synthetic Tech Corp"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '1rem' }}>
              <div className="form-group">
                <label htmlFor="comp-cin" className="label">Corporate Identification Number (CIN)</label>
                <input
                  id="comp-cin"
                  type="text"
                  className="input"
                  placeholder="Optional preview input"
                  value={cin}
                  onChange={(e) => setCin(e.target.value)}
                />
              </div>
              <div className="form-group">
                <label htmlFor="comp-sector" className="label">Primary Industry Sector</label>
                <select
                  id="comp-sector"
                  className="input"
                  value={sector}
                  onChange={(e) => setSector(e.target.value)}
                >
                  <option value="IT & Software">IT &amp; Software Services</option>
                  <option value="Manufacturing">Manufacturing &amp; Heavy Engineering</option>
                  <option value="Energy">Energy, Power &amp; Utilities</option>
                  <option value="Banking">Banking &amp; Financial Services</option>
                  <option value="Automotive">Automotive &amp; Transportation</option>
                </select>
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="comp-email" className="label">Authorized Liaison Official Email</label>
              <input
                id="comp-email"
                type="email"
                className="input"
                placeholder="liaison@example.org"
                value={officialEmail}
                onChange={(e) => setOfficialEmail(e.target.value)}
              />
            </div>

            <div className="alert alert-info" style={{ fontSize: '0.85rem' }}>
              <strong>Tenant Isolation Guarantee:</strong> Each authenticated <code>EMPLOYER</code> principal can only access committed allocation results scoped to their server-verified <code>organization_id</code>.
            </div>

            <button type="submit" className="btn btn-secondary" style={{ width: '100%', padding: '0.75rem', marginTop: '0.5rem' }}>
              Inspect Enterprise Registration Status (Preview Only) →
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
