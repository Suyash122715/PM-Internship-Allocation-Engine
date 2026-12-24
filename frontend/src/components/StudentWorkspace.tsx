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
import {
  ActivityIcon,
  CheckCircleIcon,
  FileAuditIcon,
  GraduationCapIcon,
  NetworkNodeIcon,
  RefreshIcon,
} from './ui/Icons';
import {
  EmptyState,
  KpiCard,
  Modal,
  PageHeader,
  ProgressStepper,
  SkeletonGrid,
} from './ui/Primitives';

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
  const [priorNatsNaps, setPriorNatsNaps] = useState<string>('');
  const [activeGovtSkillTraining, setActiveGovtSkillTraining] = useState<string>('');
  const [gender, setGender] = useState<string>('');
  const [pwdStatus, setPwdStatus] = useState<boolean>(false);
  const [pwdType, setPwdType] = useState<string>('');

  // Catalog state (GET /api/v1/students/me/internships)
  const [catalog, setCatalog] = useState<StudentCatalogItemResponse[]>([]);
  const [catalogProfileComplete, setCatalogProfileComplete] = useState(false);
  const [catalogLoading, setCatalogLoading] = useState(false);
  const [catalogError, setCatalogError] = useState<string | null>(null);
  const [catalogNotice, setCatalogNotice] = useState<string | null>(null);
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
    setPriorNatsNaps(p.prior_nats_naps === true ? 'yes' : p.prior_nats_naps === false ? 'no' : '');
    setActiveGovtSkillTraining(
      p.active_govt_skill_training === true ? 'yes' : p.active_govt_skill_training === false ? 'no' : '',
    );
    setGender(p.gender || '');
    setPwdStatus(Boolean(p.pwd_status));
    setPwdType(p.pwd_type || '');
  };

  const loadProfile = useCallback(async () => {
    if (!session) return;
    setProfileLoading(true);
    setProfileError(null);
    setProfileNotFound(false);
    try {
      const p = await apiClient.getStudentProfile(session);
      setProfile(p);
      hydrateProfileForm(p);
    } catch (err) {
      if (err instanceof ApiClientError && err.status === 404) {
        setProfile(null);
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

    if (priorNatsNaps !== 'yes' && priorNatsNaps !== 'no') {
      setProfileSaving(false);
      setProfileError('RULE-07 declaration required: Please answer whether you completed a prior NATS/NAPS apprenticeship.');
      return;
    }
    if (activeGovtSkillTraining !== 'yes' && activeGovtSkillTraining !== 'no') {
      setProfileSaving(false);
      setProfileError('RULE-07 declaration required: Please answer whether you are currently enrolled in government skill training.');
      return;
    }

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
      prior_nats_naps: priorNatsNaps === 'yes',
      active_govt_skill_training: activeGovtSkillTraining === 'yes',
      gender: gender.trim() || null,
      pwd_status: pwdStatus,
      pwd_type: pwdStatus ? pwdType.trim() || null : null,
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
    setCatalogNotice(null);
    if (item.is_eligible === false) {
      setPrefsError(`Ineligible choice '${item.internship_id}' cannot be added to ranked preferences.`);
      setSelectedInternship(null);
      return;
    }
    if (preferences.some((p) => p.internship_id === item.internship_id)) {
      setCatalogNotice(`'${item.title}' (${item.internship_id}) is already in your preference list.`);
      setSelectedInternship(null);
      return;
    }
    if (preferences.length >= 5) {
      setPrefsError('Maximum 5 ranked preferences allowed.');
      setSelectedInternship(null);
      return;
    }
    const nextRank = preferences.length + 1;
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
    setCatalogNotice(`Added '${item.title}' at Rank #${nextRank}. Review & save in Ranked Preferences when ready.`);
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

  const isProfileComplete = Boolean(profile) && profile?.profile_completed !== false;
  const offerPendingDecision =
    Boolean(explanation?.is_matched) &&
    (explanation?.offer_status == null || explanation?.offer_status === 'OFFERED');

  return (
    <div className="workspace-shell">
      <nav className="workspace-sidebar" aria-label="Student Navigation">
        <div className="sidebar-section-title">Candidate Workspace</div>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'overview' ? 'active' : ''}`}
          onClick={() => setActiveTab('overview')}
        >
          <ActivityIcon size={16} /> Dashboard Overview
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'profile' ? 'active' : ''}`}
          onClick={() => setActiveTab('profile')}
        >
          <GraduationCapIcon size={16} /> My Profile &amp; Eligibility
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'explore' ? 'active' : ''}`}
          onClick={() => setActiveTab('explore')}
        >
          <NetworkNodeIcon size={16} /> Explore Internships
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'preferences' ? 'active' : ''}`}
          onClick={() => setActiveTab('preferences')}
        >
          <CheckCircleIcon size={16} /> Ranked Preferences ({preferences.length}/5)
        </button>
        <button
          type="button"
          className={`sidebar-link ${activeTab === 'allocation' ? 'active' : ''}`}
          onClick={() => setActiveTab('allocation')}
        >
          <FileAuditIcon size={16} /> Allocation Outcome
        </button>
      </nav>

      <main className="workspace-main stack">
        {/* TAB 1: OVERVIEW */}
        {activeTab === 'overview' && (
          <div className="stack">
            <PageHeader
              title={`PMIS Student Workspace — ${candidateId}`}
              badge={<span className="badge badge-eligible">LIVE API</span>}
              subtitle={
                <span>
                  Server-verified Candidate ID: <code>{candidateId}</code>
                </span>
              }
              actions={
                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button type="button" className="btn btn-outline" onClick={() => setActiveTab('profile')}>
                    {profile ? 'Edit Profile' : 'Complete Profile'}
                  </button>
                  <button type="button" className="btn btn-primary" onClick={() => setActiveTab('allocation')}>
                    Allocation Outcome →
                  </button>
                </div>
              }
            />

            {/* Plain-language Action Guidance */}
            {!profileLoading && !isProfileComplete && (
              <div className="alert alert-warning" role="note">
                <span>
                  <strong>Action required — Complete your profile:</strong> Save your statutory details
                  (age, annual family income, education tier) in <strong>My Profile &amp; Eligibility</strong>{' '}
                  so we can verify your eligibility and include you in allocation runs.
                </span>
                <button type="button" className="btn btn-small btn-primary" onClick={() => setActiveTab('profile')}>
                  Complete your profile
                </button>
              </div>
            )}

            {offerPendingDecision && (
              <div className="alert alert-success" role="status">
                <span>
                  <strong>Offer received — Action required:</strong> You have a live internship offer for{' '}
                  <code>{explanation?.assigned_internship_id}</code>. Review your allocation details and
                  respond before the deadline.
                </span>
                <button type="button" className="btn btn-small btn-primary" onClick={() => setActiveTab('allocation')}>
                  Review Offer
                </button>
              </div>
            )}

            {/* Application Progress Stepper */}
            <section className="panel stack">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                <h3 style={{ margin: 0 }}>Application Progress</h3>
                <span className="muted" style={{ margin: 0 }}>
                  {offerPendingDecision
                    ? 'Offer received'
                    : isProfileComplete
                      ? preferences.length > 0
                        ? 'Waiting for allocation'
                        : 'Your profile is ready'
                      : 'Complete your profile'}
                </span>
              </div>
              <ProgressStepper
                steps={[
                  {
                    id: 'step-profile',
                    label: isProfileComplete ? 'Your profile is ready' : 'Complete your profile',
                    description: isProfileComplete
                      ? 'Statutory & academic fields persisted'
                      : 'Add age, income & education tier',
                    state: isProfileComplete ? 'done' : 'active',
                  },
                  {
                    id: 'step-elig',
                    label: 'Statutory eligibility',
                    description: profile
                      ? profile.statutory_eligible
                        ? 'Rules satisfied'
                        : 'Check statutory failure reasons'
                      : 'Evaluated after saving profile',
                    state: profile?.statutory_eligible ? 'done' : isProfileComplete ? 'blocked' : 'pending',
                  },
                  {
                    id: 'step-prefs',
                    label: 'Ranked preferences',
                    description:
                      preferences.length > 0
                        ? `${preferences.length}/5 choice(s) saved${lockedByRunId ? ' (Locked)' : ''}`
                        : 'Rank up to 5 eligible internships',
                    state: preferences.length > 0 ? 'done' : isProfileComplete ? 'active' : 'pending',
                  },
                  {
                    id: 'step-offer',
                    label: explanation?.is_matched ? 'Offer received' : 'Waiting for allocation',
                    description: explanation?.is_matched
                      ? `Status: ${explanation.offer_status ?? 'OFFERED'}`
                      : 'Query a completed Run ID in Allocation Outcome',
                    state: explanation?.offer_status === 'ACCEPTED'
                      ? 'done'
                      : explanation?.is_matched
                        ? 'active'
                        : 'pending',
                  },
                ]}
              />
            </section>

            <div className="kpi-grid">
              <KpiCard
                tone={isProfileComplete ? 'success' : 'warning'}
                label={<span>Student Profile <span className="badge badge-eligible">LIVE API</span></span>}
                value={
                  profileLoading
                    ? 'Loading...'
                    : profile
                      ? profile.profile_completed === false
                        ? 'Onboarding Needed'
                        : 'Saved'
                      : 'Not Created'
                }
                meta={
                  profile
                    ? profile.profile_completed === false
                      ? 'Complete statutory profile (age, family income, education) to enter allocations'
                      : profile.statutory_eligible
                        ? 'Statutory eligibility rules satisfied'
                        : `${profile.statutory_failure_reasons.length} statutory issue(s)`
                    : 'Save profile to check statutory eligibility'
                }
              />

              <KpiCard
                tone="warning"
                label={<span>Saved Preferences <span className="badge badge-eligible">LIVE API</span></span>}
                value={prefsLoading ? 'Loading...' : `${preferences.length} / 5`}
                meta={lockedByRunId ? `Locked by snapshot ${lockedByRunId}` : 'Persisted in backend database'}
              />

              <KpiCard
                tone="blue"
                label={<span>Active Catalog <span className="badge badge-eligible">LIVE API</span></span>}
                value={catalogLoading ? 'Loading...' : catalog.length}
                meta="Active openings returned by API"
              />

              <KpiCard
                tone="navy"
                label={<span>Allocation Outcome <span className="badge badge-eligible">LIVE API</span></span>}
                value={explanation ? (explanation.is_matched ? 'Matched' : 'Unmatched') : 'Query Run ID'}
                meta={explanation ? `Run: ${explanation.run_id.slice(0, 8)}...` : 'Open Allocation Outcome tab to fetch'}
              />
            </div>

            <div className="alert alert-info" role="note">
              <span>
                <strong>Policy &amp; Scope Notice:</strong> Statutory eligibility (age 21–24, family income ≤
                ₹8,00,000, education tier, non-government family employment, non-premier institution) is evaluated
                separately from advisory ML compatibility scores. Horizontal reservations (Women, PwD) remain
                deferred. No Aadhaar verification is connected.
              </span>
            </div>
          </div>
        )}

        {/* TAB 2: PROFILE & STATUTORY ELIGIBILITY */}
        {activeTab === 'profile' && (
          <div className="stack">
            <PageHeader
              title="My Profile & Statutory Eligibility"
              badge={<span className="badge badge-eligible">LIVE API</span>}
              subtitle={
                <span>
                  Persisted via <code>GET / PUT /api/v1/students/me/profile</code>. Evaluated server-side by{' '}
                  <code>EligibilityEngine</code>.
                </span>
              }
            />

            {profileLoading && <SkeletonGrid count={2} />}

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
                <span>
                  <strong>Complete Your Onboarding Profile:</strong> Your registration details (
                  {profile.college_university || 'college'}, {profile.degree_name || 'degree'}) are
                  saved, but statutory eligibility fields (age, annual family income, education tier)
                  must be completed below before you can be included in live allocation runs.
                </span>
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

            <div className="card">
              <form onSubmit={handleSaveProfile} className="stack">
                <div className="form-grid">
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
                      placeholder="e.g. technology, it, data, bfsi, retail"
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

                <div className="form-group">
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

                <div className="form-grid">
                  <div className="form-group">
                    <label className="label" htmlFor="prof-prior-nats">Prior NATS/NAPS Apprenticeship (RULE-07) *</label>
                    <select
                      id="prof-prior-nats"
                      className="select"
                      value={priorNatsNaps}
                      onChange={(e) => setPriorNatsNaps(e.target.value)}
                      required
                    >
                      <option value="">Select Yes or No</option>
                      <option value="no">No — I have not completed NATS/NAPS</option>
                      <option value="yes">Yes — I have completed NATS/NAPS</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-active-skilling">Active Govt Skill Training (RULE-07) *</label>
                    <select
                      id="prof-active-skilling"
                      className="select"
                      value={activeGovtSkillTraining}
                      onChange={(e) => setActiveGovtSkillTraining(e.target.value)}
                      required
                    >
                      <option value="">Select Yes or No</option>
                      <option value="no">No — Not currently enrolled</option>
                      <option value="yes">Yes — Currently enrolled</option>
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="label" htmlFor="prof-gender">Gender (for Horizontal Reservation Policy)</label>
                    <select
                      id="prof-gender"
                      className="select"
                      value={gender}
                      onChange={(e) => setGender(e.target.value)}
                    >
                      <option value="">Prefer not to specify</option>
                      <option value="Female">Female</option>
                      <option value="Male">Male</option>
                      <option value="Other">Other</option>
                    </select>
                  </div>
                  {pwdStatus && (
                    <div className="form-group">
                      <label className="label" htmlFor="prof-pwd-type">PwD Category / Type (Optional)</label>
                      <input
                        id="prof-pwd-type"
                        type="text"
                        className="input"
                        placeholder="e.g., Locomotor, Visual"
                        value={pwdType}
                        onChange={(e) => setPwdType(e.target.value)}
                      />
                    </div>
                  )}
                </div>

                <div style={{ display: 'flex', gap: '1.5rem', flexWrap: 'wrap' }}>
                  <label className="checkbox-option">
                    <input type="checkbox" checked={govtJob} onChange={(e) => setGovtJob(e.target.checked)} />
                    <span>Permanent govt employee in family (RULE-05 check)</span>
                  </label>
                  <label className="checkbox-option">
                    <input type="checkbox" checked={pwdStatus} onChange={(e) => setPwdStatus(e.target.checked)} />
                    <span>Person with Disability (PwD)</span>
                  </label>
                  <label className="checkbox-option">
                    <input type="checkbox" checked={willingRelocate} onChange={(e) => setWillingRelocate(e.target.checked)} />
                    <span>Willing to relocate</span>
                  </label>
                </div>

                <div>
                  <button type="submit" className="btn btn-primary" disabled={profileSaving}>
                    {profileSaving ? 'Saving Profile...' : 'Save Student Profile'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* TAB 3: EXPLORE INTERNSHIPS */}
        {activeTab === 'explore' && (
          <div className="stack">
            <PageHeader
              title="Explore Internship Catalog"
              badge={<span className="badge badge-eligible">LIVE API</span>}
              subtitle={
                <span>
                  Loaded from <code>GET /api/v1/students/me/internships</code>. Statutory eligibility is
                  computed server-side by <code>EligibilityEngine</code>.
                </span>
              }
              actions={
                <button type="button" className="btn btn-outline btn-small" onClick={() => void loadCatalog()} disabled={catalogLoading}>
                  <RefreshIcon size={14} />
                  {catalogLoading ? 'Refreshing...' : 'Refresh Catalog'}
                </button>
              }
            />

            {!catalogProfileComplete && !catalogLoading && (
              <div className="alert alert-warning">
                Save your <strong>My Profile &amp; Eligibility</strong> details first so the server can evaluate your eligibility per listing.
              </div>
            )}

            <div className="panel">
              <div className="filter-bar">
                <div className="field" style={{ flex: 1, minWidth: 190 }}>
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
                <div className="field" style={{ minWidth: 160 }}>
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
                <label className="checkbox-option" style={{ paddingBottom: '0.5rem' }}>
                  <input
                    type="checkbox"
                    checked={onlyEligible}
                    onChange={(e) => setOnlyEligible(e.target.checked)}
                  />
                  <span style={{ fontSize: '0.9rem' }}>Eligible Only</span>
                </label>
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

            {catalogNotice && (
              <div className="alert alert-success" role="status" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.75rem', flexWrap: 'wrap' }}>
                <span>{catalogNotice}</span>
                <button type="button" className="btn btn-small btn-outline" onClick={() => setActiveTab('preferences')}>
                  Go to Ranked Preferences ({preferences.length}/5)
                </button>
              </div>
            )}

            {catalogLoading && <SkeletonGrid count={3} />}

            {!catalogLoading && !catalogError && catalog.length === 0 && (
              <EmptyState
                icon={<NetworkNodeIcon size={20} />}
                title="No active internships found"
                description="No active internships matched your filters in the database."
              />
            )}

            <div className="stack">
              {catalog.map((item) => (
                <div
                  key={item.internship_id}
                  className="card"
                  style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '1rem', flexWrap: 'wrap' }}
                >
                  <div style={{ flex: 1, minWidth: 260 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', marginBottom: '0.35rem', flexWrap: 'wrap' }}>
                      <h3 style={{ margin: 0 }}>{item.title}</h3>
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
                    <div className="muted" style={{ fontSize: '0.875rem', marginBottom: '0.6rem' }}>
                      {item.organization_name} • {item.is_remote ? 'Remote' : `${item.work_location_district || '—'}, ${item.work_location_state || '—'}`} • {item.total_openings} Opening(s) • <code>{item.internship_id}</code>
                    </div>
                    <div style={{ display: 'flex', gap: '0.45rem', flexWrap: 'wrap', fontSize: '0.8rem' }}>
                      <span className="badge badge-info">₹{item.monthly_stipend_inr.toLocaleString('en-IN')}/mo</span>
                      <span className="badge badge-info">{item.duration_months} Months</span>
                      <span className="badge badge-info">Min Tier: {item.min_education_tier}</span>
                      {item.required_skills.map((s) => (
                        <span key={s} className="badge badge-draft">
                          {s}
                        </span>
                      ))}
                    </div>
                  </div>
                  <div className="action-cell">
                    <button type="button" className="btn btn-outline btn-small" onClick={() => void handleOpenDetails(item)}>
                      Details
                    </button>
                    {(() => {
                      const addedIdx = preferences.findIndex((p) => p.internship_id === item.internship_id);
                      const isAdded = addedIdx !== -1;
                      const atLimit = !isAdded && preferences.length >= 5;
                      return (
                        <button
                          type="button"
                          className={`btn btn-small ${isAdded ? 'btn-secondary' : 'btn-primary'}`}
                          disabled={item.is_eligible === false || isAdded || atLimit}
                          onClick={() => addPreferenceToDraft(item)}
                        >
                          {item.is_eligible === false
                            ? 'Ineligible'
                            : isAdded
                              ? `Added (Rank #${addedIdx + 1})`
                              : atLimit
                                ? 'Max 5 Reached'
                                : '+ Add to Preferences'}
                        </button>
                      );
                    })()}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 4: RANKED PREFERENCES */}
        {activeTab === 'preferences' && (
          <div className="stack">
            <PageHeader
              title="My Ranked Preferences (1 to 5)"
              badge={<span className="badge badge-eligible">LIVE API</span>}
              subtitle={
                <span>
                  Persisted via <code>GET / PUT /api/v1/students/me/preferences</code>. Maximum 5 eligible internships.
                </span>
              }
            />

            {prefsLoading && <SkeletonGrid count={2} />}

            {lockedByRunId && (
              <div className="alert alert-info" role="status">
                <span>
                  <strong>Preferences Locked:</strong> Your ranked preferences were committed into allocation snapshot{' '}
                  <code>{lockedByRunId}</code> and cannot be modified while that snapshot is active/completed.
                </span>
              </div>
            )}

            {prefsError && (
              <div className="alert alert-danger" role="alert">
                {prefsError}
              </div>
            )}

            {prefsSuccess && (
              <div className="alert alert-success" role="status">
                {prefsSuccess}
              </div>
            )}

            <div>
              {preferences.length === 0 ? (
                <EmptyState
                  icon={<CheckCircleIcon size={20} />}
                  title="No ranked preferences saved yet"
                  description="No preferences saved yet. Explore active internships to add up to 5 eligible choices."
                  action={
                    <button type="button" className="btn btn-primary" onClick={() => setActiveTab('explore')}>
                      Explore Internships
                    </button>
                  }
                />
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
                    <div className="action-cell">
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

            <div className="panel stack">
              <h4 style={{ margin: 0 }}>Save Ranked Preferences</h4>
              <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.5rem', cursor: 'pointer', fontSize: '0.88rem' }}>
                <input
                  type="checkbox"
                  checked={confirmCheckbox}
                  onChange={(e) => setConfirmCheckbox(e.target.checked)}
                  style={{ width: 'auto', marginTop: '3px' }}
                />
                <span>
                  I certify that these {preferences.length} choice(s) represent my ranked preferences. Statutory eligibility and vertical quotas govern matching; compatibility scores are advisory only.
                </span>
              </label>
              <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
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
          <div className="stack">
            <PageHeader
              title="Allocation Outcome & Explanation"
              badge={<span className="badge badge-eligible">LIVE BACKEND API</span>}
              subtitle={
                <span>
                  Queries your committed personal allocation via{' '}
                  <code>GET /api/v1/allocations/runs/&#123;run_id&#125;/candidates/{candidateId}/explanation</code>.
                </span>
              }
            />

            <form
              className="panel inline-form"
              onSubmit={(e) => {
                e.preventDefault();
                void fetchLiveAllocation(runId);
              }}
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

            {expLoading && <SkeletonGrid count={2} />}

            {!expLoading && !expError && !explanation && (
              <EmptyState
                icon={<FileAuditIcon size={20} />}
                title="Waiting for allocation lookup"
                description={`Enter a completed Run ID above to inspect your real committed allocation outcome for candidate ${candidateId}.`}
              />
            )}

            {explanation && (
              <div
                className="card stack"
                style={{ borderLeft: `5px solid ${explanation.is_matched ? 'var(--teal)' : 'var(--warning-accent)'}` }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
                  <div>
                    <span className={`badge ${explanation.is_matched ? 'badge-eligible' : 'badge-draft'}`}>
                      {explanation.is_matched ? 'LIVE BACKEND RESULT: MATCHED' : 'LIVE BACKEND RESULT: UNMATCHED'}
                    </span>
                    <h3 style={{ margin: '0.75rem 0 0.25rem', fontSize: '1.35rem' }}>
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
                    <div className="muted" style={{ fontSize: '0.75rem', fontWeight: 700, textTransform: 'uppercase' }}>
                      Preference Matched
                    </div>
                    <div style={{ color: 'var(--teal)', fontSize: '1.75rem', fontWeight: 800 }}>
                      {explanation.assigned_preference_rank != null ? `Rank #${explanation.assigned_preference_rank}` : '—'}
                    </div>
                  </div>
                </div>

                <div className="card-grid">
                  <KpiCard tone="navy" label="Quota Compartment" value={explanation.quota_compartment ?? '—'} />
                  <KpiCard
                    tone="blue"
                    label="Advisory Compatibility Score"
                    value={explanation.compatibility_score != null ? `${explanation.compatibility_score.toFixed(1)} / 100` : '—'}
                    meta="Prediction only — not selection probability"
                  />
                  <KpiCard
                    tone="warning"
                    label="Horizontal Quotas (Women / PwD)"
                    value="Deferred"
                    meta="Not operationalized in current run scope"
                  />
                </div>

                <div className="panel" style={{ background: 'var(--surface-subtle)' }}>
                  <h4 style={{ margin: '0 0 0.45rem' }}>Backend Allocation Explanation Narrative</h4>
                  <p className="narrative-text" style={{ margin: 0 }}>{explanation.narrative}</p>
                </div>

                {explanation.is_matched && (
                  <div className="panel stack" style={{ background: 'var(--surface-subtle)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                      <div>
                        <span className="muted" style={{ fontSize: '0.75rem', fontWeight: 700, display: 'block' }}>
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
                      <div className="alert alert-danger" role="alert">
                        {offerActionError}
                      </div>
                    )}

                    {offerActionSuccess && (
                      <div className="alert alert-success" role="status">
                        {offerActionSuccess}
                      </div>
                    )}

                    {(explanation.offer_status == null || explanation.offer_status === 'OFFERED') ? (
                      <div style={{ display: 'flex', gap: '0.75rem', flexWrap: 'wrap' }}>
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
                      <div className="muted" style={{ fontSize: '0.85rem' }}>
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

      <Modal
        open={declineConfirmOpen && Boolean(explanation)}
        titleId="decline-offer-title"
        title="Confirm Decline Offer"
        onClose={() => setDeclineConfirmOpen(false)}
      >
        <p style={{ marginTop: 0 }}>
          Are you sure you want to decline internship <strong>{explanation?.assigned_internship_id}</strong>?
          Declining cannot be undone once recorded.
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
        <div className="modal-actions">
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
      </Modal>

      <Modal
        open={Boolean(selectedInternship)}
        titleId="modal-title"
        title={selectedInternship?.title ?? ''}
        subtitle={
          selectedInternship && (
            <>
              {selectedInternship.organization_name} • <code>{selectedInternship.internship_id}</code>
            </>
          )
        }
        onClose={() => setSelectedInternship(null)}
      >
        {selectedInternship && (
          <div className="stack">
            <p style={{ fontSize: '0.9rem', margin: 0 }}>
              {selectedInternship.description || 'No description provided.'}
            </p>

            <div className="auth-grid-2" style={{ padding: '0.75rem 0', borderTop: '1px solid var(--border)', borderBottom: '1px solid var(--border)', fontSize: '0.86rem' }}>
              <div><strong>Stipend:</strong> ₹{selectedInternship.monthly_stipend_inr.toLocaleString('en-IN')}/mo</div>
              <div><strong>Tenure:</strong> {selectedInternship.duration_months} Months</div>
              <div><strong>Openings:</strong> {selectedInternship.total_openings}</div>
              <div><strong>Min Education:</strong> {selectedInternship.min_education_tier}</div>
            </div>

            <div>
              <h4 style={{ margin: '0 0 0.45rem' }}>Statutory Eligibility Check</h4>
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
              {(() => {
                const addedIdx = preferences.findIndex((p) => p.internship_id === selectedInternship.internship_id);
                const isAdded = addedIdx !== -1;
                const atLimit = !isAdded && preferences.length >= 5;
                return (
                  <button
                    type="button"
                    className={`btn ${isAdded ? 'btn-secondary' : 'btn-primary'}`}
                    disabled={selectedInternship.is_eligible === false || isAdded || atLimit}
                    onClick={() => addPreferenceToDraft(selectedInternship)}
                  >
                    {selectedInternship.is_eligible === false
                      ? 'Ineligible'
                      : isAdded
                        ? `Added (Rank #${addedIdx + 1})`
                        : atLimit
                          ? 'Max 5 Reached'
                          : '+ Add to Preferences'}
                  </button>
                );
              })()}
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
