import React, { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationRunStatusResponse,
  HealthResponse,
  OrganizationSummaryResponse,
  ReadinessResponse,
} from '../types/api';
import { addTrackedRunId, clearTrackedRunIds, getTrackedRunIds } from '../utils/runHistory';
import { ActivityIcon, BuildingIcon, CheckCircleIcon, RefreshIcon, ShieldCheckIcon } from './ui/Icons';
import { EmptyState, KpiCard, Modal, SkeletonGrid } from './ui/Primitives';

interface OverviewViewProps {
  apiClient: PmisApiClient;
  onSelectRun: (runId: string, tab?: 'results' | 'validation') => void;
}

export function OverviewView({ apiClient, onSelectRun }: OverviewViewProps) {
  const { session } = useAuth();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [runs, setRuns] = useState<AllocationRunStatusResponse[]>([]);
  const [missingRunIds, setMissingRunIds] = useState<string[]>([]);
  const [lookupId, setLookupId] = useState('');
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [companies, setCompanies] = useState<OrganizationSummaryResponse[]>([]);
  const [companiesLoading, setCompaniesLoading] = useState(false);
  const [companiesError, setCompaniesError] = useState<string | null>(null);
  const [companyActionId, setCompanyActionId] = useState<string | null>(null);
  const [companyActionNotice, setCompanyActionNotice] = useState<string | null>(null);
  const [companyStatusFilter, setCompanyStatusFilter] = useState<string>('ALL');
  const [companySearch, setCompanySearch] = useState<string>('');
  const [rejectTarget, setRejectTarget] = useState<OrganizationSummaryResponse | null>(null);
  const [rejectReason, setRejectReason] = useState<string>('');

  const loadDashboard = useCallback(async () => {
    if (!session) return;
    setLoading(true);
    setError(null);

    try {
      const [h, r] = await Promise.all([
        apiClient.getHealth(),
        apiClient.getReadiness(),
      ]);
      setHealth(h);
      setReadiness(r);

      const trackedIds = getTrackedRunIds(session);
      const loadedRuns: AllocationRunStatusResponse[] = [];
      const notFound: string[] = [];

      await Promise.all(
        trackedIds.map(async (id) => {
          try {
            const status = await apiClient.getRunStatus(id, session);
            loadedRuns.push(status);
          } catch (err) {
            if (err instanceof ApiClientError && err.status === 404) {
              notFound.push(id);
            } else if (err instanceof ApiClientError && err.isUnauthorized) {
              throw err;
            }
          }
        }),
      );

      loadedRuns.sort(
        (a, b) => new Date(b.submitted_at).getTime() - new Date(a.submitted_at).getTime(),
      );
      setRuns(loadedRuns);
      setMissingRunIds(notFound);

      if (
        session.role === 'SCHEME_ADMIN' &&
        typeof apiClient.listRegisteredCompanies === 'function'
      ) {
        setCompaniesLoading(true);
        setCompaniesError(null);
        try {
          const orgRes = await apiClient.listRegisteredCompanies(session);
          setCompanies(orgRes.organizations);
        } catch (orgErr) {
          if (orgErr instanceof ApiClientError) {
            setCompaniesError(`${orgErr.code}: ${orgErr.message}`);
          } else {
            setCompaniesError('Failed to load registered company approvals.');
          }
        } finally {
          setCompaniesLoading(false);
        }
      }
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError(err.message);
      } else {
        setError('Failed to load system status.');
      }
    } finally {
      setLoading(false);
    }
  }, [apiClient, session]);

  useEffect(() => {
    void loadDashboard();
  }, [loadDashboard]);

  const handleLookupSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    const trimmed = lookupId.trim();
    if (!trimmed) {
      setLookupError('Enter a Run ID to look up.');
      return;
    }
    setLookupError(null);
    try {
      await apiClient.getRunStatus(trimmed, session);
      addTrackedRunId(trimmed, session);
      setLookupId('');
      await loadDashboard();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setLookupError(err.message);
      } else {
        setLookupError('Failed to look up allocation run.');
      }
    }
  };

  const handleClearHistory = () => {
    clearTrackedRunIds(session);
    setRuns([]);
    setMissingRunIds([]);
  };

  const handleApproveCompany = async (organizationId: string) => {
    if (!session || typeof apiClient.approveCompany !== 'function') return;
    setCompanyActionId(organizationId);
    setCompaniesError(null);
    setCompanyActionNotice(null);
    try {
      const updated = await apiClient.approveCompany(organizationId, session);
      setCompanies((prev) =>
        prev.map((org) => (org.organization_id === organizationId ? updated : org)),
      );
      setCompanyActionNotice(`Approved ${updated.company_name} (${updated.organization_id}).`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setCompaniesError(`${err.code}: ${err.message}`);
      } else {
        setCompaniesError('Failed to approve organization.');
      }
    } finally {
      setCompanyActionId(null);
    }
  };

  const handleRejectCompany = async (organizationId: string, reasonText: string) => {
    if (!session || typeof apiClient.rejectCompany !== 'function') return;
    setCompanyActionId(organizationId);
    setCompaniesError(null);
    setCompanyActionNotice(null);
    try {
      const reason = reasonText.trim() || 'Rejected during admin verification review.';
      const updated = await apiClient.rejectCompany(
        organizationId,
        { reason },
        session,
      );
      setCompanies((prev) =>
        prev.map((org) => (org.organization_id === organizationId ? updated : org)),
      );
      setCompanyActionNotice(`Rejected ${updated.company_name} (${updated.organization_id}).`);
      setRejectTarget(null);
      setRejectReason('');
    } catch (err) {
      if (err instanceof ApiClientError) {
        setCompaniesError(`${err.code}: ${err.message}`);
      } else {
        setCompaniesError('Failed to reject organization.');
      }
    } finally {
      setCompanyActionId(null);
    }
  };

  const counts = {
    total: runs.length,
    queued: runs.filter((r) => r.status === 'PENDING' || r.status === 'QUEUED').length,
    running: runs.filter((r) => r.status === 'RUNNING').length,
    completed: runs.filter((r) => r.status === 'COMPLETED').length,
    failed: runs.filter((r) => r.status === 'FAILED').length,
  };

  const pendingCompaniesCount = companies.filter((c) => c.approval_status === 'PENDING_APPROVAL').length;
  const filteredCompanies = companies.filter((org) => {
    const matchesStatus =
      companyStatusFilter === 'ALL' || org.approval_status === companyStatusFilter;
    const q = companySearch.trim().toLowerCase();
    const matchesSearch =
      !q ||
      org.company_name.toLowerCase().includes(q) ||
      org.official_email.toLowerCase().includes(q) ||
      org.industry.toLowerCase().includes(q) ||
      org.organization_id.toLowerCase().includes(q);
    return matchesStatus && matchesSearch;
  });

  if (loading && !health) {
    return (
      <div className="stack" aria-busy="true">
        <div className="section-header">
          <div>
            <h2>System Overview</h2>
            <p className="muted">Loading system health, readiness, and session telemetry...</p>
          </div>
        </div>
        <SkeletonGrid count={3} />
      </div>
    );
  }

  return (
    <div className="stack">
      <div className="section-header">
        <div>
          <h2>System Overview</h2>
          <p className="muted">Live API liveness, database readiness, company approvals, and session-tracked allocation runs.</p>
        </div>
        <button type="button" className="btn btn-secondary" onClick={() => void loadDashboard()} disabled={loading}>
          <RefreshIcon size={15} />
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {error && (
        <div className="alert alert-danger" role="alert">
          <span>{error}</span>
          <button type="button" className="btn btn-small btn-secondary" onClick={() => void loadDashboard()}>
            Retry
          </button>
        </div>
      )}

      {/* Health & Readiness Cards */}
      <div className="card-grid">
        <KpiCard
          tone="success"
          label={<span>API Liveness (<code>/health</code>)</span>}
          icon={<ActivityIcon size={17} />}
          value={
            <span className={`badge ${health?.status === 'HEALTHY' ? 'badge-success' : 'badge-warning'}`}>
              {health?.status ?? 'UNKNOWN'}
            </span>
          }
          meta={`DB Connected: ${health?.database_connected ? 'Yes' : 'No'} • Dialect: ${health?.dialect ?? 'n/a'} • v${health?.version ?? '—'}`}
        />

        <KpiCard
          tone="blue"
          label={<span>Service Readiness (<code>/ready</code>)</span>}
          icon={<CheckCircleIcon size={17} />}
          value={
            <span className={`badge ${readiness?.ready ? 'badge-success' : 'badge-danger'}`}>
              {readiness?.ready ? 'READY' : 'NOT READY'}
            </span>
          }
          meta={`Schema OK: ${readiness?.components?.database?.schema_ok ? 'Yes' : 'No'}${readiness?.reason ? ` • ${readiness.reason}` : ''}`}
        />

        <KpiCard
          tone="violet"
          label="Outbox Queue"
          icon={<ShieldCheckIcon size={17} />}
          value={`${readiness?.components?.outbox_queue?.pending_events ?? '—'} pending`}
          meta={
            `Status: ${readiness?.components.outbox_queue.status ?? 'UNKNOWN'}` +
            (readiness?.components.outbox_queue.oldest_pending_seconds != null
              ? ` • Oldest: ${readiness.components.outbox_queue.oldest_pending_seconds}s`
              : '')
          }
        />

        {session?.role === 'SCHEME_ADMIN' &&
          typeof apiClient.listRegisteredCompanies === 'function' && (
            <KpiCard
              tone={pendingCompaniesCount > 0 ? 'warning' : 'navy'}
              label="Registered Companies"
              icon={<BuildingIcon size={17} />}
              value={companiesLoading ? '...' : `${companies.length} total`}
              meta={`${pendingCompaniesCount} pending admin approval`}
            />
          )}
      </div>

      {/* Session-Tracked Run Status Counts */}
      <section className="panel" aria-labelledby="tracked-runs-heading">
        <div className="section-header">
          <div>
            <h3 id="tracked-runs-heading" style={{ margin: 0 }}>Session-Tracked Allocation Runs</h3>
            <p className="muted">
              Tracks runs submitted or looked up via <code>GET /api/v1/allocations/runs/&#123;run_id&#125;</code> during this browser session.
            </p>
          </div>
          {runs.length > 0 && (
            <button type="button" className="btn btn-small btn-secondary" onClick={handleClearHistory}>
              Clear Tracked List
            </button>
          )}
        </div>

        <div className="stat-strip" style={{ margin: '1rem 0' }}>
          <div className="stat-chip">Total Tracked: <strong>{counts.total}</strong></div>
          <div className="stat-chip">Queued/Pending: <strong>{counts.queued}</strong></div>
          <div className="stat-chip">Running: <strong>{counts.running}</strong></div>
          <div className="stat-chip">Completed: <strong>{counts.completed}</strong></div>
          <div className="stat-chip">Failed: <strong>{counts.failed}</strong></div>
        </div>

        <form className="inline-form" onSubmit={handleLookupSubmit} style={{ marginBottom: '1rem' }}>
          <label htmlFor="run-lookup-input" className="sr-only">Track existing Run ID</label>
          <input
            id="run-lookup-input"
            type="text"
            placeholder="Paste existing Run ID (UUID) to track..."
            value={lookupId}
            onChange={(e) => setLookupId(e.target.value)}
          />
          <button type="submit" className="btn btn-secondary">Track Run</button>
        </form>

        {lookupError && (
          <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
            {lookupError}
          </div>
        )}

        {missingRunIds.length > 0 && (
          <div className="alert alert-info" style={{ marginBottom: '1rem' }}>
            {missingRunIds.length} previously tracked run ID(s) were not found in the current database.
          </div>
        )}

        {runs.length === 0 ? (
          <EmptyState
            icon={<ActivityIcon size={20} />}
            title="Run History Empty"
            description="No allocation runs tracked yet. Submit a new run or paste an existing Run ID above."
          />
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Run ID</th>
                  <th>Status</th>
                  <th>Progress</th>
                  <th>Case B Policy</th>
                  <th>Submitted At</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((run) => (
                  <tr key={run.run_id}>
                    <td><code>{run.run_id}</code></td>
                    <td>
                      <span className={`badge status-${run.status.toLowerCase()}`}>
                        {run.status}
                      </span>
                    </td>
                    <td>{run.progress_percent}%</td>
                    <td>
                      <code>{run.dereservation_mode ?? 'rematch'}</code>{' '}
                      ({(run.enable_case_b_dereservation ?? true) ? 'Case B On' : 'Case B Off'})
                    </td>
                    <td>{new Date(run.submitted_at).toLocaleString()}</td>
                    <td className="action-cell">
                      <button
                        type="button"
                        className="btn btn-small btn-primary"
                        onClick={() => onSelectRun(run.run_id, 'results')}
                        disabled={run.status !== 'COMPLETED'}
                      >
                        Results
                      </button>
                      <button
                        type="button"
                        className="btn btn-small btn-secondary"
                        onClick={() => onSelectRun(run.run_id, 'validation')}
                        disabled={run.status !== 'COMPLETED'}
                      >
                        Validation &amp; Explanations
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {session?.role === 'SCHEME_ADMIN' &&
        typeof apiClient.listRegisteredCompanies === 'function' && (
          <section className="card" aria-label="Registered Company Approvals">
            <div className="section-header" style={{ marginBottom: '1rem' }}>
              <div>
                <h2 style={{ margin: 0, fontSize: '1.22rem' }}>Registered Company Approvals</h2>
                <p className="muted" style={{ margin: '0.25rem 0 0' }}>
                  Approve or reject self-registered industry organizations via{' '}
                  <code>/api/v1/auth/companies</code>.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-small btn-secondary"
                onClick={() => void loadDashboard()}
                disabled={companiesLoading}
              >
                <RefreshIcon size={14} />
                {companiesLoading ? 'Refreshing...' : 'Refresh Companies'}
              </button>
            </div>

            {companies.length > 0 && (
              <div className="filter-bar" style={{ marginBottom: '1rem' }}>
                <div className="field" style={{ flex: 1, minWidth: 200 }}>
                  <label htmlFor="company-approval-search">Search Companies</label>
                  <input
                    id="company-approval-search"
                    type="text"
                    placeholder="Filter by name, email, industry, or org ID..."
                    value={companySearch}
                    onChange={(e) => setCompanySearch(e.target.value)}
                  />
                </div>
                <div className="field" style={{ minWidth: 190 }}>
                  <label htmlFor="company-approval-status-filter">Approval Status</label>
                  <select
                    id="company-approval-status-filter"
                    value={companyStatusFilter}
                    onChange={(e) => setCompanyStatusFilter(e.target.value)}
                  >
                    <option value="ALL">All Statuses</option>
                    <option value="PENDING_APPROVAL">Pending Approval</option>
                    <option value="APPROVED">Approved</option>
                    <option value="REJECTED">Rejected</option>
                  </select>
                </div>
              </div>
            )}

            {companyActionNotice && (
              <div className="alert alert-success" role="status" style={{ marginBottom: '1rem' }}>
                {companyActionNotice}
              </div>
            )}

            {companiesError && (
              <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
                {companiesError}
              </div>
            )}

            {filteredCompanies.length === 0 ? (
              <EmptyState
                icon={<BuildingIcon size={20} />}
                title="No companies match the current view"
                description={
                  companies.length === 0
                    ? 'No self-registered companies in the approval queue yet.'
                    : 'Clear or adjust your search or status filter to view registered companies.'
                }
              />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Company</th>
                      <th>Official Email</th>
                      <th>Industry</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredCompanies.map((org) => (
                      <tr key={org.organization_id}>
                        <td>
                          <strong>{org.company_name}</strong>
                          <div className="muted" style={{ fontSize: '0.8rem' }}>
                            <code>{org.organization_id}</code> · {org.contact_person}
                          </div>
                        </td>
                        <td>{org.official_email}</td>
                        <td>{org.industry}</td>
                        <td>
                          <span
                            className={`badge ${
                              org.approval_status === 'APPROVED'
                                ? 'badge-eligible'
                                : org.approval_status === 'REJECTED'
                                  ? 'badge-danger'
                                  : 'badge-warning'
                            }`}
                          >
                            {org.approval_status}
                          </span>
                        </td>
                        <td className="action-cell">
                          {org.approval_status !== 'APPROVED' && (
                            <button
                              type="button"
                              className="btn btn-small btn-primary"
                              disabled={companyActionId === org.organization_id}
                              onClick={() => void handleApproveCompany(org.organization_id)}
                            >
                              Approve
                            </button>
                          )}
                          {org.approval_status !== 'REJECTED' && (
                            <button
                              type="button"
                              className="btn btn-small btn-secondary"
                              disabled={companyActionId === org.organization_id}
                              onClick={() => {
                                setRejectReason('');
                                setRejectTarget(org);
                              }}
                            >
                              Reject
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        )}

      <Modal
        open={Boolean(rejectTarget)}
        titleId="reject-company-modal-title"
        title="Reject Organization Registration"
        onClose={() => {
          if (!companyActionId) {
            setRejectTarget(null);
            setRejectReason('');
          }
        }}
      >
        {rejectTarget && (
          <div className="stack">
            <p className="muted" style={{ margin: 0 }}>
              Provide an optional verification reason for rejecting{' '}
              <strong>{rejectTarget.company_name}</strong> (<code>{rejectTarget.organization_id}</code>).
            </p>
            <div className="field">
              <label htmlFor="company-reject-reason">Rejection Reason</label>
              <textarea
                id="company-reject-reason"
                rows={3}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Rejected during admin verification review."
                disabled={Boolean(companyActionId)}
              />
            </div>
            <div className="modal-actions">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={Boolean(companyActionId)}
                onClick={() => {
                  setRejectTarget(null);
                  setRejectReason('');
                }}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={Boolean(companyActionId)}
                onClick={() => void handleRejectCompany(rejectTarget.organization_id, rejectReason)}
              >
                {companyActionId === rejectTarget.organization_id ? 'Rejecting...' : 'Confirm Rejection'}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
