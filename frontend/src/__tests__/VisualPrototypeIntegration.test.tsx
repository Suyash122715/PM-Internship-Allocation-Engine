import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PmisApiClient } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { DashboardShell } from '../App';
import { addTrackedRunId, getTrackedRunIds } from '../utils/runHistory';

function createMockClient() {
  return {
    whoami: vi.fn(),
    getHealth: vi.fn().mockResolvedValue({
      status: 'HEALTHY',
      database_connected: true,
      dialect: 'sqlite',
      timestamp: '2026-12-01T00:00:00Z',
      version: '1.0.0',
    }),
    getReadiness: vi.fn().mockResolvedValue({
      ready: true,
      timestamp: '2026-12-01T00:00:00Z',
      version: '1.0.0',
      components: {
        database: { status: 'UP', dialect: 'sqlite', schema_ok: true, missing_tables: [] },
        outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: null },
      },
    }),
    getStudentProfile: vi.fn().mockResolvedValue({
      student_id: 'DEMO-SYNTHETIC-CAND-001',
      full_name: 'Demo Student',
      age: 22,
      annual_family_income_inr: 300000,
      govt_job_family_member: false,
      highest_education_level: 'Graduate_Technical',
      institution_type: 'Normal',
      degree_name: 'B.Tech CS',
      social_category: 'GEN',
      home_state: 'Maharashtra',
      home_district: 'Pune',
      willing_to_relocate: true,
      primary_skills: ['Python', 'SQL'],
      experience_months: 0,
      gpa_or_percentage: 75.0,
      statutory_eligible: true,
      statutory_failure_reasons: [],
      updated_at: '2026-12-01T00:00:00Z',
    }),
    upsertStudentProfile: vi.fn().mockResolvedValue({
      student_id: 'DEMO-SYNTHETIC-CAND-001',
      full_name: 'Demo Student Updated',
      age: 22,
      annual_family_income_inr: 300000,
      govt_job_family_member: false,
      highest_education_level: 'Graduate_Technical',
      institution_type: 'Normal',
      degree_name: 'B.Tech CS',
      social_category: 'GEN',
      home_state: 'Maharashtra',
      home_district: 'Pune',
      willing_to_relocate: true,
      primary_skills: ['Python', 'SQL'],
      experience_months: 0,
      gpa_or_percentage: 75.0,
      statutory_eligible: true,
      statutory_failure_reasons: [],
      updated_at: '2026-12-01T00:00:00Z',
    }),
    getStudentCatalog: vi.fn().mockResolvedValue({
      profile_complete: true,
      internships: [
        {
          internship_id: 'INT-LIVE-01',
          organization_name: 'Demo Tech Org',
          title: 'Python Backend Trainee',
          description: 'Backend API work',
          min_education_tier: 'Graduate_Technical',
          total_openings: 3,
          work_location_district: 'Pune',
          work_location_state: 'Maharashtra',
          is_remote: false,
          required_skills: ['Python', 'SQL'],
          monthly_stipend_inr: 6000,
          duration_months: 6,
          is_eligible: true,
          eligibility_reasons: [],
        },
        {
          internship_id: 'INT-LIVE-02',
          organization_name: 'Demo Ops Org',
          title: 'Cloud Operations Intern',
          description: 'Cloud infrastructure work',
          min_education_tier: '12th_Pass',
          total_openings: 2,
          work_location_district: 'Mumbai',
          work_location_state: 'Maharashtra',
          is_remote: true,
          required_skills: ['Linux'],
          monthly_stipend_inr: 5000,
          duration_months: 6,
          is_eligible: true,
          eligibility_reasons: [],
        },
      ],
      pagination: {
        total_items: 2,
        total_pages: 1,
        current_page: 1,
        page_size: 50,
        has_next: false,
        has_previous: false,
      },
    }),
    checkStudentEligibility: vi.fn().mockResolvedValue({
      student_id: 'DEMO-SYNTHETIC-CAND-001',
      internship_id: 'INT-LIVE-01',
      is_eligible: true,
      failure_reasons: [],
      statutory_scope: 'EligibilityEngine RULE-01..RULE-06',
    }),
    getStudentPreferences: vi.fn().mockResolvedValue({
      student_id: 'DEMO-SYNTHETIC-CAND-001',
      max_preferences: 5,
      preferences: [
        {
          preference_rank: 1,
          internship_id: 'INT-LIVE-01',
          title: 'Python Backend Trainee',
          organization_name: 'Demo Tech Org',
          work_location_district: 'Pune',
          work_location_state: 'Maharashtra',
          is_remote: false,
          min_education_tier: 'Graduate_Technical',
          monthly_stipend_inr: 6000,
          duration_months: 6,
          is_active: true,
          is_eligible: true,
          eligibility_reasons: [],
        },
      ],
    }),
    saveStudentPreferences: vi.fn().mockResolvedValue({
      student_id: 'DEMO-SYNTHETIC-CAND-001',
      max_preferences: 5,
      preferences: [
        {
          preference_rank: 1,
          internship_id: 'INT-LIVE-02',
          title: 'Cloud Operations Intern',
          organization_name: 'Demo Ops Org',
          work_location_district: 'Mumbai',
          work_location_state: 'Maharashtra',
          is_remote: true,
          min_education_tier: '12th_Pass',
          monthly_stipend_inr: 5000,
          duration_months: 6,
          is_active: true,
          is_eligible: true,
          eligibility_reasons: [],
        },
        {
          preference_rank: 2,
          internship_id: 'INT-LIVE-01',
          title: 'Python Backend Trainee',
          organization_name: 'Demo Tech Org',
          work_location_district: 'Pune',
          work_location_state: 'Maharashtra',
          is_remote: false,
          min_education_tier: 'Graduate_Technical',
          monthly_stipend_inr: 6000,
          duration_months: 6,
          is_active: true,
          is_eligible: true,
          eligibility_reasons: [],
        },
      ],
    }),
    getCandidateExplanation: vi.fn().mockResolvedValue({
      candidate_id: 'DEMO-SYNTHETIC-CAND-001',
      run_id: 'run-live-1',
      is_matched: true,
      assigned_internship_id: 'INT-LIVE-01',
      assigned_organization: 'Demo Tech Org',
      assigned_preference_rank: 1,
      quota_compartment: 'GEN',
      priority_score: 0.9,
      compatibility_score: 88.4,
      offer_id: 'offer-live-1',
      offer_status: 'OFFERED',
      offer_expires_at: '2026-12-10T00:00:00Z',
      offer_decided_at: null,
      offer_decision_reason: null,
      narrative: 'Matched to INT-LIVE-01 under GEN merit.',
      rejection_details: [],
    }),
    acceptStudentOffer: vi.fn().mockResolvedValue({
      offer_id: 'offer-live-1',
      run_id: 'run-live-1',
      candidate_id: 'DEMO-SYNTHETIC-CAND-001',
      internship_id: 'INT-LIVE-01',
      organization_name: 'Demo Tech Org',
      allocated_category: 'GEN',
      status: 'ACCEPTED',
      expires_at: '2026-12-10T00:00:00Z',
      decided_at: '2026-12-03T10:00:00Z',
      decision_reason: null,
      superseded_by_offer_id: null,
      version: 2,
      created_at: '2026-12-01T00:00:00Z',
      updated_at: '2026-12-03T10:00:00Z',
    }),
    declineStudentOffer: vi.fn().mockResolvedValue({
      offer_id: 'offer-live-1',
      run_id: 'run-live-1',
      candidate_id: 'DEMO-SYNTHETIC-CAND-001',
      internship_id: 'INT-LIVE-01',
      organization_name: 'Demo Tech Org',
      allocated_category: 'GEN',
      status: 'DECLINED',
      expires_at: '2026-12-10T00:00:00Z',
      decided_at: '2026-12-03T10:00:00Z',
      decision_reason: 'Withdrawn',
      superseded_by_offer_id: null,
      version: 2,
      created_at: '2026-12-01T00:00:00Z',
      updated_at: '2026-12-03T10:00:00Z',
    }),
    listCompanyInternships: vi.fn().mockResolvedValue({
      organization_id: 'ORG-DEMO-TECH',
      internships: [
        {
          internship_id: 'INT-LIVE-01',
          organization_id: 'ORG-DEMO-TECH',
          organization_name: 'Demo Tech Org',
          title: 'Python Backend Trainee',
          description: 'Backend API work',
          min_education_tier: 'Graduate_Technical',
          total_openings: 3,
          work_location_district: 'Pune',
          work_location_state: 'Maharashtra',
          is_remote: false,
          required_skills: ['Python', 'SQL'],
          social_category_quotas: { GEN: 2, SC: 1 },
          monthly_stipend_inr: 6000,
          duration_months: 6,
          is_active: true,
          created_at: '2026-12-01T00:00:00Z',
          updated_at: '2026-12-01T00:00:00Z',
        },
      ],
      pagination: {
        total_items: 1,
        total_pages: 1,
        current_page: 1,
        page_size: 50,
        has_next: false,
        has_previous: false,
      },
    }),
    createCompanyInternship: vi.fn().mockResolvedValue({
      internship_id: 'INT-ORG-NEW-01',
      organization_id: 'ORG-DEMO-TECH',
      organization_name: 'Demo Tech Org',
      title: 'FastAPI Systems Intern',
      description: 'API engineering',
      min_education_tier: 'Graduate_Technical',
      total_openings: 5,
      work_location_district: 'Pune',
      work_location_state: 'Maharashtra',
      is_remote: false,
      required_skills: ['Python'],
      social_category_quotas: { GEN: 2, OBC_NCL: 1, SC: 1, ST: 0, EWS: 1 },
      monthly_stipend_inr: 5000,
      duration_months: 6,
      is_active: true,
      created_at: '2026-12-01T00:00:00Z',
      updated_at: '2026-12-01T00:00:00Z',
    }),
    getRunResults: vi.fn().mockResolvedValue({
      run_id: 'run-live-1',
      total_candidates: 3,
      matched_candidates: 2,
      unmatched_candidates: 1,
      total_openings: 3,
      vacant_seats: 1,
      results: [
        {
          candidate_id: 'DEMO-SYNTHETIC-CAND-001',
          internship_id: 'INT-LIVE-01',
          preference_rank: 1,
          priority_score: 0.9,
          compatibility_score: 88.4,
          quota_compartment: 'GEN',
          is_reassigned: false,
          allocated_at: '2026-12-01T00:00:00Z',
        },
      ],
      pagination: {
        total_items: 1,
        total_pages: 1,
        current_page: 1,
        page_size: 25,
        has_next: false,
        has_previous: false,
      },
    }),
  } as unknown as PmisApiClient;
}

