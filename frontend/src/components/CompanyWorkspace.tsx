import React, { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  AllocationResultsResponse,
  CompanyInternshipCreateRequest,
  InternshipListingResponse,
} from '../types/api';
import { getTrackedRunIds } from '../utils/runHistory';

interface CompanyWorkspaceProps {
  apiClient: PmisApiClient;
}

export type CompanyTab = 'overview' | 'internships' | 'create' | 'candidates' | 'vacancies';

const EDUCATION_TIERS = [
  '10th_Pass',
  '12th_Pass',
  'ITI',
  'Polytechnic_Diploma',
  'Graduate_General',
  'Graduate_Technical',
];

function escapeCsvCell(val: string | number | boolean | null | undefined): string {
  const s = val == null ? '' : String(val);
  if (s.includes(',') || s.includes('"') || s.includes('\n')) {
    return `"${s.replace(/"/g, '""')}"`;
  }
  return s;
}

export function CompanyWorkspace({ apiClient }: CompanyWorkspaceProps) {
  const { session } = useAuth();
  const [activeTab, setActiveTab] = useState<CompanyTab>('overview');
  const orgId = session?.organizationId;

  // Company Listings CRUD state (GET / POST / PUT /api/v1/companies/me/internships)
  const [listings, setListings] = useState<InternshipListingResponse[]>([]);
  const [listingsLoading, setListingsLoading] = useState(false);
  const [listingsError, setListingsError] = useState<string | null>(null);

  // Create / Edit Internship form states
  const [editingId, setEditingId] = useState<string | null>(null);
  const [customInternshipId, setCustomInternshipId] = useState('');
  const [orgName, setOrgName] = useState(orgId || '');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [roleFamily, setRoleFamily] = useState('');
  const [minEducationTier, setMinEducationTier] = useState('Graduate_Technical');
  const [totalOpenings, setTotalOpenings] = useState('5');
  const [district, setDistrict] = useState('');
  const [stateName, setStateName] = useState('');
  const [isRemote, setIsRemote] = useState(false);
  const [skillsInput, setSkillsInput] = useState('');
  const [quotaGen, setQuotaGen] = useState('2');
  const [quotaObc, setQuotaObc] = useState('1');
  const [quotaSc, setQuotaSc] = useState('1');
  const [quotaSt, setQuotaSt] = useState('0');
  const [quotaEws, setQuotaEws] = useState('1');
  const [stipend, setStipend] = useState('5000');
  const [durationMonths, setDurationMonths] = useState('6');
  const [isActive, setIsActive] = useState(true);

  const [formSaving, setFormSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [formSuccess, setFormSuccess] = useState<string | null>(null);

  // Live Allocated Candidates lookup (GET /api/v1/allocations/runs/{run_id}/results)
  const [trackedRuns] = useState<string[]>(() => getTrackedRunIds(session));
  const [runId, setRunId] = useState<string>(() => getTrackedRunIds(session)[0] ?? '');
  const [selectedListingFilter, setSelectedListingFilter] = useState<string>('');
  const [page, setPage] = useState(1);
  const [liveResults, setLiveResults] = useState<AllocationResultsResponse | null>(null);
  const [resultsLoading, setResultsLoading] = useState(false);
  const [resultsError, setResultsError] = useState<string | null>(null);

  const loadListings = useCallback(async () => {
    if (!session) return;
    setListingsLoading(true);
    setListingsError(null);
    try {
      const res = await apiClient.listCompanyInternships(session, { includeInactive: true, page: 1, pageSize: 50 });
      setListings(res.internships);
    } catch (err) {
      setListings([]);
      if (err instanceof ApiClientError) {
        setListingsError(`${err.code}: ${err.message}`);
      } else {
        setListingsError('Unable to load organization internships.');
      }
    } finally {
      setListingsLoading(false);
    }
  }, [apiClient, session]);

  const fetchLiveOrganizationResults = useCallback(async (targetRunId: string, targetPage = page) => {
    if (!session || !targetRunId.trim()) return;
    setResultsLoading(true);
    setResultsError(null);
    try {
      const res = await apiClient.getRunResults(targetRunId.trim(), session, {
        page: targetPage,
        pageSize: 25,
        internshipId: selectedListingFilter || undefined,
      });
      setLiveResults(res);
    } catch (err) {
      setLiveResults(null);
      if (err instanceof ApiClientError) {
        setResultsError(`${err.code}: ${err.message}`);
      } else {
        setResultsError('Unable to retrieve organization allocation results.');
      }
    } finally {
      setResultsLoading(false);
    }
  }, [apiClient, session, selectedListingFilter, page]);

  useEffect(() => {
    void loadListings();
  }, [loadListings]);

  useEffect(() => {
    if (runId.trim() && session && (activeTab === 'candidates' || activeTab === 'vacancies')) {
      void fetchLiveOrganizationResults(runId, page);
    }
  }, [activeTab, page]);

  const resetCreateForm = () => {
    setEditingId(null);
    setCustomInternshipId('');
    setOrgName(orgId || '');
    setTitle('');
    setDescription('');
    setRoleFamily('');
    setMinEducationTier('Graduate_Technical');
    setTotalOpenings('5');
    setDistrict('');
    setStateName('');
    setIsRemote(false);
    setSkillsInput('');
    setQuotaGen('2');
    setQuotaObc('1');
    setQuotaSc('1');
    setQuotaSt('0');
    setQuotaEws('1');
    setStipend('5000');
    setDurationMonths('6');
    setIsActive(true);
    setFormError(null);
    setFormSuccess(null);
  };

  const startEditListing = (item: InternshipListingResponse) => {
    setEditingId(item.internship_id);
    setCustomInternshipId(item.internship_id);
    setOrgName(item.organization_name);
    setTitle(item.title);
    setDescription(item.description);
    setRoleFamily(item.role_family || '');
    setMinEducationTier(item.min_education_tier);
    setTotalOpenings(String(item.total_openings));
    setDistrict(item.work_location_district || '');
    setStateName(item.work_location_state || '');
    setIsRemote(item.is_remote);
    setSkillsInput((item.required_skills || []).join(', '));
    setQuotaGen(String(item.social_category_quotas?.GEN ?? 0));
    setQuotaObc(String(item.social_category_quotas?.OBC_NCL ?? 0));
    setQuotaSc(String(item.social_category_quotas?.SC ?? 0));
    setQuotaSt(String(item.social_category_quotas?.ST ?? 0));
    setQuotaEws(String(item.social_category_quotas?.EWS ?? 0));
    setStipend(String(item.monthly_stipend_inr));
    setDurationMonths(String(item.duration_months));
    setIsActive(item.is_active);
    setFormError(null);
    setFormSuccess(null);
    setActiveTab('create');
  };

  const handleListingSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setFormError(null);
    setFormSuccess(null);

    const openings = Number(totalOpenings);
    const quotas = {
      GEN: Number(quotaGen) || 0,
      OBC_NCL: Number(quotaObc) || 0,
      SC: Number(quotaSc) || 0,
      ST: Number(quotaSt) || 0,
      EWS: Number(quotaEws) || 0,
    };
    const quotaSum = Object.values(quotas).reduce((a, b) => a + b, 0);
    if (quotaSum > openings) {
      setFormError(`Sum of category quotas (${quotaSum}) cannot exceed total openings (${openings}).`);
      return;
    }

    const skills = skillsInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

    setFormSaving(true);
    try {
      if (editingId) {
        const updated = await apiClient.updateCompanyInternship(
          editingId,
          {
            organization_name: orgName.trim(),
            title: title.trim(),
            description: description.trim(),
            role_family: roleFamily.trim() || null,
            min_education_tier: minEducationTier,
            total_openings: openings,
            work_location_district: district.trim() || null,
            work_location_state: stateName.trim() || null,
            is_remote: isRemote,
            required_skills: skills,
            social_category_quotas: quotas,
            monthly_stipend_inr: Number(stipend) || 0,
            duration_months: Number(durationMonths) || 6,
            is_active: isActive,
          },
          session,
        );
        setFormSuccess(`Updated internship '${updated.internship_id}' in backend database.`);
      } else {
        const payload: CompanyInternshipCreateRequest = {
          internship_id: customInternshipId.trim() || undefined,
          organization_name: orgName.trim(),
          title: title.trim(),
          description: description.trim(),
          role_family: roleFamily.trim() || null,
          min_education_tier: minEducationTier,
          total_openings: openings,
          work_location_district: district.trim() || null,
          work_location_state: stateName.trim() || null,
          is_remote: isRemote,
          required_skills: skills,
          social_category_quotas: quotas,
          monthly_stipend_inr: Number(stipend) || 0,
          duration_months: Number(durationMonths) || 6,
          is_active: isActive,
        };
        const created = await apiClient.createCompanyInternship(payload, session);
        setFormSuccess(`Created internship '${created.internship_id}' under organization '${created.organization_id}'.`);
        setEditingId(created.internship_id);
        setCustomInternshipId(created.internship_id);
      }
      await loadListings();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setFormError(`${err.code}: ${err.message}`);
      } else {
        setFormError('Unable to save internship listing.');
      }
    } finally {
      setFormSaving(false);
    }
  };

  const handleExportCsv = () => {
    if (!liveResults || liveResults.results.length === 0) return;
    const headers = ['candidate_id', 'internship_id', 'quota_compartment', 'preference_rank', 'is_reassigned', 'allocated_at'];
    const lines = [
      headers.join(','),
      ...liveResults.results.map((r) =>
        [
          escapeCsvCell(r.candidate_id),
          escapeCsvCell(r.internship_id),
          escapeCsvCell(r.quota_compartment),
          escapeCsvCell(r.preference_rank),
          escapeCsvCell(r.is_reassigned),
          escapeCsvCell(r.allocated_at),
        ].join(','),
      ),
    ];
    const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.setAttribute('download', `pmis_${orgId || 'employer'}_${liveResults.run_id}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  };

  const totalDeclaredOpenings = listings.reduce((acc, item) => acc + item.total_openings, 0);
  const activeCount = listings.filter((l) => l.is_active).length;
  const orgMatchedCount = liveResults ? liveResults.pagination.total_items : null;

  return (
    <div className="workspace-shell">
      <nav className="workspace-sidebar" aria-label="Company Navigation">
        <div className="sidebar-section-title">Employer Workspace</div>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          📊 Dashboard Overview
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'internships' ? 'active' : ''}`}
          onClick={() => setActiveTab('internships')}
        >
          💼 My Internships ({listings.length})
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'create' ? 'active' : ''}`}
          onClick={() => {
            resetCreateForm();
            setActiveTab('create');
          }}
        >
          ➕ {editingId ? 'Edit Internship' : 'Create Internship'}
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'candidates' ? 'active' : ''}`}
          onClick={() => setActiveTab('candidates')}
        >
          👥 Allocated Candidates
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'vacancies' ? 'active' : ''}`}
          onClick={() => setActiveTab('vacancies')}
        >
          📈 Vacancies &amp; Reports
        </button>
      </nav>

      <main className="workspace-main">
        {session?.approvalStatus === 'PENDING_APPROVAL' && (
          <div className="alert alert-warning" role="alert" style={{ marginBottom: '1rem' }}>
            <div>
              <strong>Organization Pending Approval:</strong> Your company registration is in{' '}
              <code>PENDING_APPROVAL</code> status awaiting Scheme Administrator verification. You
              can inspect your organization workspace, while creating or modifying internships
              requires admin approval.
            </div>
          </div>
        )}

        {session?.approvalStatus === 'REJECTED' && (
          <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
            <div>
              <strong>Organization Rejected:</strong> This organization registration has been
              rejected by a Scheme Administrator. Contact support or an administrator for review.
            </div>
          </div>
        )}

        <div className="alert alert-info" role="note" style={{ marginBottom: '1rem' }}>
          <div>
            <strong>Employer Tenant Isolation:</strong> Organization scope is enforced server-side from your verified JWT (<code>{orgId || 'Missing'}</code>). All listing reads/writes and allocated candidate queries are strictly restricted to your organization.
          </div>
        </div>

        {/* TAB 1: OVERVIEW */}
        {activeTab === 'overview' && (
          <div>
            <div className="page-title-row">
              <div>
                <h1 style={{ color: 'var(--navy)', margin: '0 0 0.25rem', fontSize: '1.65rem' }}>
                  Employer Allocation Dashboard
                </h1>
                <p className="muted" style={{ margin: 0 }}>
                  Verified Organization ID: <code>{orgId || 'Unassigned'}</code>
                </p>
              </div>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  resetCreateForm();
                  setActiveTab('create');
                }}
              >
                + Create Internship
              </button>
            </div>

            {listingsError && (
              <div className="alert alert-danger" role="alert" style={{ marginTop: '1rem' }}>
                {listingsError}
              </div>
            )}

            <div className="kpi-grid" style={{ marginTop: '1rem' }}>
              <div className="kpi-card">
                <div className="kpi-label">
                  Active Listings <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">{listingsLoading ? 'Loading...' : activeCount}</div>
                <div className="kpi-sub">Total saved listings: {listings.length}</div>
              </div>

              <div className="kpi-card teal">
                <div className="kpi-label">
                  Declared Openings <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">{listingsLoading ? 'Loading...' : totalDeclaredOpenings}</div>
                <div className="kpi-sub">Configured across organization listings</div>
              </div>

              <div className="kpi-card navy">
                <div className="kpi-label">
                  Org Allocated Candidates{' '}
                  <span className={liveResults ? 'badge badge-eligible' : 'badge badge-draft'}>
                    {liveResults ? 'LIVE API' : 'QUERY RUN'}
                  </span>
                </div>
                <div className="kpi-val">{orgMatchedCount != null ? orgMatchedCount : '—'}</div>
                <div className="kpi-sub">
                  {liveResults ? `Run ${liveResults.run_id.slice(0, 8)}...` : 'Open Allocated Candidates tab to load a run'}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: MY INTERNSHIPS DIRECTORY */}
        {activeTab === 'internships' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', margin: '0 0 0.25rem' }}>
                  My Organization Internships <span className="badge badge-eligible">LIVE API</span>
                </h2>
                <p className="muted" style={{ margin: 0 }}>
                  Persisted listings owned by <code>{orgId || 'Unknown'}</code> via <code>GET /api/v1/companies/me/internships</code>.
                </p>
              </div>
              <div style={{ display: 'flex', gap: '0.5rem' }}>
                <button type="button" className="btn btn-outline btn-small" onClick={() => void loadListings()} disabled={listingsLoading}>
                  Refresh
                </button>
                <button
                  type="button"
                  className="btn btn-primary btn-small"
                  onClick={() => {
                    resetCreateForm();
                    setActiveTab('create');
                  }}
                >
                  + Create Internship
                </button>
              </div>
            </div>

            {listingsError && (
              <div className="alert alert-danger" role="alert" style={{ marginTop: '1rem' }}>
                {listingsError}
              </div>
            )}

            {listingsLoading && <div className="panel" aria-busy="true" style={{ marginTop: '1rem' }}>Loading organization internships...</div>}

            {!listingsLoading && !listingsError && listings.length === 0 && (
              <div className="panel empty-state" style={{ marginTop: '1rem' }}>
                <p>No internship listings created yet for organization <code>{orgId}</code>.</p>
              </div>
            )}

            {!listingsLoading && listings.length > 0 && (
              <div className="table-wrap" style={{ marginTop: '1rem' }}>
                <table>
                  <thead>
                    <tr>
                      <th>Listing ID &amp; Title</th>
                      <th>Location</th>
                      <th>Openings</th>
                      <th>Min Tier</th>
                      <th>Stipend</th>
                      <th>Status</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {listings.map((item) => (
                      <tr key={item.internship_id}>
                        <td>
                          <strong>{item.title}</strong>
                          <div className="muted" style={{ fontSize: '0.75rem' }}><code>{item.internship_id}</code></div>
                        </td>
                        <td>{item.is_remote ? 'Remote' : `${item.work_location_district || '—'}, ${item.work_location_state || '—'}`}</td>
                        <td>{item.total_openings}</td>
                        <td>{item.min_education_tier}</td>
                        <td>₹{item.monthly_stipend_inr.toLocaleString('en-IN')}/mo</td>
                        <td>
                          <span className={item.is_active ? 'badge badge-eligible' : 'badge badge-draft'}>
                            {item.is_active ? 'Active' : 'Inactive'}
                          </span>
                        </td>
                        <td>
                          <button type="button" className="btn btn-outline btn-small" onClick={() => startEditListing(item)}>
                            Edit
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {/* TAB 3: CREATE / EDIT INTERNSHIP */}
        {activeTab === 'create' && (
          <div style={{ maxWidth: '760px' }}>
            <h2 style={{ color: 'var(--navy)', marginBottom: '0.25rem' }}>
              {editingId ? `Edit Internship (${editingId})` : 'Create Internship Listing'}{' '}
              <span className="badge badge-eligible">LIVE API</span>
            </h2>
            <p className="muted" style={{ marginBottom: '1.25rem' }}>
              Saved via <code>{editingId ? `PUT /api/v1/companies/me/internships/${editingId}` : 'POST /api/v1/companies/me/internships'}</code>. Organization ownership is derived server-side.
            </p>

            {formError && (
              <div className="alert alert-danger" role="alert" style={{ marginBottom: '1rem' }}>
                {formError}
              </div>
            )}

            {formSuccess && (
              <div className="alert alert-success" role="status" style={{ marginBottom: '1rem' }}>
                {formSuccess}
              </div>
            )}

            <div className="card" style={{ padding: '1.75rem' }}>
              <form onSubmit={handleListingSubmit}>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1rem' }}>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-title">Internship Title</label>
                    <input
                      id="comp-title"
                      type="text"
                      className="input"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-org-name">Organization Display Name</label>
                    <input
                      id="comp-org-name"
                      type="text"
                      className="input"
                      value={orgName}
                      onChange={(e) => setOrgName(e.target.value)}
                      required
                    />
                  </div>
                  {!editingId && (
                    <div className="form-group">
                      <label className="label" htmlFor="comp-int-id">Listing ID (Optional)</label>
                      <input
                        id="comp-int-id"
                        type="text"
                        className="input"
                        placeholder="Auto-generated if blank"
                        value={customInternshipId}
                        onChange={(e) => setCustomInternshipId(e.target.value)}
                      />
                    </div>
                  )}
                  <div className="form-group">
                    <label className="label" htmlFor="comp-edu">Minimum Education Tier</label>
                    <select
                      id="comp-edu"
                      className="input"
                      value={minEducationTier}
                      onChange={(e) => setMinEducationTier(e.target.value)}
                    >
                      {EDUCATION_TIERS.map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-openings">Total Openings</label>
                    <input
                      id="comp-openings"
                      type="number"
                      className="input"
                      min="1"
                      max="5000"
                      value={totalOpenings}
                      onChange={(e) => setTotalOpenings(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-stipend">Monthly Stipend (INR)</label>
                    <input
                      id="comp-stipend"
                      type="number"
                      className="input"
                      min="0"
                      value={stipend}
                      onChange={(e) => setStipend(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-duration">Duration (Months)</label>
                    <input
                      id="comp-duration"
                      type="number"
                      className="input"
                      min="1"
                      max="36"
                      value={durationMonths}
                      onChange={(e) => setDurationMonths(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-district">District</label>
                    <input
                      id="comp-district"
                      type="text"
                      className="input"
                      value={district}
                      onChange={(e) => setDistrict(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-state">State</label>
                    <input
                      id="comp-state"
                      type="text"
                      className="input"
                      value={stateName}
                      onChange={(e) => setStateName(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="comp-role-family">Role Family (Optional)</label>
                    <input
                      id="comp-role-family"
                      type="text"
                      className="input"
                      placeholder="e.g. backend, data, it, bfsi, retail"
                      value={roleFamily}
                      onChange={(e) => setRoleFamily(e.target.value)}
                    />
                  </div>
                </div>

                <div className="form-group" style={{ marginTop: '0.75rem' }}>
                  <label className="label" htmlFor="comp-skills">Required Skills (Comma-separated)</label>
                  <input
                    id="comp-skills"
                    type="text"
                    className="input"
                    placeholder="Python, SQL, Linux"
                    value={skillsInput}
                    onChange={(e) => setSkillsInput(e.target.value)}
                  />
                </div>

                <div className="form-group">
                  <label className="label" htmlFor="comp-desc">Description</label>
                  <textarea
                    id="comp-desc"
                    rows={3}
                    className="input"
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </div>

                <fieldset className="field-group" style={{ marginTop: '1rem' }}>
                  <legend>Vertical Social Category Quotas (Sum ≤ Total Openings; Horizontal Reservations Deferred)</legend>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(95px, 1fr))', gap: '0.5rem' }}>
                    <div>
                      <label className="label" htmlFor="q-gen">GEN</label>
                      <input id="q-gen" type="number" className="input" min="0" value={quotaGen} onChange={(e) => setQuotaGen(e.target.value)} />
                    </div>
                    <div>
                      <label className="label" htmlFor="q-obc">OBC_NCL</label>
                      <input id="q-obc" type="number" className="input" min="0" value={quotaObc} onChange={(e) => setQuotaObc(e.target.value)} />
                    </div>
                    <div>
                      <label className="label" htmlFor="q-sc">SC</label>
                      <input id="q-sc" type="number" className="input" min="0" value={quotaSc} onChange={(e) => setQuotaSc(e.target.value)} />
                    </div>
                    <div>
                      <label className="label" htmlFor="q-st">ST</label>
                      <input id="q-st" type="number" className="input" min="0" value={quotaSt} onChange={(e) => setQuotaSt(e.target.value)} />
                    </div>
                    <div>
                      <label className="label" htmlFor="q-ews">EWS</label>
                      <input id="q-ews" type="number" className="input" min="0" value={quotaEws} onChange={(e) => setQuotaEws(e.target.value)} />
                    </div>
                  </div>
                </fieldset>

                <div style={{ display: 'flex', gap: '1.5rem', margin: '1rem 0' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input type="checkbox" checked={isRemote} onChange={(e) => setIsRemote(e.target.checked)} />
                    <span>Remote Internship</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input type="checkbox" checked={isActive} onChange={(e) => setIsActive(e.target.checked)} />
                    <span>Active in Catalog</span>
                  </label>
                </div>

                <div style={{ display: 'flex', gap: '0.75rem' }}>
                  <button type="submit" className="btn btn-primary" disabled={formSaving}>
                    {formSaving ? 'Saving...' : editingId ? 'Update Internship' : 'Publish Internship'}
                  </button>
                  <button type="button" className="btn btn-outline" onClick={() => setActiveTab('internships')}>
                    Back to Directory
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* TAB 4: LIVE ALLOCATED CANDIDATES */}
        {activeTab === 'candidates' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', margin: '0 0 0.25rem' }}>
                  Allocated Candidates Roster <span className="badge badge-eligible">LIVE BACKEND API</span>
                </h2>
                <p className="muted" style={{ margin: 0 }}>
                  Live records scoped to organization <code>{orgId || 'Unknown'}</code> via{' '}
                  <code>GET /api/v1/allocations/runs/&#123;run_id&#125;/results</code>.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-outline btn-small"
                disabled={!liveResults || liveResults.results.length === 0}
                onClick={handleExportCsv}
              >
                Export Live Roster (CSV)
              </button>
            </div>

            <form
              className="panel inline-form"
              onSubmit={(e) => {
                e.preventDefault();
                setPage(1);
                void fetchLiveOrganizationResults(runId, 1);
              }}
              style={{ marginTop: '1rem' }}
            >
              <div className="field" style={{ flex: 1 }}>
                <label htmlFor="company-run-id">Live Allocation Run ID</label>
                <input
                  id="company-run-id"
                  type="text"
                  placeholder="Enter completed Run ID"
                  value={runId}
                  onChange={(e) => setRunId(e.target.value)}
                  required
                />
                {trackedRuns.length > 0 && (
                  <span className="muted" style={{ fontSize: '0.8rem' }}>
                    Session runs: {trackedRuns.slice(0, 3).join(', ')}
                  </span>
                )}
              </div>
              <div className="field" style={{ minWidth: '220px' }}>
                <label htmlFor="company-listing-filter">Filter by Listing (Optional)</label>
                <select
                  id="company-listing-filter"
                  value={selectedListingFilter}
                  onChange={(e) => setSelectedListingFilter(e.target.value)}
                >
                  <option value="">All Organization Internships</option>
                  {listings.map((l) => (
                    <option key={l.internship_id} value={l.internship_id}>
                      {l.internship_id} — {l.title}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="btn btn-primary" disabled={resultsLoading || !runId.trim()}>
                {resultsLoading ? 'Loading...' : 'Load Live Run Data'}
              </button>
            </form>

            {resultsError && (
              <div className="alert alert-danger" role="alert">
                {resultsError}
              </div>
            )}

            {!resultsLoading && !resultsError && !liveResults && (
              <div className="panel empty-state" style={{ marginTop: '1rem' }}>
                <p>Enter a completed Run ID above to inspect candidates allocated to <code>{orgId || 'your organization'}</code>.</p>
              </div>
            )}

            {liveResults && (
              <div className="panel" style={{ marginTop: '1rem' }}>
                {liveResults.results.length === 0 ? (
                  <div className="empty-state">
                    <p>No candidates were allocated to organization <code>{orgId}</code> in run <code>{liveResults.run_id}</code>.</p>
                  </div>
                ) : (
                  <div className="table-wrap">
                    {liveResults.offer_summary && (
                      <div className="alert alert-info" style={{ marginBottom: '0.75rem' }}>
                        <strong>Organization Offer Lifecycle Summary:</strong>{' '}
                        Offered: {liveResults.offer_summary.OFFERED ?? 0} • Accepted: {liveResults.offer_summary.ACCEPTED ?? 0} • Declined: {liveResults.offer_summary.DECLINED ?? 0} • Expired: {liveResults.offer_summary.EXPIRED ?? 0}
                      </div>
                    )}
                    <table>
                      <thead>
                        <tr>
                          <th>Candidate Ref ID</th>
                          <th>Allocated Internship ID</th>
                          <th>Quota Compartment</th>
                          <th>Offer Status</th>
                          <th>Compatibility (Advisory)</th>
                          <th>Reassigned</th>
                          <th>Allocated At</th>
                        </tr>
                      </thead>
                      <tbody>
                        {liveResults.results.map((item) => (
                          <tr key={`${item.candidate_id}-${item.internship_id ?? 'none'}`}>
                            <td><code>{item.candidate_id}</code></td>
                            <td><code>{item.internship_id ?? '—'}</code></td>
                            <td>{item.quota_compartment ?? '—'}</td>
                            <td>
                              <span
                                className={`badge ${
                                  item.offer_status === 'ACCEPTED'
                                    ? 'badge-eligible'
                                    : item.offer_status === 'DECLINED' ||
                                      item.offer_status === 'EXPIRED' ||
                                      item.offer_status === 'REPLACED'
                                      ? 'badge-ineligible'
                                      : 'badge-fit'
                                }`}
                              >
                                {item.offer_status ?? 'OFFERED'}
                              </span>
                              <span className="badge badge-draft" style={{ marginLeft: '0.35rem' }}>
                                Wave #{item.offer_wave_number ?? 1}
                              </span>
                            </td>
                            <td>
                              {item.compatibility_score != null ? (
                                <span className="badge badge-fit">{item.compatibility_score.toFixed(1)} (Advisory)</span>
                              ) : (
                                '—'
                              )}
                            </td>
                            <td>{item.is_reassigned ? 'Yes' : 'No'}</td>
                            <td>{item.allocated_at ? new Date(item.allocated_at).toLocaleString() : '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div className="pagination-bar">
                  <span className="muted">
                    Page {liveResults.pagination.current_page} of {liveResults.pagination.total_pages} ({liveResults.pagination.total_items} org-scoped records)
                  </span>
                  <div className="action-cell">
                    <button
                      type="button"
                      className="btn btn-small btn-secondary"
                      disabled={!liveResults.pagination.has_previous || resultsLoading}
                      onClick={() => setPage((p) => Math.max(1, p - 1))}
                    >
                      Previous
                    </button>
                    <button
                      type="button"
                      className="btn btn-small btn-secondary"
                      disabled={!liveResults.pagination.has_next || resultsLoading}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 5: VACANCIES & REPORTS */}
        {activeTab === 'vacancies' && (
          <div>
            <h2 style={{ color: 'var(--navy)', marginBottom: '0.25rem' }}>Vacancies &amp; Run Summary Reports</h2>
            <p className="muted" style={{ marginBottom: '1.25rem' }}>
              Displays declared openings and run-level vacancy statistics when a completed Run ID is loaded.
            </p>

            <div className="kpi-grid">
              <div className="kpi-card">
                <div className="kpi-label">Organization Declared Openings</div>
                <div className="kpi-val">{totalDeclaredOpenings}</div>
                <div className="kpi-sub">{activeCount} active listing(s)</div>
              </div>
              <div className="kpi-card teal">
                <div className="kpi-label">Run Matched Candidates</div>
                <div className="kpi-val">{liveResults ? `${liveResults.matched_candidates} / ${liveResults.total_candidates}` : '—'}</div>
                <div className="kpi-sub">{liveResults ? `Run: ${liveResults.run_id.slice(0, 8)}...` : 'Load a Run ID in Allocated Candidates'}</div>
              </div>
              <div className="kpi-card amber">
                <div className="kpi-label">Run Vacant Seats (Global)</div>
                <div className="kpi-val">{liveResults ? `${liveResults.vacant_seats} Seats` : '—'}</div>
                <div className="kpi-sub">Total openings: {liveResults ? liveResults.total_openings : '—'}</div>
              </div>
            </div>

            <div className="panel" style={{ marginTop: '1.5rem' }}>
              <span className="badge badge-simulated" style={{ marginBottom: '0.5rem' }}>
                PLANNED FEATURE
              </span>
              <h4 style={{ color: 'var(--navy)', margin: '0 0 0.5rem' }}>Automated Reallocation &amp; Candidate Decline Handling</h4>
              <p className="muted" style={{ fontSize: '0.875rem', margin: 0 }}>
                Candidate offer acceptance/decline workflows and Case C replacement backfilling are excluded from this batch and remain planned future features.
              </p>
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
