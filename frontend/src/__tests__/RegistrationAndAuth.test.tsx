import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { PmisApiClient } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { DashboardShell } from '../App';
import { StudentRegistrationView } from '../components/StudentRegistrationView';
import { CompanyWorkspace } from '../components/CompanyWorkspace';

describe('PMIS Batch 12B.1 — Real Registration, Password Login & Approval UI', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it('validates candidate registration, calls registerCandidate, and never persists passwords', async () => {
    const user = userEvent.setup();
    const registerCandidate = vi.fn().mockResolvedValue({
      user_id: 'STU-REG-1001',
      email: 'aarav@example.edu.in',
      full_name: 'Aarav Verma',
      role: 'APPLICANT',
      account_status: 'ACTIVE',
      profile_completed: false,
      college_university: 'Pune Institute of Technology',
      degree_name: 'B.Tech',
      branch: 'Computer Science',
      graduation_year: 2025,
      message: 'Candidate account created.',
    });
    const onRegistrationSuccess = vi.fn();

    const mockClient = { registerCandidate } as unknown as PmisApiClient;
    render(
      <StudentRegistrationView
        apiClient={mockClient}
        onNavigateLogin={vi.fn()}
        onNavigateHome={vi.fn()}
        onRegistrationSuccess={onRegistrationSuccess}
      />,
    );

    await user.type(screen.getByLabelText(/full name/i), 'Aarav Verma');
    await user.type(screen.getByLabelText(/email address/i), 'aarav@example.edu.in');
    await user.type(screen.getByLabelText(/phone number/i), '+91 9876543210');
    await user.type(screen.getByLabelText(/college \/ university/i), 'Pune Institute of Technology');
    await user.type(screen.getByLabelText(/^degree$/i), 'B.Tech');
    await user.type(screen.getByLabelText(/branch/i), 'Computer Science');
    await user.type(screen.getByLabelText(/^password$/i), 'Password123');
    await user.type(screen.getByLabelText(/confirm password/i), 'Mismatch123');

    await user.click(screen.getByRole('button', { name: /register candidate account/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/do not match/i);
    expect(registerCandidate).not.toHaveBeenCalled();

    const confirmInput = screen.getByLabelText(/confirm password/i);
    await user.clear(confirmInput);
    await user.type(confirmInput, 'Password123');
    await user.click(screen.getByRole('button', { name: /register candidate account/i }));

    await waitFor(() => {
      expect(registerCandidate).toHaveBeenCalledTimes(1);
    });
    expect(registerCandidate).toHaveBeenCalledWith(
      expect.objectContaining({
        full_name: 'Aarav Verma',
        email: 'aarav@example.edu.in',
        password: 'Password123',
        college_university: 'Pune Institute of Technology',
        graduation_year: 2025,
      }),
    );

    expect(window.localStorage.length).toBe(0);
    expect(window.sessionStorage.length).toBe(0);

    await user.click(screen.getByRole('button', { name: /continue to sign in/i }));
    expect(onRegistrationSuccess).toHaveBeenCalledWith(
      'aarav@example.edu.in',
      expect.stringMatching(/candidate account created/i),
    );
  });

  it('registers company in PENDING_APPROVAL state and navigates to Email & Password login', async () => {
    const user = userEvent.setup();
    const registerCompany = vi.fn().mockResolvedValue({
      user_id: 'EMP-REG-2001',
      organization_id: 'ORG-ACME-1',
      company_name: 'Acme Robotics Pvt Ltd',
      official_email: 'hr@acmerobotics.in',
      contact_person: 'Priya Sharma',
      industry: 'Automation',
      website: 'https://acmerobotics.in',
      role: 'EMPLOYER',
      approval_status: 'PENDING_APPROVAL',
      account_status: 'ACTIVE',
      message: 'Company registration submitted and awaiting admin approval.',
    });
    const login = vi.fn().mockResolvedValue({
      access_token: 'jwt-employer-token',
      token_type: 'bearer',
      expires_in: 3600,
      user_id: 'EMP-REG-2001',
      email: 'hr@acmerobotics.in',
      full_name: 'Priya Sharma',
      role: 'EMPLOYER',
      organization_id: 'ORG-ACME-1',
      approval_status: 'PENDING_APPROVAL',
    });

    const mockClient = {
      registerCompany,
      login,
      getHealth: vi.fn().mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'postgresql',
        timestamp: '2026-12-05T12:00:00Z',
        version: '1.0.0',
      }),
      getReadiness: vi.fn().mockResolvedValue({
        ready: true,
        timestamp: '2026-12-05T12:00:00Z',
        version: '1.0.0',
        components: {
          database: { status: 'UP', dialect: 'postgresql', schema_ok: true, missing_tables: [] },
          outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: 0 },
        },
      }),
    } as unknown as PmisApiClient;

    render(
      <AuthProvider>
        <DashboardShell apiClient={mockClient} />
      </AuthProvider>,
    );

    await user.click(screen.getByRole('button', { name: /company portal/i }));
    await user.type(screen.getByLabelText(/company name/i), 'Acme Robotics Pvt Ltd');
    await user.type(screen.getByLabelText(/official company email/i), 'hr@acmerobotics.in');
    await user.type(screen.getByLabelText(/contact person/i), 'Priya Sharma');
    await user.type(screen.getByLabelText(/phone number/i), '+91 9811122233');
    await user.type(screen.getByLabelText(/industry/i), 'Automation');
    await user.type(screen.getByLabelText(/website/i), 'https://acmerobotics.in');
    await user.type(screen.getByLabelText(/^password$/i), 'Password123');
    await user.type(screen.getByLabelText(/confirm password/i), 'Password123');
    await user.type(screen.getByLabelText(/company description/i), 'Robotics systems');

    await user.click(screen.getByRole('button', { name: /register company account/i }));

    await waitFor(() => {
      expect(screen.getByText(/pending admin approval/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /continue to sign in/i }));
    expect(screen.getByLabelText(/email address/i)).toHaveValue('hr@acmerobotics.in');

    await user.type(screen.getByLabelText(/^password$/i), 'Password123');
    await user.click(screen.getByRole('button', { name: /^sign in$/i }));

    await waitFor(() => {
      expect(login).toHaveBeenCalledWith({
        email: 'hr@acmerobotics.in',
        password: 'Password123',
      });
    });

    const storedSession = window.sessionStorage.getItem('pmis_admin_session') || '';
    expect(storedSession).toContain('jwt-employer-token');
    expect(storedSession).not.toContain('Password123');
    expect(window.localStorage.length).toBe(0);
  });

  it('displays pending approval notice inside CompanyWorkspace for unapproved employers', async () => {
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'bearer_jwt',
        role: 'EMPLOYER',
        userId: 'EMP-1',
        organizationId: 'ORG-PENDING',
        approvalStatus: 'PENDING_APPROVAL',
        credential: 'jwt-token',
      }),
    );

    const mockClient = {
      getCompanyInternships: vi.fn().mockResolvedValue({ organization_id: 'ORG-PENDING', listings: [] }),
    } as unknown as PmisApiClient;

    render(
      <AuthProvider>
        <CompanyWorkspace apiClient={mockClient} />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/organization pending approval/i)).toBeInTheDocument();
    });
  });

  it('shows registered companies table to SCHEME_ADMIN and approves organizations', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'api_key',
        role: 'SCHEME_ADMIN',
        userId: 'admin-1',
        credential: 'secret-key',
      }),
    );

    const approveCompany = vi.fn().mockResolvedValue({
      organization_id: 'ORG-1',
      company_name: 'Acme Robotics',
      official_email: 'hr@acme.in',
      contact_person: 'Priya',
      phone_number: '9999999999',
      industry: 'Tech',
      website: 'https://acme.in',
      description: 'Tech firm',
      approval_status: 'APPROVED',
      created_at: '2026-12-05T10:00:00Z',
    });

    const mockClient = {
      getHealth: vi.fn().mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'postgresql',
        timestamp: '2026-12-05T12:00:00Z',
        version: '1.0.0',
      }),
      getReadiness: vi.fn().mockResolvedValue({
        ready: true,
        timestamp: '2026-12-05T12:00:00Z',
        version: '1.0.0',
        components: {
          database: { status: 'UP', dialect: 'postgresql', schema_ok: true, missing_tables: [] },
          outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: 0 },
        },
      }),
      listRegisteredCompanies: vi.fn().mockResolvedValue({
        organizations: [
          {
            organization_id: 'ORG-1',
            company_name: 'Acme Robotics',
            official_email: 'hr@acme.in',
            contact_person: 'Priya',
            phone_number: '9999999999',
            industry: 'Tech',
            website: 'https://acme.in',
            description: 'Tech firm',
            approval_status: 'PENDING_APPROVAL',
            created_at: '2026-12-05T10:00:00Z',
          },
        ],
      }),
      approveCompany,
      rejectCompany: vi.fn(),
    } as unknown as PmisApiClient;

    render(
      <AuthProvider>
        <DashboardShell apiClient={mockClient} />
      </AuthProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText('Acme Robotics')).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^approve$/i }));
    await waitFor(() => {
      expect(approveCompany).toHaveBeenCalledWith('ORG-1', expect.any(Object));
    });
    expect(screen.getByRole('status')).toHaveTextContent(/approved acme robotics/i);
  });

  it('renders flagship LandingView and routes cleanly to Student Registration, Company Registration, and Login', async () => {
    const user = userEvent.setup();
    render(
      <AuthProvider>
        <DashboardShell initialPublicPage="landing" apiClient={{} as unknown as PmisApiClient} />
      </AuthProvider>,
    );

    expect(screen.getByText(/connecting india's talent/i)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^platform$/i })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /^how it works$/i })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /explore opportunities/i }));
    expect(screen.getByText(/candidate account & profile registration/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /back to overview/i }));
    await user.click(screen.getByRole('button', { name: /register as an organization/i }));
    expect(screen.getByText(/organization & employer account registration/i)).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^sign in$/i }));
    expect(screen.getByText(/portal gateway sign in/i)).toBeInTheDocument();
  });

  it('supports student email/password login with visibility toggle and plain-language onboarding guidance', async () => {
    const user = userEvent.setup();
    const login = vi.fn().mockResolvedValue({
      access_token: 'jwt-student-token',
      token_type: 'bearer',
      expires_in: 3600,
      user_id: 'STU-ONBOARD-1',
      email: 'student@example.edu.in',
      full_name: 'Riya Kapoor',
      role: 'APPLICANT',
      organization_id: null,
      approval_status: null,
    });

    const mockClient = {
      login,
      getStudentProfile: vi.fn().mockResolvedValue({
        student_id: 'STU-ONBOARD-1',
        full_name: 'Riya Kapoor',
        age: null,
        annual_family_income_inr: null,
        govt_job_family_member: false,
        highest_education_level: null,
        institution_type: 'Normal',
        degree_name: 'B.Tech',
        social_category: 'GEN',
        home_state: null,
        home_district: null,
        willing_to_relocate: true,
        primary_skills: [],
        experience_months: 0,
        gpa_or_percentage: null,
        profile_completed: false,
        statutory_eligible: false,
        statutory_failure_reasons: ['PROFILE_INCOMPLETE'],
        updated_at: '2026-12-06T00:00:00Z',
      }),
      getStudentPreferences: vi.fn().mockResolvedValue({
        student_id: 'STU-ONBOARD-1',
        max_preferences: 5,
        preferences: [],
      }),
      getStudentCatalog: vi.fn().mockResolvedValue({
        profile_complete: false,
        internships: [],
        pagination: {
          total_items: 0,
          total_pages: 1,
          current_page: 1,
          page_size: 50,
          has_next: false,
          has_previous: false,
        },
      }),
    } as unknown as PmisApiClient;

    render(
      <AuthProvider>
        <DashboardShell apiClient={mockClient} />
      </AuthProvider>,
    );

    await user.click(screen.getByRole('radio', { name: /email & password/i }));
    await user.type(screen.getByLabelText(/email address/i), 'student@example.edu.in');
    const pwdInput = screen.getByLabelText(/^password$/i) as HTMLInputElement;
    await user.type(pwdInput, 'SecretPass1');
    expect(pwdInput.type).toBe('password');

    await user.click(screen.getByRole('button', { name: /toggle visibility/i }));
    expect(pwdInput.type).toBe('text');

    await user.click(screen.getByRole('button', { name: /^sign in$/i }));

    await waitFor(() => {
      expect(login).toHaveBeenCalledWith({
        email: 'student@example.edu.in',
        password: 'SecretPass1',
      });
      expect(screen.getByText(/application progress/i)).toBeInTheDocument();
      expect(screen.getByText(/action required — complete your profile/i)).toBeInTheDocument();
    });
  });
});