function renderWithAuth(apiClient: PmisApiClient) {
  return render(
    <AuthProvider>
      <DashboardShell apiClient={apiClient} />
    </AuthProvider>,
  );
}

describe('PMIS Batch 6 Integrated Frontend & Session Safety', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it('scopes browser run history per user/role and clears it on logout or account switch', async () => {
    const user = userEvent.setup();
    const adminA = { role: 'SCHEME_ADMIN' as const, userId: 'admin-a' };
    const adminB = { role: 'SCHEME_ADMIN' as const, userId: 'admin-b' };
    const employerA = { role: 'EMPLOYER' as const, userId: 'emp-a', organizationId: 'ORG-A' };

    addTrackedRunId('run-secret-admin-a', adminA);
    expect(getTrackedRunIds(adminA)).toEqual(['run-secret-admin-a']);
    expect(getTrackedRunIds(adminB)).toEqual([]);
    expect(getTrackedRunIds(employerA)).toEqual([]);
    expect(getTrackedRunIds(null)).toEqual([]);

    // Legacy localStorage key is never populated
    expect(window.localStorage.getItem('pmis_tracked_run_ids')).toBeNull();

    // Signing out clears tracked run history
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({ method: 'api_key', role: 'SCHEME_ADMIN', userId: 'admin-a', credential: 'key' }),
    );
    const mockClient = createMockClient();
    renderWithAuth(mockClient);
    await waitFor(() => expect(screen.getByText('System Overview')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /sign out/i }));
    expect(getTrackedRunIds(adminA)).toEqual([]);

    // Role / account switch clears prior user's tracked run history
    addTrackedRunId('run-for-emp-a', employerA);
    mockClient.whoami = vi.fn().mockResolvedValue({
      user_id: 'auditor-01',
      role: 'SYSTEM_AUDITOR',
      organization_id: null,
    });
    await user.click(screen.getByRole('radio', { name: /^signed bearer jwt$/i }));
    await user.type(screen.getByRole('textbox', { name: /^signed bearer jwt$/i }), 'new-auditor-jwt');
    await user.click(screen.getByRole('button', { name: /^sign in$/i }));
    await waitFor(() => expect(screen.getByText('auditor-01')).toBeInTheDocument());
    expect(getTrackedRunIds(employerA)).toEqual([]);
  });

  it('connects APPLICANT workspace to live profile, catalog, ranked preferences, and allocation explanation APIs', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'bearer_jwt',
        role: 'APPLICANT',
        userId: 'DEMO-SYNTHETIC-CAND-001',
        credential: 'signed.applicant.jwt',
      }),
    );

    const mockClient = createMockClient();
    renderWithAuth(mockClient);

    // Role isolation: Applicant cannot see Admin/Company/Results tabs
    expect(screen.queryByRole('button', { name: /create allocation run/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /company portal/i })).not.toBeInTheDocument();

    // Wait for initial live fetches
    await waitFor(() => {
      expect(mockClient.getStudentProfile).toHaveBeenCalled();
      expect(mockClient.getStudentPreferences).toHaveBeenCalled();
    });

    // Save profile via live API (explicitly provide required RULE-07 declarations)
    await user.click(screen.getByRole('button', { name: /my profile & eligibility/i }));
    await user.selectOptions(screen.getByLabelText(/prior nats\/naps apprenticeship/i), 'no');
    await user.selectOptions(screen.getByLabelText(/active govt skill training/i), 'no');
    await user.click(screen.getByRole('button', { name: /save student profile/i }));
    await waitFor(() => {
      expect(mockClient.upsertStudentProfile).toHaveBeenCalledTimes(1);
      expect(screen.getByText(/student profile saved and persisted/i)).toBeInTheDocument();
    });

    // Explore catalog & add second internship to preferences
    await user.click(screen.getByRole('button', { name: /explore internships/i }));
    await waitFor(() => expect(screen.getByText('Cloud Operations Intern')).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /added \(rank #1\)/i })).toBeDisabled();
    const addButtons = screen.getAllByRole('button', { name: /\+ add to preferences/i });
    expect(addButtons).toHaveLength(1);
    await user.click(addButtons[0]);

    // Move newly added INT-LIVE-02 up to rank #1 and save to backend
    const moveUpButtons = screen.getAllByRole('button', { name: /move up/i });
    await user.click(moveUpButtons[1]);
    await user.click(screen.getByRole('checkbox'));
    await user.click(screen.getByRole('button', { name: /^save ranked preferences$/i }));

    await waitFor(() => {
      expect(mockClient.saveStudentPreferences).toHaveBeenCalledWith(
        [
          { internship_id: 'INT-LIVE-02', preference_rank: 1 },
          { internship_id: 'INT-LIVE-01', preference_rank: 2 },
        ],
        expect.objectContaining({ role: 'APPLICANT', userId: 'DEMO-SYNTHETIC-CAND-001' }),
      );
      expect(screen.getByText(/saved 2 ranked preference\(s\)/i)).toBeInTheDocument();
    });

    // Fetch live Allocation Outcome & test Accept Offer lifecycle control
    await user.click(screen.getByRole('button', { name: /allocation outcome/i }));
    await user.type(screen.getByLabelText(/completed allocation run id/i), 'run-live-1');
    await user.click(screen.getByRole('button', { name: /fetch live allocation outcome/i }));

    await waitFor(() => {
      expect(screen.getByText(/live backend result: matched/i)).toBeInTheDocument();
      expect(screen.getByText(/matched to int-live-01 under gen merit/i)).toBeInTheDocument();
      expect(screen.getByTestId('offer-status-value')).toHaveTextContent('OFFERED');
      expect(screen.getByText(/acceptance deadline:/i)).toBeInTheDocument();
    });

    (mockClient.getCandidateExplanation as ReturnType<typeof vi.fn>).mockResolvedValueOnce({
      candidate_id: 'DEMO-SYNTHETIC-CAND-001',
      run_id: 'run-live-1',
      is_matched: true,
      assigned_internship_id: 'INT-LIVE-01',
      assigned_organization: 'Demo Tech Org',
      assigned_preference_rank: 1,
      quota_compartment: 'GEN',
      priority_score: 0.9,
      compatibility_score: 88.4,
      offer_id: 'offer-live-1',
      offer_status: 'ACCEPTED',
      offer_expires_at: '2026-12-10T00:00:00Z',
      offer_decided_at: '2026-12-03T10:00:00Z',
      offer_decision_reason: null,
      narrative: 'Matched to INT-LIVE-01 under GEN merit.',
      rejection_details: [],
    });

    await user.click(screen.getByRole('button', { name: /^accept offer$/i }));
    await waitFor(() => {
      expect(mockClient.acceptStudentOffer).toHaveBeenCalledWith(
        'run-live-1',
        expect.objectContaining({ role: 'APPLICANT' }),
      );
      expect(screen.getByTestId('offer-status-value')).toHaveTextContent('ACCEPTED');
      expect(screen.getByText(/offer accepted: decision recorded atomically/i)).toBeInTheDocument();
    });
  });

  it('connects EMPLOYER workspace to live internship CRUD and org-scoped allocated candidates', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'bearer_jwt',
        role: 'EMPLOYER',
        userId: 'employer-01',
        organizationId: 'ORG-DEMO-TECH',
        credential: 'signed.employer.jwt',
      }),
    );

    const mockClient = createMockClient();
    renderWithAuth(mockClient);

    await waitFor(() => expect(screen.getByText('System Overview')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /company portal/i }));
    await waitFor(() => expect(mockClient.listCompanyInternships).toHaveBeenCalled());

    // Create new internship via backend POST endpoint
    await user.click(screen.getByRole('button', { name: /\+ create internship/i }));
    await user.type(screen.getByLabelText(/internship title/i), 'FastAPI Systems Intern');
    await user.click(screen.getByRole('button', { name: /publish internship/i }));

    await waitFor(() => {
      expect(mockClient.createCompanyInternship).toHaveBeenCalledWith(
        expect.objectContaining({ title: 'FastAPI Systems Intern', total_openings: 5 }),
        expect.objectContaining({ role: 'EMPLOYER', organizationId: 'ORG-DEMO-TECH' }),
      );
      expect(screen.getByText(/created internship 'int-org-new-01'/i)).toBeInTheDocument();
    });

    // Load allocated candidates scoped to organization
    await user.click(screen.getByRole('button', { name: /allocated candidates/i }));
    await user.type(screen.getByLabelText(/live allocation run id/i), 'run-live-1');
    await user.click(screen.getByRole('button', { name: /load live run data/i }));

    await waitFor(() => {
      expect(screen.getByText('DEMO-SYNTHETIC-CAND-001')).toBeInTheDocument();
    });
  });
});
