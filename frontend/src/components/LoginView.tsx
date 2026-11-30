import React, { useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type { AuthMethod, AuthSession, UserRole } from '../types/api';

interface LoginViewProps {
  apiClient: PmisApiClient;
}

export function LoginView({ apiClient }: LoginViewProps) {
  const { signIn, sessionExpiredMessage, clearExpiredMessage } = useAuth();
  const [authMethod, setAuthMethod] = useState<AuthMethod>('api_key');
  const [apiKey, setApiKey] = useState('');
  const [role, setRole] = useState<UserRole>('SCHEME_ADMIN');
  const [userId, setUserId] = useState('');
  const [organizationId, setOrganizationId] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    clearExpiredMessage();

    let candidateSession: AuthSession;
    if (authMethod === 'api_key') {
      const trimmedKey = apiKey.trim();
      if (!trimmedKey) {
        setError('API key is required.');
        return;
      }
      candidateSession = {
        method: 'api_key',
        role: 'SCHEME_ADMIN',
        userId: 'admin-service',
        credential: trimmedKey,
      };
    } else {
      const trimmedUser = userId.trim();
      if (!trimmedUser) {
        setError('User ID is required.');
        return;
      }
      if (role === 'EMPLOYER' && !organizationId.trim()) {
        setError('Organization / Internship ID is required for EMPLOYER role.');
        return;
      }
      const orgPart = role === 'EMPLOYER' ? `:${organizationId.trim()}` : '';
      candidateSession = {
        method: 'bearer_role',
        role,
        userId: trimmedUser,
        organizationId: role === 'EMPLOYER' ? organizationId.trim() : undefined,
        credential: `${role}:${trimmedUser}${orgPart}`,
      };
    }

    setIsSubmitting(true);
    try {
      // Verify credentials against the backend authenticate_user guard.
      // Expect 404 RUN_NOT_FOUND for valid credentials, or 401 for invalid credentials.
      await apiClient.getRunStatus('__auth_verify__', candidateSession);
      signIn(candidateSession);
    } catch (err) {
      if (err instanceof ApiClientError) {
        if (err.status === 404) {
          // Authenticated successfully; probe ID simply does not exist.
          signIn(candidateSession);
          return;
        }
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
      <div className="login-card" role="region" aria-labelledby="login-heading">
        <div className="login-header">
          <span className="badge badge-info">SIH25033 • PMIS Engine</span>
          <h1 id="login-heading">Administrative Console Sign In</h1>
          <p className="muted">
            Authenticate against the PMIS FastAPI service. Credentials are held in session storage
            only and never embedded in client configuration.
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
                  value="bearer_role"
                  checked={authMethod === 'bearer_role'}
                  onChange={() => setAuthMethod('bearer_role')}
                />
                <span>Role Bearer Token</span>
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
            <>
              <div className="field">
                <label htmlFor="role-select">Role</label>
                <select
                  id="role-select"
                  value={role}
                  onChange={(e) => setRole(e.target.value as UserRole)}
                >
                  <option value="SCHEME_ADMIN">SCHEME_ADMIN</option>
                  <option value="SYSTEM_AUDITOR">SYSTEM_AUDITOR</option>
                  <option value="EMPLOYER">EMPLOYER</option>
                  <option value="APPLICANT">APPLICANT</option>
                </select>
              </div>

              <div className="field">
                <label htmlFor="user-id-input">
                  {role === 'APPLICANT' ? 'Candidate ID' : 'User ID'}
                </label>
                <input
                  id="user-id-input"
                  type="text"
                  placeholder={role === 'APPLICANT' ? 'e.g. DEMO-SYNTHETIC-CAND-001' : 'e.g. admin-01'}
                  value={userId}
                  onChange={(e) => setUserId(e.target.value)}
                  required
                />
              </div>

              {role === 'EMPLOYER' && (
                <div className="field">
                  <label htmlFor="org-id-input">Organization / Internship ID</label>
                  <input
                    id="org-id-input"
                    type="text"
                    placeholder="e.g. DEMO-SYNTHETIC-INT-TECH"
                    value={organizationId}
                    onChange={(e) => setOrganizationId(e.target.value)}
                    required
                  />
                </div>
              )}
            </>
          )}

          <button type="submit" className="btn btn-primary btn-full" disabled={isSubmitting}>
            {isSubmitting ? 'Verifying Credentials...' : 'Sign In'}
          </button>
        </form>
      </div>
    </div>
  );
}
