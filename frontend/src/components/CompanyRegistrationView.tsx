import React, { useMemo, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { CompanyRegisterResponse } from '../types/api';

interface CompanyRegistrationViewProps {
  apiClient?: PmisApiClient;
  onNavigateLogin: () => void;
  onNavigateHome: () => void;
  onRegistrationSuccess?: (email: string, notice: string) => void;
}

export function CompanyRegistrationView({
  apiClient: injectedClient,
  onNavigateLogin,
  onNavigateHome,
  onRegistrationSuccess,
}: CompanyRegistrationViewProps) {
  const apiClient = useMemo(() => injectedClient ?? new PmisApiClient(), [injectedClient]);

  const [companyName, setCompanyName] = useState('');
  const [officialEmail, setOfficialEmail] = useState('');
  const [contactPerson, setContactPerson] = useState('');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [industry, setIndustry] = useState('');
  const [website, setWebsite] = useState('');
  const [description, setDescription] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registered, setRegistered] = useState<CompanyRegisterResponse | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (
      !companyName.trim() ||
      !officialEmail.trim() ||
      !contactPerson.trim() ||
      !phoneNumber.trim() ||
      !industry.trim() ||
      !website.trim() ||
      !description.trim()
    ) {
      setError('All company registration fields are required.');
      return;
    }
    if (!/^https?:\/\/.+/i.test(website.trim())) {
      setError('Website must start with http:// or https://.');
      return;
    }
    if (password.length < 8 || !/[a-zA-Z]/.test(password) || !/\d/.test(password)) {
      setError('Password must be at least 8 characters and include at least one letter and one number.');
      return;
    }
    if (password !== confirmPassword) {
      setError('Password and Confirm Password do not match.');
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiClient.registerCompany({
        company_name: companyName.trim(),
        official_email: officialEmail.trim(),
        password,
        confirm_password: confirmPassword,
        contact_person: contactPerson.trim(),
        phone_number: phoneNumber.trim(),
        industry: industry.trim(),
        website: website.trim(),
        description: description.trim(),
      });
      setPassword('');
      setConfirmPassword('');
      setRegistered(response);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError('Unable to complete company registration.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="login-page">
      <div className="card" style={{ width: '100%', maxWidth: 700, padding: '1.75rem' }}>
        <div className="brand" style={{ justifyContent: 'space-between', marginBottom: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span className="emblem-pill">PMIS EMPLOYER REGISTRATION</span>
            <h1 style={{ fontSize: '1.3rem', margin: 0, color: 'var(--navy)' }}>
              Organization &amp; Employer Account Registration
            </h1>
          </div>
          <span className="badge badge-eligible">LIVE API</span>
        </div>

        <p className="muted" style={{ marginTop: 0 }}>
          Registers your organization with an <strong>EMPLOYER</strong> account via{' '}
          <code>POST /api/v1/auth/register/company</code>. New organizations start in{' '}
          <strong>PENDING_APPROVAL</strong> status until verified by a Scheme Administrator.
        </p>

        {error && (
          <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
            {error}
          </div>
        )}

        {registered ? (
          <div>
            <div className="alert alert-warning" role="status" style={{ marginBottom: '1rem' }}>
              <strong>Company Account Registered — Pending Admin Approval</strong>
              <p style={{ margin: '0.35rem 0 0' }}>{registered.message}</p>
            </div>
            <div className="panel" style={{ padding: '1rem', marginBottom: '1rem' }}>
              <div><strong>Organization ID:</strong> <code>{registered.organization_id}</code></div>
              <div><strong>Company Name:</strong> {registered.company_name}</div>
              <div><strong>Official Email:</strong> {registered.official_email}</div>
              <div><strong>Contact Person:</strong> {registered.contact_person}</div>
              <div><strong>Industry:</strong> {registered.industry}</div>
              <div><strong>Approval Status:</strong> <span className="badge badge-warning">{registered.approval_status}</span></div>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  if (onRegistrationSuccess) {
                    onRegistrationSuccess(
                      registered.official_email,
                      'Company registered in PENDING_APPROVAL state. You can sign in now, while posting internships requires Scheme Admin approval.',
                    );
                  } else {
                    onNavigateLogin();
                  }
                }}
              >
                Continue to Sign In
              </button>
              <button type="button" className="btn btn-secondary" onClick={onNavigateHome}>
                Back to Overview
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} noValidate>
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))',
                gap: '0.85rem',
              }}
            >
              <div className="form-group">
                <label className="label" htmlFor="comp-reg-name">Company Name</label>
                <input
                  id="comp-reg-name"
                  type="text"
                  className="input"
                  value={companyName}
                  onChange={(e) => setCompanyName(e.target.value)}
                  placeholder="e.g. Acme Robotics Pvt Ltd"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-email">Official Company Email</label>
                <input
                  id="comp-reg-email"
                  type="email"
                  className="input"
                  value={officialEmail}
                  onChange={(e) => setOfficialEmail(e.target.value)}
                  placeholder="e.g. hr@acmerobotics.in"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-contact">Contact Person</label>
                <input
                  id="comp-reg-contact"
                  type="text"
                  className="input"
                  value={contactPerson}
                  onChange={(e) => setContactPerson(e.target.value)}
                  placeholder="e.g. Priya Sharma"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-phone">Phone Number</label>
                <input
                  id="comp-reg-phone"
                  type="tel"
                  className="input"
                  value={phoneNumber}
                  onChange={(e) => setPhoneNumber(e.target.value)}
                  placeholder="+91 9811122233"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-industry">Industry</label>
                <input
                  id="comp-reg-industry"
                  type="text"
                  className="input"
                  value={industry}
                  onChange={(e) => setIndustry(e.target.value)}
                  placeholder="e.g. Industrial Automation"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-website">Website</label>
                <input
                  id="comp-reg-website"
                  type="url"
                  className="input"
                  value={website}
                  onChange={(e) => setWebsite(e.target.value)}
                  placeholder="https://acmerobotics.in"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-password">Password</label>
                <input
                  id="comp-reg-password"
                  type="password"
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 8 chars, letters + numbers"
                  autoComplete="new-password"
                  required
                />
              </div>

              <div className="form-group">
                <label className="label" htmlFor="comp-reg-confirm-password">Confirm Password</label>
                <input
                  id="comp-reg-confirm-password"
                  type="password"
                  className="input"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  autoComplete="new-password"
                  required
                />
              </div>
            </div>

            <div className="form-group" style={{ marginTop: '0.85rem' }}>
              <label className="label" htmlFor="comp-reg-description">Company Description</label>
              <textarea
                id="comp-reg-description"
                className="input"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Brief overview of your organization and internship domains..."
                required
              />
            </div>

            <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem', flexWrap: 'wrap' }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Registering Company...' : 'Register Company Account'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={onNavigateLogin} disabled={submitting}>
                Already Registered? Sign In
              </button>
              <button type="button" className="btn btn-outline" onClick={onNavigateHome} disabled={submitting}>
                Back to Overview
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
