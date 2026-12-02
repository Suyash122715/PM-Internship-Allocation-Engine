import React, { useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { AuthMethod, AuthSession } from '../types/api';

interface LoginViewProps {
  apiClient: PmisApiClient;
  onNavigateLanding?: () => void;
  onNavigateStudentRegister?: () => void;
  onNavigateCompanyRegister?: () => void;
}

export function LoginView({
  apiClient,
  onNavigateLanding,
  onNavigateStudentRegister,
  onNavigateCompanyRegister,
}: LoginViewProps) {
  const { signIn, sessionExpiredMessage, clearExpiredMessage } = useAuth();
  const [authMethod, setAuthMethod] = useState<AuthMethod>('api_key');
  const [apiKey, setApiKey] = useState('');
  const [bearerJwt, setBearerJwt] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    clearExpiredMessage();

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
      <div style={{ position: 'fixed', top: '1rem', left: '1rem', right: '1rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', pointerEvents: 'auto' }}>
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
            Authenticate with a server-verified Admin API Key or a signed HS256 Bearer JWT.
            Credentials are stored in session memory only and never hardcoded.
          </p>
        </div>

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
            <div className="radio-row">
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
            </div>
          </fieldset>

          {authMethod === 'api_key' ? (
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
          ) : (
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
