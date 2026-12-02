import React, { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationValidationResponse,
  CandidateExplanationResponse,
} from '../types/api';

interface ValidationAndExplanationsViewProps {
  apiClient: PmisApiClient;
  initialRunId: string;
}

export function ValidationAndExplanationsView({
  apiClient,
  initialRunId,
}: ValidationAndExplanationsViewProps) {
  const { session } = useAuth();
  const [runId, setRunId] = useState(initialRunId);
  const [validation, setValidation] = useState<AllocationValidationResponse | null>(null);
  const [valLoading, setValLoading] = useState(false);
  const [valError, setValError] = useState<string | null>(null);

  const isApplicant = session?.role === 'APPLICANT';
  const canViewValidation =
    session?.role === 'SCHEME_ADMIN' || session?.role === 'SYSTEM_AUDITOR';
  const canViewExplanation =
    session?.role === 'APPLICANT' ||
    session?.role === 'SCHEME_ADMIN' ||
    session?.role === 'SYSTEM_AUDITOR';

  const [candidateId, setCandidateId] = useState(
    isApplicant ? (session?.userId ?? '') : '',
  );
  const [explanation, setExplanation] = useState<CandidateExplanationResponse | null>(null);
  const [expLoading, setExpLoading] = useState(false);
  const [expError, setExpError] = useState<string | null>(null);

  useEffect(() => {
    setRunId(initialRunId);
  }, [initialRunId]);

  useEffect(() => {
    if (isApplicant && session?.userId) {
      setCandidateId(session.userId);
    }
  }, [isApplicant, session?.userId]);

  const fetchValidation = useCallback(async () => {
    if (!session || !runId.trim() || !canViewValidation) return;
    setValLoading(true);
    setValError(null);
    try {
      const res = await apiClient.getRunValidation(runId.trim(), session);
      setValidation(res);
    } catch (err) {
      setValidation(null);
      if (err instanceof ApiClientError) {
        setValError(`${err.code}: ${err.message}`);
      } else {
        setValError('Unable to load validation report.');
      }
    } finally {
      setValLoading(false);
    }
  }, [apiClient, session, runId, canViewValidation]);

  useEffect(() => {
    if (runId.trim() && canViewValidation) {
      void fetchValidation();
    }
  }, [fetchValidation, runId, canViewValidation]);

  const handleFetchExplanation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session || !runId.trim() || !candidateId.trim() || !canViewExplanation) return;
    setExpLoading(true);
    setExpError(null);
    try {
      const res = await apiClient.getCandidateExplanation(
        runId.trim(),
        candidateId.trim(),
        session,
      );
      setExplanation(res);
    } catch (err) {
      setExplanation(null);
      if (err instanceof ApiClientError) {
        setExpError(`${err.code}: ${err.message}`);
      } else {
        setExpError('Unable to retrieve candidate explanation.');
      }
    } finally {
      setExpLoading(false);
    }
  };

  return (
    <div className="stack">
      <div className="section-header">
        <div>
          <h2>Validation &amp; Candidate Explanations</h2>
          <p className="muted">
            Inspect mathematical stability, vertical quota compliance, and authorized candidate narratives.
          </p>
        </div>
      </div>

      <div className="panel inline-form">
        <div className="field" style={{ flex: 1 }}>
          <label htmlFor="val-run-id">Target Run ID</label>
          <input
            id="val-run-id"
            type="text"
            placeholder="Enter completed Run ID"
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
          />
        </div>
        {canViewValidation && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={!runId.trim() || valLoading}
            onClick={() => void fetchValidation()}
          >
            {valLoading ? 'Loading Report...' : 'Load Validation Report'}
          </button>
        )}
      </div>

      {/* Validation Section */}
      <section className="panel" aria-labelledby="validation-section-heading">
        <h3 id="validation-section-heading">Matching &amp; Quota Validation Report</h3>

        {!canViewValidation ? (
          <div className="alert alert-info">
            Validation audit reports require <strong>SCHEME_ADMIN</strong> or{' '}
            <strong>SYSTEM_AUDITOR</strong> role.
          </div>
        ) : (
          <>
            {valError && (
              <div className="alert alert-danger" role="alert">
                {valError}
              </div>
            )}

            {!valLoading && !valError && !validation && (
              <div className="empty-state">
                <p>Enter a completed Run ID above to inspect validation metrics.</p>
              </div>
            )}

            {validation && (
              <div className="stack">
                <div className="alert alert-warning" role="note">
                  <strong>Statutory Reservation Scope:</strong>{' '}
                  {validation.statutory_reservation_scope}
                </div>

                <div className="card-grid">
                  <div className="card">
                    <div className="card-label">Overall Matching Validity</div>
                    <div className="card-value">
                      <span className={`badge ${validation.is_valid ? 'badge-success' : 'badge-danger'}`}>
                        {validation.is_valid ? 'VALID' : 'INVALID'}
                      </span>
                    </div>
                    <div className="card-meta">
                      Run Stability Audit: {validation.is_stable ? '0 blocking pairs in this run (within enforced vertical scope)' : `${validation.blocking_pair_count} blocking pair(s)`}
                    </div>
                  </div>

                  <div className="card">
                    <div className="card-label">Vertical Quota Check (GEN/SC/ST/OBC_NCL/EWS)</div>
                    <div className="card-value">
                      <span className={`badge ${validation.is_quota_compliant ? 'badge-success' : 'badge-danger'}`}>
                        {validation.is_quota_compliant ? 'VERTICAL QUOTAS MET' : 'VIOLATIONS DETECTED'}
                      </span>
                    </div>
                    <div className="card-meta">
                      Vertical Quota Violations: {validation.quota_violations_count}
                    </div>
                  </div>

                  <div className="card">
                    <div className="card-label">Horizontal Reservations (Women, PwD)</div>
                    <div className="card-value">
                      <span className="badge badge-warning">DEFERRED / NOT ENFORCED</span>
                    </div>
                    <div className="card-meta">
                      Not operationalized in current engine scope; vertical compliance does not imply full statutory compliance.
                    </div>
                  </div>
                </div>

                {validation.validation_details && (
                  <details className="details-box">
                    <summary>Raw Validation Details</summary>
                    <pre>{JSON.stringify(validation.validation_details, null, 2)}</pre>
                  </details>
                )}
              </div>
            )}
          </>
        )}
      </section>

      {/* Explanations Section */}
      <section className="panel" aria-labelledby="explanation-section-heading">
        <h3 id="explanation-section-heading">Candidate Allocation Explanation</h3>

        {!canViewExplanation ? (
          <div className="alert alert-info">
            Candidate explanations are restricted to <strong>APPLICANT</strong> (own ID only),{' '}
            <strong>SCHEME_ADMIN</strong>, and <strong>SYSTEM_AUDITOR</strong>.
          </div>
        ) : (
          <>
            <form className="inline-form" onSubmit={handleFetchExplanation}>
              <div className="field" style={{ flex: 1 }}>
                <label htmlFor="exp-candidate-id">Candidate ID</label>
                <input
                  id="exp-candidate-id"
                  type="text"
                  placeholder="e.g. DEMO-SYNTHETIC-CAND-001"
                  value={candidateId}
                  onChange={(e) => setCandidateId(e.target.value)}
                  disabled={isApplicant}
                  required
                />
              </div>
              <button
                type="submit"
                className="btn btn-primary"
                disabled={expLoading || !runId.trim() || !candidateId.trim()}
              >
                {expLoading ? 'Fetching...' : 'Fetch Explanation'}
              </button>
            </form>

            {expError && (
              <div className="alert alert-danger" role="alert">
                {expError}
              </div>
            )}

            {explanation && (
              <div className="explanation-card">
                <div className="section-header">
                  <div>
                    <strong>Candidate:</strong> <code>{explanation.candidate_id}</code>
                  </div>
                  <span className={`badge ${explanation.is_matched ? 'badge-success' : 'badge-warning'}`}>
                    {explanation.is_matched ? 'MATCHED' : 'UNMATCHED'}
                  </span>
                </div>

                <p className="narrative-text">{explanation.narrative}</p>

                <div className="stat-strip">
                  <div className="stat-chip">
                    Assigned Internship: <strong>{explanation.assigned_internship_id ?? 'None'}</strong>
                  </div>
                  <div className="stat-chip">
                    Preference Rank: <strong>{explanation.assigned_preference_rank ?? '—'}</strong>
                  </div>
                  <div className="stat-chip">
                    Compartment: <strong>{explanation.quota_compartment ?? '—'}</strong>
                  </div>
                  {explanation.compatibility_score != null && (
                    <div className="stat-chip">
                      Advisory Compatibility: <strong>{explanation.compatibility_score.toFixed(1)}</strong> (prediction only, not selection probability)
                    </div>
                  )}
                </div>

                {explanation.rejection_details.length > 0 && (
                  <details className="details-box">
                    <summary>Preference Rejection Details ({explanation.rejection_details.length})</summary>
                    <pre>{JSON.stringify(explanation.rejection_details, null, 2)}</pre>
                  </details>
                )}
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
