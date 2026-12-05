import React, { useCallback, useEffect, useState } from 'react';
import { ApiClientError, PmisApiClient } from '../api/client';
import { useAuth } from '../context/AuthContext';
import type {
  CandidateExplanationResponse,
  EligibilityCheckResponse,
  StudentCatalogItemResponse,
  StudentProfileResponse,
  StudentProfileUpsertRequest,
} from '../types/api';
import { getTrackedRunIds } from '../utils/runHistory';

interface StudentWorkspaceProps {
  apiClient: PmisApiClient;
}

export type StudentTab = 'overview' | 'profile' | 'explore' | 'preferences' | 'allocation';

interface LocalPrefItem {
  internship_id: string;
  title: string;
  organization_name: string;
  is_eligible: boolean;
  eligibility_reasons: string[];
  monthly_stipend_inr: number;
  duration_months: number;
}

const EDUCATION_TIERS = [
  '10th_Pass',
  '12th_Pass',
  'ITI',
  'Polytechnic_Diploma',
  'Graduate_General',
  'Graduate_Technical',
];

const SOCIAL_CATEGORIES = ['GEN', 'OBC_NCL', 'SC', 'ST', 'EWS'];

export function StudentWorkspace({ apiClient }: StudentWorkspaceProps) {
  const { session } = useAuth();
  const [activeTab, setActiveTab] = useState<StudentTab>('overview');
  const candidateId = session?.userId || '';

  // Profile state (GET / PUT /api/v1/students/me/profile)
  const [profile, setProfile] = useState<StudentProfileResponse | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [profileError, setProfileError] = useState<string | null>(null);
  const [profileNotFound, setProfileNotFound] = useState(false);
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileSuccess, setProfileSuccess] = useState<string | null>(null);

  const [fullName, setFullName] = useState('');
  const [age, setAge] = useState('22');
  const [income, setIncome] = useState('300000');
  const [govtJob, setGovtJob] = useState(false);
  const [eduTier, setEduTier] = useState('Graduate_Technical');
  const [institutionType, setInstitutionType] = useState('Normal');
  const [degreeName, setDegreeName] = useState('');
  const [socialCategory, setSocialCategory] = useState('GEN');
  const [homeState, setHomeState] = useState('');
  const [homeDistrict, setHomeDistrict] = useState('');
  const [willingRelocate, setWillingRelocate] = useState(true);
  const [skillsInput, setSkillsInput] = useState('');
  const [experienceMonths, setExperienceMonths] = useState('0');
  const [gpa, setGpa] = useState('70');
  const [roleFamilyPreference, setRoleFamilyPreference] = useState('');

  // Catalog state (GET /api/v1/students/me/internships)
  const [catalog, setCatalog] = useState<StudentCatalogItemResponse[]>([]);
  const [catalogProfileComplete, setCatalogProfileComplete] = useState(false);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [stateFilter, setStateFilter] = useState('');
  const [onlyEligible, setOnlyEligible] = useState(false);

  // Modal & Eligibility detail (GET /api/v1/students/me/eligibility/{id})
  const [selectedInternship, setSelectedInternship] = useState<StudentCatalogItemResponse | null>(null);
  const [pairEligibility, setPairEligibility] = useState<EligibilityCheckResponse | null>(null);
  const [pairEligLoading, setPairEligLoading] = useState(false);
  const [pairEligError, setPairEligError] = useState<string | null>(null);

  // Preferences state (GET / PUT /api/v1/students/me/preferences)
  const [preferences, setPreferences] = useState<LocalPrefItem[]>([]);
  const [lockedByRunId, setLockedByRunId] = useState<string | null>(null);
  const [prefsLoading, setPrefsLoading] = useState(false);
  const [prefsError, setPrefsError] = useState<string | null>(null);
  const [prefsSaving, setPrefsSaving] = useState(false);
  const [prefsSuccess, setPrefsSuccess] = useState<string | null>(null);
  const [confirmCheckbox, setConfirmCheckbox] = useState(false);

  // Allocation Outcome state (GET /api/v1/allocations/runs/{run_id}/candidates/{id}/explanation)
  const [trackedRuns] = useState<string[]>(() => getTrackedRunIds(session));
  const [runId, setRunId] = useState<string>(() => getTrackedRunIds(session)[0] ?? '');
  const [explanation, setExplanation] = useState<CandidateExplanationResponse | null>(null);
  const [expLoading, setExpLoading] = useState(false);
  const [expError, setExpError] = useState<string | null>(null);
  const [offerActionLoading, setOfferActionLoading] = useState(false);
  const [offerActionError, setOfferActionError] = useState<string | null>(null);
  const [offerActionSuccess, setOfferActionSuccess] = useState<string | null>(null);
  const [declineConfirmOpen, setDeclineConfirmOpen] = useState(false);
  const [declineReason, setDeclineReason] = useState('');

  const hydrateProfileForm = (p: StudentProfileResponse) => {
    setFullName(p.full_name);
    setAge(p.age != null ? String(p.age) : '');
    setIncome(p.annual_family_income_inr != null ? String(p.annual_family_income_inr) : '');
    setGovtJob(p.govt_job_family_member);
    setEduTier(p.highest_education_level || 'Graduate_Technical');
    setInstitutionType(p.institution_type || 'Normal');
    setDegreeName(p.degree_name || '');
    setSocialCategory(p.social_category);
    setHomeState(p.home_state || '');
    setHomeDistrict(p.home_district || '');
    setWillingRelocate(p.willing_to_relocate);
    setSkillsInput((p.primary_skills || []).join(', '));
    setExperienceMonths(String(p.experience_months));
    setGpa(p.gpa_or_percentage != null ? String(p.gpa_or_percentage) : '');
    setRoleFamilyPreference(p.role_family_preference || '');
  };

  const loadProfile = useCallback(async () => {
    if (!session) return;
    setProfileLoading(true);
    setProfileError(null);
    try {
      const res = await apiClient.getStudentProfile(session);
      setProfile(res);
      setProfileNotFound(false);
      hydrateProfileForm(res);
    } catch (err) {
      setProfile(null);
      if (err instanceof ApiClientError && err.status === 404) {
        setProfileNotFound(true);
      } else if (err instanceof ApiClientError) {
        setProfileError(`${err.code}: ${err.message}`);
      } else {
        setProfileError('Unable to load student profile.');
      }
    } finally {
      setProfileLoading(false);
    }
  }, [apiClient, session]);

  const loadCatalog = useCallback(async () => {
    if (!session) return;
    setCatalogLoading(true);
    setCatalogError(null);
    try {
      const res = await apiClient.getStudentCatalog(session, {
        search: searchQuery.trim() || undefined,
        state: stateFilter.trim() || undefined,
        eligibleOnly: onlyEligible,
        page: 1,
        pageSize: 50,
      });
      setCatalog(res.internships);
      setCatalogProfileComplete(res.profile_complete);
    } catch (err) {
      setCatalog([]);
      if (err instanceof ApiClientError) {
        setCatalogError(`${err.code}: ${err.message}`);
      } else {
        setCatalogError('Unable to load internship catalog.');
      }
    } finally {
      setCatalogLoading(false);
    }
  }, [apiClient, session, searchQuery, stateFilter, onlyEligible]);

  const loadPreferences = useCallback(async () => {
    if (!session) return;
    setPrefsLoading(true);
    setPrefsError(null);
    try {
      const res = await apiClient.getStudentPreferences(session);
      setLockedByRunId(res.locked_by_run_id ?? null);
      setPreferences(
        res.preferences.map((p) => ({
          internship_id: p.internship_id,
          title: p.title,
          organization_name: p.organization_name,
          is_eligible: p.is_eligible,
          eligibility_reasons: p.eligibility_reasons,
          monthly_stipend_inr: p.monthly_stipend_inr,
          duration_months: p.duration_months,
        })),
      );
    } catch (err) {
      if (err instanceof ApiClientError) {
        setPrefsError(`${err.code}: ${err.message}`);
      } else {
        setPrefsError('Unable to load saved preferences.');
      }
    } finally {
      setPrefsLoading(false);
    }
  }, [apiClient, session]);

  useEffect(() => {
    void loadProfile();
    void loadPreferences();
  }, [loadProfile, loadPreferences]);

  useEffect(() => {
    if (activeTab === 'explore' || activeTab === 'overview') {
      void loadCatalog();
    }
  }, [activeTab, loadCatalog]);

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!session) return;
    setProfileSaving(true);
    setProfileError(null);
    setProfileSuccess(null);

    const payload: StudentProfileUpsertRequest = {
      full_name: fullName.trim(),
      age: Number(age),
      annual_family_income_inr: Number(income),
      govt_job_family_member: govtJob,
      highest_education_level: eduTier,
      institution_type: institutionType.trim() || 'Normal',
      degree_name: degreeName.trim() || null,
      social_category: socialCategory,
      home_state: homeState.trim() || null,
      home_district: homeDistrict.trim() || null,
      willing_to_relocate: willingRelocate,
      primary_skills: skillsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      experience_months: Number(experienceMonths) || 0,
      gpa_or_percentage: gpa.trim() === '' ? null : Number(gpa),
      role_family_preference: roleFamilyPreference.trim() || null,
    };

    try {
      const saved = await apiClient.upsertStudentProfile(payload, session);
      setProfile(saved);
      setProfileNotFound(false);
      setProfileSuccess('Student profile saved and persisted to backend database.');
      void loadCatalog();
    } catch (err) {
      if (err instanceof ApiClientError) {
        setProfileError(`${err.code}: ${err.message}`);
      } else {
        setProfileError('Unable to save student profile.');
      }
    } finally {
      setProfileSaving(false);
    }
  };

  const handleOpenDetails = async (item: StudentCatalogItemResponse) => {
    setSelectedInternship(item);
    setPairEligibility(null);
    setPairEligError(null);
    if (!session || !profile) return;
    setPairEligLoading(true);
    try {
      const res = await apiClient.checkStudentEligibility(item.internship_id, session);
      setPairEligibility(res);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setPairEligError(`${err.code}: ${err.message}`);
      } else {
        setPairEligError('Unable to verify pair eligibility.');
      }
    } finally {
      setPairEligLoading(false);
    }
  };

  const addPreferenceToDraft = (item: StudentCatalogItemResponse) => {
    setPrefsError(null);
    setPrefsSuccess(null);
    if (item.is_eligible === false) {
      setPrefsError(`Ineligible choice '${item.internship_id}' cannot be added to ranked preferences.`);
      setSelectedInternship(null);
      setActiveTab('preferences');
      return;
    }
    if (preferences.some((p) => p.internship_id === item.internship_id)) {
      setPrefsError(`'${item.internship_id}' is already in your preference list.`);
      setSelectedInternship(null);
      setActiveTab('preferences');
      return;
    }
    if (preferences.length >= 5) {
      setPrefsError('Maximum 5 ranked preferences allowed.');
      setSelectedInternship(null);
      setActiveTab('preferences');
      return;
    }
    setPreferences((prev) => [
      ...prev,
      {
        internship_id: item.internship_id,
        title: item.title,
        organization_name: item.organization_name,
        is_eligible: item.is_eligible ?? true,
        eligibility_reasons: item.eligibility_reasons,
        monthly_stipend_inr: item.monthly_stipend_inr,
        duration_months: item.duration_months,
      },
    ]);
    setSelectedInternship(null);
    setActiveTab('preferences');
  };

  const moveUp = (index: number) => {
    if (index === 0) return;
    setPreferences((prev) => {
      const copy = [...prev];
      const temp = copy[index - 1];
      copy[index - 1] = copy[index];
      copy[index] = temp;
      return copy;
    });
    setPrefsSuccess(null);
  };

  const moveDown = (index: number) => {
    if (index === preferences.length - 1) return;
    setPreferences((prev) => {
      const copy = [...prev];
      const temp = copy[index + 1];
      copy[index + 1] = copy[index];
      copy[index] = temp;
      return copy;
    });
    setPrefsSuccess(null);
  };

  const removePreference = (internshipId: string) => {
    setPreferences((prev) => prev.filter((p) => p.internship_id !== internshipId));
    setPrefsSuccess(null);
  };

  const handleSavePreferencesToBackend = async () => {
    if (!session) return;
    setPrefsError(null);
    setPrefsSuccess(null);
    if (!confirmCheckbox) {
      setPrefsError('Please check the confirmation certifying these represent your ranked preferences.');
      return;
    }
    setPrefsSaving(true);
    try {
      const entries = preferences.map((p, idx) => ({
        internship_id: p.internship_id,
        preference_rank: idx + 1,
      }));
      const saved = await apiClient.saveStudentPreferences(entries, session);
      setLockedByRunId(saved.locked_by_run_id ?? null);
      setPreferences(
        saved.preferences.map((p) => ({
          internship_id: p.internship_id,
          title: p.title,
          organization_name: p.organization_name,
          is_eligible: p.is_eligible,
          eligibility_reasons: p.eligibility_reasons,
          monthly_stipend_inr: p.monthly_stipend_inr,
          duration_months: p.duration_months,
        })),
      );
      setPrefsSuccess(`Saved ${saved.preferences.length} ranked preference(s) to backend database.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setPrefsError(`${err.code}: ${err.message}`);
      } else {
        setPrefsError('Unable to save preferences to backend.');
      }
    } finally {
      setPrefsSaving(false);
    }
  };

  const fetchLiveAllocation = useCallback(async (targetRunId: string) => {
    if (!session || !targetRunId.trim()) return;
    setExpLoading(true);
    setExpError(null);
    setOfferActionError(null);
    setOfferActionSuccess(null);
    try {
      const res = await apiClient.getCandidateExplanation(
        targetRunId.trim(),
        session.userId,
        session,
      );
      setExplanation(res);
    } catch (err) {
      setExplanation(null);
      if (err instanceof ApiClientError) {
        setExpError(`${err.code}: ${err.message}`);
      } else {
        setExpError('Unable to retrieve allocation outcome from backend API.');
      }
    } finally {
      setExpLoading(false);
    }
  }, [apiClient, session]);

  const handleAcceptOffer = async () => {
    if (!session || !explanation) return;
    setOfferActionLoading(true);
    setOfferActionError(null);
    setOfferActionSuccess(null);
    try {
      const updatedOffer = await apiClient.acceptStudentOffer(explanation.run_id, session);
      const refreshed = await apiClient.getCandidateExplanation(
        explanation.run_id,
        session.userId,
        session,
      );
      setExplanation(refreshed);
      setOfferActionSuccess(`Offer ${updatedOffer.status}: Decision recorded atomically.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setOfferActionError(`${err.code}: ${err.message}`);
      } else {
        setOfferActionError('Unable to accept offer.');
      }
      try {
        const refreshed = await apiClient.getCandidateExplanation(
          explanation.run_id,
          session.userId,
          session,
        );
        setExplanation(refreshed);
      } catch {
        // Retain explicit error banner above if refresh also fails.
      }
    } finally {
      setOfferActionLoading(false);
    }
  };

  const handleConfirmDeclineOffer = async () => {
    if (!session || !explanation) return;
    setOfferActionLoading(true);
    setOfferActionError(null);
    setOfferActionSuccess(null);
    try {
      const updatedOffer = await apiClient.declineStudentOffer(
        explanation.run_id,
        session,
        declineReason.trim() || undefined,
      );
      setDeclineConfirmOpen(false);
      setDeclineReason('');
      const refreshed = await apiClient.getCandidateExplanation(
        explanation.run_id,
        session.userId,
        session,
      );
      setExplanation(refreshed);
      setOfferActionSuccess(`Offer ${updatedOffer.status}: Your decision has been recorded.`);
    } catch (err) {
      if (err instanceof ApiClientError) {
        setOfferActionError(`${err.code}: ${err.message}`);
      } else {
        setOfferActionError('Unable to decline offer.');
      }
      try {
        const refreshed = await apiClient.getCandidateExplanation(
          explanation.run_id,
          session.userId,
          session,
        );
        setExplanation(refreshed);
      } catch {
        // Retain explicit error banner above if refresh also fails.
      }
    } finally {
      setOfferActionLoading(false);
    }
  };

  return (
    <div className="workspace-shell">
      <nav className="workspace-sidebar" aria-label="Student Navigation">
        <div className="sidebar-section-title">Candidate Realm</div>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          📊 Dashboard Overview
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'profile' ? 'active' : ''}`}
          onClick={() => setActiveTab('profile')}
        >
          👤 My Profile &amp; Eligibility
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'explore' ? 'active' : ''}`}
          onClick={() => setActiveTab('explore')}
        >
          🔍 Explore Internships
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'preferences' ? 'active' : ''}`}
          onClick={() => setActiveTab('preferences')}
        >
          ⭐ Ranked Preferences ({preferences.length}/5)
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'allocation' ? 'active' : ''}`}
          onClick={() => setActiveTab('allocation')}
        >
          🏆 Allocation Outcome
        </button>
      </nav>

      <main className="workspace-main">
        {/* TAB 1: OVERVIEW */}
        {activeTab === 'overview' && (
          <div>
            <div className="page-title-row">
              <div>
                <h1 style={{ color: 'var(--navy)', margin: '0 0 0.25rem', fontSize: '1.65rem' }}>
                  PMIS Student Workspace — {candidateId}
                </h1>
                <p className="muted" style={{ margin: 0 }}>
                  Server-verified Candidate ID: <code>{candidateId}</code>
                </p>
              </div>
              <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                <button type="button" className="btn btn-outline" onClick={() => setActiveTab('profile')}>
                  {profile ? 'Edit Profile' : 'Complete Profile'}
                </button>
                <button type="button" className="btn btn-primary" onClick={() => setActiveTab('allocation')}>
                  Allocation Outcome →
                </button>
              </div>
            </div>

            <div className="kpi-grid" style={{ marginTop: '1rem' }}>
              <div className="kpi-card teal">
                <div className="kpi-label">
                  Student Profile <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">
                  {profileLoading
                    ? 'Loading...'
                    : profile
                      ? profile.profile_completed === false
                        ? 'Onboarding Needed'
                        : 'Saved'
                      : 'Not Created'}
                </div>
                <div className="kpi-sub">
                  {profile
                    ? profile.profile_completed === false
                      ? 'Complete statutory profile (age, family income, education) to enter allocations'
                      : profile.statutory_eligible
                        ? 'Statutory eligibility rules satisfied'
                        : `${profile.statutory_failure_reasons.length} statutory issue(s)`
                    : 'Save profile to check statutory eligibility'}
                </div>
              </div>

              <div className="kpi-card amber">
                <div className="kpi-label">
                  Saved Preferences <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">{prefsLoading ? 'Loading...' : `${preferences.length} / 5`}</div>
                <div className="kpi-sub">Persisted in backend database</div>
              </div>

              <div className="kpi-card">
                <div className="kpi-label">
                  Active Catalog <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">{catalogLoading ? 'Loading...' : catalog.length}</div>
                <div className="kpi-sub">Active openings returned by API</div>
              </div>

              <div className="kpi-card navy">
                <div className="kpi-label">
                  Allocation Outcome <span className="badge badge-eligible">LIVE API</span>
                </div>
                <div className="kpi-val">{explanation ? (explanation.is_matched ? 'Matched' : 'Unmatched') : 'Query Run ID'}</div>
                <div className="kpi-sub">
                  {explanation ? `Run: ${explanation.run_id.slice(0, 8)}...` : 'Open Allocation Outcome tab to fetch'}
                </div>
              </div>
            </div>

            <div className="alert alert-info" role="note">
              <strong>Policy &amp; Scope Notice:</strong> Statutory eligibility (age 21–24, family income ≤ ₹8,00,000, education tier, non-government family employment, non-premier institution) is evaluated separately from advisory ML compatibility scores. Horizontal reservations (Women, PwD) remain deferred. No Aadhaar verification is connected.
            </div>
          </div>
        )}

        {/* TAB 2: PROFILE & STATUTORY ELIGIBILITY */}
        {activeTab === 'profile' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', marginBottom: '0.25rem' }}>
                  My Profile &amp; Statutory Eligibility <span className="badge badge-eligible">LIVE API</span>
                </h2>
                <p className="muted">
                  Persisted via <code>GET / PUT /api/v1/students/me/profile</code>. Evaluated server-side by <code>EligibilityEngine</code>.
                </p>
              </div>
            </div>

            {profileLoading && <div className="panel" aria-busy="true">Loading student profile...</div>}

            {profileNotFound && !profileLoading && (
              <div className="alert alert-warning" role="note">
                No profile is persisted yet for <code>{candidateId}</code>. Fill out the form below to create your profile.
              </div>
            )}

            {profileError && (
              <div className="alert alert-danger" role="alert">
                {profileError}
              </div>
            )}

            {profileSuccess && (
              <div className="alert alert-success" role="status">
                {profileSuccess}
              </div>
            )}

            {profile && profile.profile_completed === false && (
              <div className="alert alert-warning" role="note">
                <strong>Complete Your Onboarding Profile:</strong> Your registration details (
                {profile.college_university || 'college'}, {profile.degree_name || 'degree'}) are
                saved, but statutory eligibility fields (age, annual family income, education tier)
                must be completed below before you can be included in live allocation runs.
              </div>
            )}

            {profile && profile.profile_completed !== false && (
              <div className={`alert ${profile.statutory_eligible ? 'alert-success' : 'alert-warning'}`} role="note">
                <div>
                  <strong>
                    Scheme-Level Statutory Eligibility:{' '}
                    {profile.statutory_eligible ? 'ELIGIBLE (RULE-01, 03, 04, 05, 06)' : 'INELIGIBLE'}
                  </strong>
                  {!profile.statutory_eligible && profile.statutory_failure_reasons.length > 0 && (
                    <ul style={{ margin: '0.35rem 0 0 1.25rem' }}>
                      {profile.statutory_failure_reasons.map((r) => (
                        <li key={r}>{r}</li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            )}

            <div className="card" style={{ padding: '1.5rem' }}>
              <form onSubmit={handleSaveProfile}>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '1rem' }}>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-name">Full Name</label>
                    <input
                      id="prof-name"
                      type="text"
                      className="input"
                      value={fullName}
                      onChange={(e) => setFullName(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-age">Age (Statutory range: 21–24)</label>
                    <input
                      id="prof-age"
                      type="number"
                      className="input"
                      min="14"
                      max="100"
                      value={age}
                      onChange={(e) => setAge(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-income">Annual Family Income (INR)</label>
                    <input
                      id="prof-income"
                      type="number"
                      className="input"
                      min="0"
                      value={income}
                      onChange={(e) => setIncome(e.target.value)}
                      required
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-edu">Highest Education Tier</label>
                    <select
                      id="prof-edu"
                      className="input"
                      value={eduTier}
                      onChange={(e) => setEduTier(e.target.value)}
                    >
                      {EDUCATION_TIERS.map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-cat">Vertical Social Category</label>
                    <select
                      id="prof-cat"
                      className="input"
                      value={socialCategory}
                      onChange={(e) => setSocialCategory(e.target.value)}
                    >
                      {SOCIAL_CATEGORIES.map((c) => (
                        <option key={c} value={c}>{c}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-inst">Institution Type</label>
                    <input
                      id="prof-inst"
                      type="text"
                      className="input"
                      value={institutionType}
                      onChange={(e) => setInstitutionType(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-degree">Degree Name</label>
                    <input
                      id="prof-degree"
                      type="text"
                      className="input"
                      placeholder="e.g. B.Tech Computer Science"
                      value={degreeName}
                      onChange={(e) => setDegreeName(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-state">Home State</label>
                    <input
                      id="prof-state"
                      type="text"
                      className="input"
                      value={homeState}
                      onChange={(e) => setHomeState(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-district">Home District</label>
                    <input
                      id="prof-district"
                      type="text"
                      className="input"
                      value={homeDistrict}
                      onChange={(e) => setHomeDistrict(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-exp">Experience (Months)</label>
                    <input
                      id="prof-exp"
                      type="number"
                      className="input"
                      min="0"
                      value={experienceMonths}
                      onChange={(e) => setExperienceMonths(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-gpa">GPA / Percentage (0–100)</label>
                    <input
                      id="prof-gpa"
                      type="number"
                      className="input"
                      min="0"
                      max="100"
                      step="0.1"
                      placeholder="Optional (defaults to model median 75.0)"
                      value={gpa}
                      onChange={(e) => setGpa(e.target.value)}
                    />
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-role-family">Preferred Role Family (Optional)</label>
                    <input
                      id="prof-role-family"
                      type="text"
                      list="pmis-role-family-options"
                      className="input"
                      placeholder="e.g. technology, it, data, bfSI, retail"
                      value={roleFamilyPreference}
                      onChange={(e) => setRoleFamilyPreference(e.target.value)}
                    />
                  </div>
                </div>
                <datalist id="pmis-role-family-options">
                  <option value="technology" />
                  <option value="it" />
                  <option value="backend" />
                  <option value="frontend" />
                  <option value="fullstack" />
                  <option value="data" />
                  <option value="devops" />
                  <option value="mobile" />
                  <option value="product" />
                  <option value="manufacturing" />
                  <option value="logistics" />
                  <option value="retail" />
                  <option value="bfsi" />
                  <option value="automotive" />
                  <option value="healthcare" />
                </datalist>

                <div className="form-group" style={{ marginTop: '0.75rem' }}>
                  <label className="label" htmlFor="prof-skills">Primary Skills (Comma-separated)</label>
                  <input
                    id="prof-skills"
                    type="text"
                    className="input"
                    placeholder="Python, SQL, Data Analysis"
                    value={skillsInput}
                    onChange={(e) => setSkillsInput(e.target.value)}
                  />
                </div>

                <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap', margin: '0.75rem 0 1.25rem' }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input type="checkbox" checked={govtJob} onChange={(e) => setGovtJob(e.target.checked)} />
                    <span>Permanent govt employee in family (RULE-05 check)</span>
                  </label>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input type="checkbox" checked={willingRelocate} onChange={(e) => setWillingRelocate(e.target.checked)} />
                    <span>Willing to relocate</span>
                  </label>
                </div>

                <button type="submit" className="btn btn-primary" disabled={profileSaving}>
                  {profileSaving ? 'Saving Profile...' : 'Save Student Profile'}
                </button>
              </form>
            </div>
          </div>
        )}

        {/* TAB 3: EXPLORE INTERNSHIPS */}
        {activeTab === 'explore' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', marginBottom: '0.25rem' }}>
                  Explore Internship Catalog <span className="badge badge-eligible">LIVE API</span>
                </h2>
                <p className="muted">
                  Loaded from <code>GET /api/v1/students/me/internships</code>. Statutory eligibility is computed server-side by <code>EligibilityEngine</code>.
                </p>
              </div>
              <button type="button" className="btn btn-outline btn-small" onClick={() => void loadCatalog()} disabled={catalogLoading}>
                {catalogLoading ? 'Refreshing...' : 'Refresh Catalog'}
              </button>
            </div>

            {!catalogProfileComplete && !catalogLoading && (
              <div className="alert alert-warning" style={{ marginBottom: '1rem' }}>
                Save your <strong>My Profile &amp; Eligibility</strong> details first so the server can evaluate your eligibility per listing.
              </div>
            )}

            <div className="panel" style={{ marginBottom: '1.25rem' }}>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', alignItems: 'end' }}>
                <div>
                  <label className="label" htmlFor="search-input">Search Catalog</label>
                  <input
                    id="search-input"
                    type="text"
                    className="input"
                    placeholder="Title, org, skill, ID..."
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                  />
                </div>
                <div>
                  <label className="label" htmlFor="state-filter">State Filter</label>
                  <input
                    id="state-filter"
                    type="text"
                    className="input"
                    placeholder="Optional state"
                    value={stateFilter}
                    onChange={(e) => setStateFilter(e.target.value)}
                  />
                </div>
                <div>
                  <label style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={onlyEligible}
                      onChange={(e) => setOnlyEligible(e.target.checked)}
                    />
                    <span style={{ fontSize: '0.9rem' }}>Eligible Only</span>
                  </label>
                </div>
                <button type="button" className="btn btn-primary" onClick={() => void loadCatalog()} disabled={catalogLoading}>
                  Apply Filters
                </button>
              </div>
            </div>

            {catalogError && (
              <div className="alert alert-danger" role="alert">
                {catalogError}
              </div>
            )}

            {catalogLoading && <div className="panel" aria-busy="true">Loading internship catalog...</div>}

            {!catalogLoading && !catalogError && catalog.length === 0 && (
              <div className="panel empty-state">
                <p>No active internships matched your filters in the database.</p>
              </div>
            )}

            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              {catalog.map((item) => (
                <div key={item.internship_id} className="card" style={{ padding: '1.25rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}>
                  <div style={{ flex: '1', minWidth: '260px' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.35rem', flexWrap: 'wrap' }}>
                      <h3 style={{ color: 'var(--navy)', margin: 0 }}>{item.title}</h3>
                      {item.is_eligible === true && (
                        <span className="badge badge-eligible">✓ Statutorily Eligible</span>
                      )}
                      {item.is_eligible === false && (
                        <span className="badge badge-ineligible">✕ Ineligible</span>
                      )}
                      {item.is_eligible === null && (
                        <span className="badge badge-draft">Profile Required</span>
                      )}
                    </div>
                    <div className="muted" style={{ fontSize: '0.875rem', marginBottom: '0.5rem' }}>
                      {item.organization_name} • {item.is_remote ? 'Remote' : `${item.work_location_district || '—'}, ${item.work_location_state || '—'}`} • {item.total_openings} Opening(s) • <code>{item.internship_id}</code>
                    </div>
                    <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', fontSize: '0.8rem' }}>
                      <span className="badge badge-info">₹{item.monthly_stipend_inr.toLocaleString('en-IN')}/mo</span>
                      <span className="badge badge-info">{item.duration_months} Months</span>
                      <span className="badge badge-info">Min Tier: {item.min_education_tier}</span>
                      {item.required_skills.map((s) => (
                        <span key={s} style={{ background: 'var(--bg)', padding: '2px 8px', borderRadius: '4px', border: '1px solid var(--border)' }}>
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    <button type="button" className="btn btn-outline btn-small" onClick={() => void handleOpenDetails(item)}>
                      Details
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary btn-small"
                      disabled={item.is_eligible === false}
                      onClick={() => addPreferenceToDraft(item)}
                    >
                      {item.is_eligible === false ? 'Ineligible' : '+ Add to Preferences'}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 4: RANKED PREFERENCES */}
        {activeTab === 'preferences' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', margin: '0 0 0.25rem' }}>
                  My Ranked Preferences (1 to 5) <span className="badge badge-eligible">LIVE API</span>
                </h2>
                <p className="muted" style={{ margin: 0 }}>
                  Persisted via <code>GET / PUT /api/v1/students/me/preferences</code>. Maximum 5 eligible internships.
                </p>
              </div>
            </div>

            {prefsLoading && <div className="panel" aria-busy="true">Loading saved preferences...</div>}

            {lockedByRunId && (
              <div className="alert alert-info" role="status" style={{ marginTop: '0.75rem' }}>
                <strong>Preferences Locked:</strong> Your ranked preferences were committed into allocation snapshot{' '}
                <code>{lockedByRunId}</code> and cannot be modified while that snapshot is active/completed.
              </div>
            )}

            {prefsError && (
              <div className="alert alert-danger" role="alert" style={{ marginTop: '0.75rem' }}>
                {prefsError}
              </div>
            )}

            {prefsSuccess && (
              <div className="alert alert-success" role="status" style={{ marginTop: '0.75rem' }}>
                {prefsSuccess}
              </div>
            )}

            <div style={{ marginTop: '1rem', marginBottom: '1.5rem' }}>
              {preferences.length === 0 ? (
                <div className="empty-state">
                  No preferences saved yet. Explore active internships to add up to 5 eligible choices.
                </div>
              ) : (
                preferences.map((item, index) => (
                  <div key={item.internship_id} className="rank-row">
                    <div className="rank-num">{index + 1}</div>
                    <div className="rank-info">
                      <div className="rank-title">{item.title} — {item.organization_name}</div>
                      <div className="rank-sub">
                        <span className={item.is_eligible ? 'badge badge-eligible' : 'badge badge-ineligible'}>
                          {item.is_eligible ? '✓ Statutorily Eligible' : '✕ Ineligible'}
                        </span>
                        <span><code>{item.internship_id}</code></span>
                        <span>₹{item.monthly_stipend_inr.toLocaleString('en-IN')}/mo</span>
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: '0.35rem' }}>
                      <button
                        type="button"
                        className="btn btn-outline btn-small"
                        disabled={index === 0 || prefsSaving || Boolean(lockedByRunId)}
                        onClick={() => moveUp(index)}
                        aria-label={`Move up ${item.title}`}
                      >
                        ▲
                      </button>
                      <button
                        type="button"
                        className="btn btn-outline btn-small"
                        disabled={index === preferences.length - 1 || prefsSaving || Boolean(lockedByRunId)}
                        onClick={() => moveDown(index)}
                        aria-label={`Move down ${item.title}`}
                      >
                        ▼
                      </button>
                      <button
                        type="button"
                        className="btn btn-danger btn-small"
                        disabled={prefsSaving || Boolean(lockedByRunId)}
                        onClick={() => removePreference(item.internship_id)}
                        aria-label={`Remove ${item.title}`}
                      >
                        ✕
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>

            <div className="panel" style={{ background: '#fff' }}>
              <h4 style={{ color: 'var(--navy)', margin: '0 0 0.5rem' }}>Save Ranked Preferences</h4>
              <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', cursor: 'pointer', fontSize: '0.875rem' }}>
                <input
                  type="checkbox"
                  checked={confirmCheckbox}
                  onChange={(e) => setConfirmCheckbox(e.target.checked)}
                  style={{ marginTop: '3px' }}
                />
                <span>
                  I certify that these {preferences.length} choice(s) represent my ranked preferences. Statutory eligibility and vertical quotas govern matching; compatibility scores are advisory only.
                </span>
              </label>
              <div style={{ marginTop: '1.25rem', display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={prefsSaving || Boolean(lockedByRunId)}
                  onClick={() => void handleSavePreferencesToBackend()}
                >
                  {lockedByRunId ? 'Preferences Locked by Snapshot' : prefsSaving ? 'Saving Preferences...' : 'Save Ranked Preferences'}
                </button>
                <button
                  type="button"
                  className="btn btn-outline"
                  disabled={prefsLoading || prefsSaving}
                  onClick={() => void loadPreferences()}
                >
                  Reload from Server
                </button>
              </div>
            </div>
          </div>
        )}

        {/* TAB 5: LIVE ALLOCATION OUTCOME */}
        {activeTab === 'allocation' && (
          <div>
            <div className="page-title-row">
              <div>
                <h2 style={{ color: 'var(--navy)', margin: '0 0 0.25rem' }}>
                  Allocation Outcome &amp; Explanation <span className="badge badge-eligible">LIVE BACKEND API</span>
                </h2>
                <p className="muted" style={{ margin: 0 }}>
                  Queries your committed personal allocation via{' '}
                  <code>GET /api/v1/allocations/runs/&#123;run_id&#125;/candidates/{candidateId}/explanation</code>.
                </p>
              </div>
            </div>

            <form
              className="panel inline-form"
              onSubmit={(e) => {
                e.preventDefault();
                void fetchLiveAllocation(runId);
              }}
              style={{ marginTop: '1rem' }}
            >
              <div className="field" style={{ flex: 1 }}>
                <label htmlFor="student-run-id">Completed Allocation Run ID</label>
                <input
                  id="student-run-id"
                  type="text"
                  placeholder="Enter Run ID (UUID)"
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
              <button type="submit" className="btn btn-primary" disabled={expLoading || !runId.trim()}>
                {expLoading ? 'Loading Live Outcome...' : 'Fetch Live Allocation Outcome'}
              </button>
            </form>

            {expError && (
              <div className="alert alert-danger" role="alert">
                {expError}
              </div>
            )}

            {!expLoading && !expError && !explanation && (
              <div className="panel empty-state">
                <p>
                  Enter a completed Run ID above to inspect your real committed allocation outcome for candidate{' '}
                  <code>{candidateId}</code>.
                </p>
              </div>
            )}

            {explanation && (
              <div className="card" style={{ borderLeft: `6px solid ${explanation.is_matched ? 'var(--teal)' : 'var(--warning)'}`, padding: '1.75rem' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
                  <div>
                    <span className={`badge ${explanation.is_matched ? 'badge-eligible' : 'badge-draft'}`} style={{ fontSize: '0.85rem', padding: '4px 10px' }}>
                      {explanation.is_matched ? 'LIVE BACKEND RESULT: MATCHED' : 'LIVE BACKEND RESULT: UNMATCHED'}
                    </span>
                    <h3 style={{ color: 'var(--navy)', margin: '0.75rem 0 0.25rem', fontSize: '1.35rem' }}>
                      {explanation.assigned_internship_id ? `Internship: ${explanation.assigned_internship_id}` : 'No Internship Assigned'}
                    </h3>
                    {explanation.assigned_organization && (
                      <div style={{ color: 'var(--blue)', fontWeight: 600, fontSize: '1.05rem' }}>
                        {explanation.assigned_organization}
                      </div>
                    )}
                    <div className="muted" style={{ fontSize: '0.85rem', marginTop: '0.25rem' }}>
                      Run ID: <code>{explanation.run_id}</code> • Candidate ID: <code>{explanation.candidate_id}</code>
                    </div>
                  </div>
                  <div style={{ textAlign: 'right' }}>
                    <div className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, textTransform: 'uppercase' }}>
                      Preference Matched
                    </div>
                    <div style={{ color: 'var(--teal)', fontSize: '1.75rem', fontWeight: 800 }}>
                      {explanation.assigned_preference_rank != null ? `Rank #${explanation.assigned_preference_rank}` : '—'}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '1rem', margin: '1.5rem 0', padding: '1rem', background: 'var(--bg)', borderRadius: '6px' }}>
                  <div>
                    <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>QUOTA COMPARTMENT</span>
                    <strong>{explanation.quota_compartment ?? '—'}</strong>
                  </div>
                  <div>
                    <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>ADVISORY COMPATIBILITY SCORE</span>
                    <strong>{explanation.compatibility_score != null ? `${explanation.compatibility_score.toFixed(1)} / 100 (Advisory)` : '—'}</strong>
                  </div>
                  <div>
                    <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>HORIZONTAL QUOTAS (WOMEN / PWD)</span>
                    <strong>Deferred / Not Operationalized</strong>
                  </div>
                </div>

                <div className="panel" style={{ background: '#fff' }}>
                  <h4 style={{ color: 'var(--navy)', margin: '0 0 0.5rem' }}>Backend Allocation Explanation Narrative</h4>
                  <p className="narrative-text" style={{ margin: 0 }}>{explanation.narrative}</p>
                </div>

                {explanation.is_matched && (
                  <div className="panel" style={{ marginTop: '1rem', background: '#fff' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                      <div>
                        <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 600, display: 'block' }}>
                          OFFER LIFECYCLE STATUS
                        </span>
                        <strong data-testid="offer-status-value">
                          {explanation.offer_status ?? 'OFFERED'}
                        </strong>
                        <span className="badge badge-draft" style={{ marginLeft: '0.5rem' }}>
                          {explanation.offer_wave_number && explanation.offer_wave_number > 1
                            ? `Wave #${explanation.offer_wave_number} (Case C Replacement)`
                            : `Wave #${explanation.offer_wave_number ?? 1}`}
                        </span>
                        {explanation.replaced_from_offer_id && (
                          <div className="muted" style={{ fontSize: '0.78rem', marginTop: '0.2rem' }}>
                            Replaced Vacated Offer: <code>{explanation.replaced_from_offer_id}</code>
                          </div>
                        )}
                        {explanation.offer_expires_at && (
                          <div className="muted" style={{ fontSize: '0.8rem', marginTop: '0.2rem' }}>
                            Acceptance Deadline: {new Date(explanation.offer_expires_at).toLocaleString()}
                          </div>
                        )}
                        {explanation.offer_decided_at && (
                          <div className="muted" style={{ fontSize: '0.8rem', marginTop: '0.15rem' }}>
                            Decided At: {new Date(explanation.offer_decided_at).toLocaleString()}
                          </div>
                        )}
                      </div>
                      <span
                        className={`badge ${
                          explanation.offer_status === 'ACCEPTED'
                            ? 'badge-eligible'
                            : explanation.offer_status === 'DECLINED' ||
                              explanation.offer_status === 'EXPIRED' ||
                              explanation.offer_status === 'REPLACED'
                              ? 'badge-ineligible'
                              : 'badge-fit'
                        }`}
                      >
                        {explanation.offer_status ?? 'OFFERED'}
                      </span>
                    </div>

                    {offerActionError && (
                      <div className="alert alert-danger" role="alert" style={{ marginTop: '0.75rem' }}>
                        {offerActionError}
                      </div>
                    )}

                    {offerActionSuccess && (
                      <div className="alert alert-success" role="status" style={{ marginTop: '0.75rem' }}>
                        {offerActionSuccess}
                      </div>
                    )}

                    {(explanation.offer_status == null || explanation.offer_status === 'OFFERED') ? (
                      <div style={{ display: 'flex', gap: '0.75rem', marginTop: '1rem', flexWrap: 'wrap' }}>
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={offerActionLoading}
                          onClick={() => void handleAcceptOffer()}
                        >
                          {offerActionLoading ? 'Submitting...' : 'Accept Offer'}
                        </button>
                        <button
                          type="button"
                          className="btn btn-outline"
                          disabled={offerActionLoading}
                          onClick={() => {
                            setOfferActionError(null);
                            setDeclineConfirmOpen(true);
                          }}
                        >
                          Decline Offer
                        </button>
                      </div>
                    ) : (
                      <div className="muted" style={{ marginTop: '0.75rem', fontSize: '0.85rem' }}>
                        This offer is in final/non-actionable state <code>{explanation.offer_status}</code>.
                        {explanation.offer_decision_reason ? ` Reason: ${explanation.offer_decision_reason}` : ''}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        )}
      </main>

      {declineConfirmOpen && explanation && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="decline-offer-title">
          <div className="modal-card">
            <h3 id="decline-offer-title" style={{ color: 'var(--navy)', marginTop: 0 }}>
              Confirm Decline Offer
            </h3>
            <p>
              Are you sure you want to decline internship <strong>{explanation.assigned_internship_id}</strong>? Declining
              cannot be undone once recorded.
            </p>
            <div className="form-group" style={{ marginBottom: '1rem' }}>
              <label className="label" htmlFor="decline-reason-input">
                Optional Reason
              </label>
              <input
                id="decline-reason-input"
                type="text"
                className="input"
                placeholder="e.g., Accepted another opportunity"
                value={declineReason}
                onChange={(e) => setDeclineReason(e.target.value)}
              />
            </div>
            <div style={{ display: 'flex', gap: '0.75rem', justifyContent: 'flex-end' }}>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={offerActionLoading}
                onClick={() => setDeclineConfirmOpen(false)}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-danger"
                disabled={offerActionLoading}
                onClick={() => void handleConfirmDeclineOffer()}
              >
                {offerActionLoading ? 'Declining...' : 'Confirm Decline'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: INTERNSHIP DETAILS + STATUTORY ELIGIBILITY */}
      {selectedInternship && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="modal-title">
          <div className="modal-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '0.75rem' }}>
              <div>
                <h3 id="modal-title" style={{ color: 'var(--navy)', margin: '0 0 0.25rem' }}>{selectedInternship.title}</h3>
                <div className="muted">{selectedInternship.organization_name} • <code>{selectedInternship.internship_id}</code></div>
              </div>
              <button type="button" className="btn btn-outline btn-small" onClick={() => setSelectedInternship(null)}>
                ✕
              </button>
            </div>

            <p style={{ fontSize: '0.875rem', marginBottom: '0.75rem' }}>
              {selectedInternship.description || 'No description provided.'}
            </p>

            <div style={{ padding: '0.75rem 0', borderTop: '1px solid var(--border)', borderBottom: '1px solid var(--border)', margin: '0.75rem 0', display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', fontSize: '0.85rem' }}>
              <div><strong>Stipend:</strong> ₹{selectedInternship.monthly_stipend_inr.toLocaleString('en-IN')}/mo</div>
              <div><strong>Tenure:</strong> {selectedInternship.duration_months} Months</div>
              <div><strong>Openings:</strong> {selectedInternship.total_openings}</div>
              <div><strong>Min Education:</strong> {selectedInternship.min_education_tier}</div>
            </div>

            <div style={{ marginBottom: '1rem' }}>
              <h4 style={{ color: 'var(--navy)', margin: '0 0 0.35rem' }}>Statutory Eligibility Check</h4>
              {pairEligLoading && <p className="muted">Evaluating via EligibilityEngine...</p>}
              {pairEligError && <div className="alert alert-danger">{pairEligError}</div>}
              {!profile && (
                <div className="alert alert-warning">
                  Save your student profile first to evaluate pair eligibility.
                </div>
              )}
              {pairEligibility && (
                <div className={`alert ${pairEligibility.is_eligible ? 'alert-success' : 'alert-danger'}`}>
                  <div>
                    <strong>{pairEligibility.is_eligible ? 'ELIGIBLE' : 'INELIGIBLE'}</strong>
                    {pairEligibility.failure_reasons.length > 0 && (
                      <ul style={{ margin: '0.25rem 0 0 1.25rem' }}>
                        {pairEligibility.failure_reasons.map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="modal-actions">
              <button type="button" className="btn btn-secondary" onClick={() => setSelectedInternship(null)}>
                Close
              </button>
              <button
                type="button"
                className="btn btn-primary"
                disabled={selectedInternship.is_eligible === false}
                onClick={() => addPreferenceToDraft(selectedInternship)}
              >
                + Add to Preferences
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
