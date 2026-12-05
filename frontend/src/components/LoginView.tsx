import React, { useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { AuthSession } from '../types/api';

export type LoginMode = 'api_key' | 'bearer_jwt' | 'email_password';

interface LoginViewProps {
  apiClient: PmisApiClient;
  initialMode?: LoginMode;
  initialEmail?: string;
  registrationNotice?: string | null;
  onNavigateLanding?: () => void;
  onNavigateStudentRegister?: () => void;
  onNavigateCompanyRegister?: () => void;
}

export function LoginView({
  apiClient,
  initialMode = 'api_key',
  initialEmail = '',
  registrationNotice = null,
  onNavigateLanding,
  onNavigateStudentRegister,
  onNavigateCompanyRegister,
}: LoginViewProps) {
  const { signIn, sessionExpiredMessage, clearExpiredMessage } = useAuth();
  const [authMethod, setAuthMethod] = useState<LoginMode>(initialMode);
  const [apiKey, setApiKey] = useState('');
  const [bearerJwt, setBearerJwt] = useState('');
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  useEffect(() => {
    setAuthMethod(initialMode);
  }, [initialMode]);

  useEffect(() => {
    if (initialEmail) {
      setEmail(initialEmail);
    }
  }, [initialEmail]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    clearExpiredMessage();

    if (authMethod === 'email_password') {
      const trimmedEmail = email.trim();
      if (!trimmedEmail || !password) {
        setError('Email address and password are required.');
        return;
      }

      setIsSubmitting(true);
      try {
        const res = await apiClient.login({
          email: trimmedEmail,
          password,
        });
        setPassword('');
        signIn({
          method: 'bearer_jwt',
          role: res.role,
          userId: res.user_id,
          organizationId: res.organization_id ?? undefined,
          approvalStatus: res.approval_status ?? undefined,
          credential: res.access_token,
        });
      } catch (err) {
        setPassword('');
        if (err instanceof ApiClientError) {
          if (err.isUnauthorized) {
            setError(`Authentication failed: ${err.message}`);
            return;
          }
          setError(`Sign-in error (${err.status}): ${err.message}`);
        } else {
          setError('Unable to reach backend API to sign in.');
        }
      } finally {
        setIsSubmitting(false);
      }
      return;
    }

    let probeSession: AuthSession;
    if (authMethod === 'api_key') {
      const trimmedKey = apiKey.trim();
      if (!trimmedKey) {
        setError('API key is required.');
        return;
      }
      probeSession = {
        method: 'api_key',
        role: 'SCHEME_ADMIN',
        userId: 'pending-verification',
        credential: trimmedKey,
      };
    } else {
      const trimmedJwt = bearerJwt.trim();
      if (!trimmedJwt) {
        setError('Signed Bearer JWT is required.');
        return;
      }
      probeSession = {
        method: 'bearer_jwt',
        role: 'APPLICANT',
        userId: 'pending-verification',
        credential: trimmedJwt,
      };
    }

    setIsSubmitting(true);
    try {
      // Verify credentials cryptographically via GET /api/v1/auth/me.
      // Role, userId, and organizationId are taken strictly from the server response.
      const verified = await apiClient.whoami(probeSession);
      signIn({
        method: probeSession.method,
        role: verified.role,
        userId: verified.user_id,
        organizationId: verified.organization_id ?? undefined,
        approvalStatus: verified.approval_status ?? undefined,
        credential: probeSession.credential,
      });
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.isUnauthorized) {
          setError(`Authentication failed: ${err.message}`);
          return;
        }
        setError(`Backend verification error (${err.status}): ${err.message}`);
      } else {
        setError('Unable to reach backend API to verify credentials.');
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="login-shell">
      <div
        style={{
          position: 'fixed',
          top: '1rem',
          left: '1rem',
          right: '1rem',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          pointerEvents: 'auto',
        }}
      >
        <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
          <span className="emblem-pill">GOVERNMENT OF INDIA</span>
          <span style={{ fontWeight: 700, color: 'var(--navy)' }}>PMIS Central Gateway</span>
        </div>
        <div style={{ display: 'flex', gap: '0.5rem' }}>
          {onNavigateLanding && (
            <button type="button" className="btn btn-outline btn-small" onClick={onNavigateLanding}>
              Home
            </button>
          )}
          {onNavigateStudentRegister && (
            <button type="button" className="btn btn-secondary btn-small" onClick={onNavigateStudentRegister}>
              Student Register
            </button>
          )}
          {onNavigateCompanyRegister && (
            <button type="button" className="btn btn-outline btn-small" onClick={onNavigateCompanyRegister}>
              Company Portal
            </button>
          )}
        </div>
      </div>

      <div className="login-card" role="region" aria-labelledby="login-heading" style={{ marginTop: '2rem' }}>
        <div className="login-header">
          <span className="badge badge-info">SIH25033 • PMIS Engine</span>
          <h1 id="login-heading">Portal Gateway Sign In</h1>
          <p className="muted">
            Sign in with your registered email &amp; password, Admin API Key, or signed HS256 Bearer JWT.
            Session tokens are kept in session memory only and never hardcoded.
          </p>
        </div>

        {registrationNotice && (
          <div className="alert alert-success" role="status">
            {registrationNotice}
          </div>
        )}

        {sessionExpiredMessage && (
          <div className="alert alert-warning" role="alert">
            <strong>Session Expired / Unauthorized:</strong> {sessionExpiredMessage}
          </div>
        )}

        {error && (
          <div className="alert alert-danger" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate>
          <fieldset className="field-group">
            <legend>Authentication Method</legend>
            <div className="radio-row" style={{ flexWrap: 'wrap' }}>
              <label className="radio-option">
                <input
                  type="radio"
                  name="authMethod"
                  value="api_key"
                  checked={authMethod === 'api_key'}
                  onChange={() => setAuthMethod('api_key')}
                />
                <span>Admin API Key (<code>X-API-Key</code>)</span>
              </label>
              <label className="radio-option">
                <input
                  type="radio"
                  name="authMethod"
                  value="bearer_jwt"
                  checked={authMethod === 'bearer_jwt'}
                  onChange={() => setAuthMethod('bearer_jwt')}
                />
                <span>Signed Bearer JWT</span>
              </label>
              <label className="radio-option">
                <input
                  type="radio"
                  name="authMethod"
                  value="email_password"
                  checked={authMethod === 'email_password'}
                  onChange={() => setAuthMethod('email_password')}
                />
                <span>Email &amp; Password</span>
              </label>
            </div>
          </fieldset>

          {authMethod === 'api_key' && (
            <div className="field">
              <label htmlFor="api-key-input">API Key</label>
              <input
                id="api-key-input"
                type="password"
                autoComplete="off"
                placeholder="Enter configured PMIS API key"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required
              />
            </div>
          )}

          {authMethod === 'bearer_jwt' && (
            <div className="field">
              <label htmlFor="jwt-input">Signed Bearer JWT</label>
              <textarea
                id="jwt-input"
                rows={3}
                autoComplete="off"
                placeholder="Paste signed HS256 JWT issued by /api/v1/auth/token"
                value={bearerJwt}
                onChange={(e) => setBearerJwt(e.target.value)}
                required
              />
            </div>
          )}

          {authMethod === 'email_password' && (
            <>
              <div className="field">
                <label htmlFor="login-email-input">Email Address</label>
                <input
                  id="login-email-input"
                  type="email"
                  autoComplete="email"
                  placeholder="Enter registered candidate or company email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="login-password-input">Password</label>
                <input
                  id="login-password-input"
                  type="password"
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
              </div>
            </>
          )}

          <button type="submit" className="btn btn-primary btn-full" disabled={isSubmitting}>
            {isSubmitting ? 'Verifying Credentials...' : 'Sign In'}
          </button>
        </form>

        {onNavigateLanding && (
          <div style={{ marginTop: '1.25rem', textAlign: 'center', fontSize: '0.85rem' }}>
            <button
              type="button"
              className="btn btn-outline btn-small"
              onClick={onNavigateLanding}
              style={{ width: '100%' }}
            >
              ← Back to PMIS Public Website
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
