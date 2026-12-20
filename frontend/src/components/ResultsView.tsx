import { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationResultsResponse,
  OfferVacancyListResponse,
  ReplacementProcessResponse,
} from '../types/api';
import { ActivityIcon } from './ui/Icons';
import { EmptyState, PageHeader, SkeletonGrid } from './ui/Primitives';

interface ResultsViewProps {
  apiClient: PmisApiClient;
  initialRunId: string;
}

export function ResultsView({ apiClient, initialRunId }: ResultsViewProps) {
  const { session } = useAuth();
  const [runId, setRunId] = useState(initialRunId);
  const [internshipFilter, setInternshipFilter] = useState(
    session?.role === 'EMPLOYER' ? (session.organizationId ?? '') : '',
  );
  const [compartmentFilter, setCompartmentFilter] = useState('');
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AllocationResultsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [vacancies, setVacancies] = useState<OfferVacancyListResponse | null>(null);
  const [vacError, setVacError] = useState<string | null>(null);
  const [repLoading, setRepLoading] = useState(false);
  const [repSummary, setRepSummary] = useState<ReplacementProcessResponse | null>(null);

  useEffect(() => {
    setRunId(initialRunId);
    setPage(1);
  }, [initialRunId]);

  const isApplicant = session?.role === 'APPLICANT';
  const isEmployer = session?.role === 'EMPLOYER';
  const isAdminOrAuditor = session?.role === 'SCHEME_ADMIN' || session?.role === 'SYSTEM_AUDITOR';

  const fetchResults = useCallback(async () => {
    if (!session || !runId.trim() || isApplicant) return;
    setLoading(true);
    setError(null);
    setVacError(null);
    try {
      const res = await apiClient.getRunResults(runId.trim(), session, {
        page,
        pageSize: 25,
        internshipId: internshipFilter.trim() || undefined,
        quotaCompartment: compartmentFilter || undefined,
      });
      setData(res);
      if (isAdminOrAuditor) {
        try {
          const vacRes = await apiClient.getRunVacancies(runId.trim(), session);
          setVacancies(vacRes);
        } catch {
          setVacancies(null);
        }
      }
    } catch (err) {
      setData(null);
      if (err instanceof ApiClientError) {
        setError(`${err.code}: ${err.message}`);
      } else {
        setError('Unable to retrieve allocation results.');
      }
    } finally {
      setLoading(false);
    }
  }, [apiClient, session, runId, page, internshipFilter, compartmentFilter, isApplicant, isAdminOrAuditor]);

  const handleProcessReplacements = async () => {
    if (!session || !runId.trim() || session.role !== 'SCHEME_ADMIN') return;
    setRepLoading(true);
    setVacError(null);
    setRepSummary(null);
    try {
      const proc = await apiClient.processRunReplacements(runId.trim(), session);
      setRepSummary(proc);
      await fetchResults();
    } catch (err) {
      setVacError(
        err instanceof ApiClientError ? `${err.code}: ${err.message}` : 'Replacement processing failed.',
      );
    } finally {
      setRepLoading(false);
    }
  };

  useEffect(() => {
    if (runId.trim() && !isApplicant) {
      void fetchResults();
    }
  }, [fetchResults, runId, isApplicant]);

  if (isApplicant) {
    return (
      <section className="panel stack">
        <PageHeader title="Allocation Results" />
        <div className="alert alert-warning" role="alert">
          <strong>Access Restricted (403 Policy):</strong> Applicants cannot view aggregate allocation
          results. Please use the <strong>Validation &amp; Explanations</strong> tab to view your
          personal allocation explanation.
        </div>
      </section>
    );
  }

  return (
    <div className="stack">
      <PageHeader
        title="Allocation Results"
        badge={<span className="badge badge-eligible">LIVE API</span>}
        subtitle={
          <span>
            Committed assignments from <code>GET /api/v1/allocations/runs/&#123;run_id&#125;/results</code>.
            {isEmployer && session?.organizationId && (
              <> Multi-tenant isolation active for organization <code>{session.organizationId}</code>.</>
            )}
          </span>
        }
      />

      <form
        className="panel filter-bar"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          void fetchResults();
        }}
      >
        <div className="field" style={{ flex: 1, minWidth: 200 }}>
          <label htmlFor="results-run-id">Run ID</label>
          <input
            id="results-run-id"
            type="text"
            placeholder="Enter completed Run ID"
            value={runId}
            onChange={(e) => setRunId(e.target.value)}
            required
          />
        </div>

        <div className="field" style={{ minWidth: 200 }}>
          <label htmlFor="results-internship-filter">Internship ID</label>
          <input
            id="results-internship-filter"
            type="text"
            placeholder={isEmployer ? 'Locked to your organization' : 'Optional filter'}
            value={internshipFilter}
            onChange={(e) => setInternshipFilter(e.target.value)}
            disabled={isEmployer}
          />
        </div>

        <div className="field" style={{ minWidth: 180 }}>
          <label htmlFor="results-compartment-filter">Quota Compartment</label>
          <select
            id="results-compartment-filter"
            value={compartmentFilter}
            onChange={(e) => {
              setCompartmentFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="">All Compartments</option>
            <option value="GEN">GEN</option>
            <option value="SC">SC</option>
            <option value="ST">ST</option>
            <option value="OBC_NCL">OBC_NCL</option>
            <option value="EWS">EWS</option>
          </select>
        </div>

        <div className="filter-actions">
          <button type="submit" className="btn btn-primary" disabled={loading || !runId.trim()}>
            {loading ? 'Loading...' : 'Load Results'}
          </button>
        </div>
      </form>

      {error && (
        <div className="alert alert-danger" role="alert">
          <span>{error}</span>
          <button type="button" className="btn btn-small btn-secondary" onClick={() => void fetchResults()}>
            Retry
          </button>
        </div>
      )}

      {loading && <SkeletonGrid count={3} />}

      {!loading && !error && !data && (
        <EmptyState
          icon={<ActivityIcon size={20} />}
          title="No run selected"
          description="Enter a completed Run ID above to inspect committed allocation results."
        />
      )}

      {data && (
        <>
          <div className="stat-strip">
            <div className="stat-chip">Candidates: <strong>{data.total_candidates}</strong></div>
            <div className="stat-chip">Matched: <strong>{data.matched_candidates}</strong></div>
            <div className="stat-chip">Unmatched: <strong>{data.unmatched_candidates}</strong></div>
            <div className="stat-chip">Total Openings: <strong>{data.total_openings}</strong></div>
            <div className="stat-chip">Vacant Seats: <strong>{data.vacant_seats}</strong></div>
          </div>

          <section className="panel">
            {data.results.length === 0 ? (
              <EmptyState
                title="No matching results"
                description="No allocation result records matched the current filters."
              />
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Candidate ID</th>
                      <th>Internship ID</th>
                      <th>Assignment Status</th>
                      <th>Quota Compartment</th>
                      <th>Offer Status &amp; Wave</th>
                      <th>Preference Rank</th>
                      <th>Reassigned</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.results.map((item) => (
                      <tr key={`${item.candidate_id}-${item.internship_id ?? 'none'}`}>
                        <td><code>{item.candidate_id}</code></td>
                        <td>{item.internship_id ? <code>{item.internship_id}</code> : '—'}</td>
                        <td>
                          <span className={`badge ${item.internship_id ? 'badge-success' : 'badge-warning'}`}>
                            {item.internship_id ? 'ALLOCATED' : 'UNMATCHED'}
                          </span>
                        </td>
                        <td>{item.quota_compartment ?? '—'}</td>
                        <td>
                          {item.offer_status ?? 'OFFERED'} (Wave #{item.offer_wave_number ?? 1})
                        </td>
                        <td>{item.preference_rank != null ? item.preference_rank : '—'}</td>
                        <td>{item.is_reassigned ? 'Yes' : 'No'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            <div className="pagination-bar">
              <span className="muted">
                Page {data.pagination.current_page} of {data.pagination.total_pages} ({data.pagination.total_items} total records)
              </span>
              <div className="action-cell">
                <button
                  type="button"
                  className="btn btn-small btn-secondary"
                  disabled={!data.pagination.has_previous || loading}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                >
                  Previous
                </button>
                <button
                  type="button"
                  className="btn btn-small btn-secondary"
                  disabled={!data.pagination.has_next || loading}
                  onClick={() => setPage((p) => p + 1)}
                >
                  Next
                </button>
              </div>
            </div>
          </section>

          {isAdminOrAuditor && vacancies && (
            <section className="panel">
              <div className="section-header" style={{ marginBottom: '0.85rem' }}>
                <div>
                  <h3 style={{ margin: 0 }}>Case C Vacancy &amp; Replacement Ledger</h3>
                  <p className="muted">
                    Mode: <code>{vacancies.replacement_mode}</code> • Max Waves: {vacancies.max_replacement_waves} •
                    TTL: {vacancies.replacement_ttl_hours}h •
                    Cutoff: {vacancies.replacement_cutoff_at ? new Date(vacancies.replacement_cutoff_at).toLocaleString() : 'Not Set'}
                  </p>
                </div>
                {session?.role === 'SCHEME_ADMIN' && vacancies.replacement_mode === 'CONSTRAINED_QUOTA_REFILL' && (
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={repLoading}
                    onClick={() => void handleProcessReplacements()}
                  >
                    {repLoading ? 'Processing Replacements...' : 'Process Pending Replacements'}
                  </button>
                )}
              </div>
              {vacError && <div className="alert alert-danger">{vacError}</div>}
              {repSummary && (
                <div className="alert alert-success" style={{ marginBottom: '0.85rem' }}>
                  Processed {repSummary.processed_vacancies} vacanc(y/ies): {repSummary.filled_count} filled,{' '}
                  {repSummary.exhausted_count} exhausted.
                </div>
              )}
              {vacancies.vacancies.length === 0 ? (
                <p className="muted">No Case C vacancies recorded for this run.</p>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Vacancy ID</th>
                        <th>Internship</th>
                        <th>Compartment</th>
                        <th>Trigger</th>
                        <th>Wave</th>
                        <th>Status</th>
                        <th>Replacement / Reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      {vacancies.vacancies.map((v) => (
                        <tr key={v.vacancy_id}>
                          <td><code>{v.vacancy_id.slice(0, 8)}…</code></td>
                          <td><code>{v.internship_id}</code></td>
                          <td>{v.allocated_category}</td>
                          <td>{v.trigger_event}</td>
                          <td>Wave #{v.wave_number}</td>
                          <td>{v.status}</td>
                          <td>{v.replacement_offer_id ? <code>{v.replacement_offer_id}</code> : (v.exhaustion_reason ?? '—')}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}
        </>
      )}
    </div>
  );
}
