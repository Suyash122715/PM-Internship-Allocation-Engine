import React, { useMemo, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import type { CandidateRegisterResponse } from '../types/api';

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

    if (!fullName.trim() || !email.trim() || !phoneNumber.trim() || !collegeUniversity.trim() || !degreeName.trim() || !branch.trim()) {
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
      // Never retain credentials in component state or web storage after registration.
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
    <div className="login-page">
      <div className="card" style={{ width: '100%', maxWidth: 680, padding: '1.75rem' }}>
        <div className="brand" style={{ justifyContent: 'space-between', marginBottom: '0.75rem' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            <span className="emblem-pill">PMIS CANDIDATE REGISTRATION</span>
            <h1 style={{ fontSize: '1.3rem', margin: 0, color: 'var(--navy)' }}>
              Candidate Account &amp; Profile Registration
            </h1>
          </div>
          <span className="badge badge-eligible">LIVE API</span>
        </div>

        <p className="muted" style={{ marginTop: 0 }}>
          Creates a real <strong>APPLICANT</strong> account and candidate profile via{' '}
          <code>POST /api/v1/auth/register/candidate</code>. After signing in, complete your statutory
          eligibility onboarding in the Student Portal to enter allocation runs.
        </p>

        {error && (
          <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
            {error}
          </div>
        )}

        {registered ? (
          <div>
            <div className="alert alert-success" role="status" style={{ marginBottom: '1rem' }}>
              <strong>Registration Complete</strong>
              <p style={{ margin: '0.35rem 0 0' }}>{registered.message}</p>
            </div>
            <div className="panel" style={{ padding: '1rem', marginBottom: '1rem' }}>
              <div><strong>Candidate ID:</strong> <code>{registered.user_id}</code></div>
              <div><strong>Email:</strong> {registered.email}</div>
              <div><strong>Institution:</strong> {registered.college_university}</div>
              <div>
                <strong>Degree / Branch:</strong> {registered.degree_name} ({registered.branch},{' '}
                {registered.graduation_year})
              </div>
              <div>
                <strong>Statutory Onboarding:</strong>{' '}
                {registered.profile_completed ? 'Complete' : 'Pending in Student Portal'}
              </div>
            </div>
            <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn btn-primary"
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
                <input
                  id="cand-reg-password"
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
                <label className="label" htmlFor="cand-reg-confirm-password">Confirm Password</label>
                <input
                  id="cand-reg-confirm-password"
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

            <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1.25rem', flexWrap: 'wrap' }}>
              <button type="submit" className="btn btn-primary" disabled={submitting}>
                {submitting ? 'Registering Candidate...' : 'Register Candidate Account'}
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
