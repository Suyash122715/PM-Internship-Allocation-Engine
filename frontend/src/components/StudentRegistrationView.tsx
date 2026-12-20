import React, { useMemo, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { CandidateRegisterResponse } from '../types/api';
import { AuthSplitShell } from './ui/AuthSplitShell';
import { ArrowRightIcon, CheckCircleIcon, EyeIcon, EyeOffIcon, GraduationCapIcon } from './ui/Icons';

interface StudentRegistrationViewProps {
  apiClient?: PmisApiClient;
  onNavigateLogin: () => void;
  onNavigateHome: () => void;
  onRegistrationSuccess?: (email: string, notice: string) => void;
}

export function StudentRegistrationView({
  apiClient: injectedClient,
  onNavigateLogin,
  onNavigateHome,
  onRegistrationSuccess,
}: StudentRegistrationViewProps) {
  const apiClient = useMemo(() => injectedClient ?? new PmisApiClient(), [injectedClient]);

  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [phoneNumber, setPhoneNumber] = useState('');
  const [collegeUniversity, setCollegeUniversity] = useState('');
  const [degreeName, setDegreeName] = useState('');
  const [branch, setBranch] = useState('');
  const [graduationYear, setGraduationYear] = useState('2025');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [registered, setRegistered] = useState<CandidateRegisterResponse | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (
      !fullName.trim() ||
      !email.trim() ||
      !phoneNumber.trim() ||
      !collegeUniversity.trim() ||
      !degreeName.trim() ||
      !branch.trim()
    ) {
      setError('All required registration fields must be filled in.');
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
    const parsedYear = Number(graduationYear);
    if (!Number.isInteger(parsedYear) || parsedYear < 1995 || parsedYear > 2035) {
      setError('Graduation year must be a valid year between 1995 and 2035.');
      return;
    }

    setSubmitting(true);
    try {
      const response = await apiClient.registerCandidate({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        confirm_password: confirmPassword,
        phone_number: phoneNumber.trim(),
        college_university: collegeUniversity.trim(),
        degree_name: degreeName.trim(),
        branch: branch.trim(),
        graduation_year: parsedYear,
      });
      setPassword('');
      setConfirmPassword('');
      setRegistered(response);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError('Unable to complete candidate registration.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthSplitShell
      badgeText="Candidate Onboarding"
      asideTitle="Launch Your Internship Journey"
      asideSubtitle="Create your APPLICANT account to check statutory eligibility across active internships, submit up to 5 ranked preferences, and receive traceable offers."
      wide
      highlights={[
        {
          title: 'Step 1 — Account & Academic Registration',
          detail: 'Transactional creation of your verified student credentials and profile.',
        },
        {
          title: 'Step 2 — Statutory Eligibility Onboarding',
          detail: 'Complete age, family income, and education details in the Student Portal.',
        },
        {
          title: 'Step 3 — Transparent Preference Matching',
          detail: 'Rank up to 5 internships cleanly without strategic ranking penalties.',
        },
      ]}
      topActions={
        <>
          <span className="emblem-pill">
            <GraduationCapIcon size={14} /> Candidate Portal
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
        <span className="badge badge-eligible">LIVE API • APPLICANT ROLE</span>
        <h1>Candidate Account &amp; Profile Registration</h1>
        <p className="muted" style={{ marginBottom: 0 }}>
          Persisted transactionally via <code>POST /api/v1/auth/register/candidate</code>. After
          signing in, finish statutory eligibility onboarding inside the Student Portal.
        </p>
      </div>

      {error && (
        <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
          {error}
        </div>
      )}

      {registered ? (
        <div className="stack">
          <div className="alert alert-success" role="status">
            <div>
              <strong style={{ display: 'flex', alignItems: 'center', gap: '0.4rem' }}>
                <CheckCircleIcon size={17} /> Registration Complete
              </strong>
              <p style={{ margin: '0.35rem 0 0' }}>{registered.message}</p>
            </div>
          </div>

          <div className="panel" style={{ background: 'var(--surface-subtle)' }}>
            <div className="auth-grid-2" style={{ fontSize: '0.88rem' }}>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>CANDIDATE ID</span><code>{registered.user_id}</code></div>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>EMAIL</span><strong>{registered.email}</strong></div>
              <div><span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>INSTITUTION</span><strong>{registered.college_university}</strong></div>
              <div>
                <span className="muted" style={{ display: 'block', fontSize: '0.75rem' }}>DEGREE / BRANCH</span>
                <strong>{registered.degree_name} ({registered.branch}, {registered.graduation_year})</strong>
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
            <button
              type="button"
              className="btn btn-primary btn-lg"
              onClick={() => {
                if (onRegistrationSuccess) {
                  onRegistrationSuccess(
                    registered.email,
                    'Candidate account created. Sign in with your email and password to complete your Student Profile.',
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
              <label className="label" htmlFor="cand-reg-name">Full Name</label>
              <input
                id="cand-reg-name"
                type="text"
                className="input"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="e.g. Aarav Verma"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-email">Email Address</label>
              <input
                id="cand-reg-email"
                type="email"
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="e.g. aarav@example.edu.in"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-phone">Phone Number</label>
              <input
                id="cand-reg-phone"
                type="tel"
                className="input"
                value={phoneNumber}
                onChange={(e) => setPhoneNumber(e.target.value)}
                placeholder="+91 9876543210"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-college">College / University</label>
              <input
                id="cand-reg-college"
                type="text"
                className="input"
                value={collegeUniversity}
                onChange={(e) => setCollegeUniversity(e.target.value)}
                placeholder="e.g. Pune Institute of Technology"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-degree">Degree</label>
              <input
                id="cand-reg-degree"
                type="text"
                className="input"
                value={degreeName}
                onChange={(e) => setDegreeName(e.target.value)}
                placeholder="e.g. B.Tech"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-branch">Branch / Specialization</label>
              <input
                id="cand-reg-branch"
                type="text"
                className="input"
                value={branch}
                onChange={(e) => setBranch(e.target.value)}
                placeholder="e.g. Computer Science"
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-gradyear">Graduation Year</label>
              <input
                id="cand-reg-gradyear"
                type="number"
                className="input"
                min={1995}
                max={2035}
                value={graduationYear}
                onChange={(e) => setGraduationYear(e.target.value)}
                required
              />
            </div>

            <div className="form-group">
              <label className="label" htmlFor="cand-reg-password">Password</label>
              <div className="password-input-wrap">
                <input
                  id="cand-reg-password"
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

            <div className="form-group" style={{ gridColumn: '1 / -1' }}>
              <label className="label" htmlFor="cand-reg-confirm-password">Confirm Password</label>
              <div className="password-input-wrap">
                <input
                  id="cand-reg-confirm-password"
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

          <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap', paddingTop: '0.4rem' }}>
            <button type="submit" className="btn btn-primary btn-lg" disabled={submitting}>
              {submitting ? 'Registering Candidate...' : 'Register Candidate Account'}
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
