import React, { useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { AuthSession } from '../types/api';
import { AuthSplitShell } from './ui/AuthSplitShell';
import { EyeIcon, EyeOffIcon, KeyIcon, LockIcon } from './ui/Icons';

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
  const [showApiKey, setShowApiKey] = useState(false);
  const [bearerJwt, setBearerJwt] = useState('');
  const [email, setEmail] = useState(initialEmail);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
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
    <AuthSplitShell
      badgeText="SIH25033 • Gateway Access"
      asideTitle="Unified Authentication Gateway"
      asideSubtitle="Sign in to your role-isolated workspace — Students, Partner Organizations, Scheme Administrators, and Auditors share one verified access plane."
      highlights={[
        {
          title: 'Admin API Key (X-API-Key)',
          detail: 'Constant-time verification against PMIS_ADMIN_API_KEY for Scheme Administrators.',
        },
        {
          title: 'Registered Accounts (Email & Password)',
          detail: 'PBKDF2-SHA256 verification issuing signed HS256 Bearer JWT sessions.',
        },
        {
          title: 'Strict Role-Based Access',
          detail: 'Workspace permissions, organization scope, and approvals enforced server-side.',
        },
      ]}
      topActions={
        <>
          <div style={{ display: 'flex', gap: '0.5rem', alignItems: 'center' }}>
            <span className="emblem-pill">PMIS Central Gateway</span>
          </div>
          <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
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
        </>
      }
    >
      <div className="login-header">
        <span className="badge badge-info">Role-Verified Sign In</span>
        <h1 id="login-heading">Portal Gateway Sign In</h1>
        <p className="muted">
          Choose your authentication method below. Credentials stay in session memory only and are
          verified via the backend gateway.
        </p>
      </div>

      {registrationNotice && (
        <div className="alert alert-success" role="status" style={{ marginBottom: '1rem' }}>
          {registrationNotice}
        </div>
      )}

      {sessionExpiredMessage && !error && (
        <div className="alert alert-warning" role="alert" style={{ marginBottom: '1rem' }}>
          <span>
            <strong>Session Expired / Unauthorized:</strong> {sessionExpiredMessage}
          </span>
        </div>
      )}

      {error && (
        <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
          {error}
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate className="stack">
        <fieldset className="field-group">
          <legend>Authentication Method</legend>
          <div className="radio-row">
            <label className="radio-option">
              <input
                type="radio"
                name="authMethod"
                value="api_key"
                checked={authMethod === 'api_key'}
                onChange={() => {
                  setAuthMethod('api_key');
                  setError(null);
                }}
              />
              <span>Admin API Key (<code>X-API-Key</code>)</span>
            </label>
            <label className="radio-option">
              <input
                type="radio"
                name="authMethod"
                value="bearer_jwt"
                checked={authMethod === 'bearer_jwt'}
                onChange={() => {
                  setAuthMethod('bearer_jwt');
                  setError(null);
                }}
              />
              <span>Signed Bearer JWT</span>
            </label>
            <label className="radio-option">
              <input
                type="radio"
                name="authMethod"
                value="email_password"
                checked={authMethod === 'email_password'}
                onChange={() => {
                  setAuthMethod('email_password');
                  setError(null);
                }}
              />
              <span>Email &amp; Password</span>
            </label>
          </div>
        </fieldset>

        {authMethod === 'api_key' && (
          <div className="field">
            <label htmlFor="api-key-input">API Key</label>
            <div className="password-input-wrap">
              <input
                id="api-key-input"
                type={showApiKey ? 'text' : 'password'}
                autoComplete="off"
                placeholder="Enter configured PMIS_ADMIN_API_KEY"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                required
              />
              <button
                type="button"
                className="password-toggle-btn"
                aria-label="Toggle API key visibility"
                aria-pressed={showApiKey}
                title={showApiKey ? 'Hide API key' : 'Show API key'}
                onClick={() => setShowApiKey((v) => !v)}
              >
                {showApiKey ? <EyeOffIcon /> : <EyeIcon />}
              </button>
            </div>
            <span className="muted" style={{ fontSize: '0.78rem' }}>
              <KeyIcon size={12} /> Sends header <code>X-API-Key</code> to verify administrator privileges.
            </span>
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
              <div className="password-input-wrap">
                <input
                  id="login-password-input"
                  type={showPassword ? 'text' : 'password'}
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  aria-label="Toggle visibility"
                  aria-pressed={showPassword}
                  title={showPassword ? 'Hide password' : 'Show password'}
                  onClick={() => setShowPassword((v) => !v)}
                >
                  {showPassword ? <EyeOffIcon /> : <EyeIcon />}
                </button>
              </div>
            </div>
          </>
        )}

        <button type="submit" className="btn btn-primary btn-full btn-lg" disabled={isSubmitting}>
          <LockIcon size={16} />
          {isSubmitting ? 'Verifying Credentials...' : 'Sign In'}
        </button>
      </form>

      {onNavigateLanding && (
        <div style={{ marginTop: '1.25rem', paddingTop: '1rem', borderTop: '1px solid var(--border)' }}>
          <button
            type="button"
            className="btn btn-outline btn-small btn-full"
            onClick={onNavigateLanding}
          >
            ← Back to PMIS Public Website
          </button>
        </div>
      )}
    </AuthSplitShell>
  );
}
