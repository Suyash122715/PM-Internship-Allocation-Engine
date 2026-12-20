import React, { useMemo, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { CompanyRegisterResponse } from '../types/api';
import { AuthSplitShell } from './ui/AuthSplitShell';
import { ArrowRightIcon, BuildingIcon, EyeIcon, EyeOffIcon } from './ui/Icons';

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
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);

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
    <AuthSplitShell
      badgeText="Employer Onboarding"
      asideTitle="Partner With Verified Talent"
      asideSubtitle="Register your industry organization to publish quota-configured internship openings and receive matched candidate rosters."
      wide
      highlights={[
        {
          title: 'Admin Approval Governance',
          detail: 'New company accounts start in PENDING_APPROVAL until approved by a Scheme Administrator.',
        },
        {
          title: 'Multi-Tenant Isolation',
          detail: 'Organization ID scoping guarantees strict isolation of listings and allocated rosters.',
        },
        {
          title: 'Live Allocation Visibility',
          detail: 'Inspect offer status waves and export your matched cohort in CSV format.',
        },
      ]}
      topActions={
        <>
          <span className="emblem-pill">
            <BuildingIcon size={14} /> Employer Portal
          </span>
          <div style={{ display: 'flex', gap: '0.5rem' }}>
            <button type="button" className="btn btn-outline btn-small" onClick={onNavigateHome}>
              Back to Overview
            </button>
            <button type="button" className="btn btn-secondary btn-small" onClick={onNavigateLogin}>
              Sign In
            </button>
          </div>
        </>
      }
    >
      <div className="login-header">
        <span className="badge badge-info">LIVE API • EMPLOYER ROLE</span>
        <h1>Organization &amp; Employer Account Registration</h1>
        <p className="muted" style={{ marginBottom: 0 }}>
          Persisted via <code>POST /api/v1/auth/register/company</code>. New organizations begin in{' '}
          <strong>PENDING_APPROVAL</strong> status prior to publishing internships.
        </p>
      </div>

      {error && (
        <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
          {error}
        </div>
      )}

      {registered ? (
        <div className="stack">
          <div className="alert alert-warning" role="status">
            <div>
              <strong>Company Account Registered — Pending Admin Approval</strong>
              <p style={{ margin: '0.35rem 0 0' }}>{registered.message}</p>
            </div>
          </div>

          <div className="panel" style={{ background: 'var(--surface-subtle)' }}>
            <div className="auth-grid-2" style={{ fontSize: '0.88rem' }}>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>ORGANIZATION ID</span><code>{registered.organization_id}</code></div>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>COMPANY NAME</span><strong>{registered.company_name}</strong></div>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>OFFICIAL EMAIL</span><strong>{registered.official_email}</strong></div>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>APPROVAL STATUS</span><span className="badge badge-warning">{registered.approval_status}</span></div>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary btn-lg"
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
              Continue to Sign In <ArrowRightIcon size={15} />
            </button>
            <button type="button" className="btn btn-secondary" onClick={onNavigateHome}>
              Back to Overview
            </button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="stack">
          <div className="auth-grid-2">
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
              <div className="password-input-wrap">
                <input
                  id="comp-reg-password"
                  type={showPassword ? 'text' : 'password'}
                  className="input"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Min 8 chars, letters + numbers"
                  autoComplete="new-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  aria-label="Toggle input visibility"
                  aria-pressed={showPassword}
                  title={showPassword ? 'Hide secret' : 'Show secret'}
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? <EyeOffIcon /> : <EyeIcon />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label className="label" htmlFor="comp-reg-confirm-password">Confirm Password</label>
              <div className="password-input-wrap">
                <input
                  id="comp-reg-confirm-password"
                  type={showConfirmPassword ? 'text' : 'password'}
                  className="input"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  placeholder="Re-enter password"
                  autoComplete="new-password"
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  aria-label="Toggle confirmation visibility"
                  aria-pressed={showConfirmPassword}
                  title={showConfirmPassword ? 'Hide confirmation' : 'Show confirmation'}
                  onClick={() => setShowConfirmPassword((v) => !v)}
                >
                  {showConfirmPassword ? <EyeOffIcon /> : <EyeIcon />}
                </button>
              </div>
            </div>
          </div>

          <div className="form-group">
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

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', paddingTop: '0.4rem' }}>
            <button type="submit" className="btn btn-primary btn-lg" disabled={submitting}>
              {submitting ? 'Registering Company...' : 'Register Company Account'}
            </button>
            <button type="button" className="btn btn-secondary" onClick={onNavigateLogin} disabled={submitting}>
              Already Registered? Sign In
            </button>
          </div>
        </form>
      )}
    </AuthSplitShell>
  );
}
