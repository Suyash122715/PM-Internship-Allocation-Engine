import React, { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationValidationResponse,
  CandidateExplanationResponse,
} from '../types/api';
import { FileAuditIcon, ShieldCheckIcon } from './ui/Icons';
import { EmptyState, KpiCard, PageHeader, SkeletonGrid } from './ui/Primitives';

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
      <PageHeader
        title="Validation & Candidate Explanations"
        badge={<span className="badge badge-eligible">LIVE API</span>}
        subtitle="Inspect mathematical stability, vertical quota compliance, and authorized candidate narratives."
      />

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
      <section className="panel stack" aria-labelledby="validation-section-heading">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <ShieldCheckIcon size={18} />
          <h3 id="validation-section-heading" style={{ margin: 0 }}>
            Matching &amp; Quota Validation Report
          </h3>
        </div>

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

            {valLoading && <SkeletonGrid count={3} />}

            {!valLoading && !valError && !validation && (
              <EmptyState
                icon={<ShieldCheckIcon size={20} />}
                title="No validation report loaded"
                description="Enter a completed Run ID above to inspect validation metrics."
              />
            )}

            {validation && (
              <div className="stack">
                <div className="alert alert-warning" role="note">
                  <span>
                    <strong>Statutory Reservation Scope:</strong>{' '}
                    {validation.statutory_reservation_scope}
                  </span>
                </div>

                <div className="card-grid">
                  <KpiCard
                    tone={validation.is_valid ? 'success' : 'warning'}
                    label="Overall Matching Validity"
                    value={
                      <span className={`badge ${validation.is_valid ? 'badge-success' : 'badge-danger'}`}>
                        {validation.is_valid ? 'VALID' : 'INVALID'}
                      </span>
                    }
                    meta={
                      validation.is_stable
                        ? '0 blocking pairs in this run (within enforced vertical scope)'
                        : `${validation.blocking_pair_count} blocking pair(s)`
                    }
                  />

                  <KpiCard
                    tone={validation.is_quota_compliant ? 'success' : 'warning'}
                    label="Vertical Quota Check (GEN/SC/ST/OBC_NCL/EWS)"
                    value={
                      <span className={`badge ${validation.is_quota_compliant ? 'badge-success' : 'badge-danger'}`}>
                        {validation.is_quota_compliant ? 'VERTICAL QUOTAS MET' : 'VIOLATIONS DETECTED'}
                      </span>
                    }
                    meta={`Vertical Quota Violations: ${validation.quota_violations_count}`}
                  />

                  {(() => {
                    const horizReport = (validation.validation_details as {
                      horizontal_quota_report?: {
                        enforced?: boolean;
                        internships?: Record<
                          string,
                          Record<
                            string,
                            {
                              compartment_seats: number;
                              women_target: number;
                              women_held: number;
                              women_shortfall: number;
                              pwd_target: number;
                              pwd_held: number;
                              pwd_shortfall: number;
                              dual_eligible_overlap_held: number;
                            }
                          >
                        >;
                      };
                    } | null)?.horizontal_quota_report;
                    const horizEnforced = Boolean(horizReport?.enforced);
                    const totalShortfall = horizEnforced && horizReport?.internships
                      ? Object.values(horizReport.internships).reduce(
                          (acc, comps) =>
                            acc +
                            Object.values(comps).reduce(
                              (cAcc, row) => cAcc + (row.women_shortfall || 0) + (row.pwd_shortfall || 0),
                              0,
                            ),
                          0,
                        )
                      : 0;
                    return (
                      <KpiCard
                        tone={!horizEnforced ? 'warning' : totalShortfall > 0 ? 'warning' : 'success'}
                        label="Horizontal Reservations (Women, PwD)"
                        value={
                          horizEnforced ? (
                            <span className={`badge ${totalShortfall > 0 ? 'badge-warning' : 'badge-success'}`}>
                              {totalShortfall > 0 ? `ENFORCED (${totalShortfall} SHORTFALL)` : 'ENFORCED & MET'}
                            </span>
                          ) : (
                            <span className="badge badge-warning">DEFERRED / NOT ENFORCED</span>
                          )
                        }
                        meta={
                          horizEnforced
                            ? 'Floor rounding inside each vertical compartment; overlapping eligibility; same-compartment merit fallback.'
                            : 'Not operationalized in current run scope; enable toggle on Create Allocation Run to enforce.'
                        }
                      />
                    );
                  })()}
                </div>

                {(() => {
                  const horizReport = (validation.validation_details as {
                    horizontal_quota_report?: {
                      enforced?: boolean;
                      internships?: Record<
                        string,
                        Record<
                          string,
                          {
                            compartment_seats: number;
                            women_target: number;
                            women_held: number;
                            women_shortfall: number;
                            pwd_target: number;
                            pwd_held: number;
                            pwd_shortfall: number;
                            dual_eligible_overlap_held: number;
                          }
                        >
                      >;
                    };
                  } | null)?.horizontal_quota_report;
                  if (!horizReport?.enforced || !horizReport.internships) return null;
                  const rows = Object.entries(horizReport.internships).flatMap(([iid, comps]) =>
                    Object.entries(comps).map(([comp, stats]) => ({ iid, comp, ...stats })),
                  );
                  if (rows.length === 0) return null;
                  return (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Internship ID</th>
                            <th>Compartment</th>
                            <th>Seats</th>
                            <th>Women (Held / Target)</th>
                            <th>PwD (Held / Target)</th>
                            <th>Overlap</th>
                            <th>Shortfall</th>
                          </tr>
                        </thead>
                        <tbody>
                          {rows.map((r) => (
                            <tr key={`${r.iid}-${r.comp}`}>
                              <td><code>{r.iid}</code></td>
                              <td>{r.comp}</td>
                              <td>{r.compartment_seats}</td>
                              <td>{r.women_held} / {r.women_target}</td>
                              <td>{r.pwd_held} / {r.pwd_target}</td>
                              <td>{r.dual_eligible_overlap_held}</td>
                              <td>
                                {r.women_shortfall + r.pwd_shortfall > 0 ? (
                                  <span className="badge badge-warning">
                                    W:{r.women_shortfall} / P:{r.pwd_shortfall}
                                  </span>
                                ) : (
                                  <span className="badge badge-success">Met</span>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  );
                })()}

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
      <section className="panel stack" aria-labelledby="explanation-section-heading">
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <FileAuditIcon size={18} />
          <h3 id="explanation-section-heading" style={{ margin: 0 }}>
            Candidate Allocation Explanation
          </h3>
        </div>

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
                      Advisory Compatibility: <strong>{explanation.compatibility_score.toFixed(1)}</strong>{' '}
                      (prediction only, not selection probability)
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
