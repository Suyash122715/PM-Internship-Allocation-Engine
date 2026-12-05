import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiClientError, PmisApiClient } from '../api/client';
import { AuthProvider } from '../context/AuthContext';
import { DashboardShell } from '../App';

function renderWithAuth(apiClient: PmisApiClient) {
  return render(
    <AuthProvider>
      <DashboardShell apiClient={apiClient} />
    </AuthProvider>,
  );
}

describe('PMIS Administrative Dashboard', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
  });

  it('rejects empty API key and handles 401 unauthorized login clearly', async () => {
    const user = userEvent.setup();
    const mockClient = {
      whoami: vi.fn().mockRejectedValue(new ApiClientError('Invalid API Key.', 401, 'HTTP_401')),
    } as unknown as PmisApiClient;

    renderWithAuth(mockClient);

    await user.click(screen.getByRole('button', { name: /sign in/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/api key is required/i);

    await user.type(screen.getByLabelText(/^api key$/i), 'wrong-key');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/authentication failed/i);
    });
  });

  it('signs in via /auth/me verification and shows overview health, readiness, empty & error/retry states', async () => {
    const user = userEvent.setup();
    const getHealth = vi
      .fn()
      .mockRejectedValueOnce(new ApiClientError('Database down', 503, 'HTTP_503'))
      .mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'sqlite',
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
      });
    const getReadiness = vi.fn().mockResolvedValue({
      ready: true,
      timestamp: '2026-11-30T00:00:00Z',
      version: '1.0.0',
      components: {
        database: { status: 'UP', dialect: 'sqlite', schema_ok: true, missing_tables: [] },
        outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: null },
      },
    });
    const whoami = vi.fn().mockResolvedValue({
      user_id: 'admin-service',
      role: 'SCHEME_ADMIN',
      organization_id: null,
    });

    const mockClient = {
      whoami,
      getHealth,
      getReadiness,
    } as unknown as PmisApiClient;

    renderWithAuth(mockClient);

    await user.type(screen.getByLabelText(/^api key$/i), 'valid-test-key');
    await user.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/database down/i);
    });

    await user.click(screen.getByRole('button', { name: /retry/i }));

    await waitFor(() => {
      expect(screen.getByText('HEALTHY')).toBeInTheDocument();
      expect(screen.getByText('READY')).toBeInTheDocument();
      expect(screen.getByText(/no allocation runs tracked yet/i)).toBeInTheDocument();
    });
  });

  it('validates weights, requires confirmation, and submits run with Idempotency-Key (202 Accepted)', async () => {
    const user = userEvent.setup();
    const submitAllocationRun = vi.fn().mockResolvedValue({
      run_id: 'run-demo-202',
      status: 'PENDING',
      submitted_at: '2026-11-30T00:00:00Z',
      status_url: '/api/v1/allocations/runs/run-demo-202',
      idempotency_key: 'pmis-ui-key',
      dereservation_mode: 'rematch',
      enable_case_b_dereservation: true,
    });
    const whoami = vi.fn().mockResolvedValue({
      user_id: 'admin-service',
      role: 'SCHEME_ADMIN',
      organization_id: null,
    });
    const getRunStatus = vi.fn().mockResolvedValue({
      run_id: 'run-demo-202',
      status: 'COMPLETED',
      progress_percent: 100,
      submitted_at: '2026-11-30T00:00:00Z',
      started_at: '2026-11-30T00:00:01Z',
      completed_at: '2026-11-30T00:00:02Z',
      dereservation_mode: 'rematch',
      enable_case_b_dereservation: true,
      phase_progress: null,
      timing_metrics: null,
      error_message: null,
    });

    const mockClient = {
      whoami,
      getRunStatus,
      getHealth: vi.fn().mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'sqlite',
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
      }),
      getReadiness: vi.fn().mockResolvedValue({
        ready: true,
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
        components: {
          database: { status: 'UP', dialect: 'sqlite', schema_ok: true, missing_tables: [] },
          outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: null },
        },
      }),
      submitAllocationRun,
    } as unknown as PmisApiClient;

    renderWithAuth(mockClient);

    await user.type(screen.getByLabelText(/^api key$/i), 'valid-test-key');
    await user.click(screen.getByRole('button', { name: /sign in/i }));
    await waitFor(() => expect(screen.getByText('System Overview')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /create allocation run/i }));

    // Verify POL-B-01: only 'rematch' is selectable (local_refill / full_rematch removed)
    const deresSelect = screen.getByLabelText(/de-reservation mode/i) as HTMLSelectElement;
    const optionValues = Array.from(deresSelect.options).map((o) => o.value);
    expect(optionValues).toEqual(['rematch']);
    expect(screen.getByLabelText(/enable immediate case b de-reservation/i)).toBeChecked();

    // Break weight sum validation
    const compatInput = screen.getByLabelText(/weight: compatibility/i);
    await user.clear(compatInput);
    await user.type(compatInput, '0.9');
    await user.click(screen.getByRole('button', { name: /submit allocation run/i }));
    expect(screen.getByRole('alert')).toHaveTextContent(/objective weights must sum to 1\.0/i);

    // Load synthetic demo preset (resets valid weights)
    await user.click(screen.getByRole('button', { name: /load synthetic demo payload/i }));
    await user.click(screen.getByRole('button', { name: /submit allocation run/i }));

    // Confirmation dialog appears
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: /confirm & submit/i }));

    await waitFor(() => {
      expect(submitAllocationRun).toHaveBeenCalledTimes(1);
      expect(submitAllocationRun).toHaveBeenCalledWith(
        expect.objectContaining({
          dereservation_mode: 'rematch',
          enable_case_b_dereservation: true,
        }),
        expect.objectContaining({ role: 'SCHEME_ADMIN' }),
        expect.any(String),
      );
      expect(screen.getByText(/run accepted \(202 accepted\)/i)).toBeInTheDocument();
      expect(screen.getByText('run-demo-202')).toBeInTheDocument();
      expect(screen.getByText(/case b enabled/i)).toBeInTheDocument();
    });

    await user.click(screen.getByRole('button', { name: /^overview$/i }));
    await waitFor(() => {
      expect(screen.getByText(/case b on/i)).toBeInTheDocument();
    });
  });

  it('enforces employer tenant filter lock and distinguishes vertical quotas from deferred horizontal reservations', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'bearer_jwt',
        role: 'EMPLOYER',
        userId: 'emp-01',
        organizationId: 'DEMO-SYNTHETIC-INT-TECH',
        credential: 'signed.jwt.token',
      }),
    );

    const getRunResults = vi.fn().mockResolvedValue({
      run_id: 'run-1',
      total_candidates: 2,
      matched_candidates: 1,
      unmatched_candidates: 1,
      total_openings: 1,
      vacant_seats: 0,
      results: [
        {
          candidate_id: 'DEMO-SYNTHETIC-CAND-001',
          internship_id: 'DEMO-SYNTHETIC-INT-TECH',
          preference_rank: 1,
          priority_score: 0.9,
          compatibility_score: 0.85,
          quota_compartment: 'GEN',
          is_reassigned: false,
          allocated_at: '2026-11-30T00:00:00Z',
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
    });

    const mockClient = {
      getHealth: vi.fn().mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'sqlite',
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
      }),
      getReadiness: vi.fn().mockResolvedValue({
        ready: true,
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
        components: {
          database: { status: 'UP', dialect: 'sqlite', schema_ok: true, missing_tables: [] },
          outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: null },
        },
      }),
      getRunResults,
    } as unknown as PmisApiClient;

    renderWithAuth(mockClient);
    await waitFor(() => expect(screen.getByText('System Overview')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /allocation results/i }));
    const internshipInput = screen.getByLabelText(/internship id/i);
    expect(internshipInput).toBeDisabled();
    expect(internshipInput).toHaveValue('DEMO-SYNTHETIC-INT-TECH');

    await user.type(screen.getByLabelText(/run id/i), 'run-1');
    await user.click(screen.getByRole('button', { name: /load results/i }));

    await waitFor(() => {
      expect(screen.getByText('DEMO-SYNTHETIC-CAND-001')).toBeInTheDocument();
      expect(screen.getByText('ALLOCATED')).toBeInTheDocument();
    });
  });

  it('displays vertical quota scope separately from deferred horizontal reservations on Validation screen', async () => {
    const user = userEvent.setup();
    window.sessionStorage.setItem(
      'pmis_admin_session',
      JSON.stringify({
        method: 'bearer_jwt',
        role: 'SYSTEM_AUDITOR',
        userId: 'auditor-01',
        credential: 'signed.auditor.jwt',
      }),
    );

    const mockClient = {
      getHealth: vi.fn().mockResolvedValue({
        status: 'HEALTHY',
        database_connected: true,
        dialect: 'sqlite',
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
      }),
      getReadiness: vi.fn().mockResolvedValue({
        ready: true,
        timestamp: '2026-11-30T00:00:00Z',
        version: '1.0.0',
        components: {
          database: { status: 'UP', dialect: 'sqlite', schema_ok: true, missing_tables: [] },
          outbox_queue: { status: 'UP', pending_events: 0, oldest_pending_seconds: null },
        },
      }),
      getRunValidation: vi.fn().mockResolvedValue({
        run_id: 'run-val-1',
        is_valid: true,
        is_quota_compliant: true,
        is_stable: true,
        has_blocking_pairs: false,
        blocking_pair_count: 0,
        quota_violations_count: 0,
        statutory_reservation_scope:
          'Vertical Social Category Quotas (GEN/SC/ST/OBC_NCL/EWS) only. Horizontal reservations (Women, PwD) are deferred and not yet operationalized.',
        validation_details: null,
      }),
      getCandidateExplanation: vi.fn().mockResolvedValue({
        candidate_id: 'DEMO-SYNTHETIC-CAND-001',
        run_id: 'run-val-1',
        is_matched: true,
        assigned_internship_id: 'DEMO-SYNTHETIC-INT-TECH',
        assigned_organization: 'Demo Synthetic Tech Corp',
        assigned_preference_rank: 1,
        quota_compartment: 'GEN',
        priority_score: 0.9,
        compatibility_score: 0.85,
        narrative: 'Matched to DEMO-SYNTHETIC-INT-TECH under GEN merit.',
        rejection_details: [],
      }),
    } as unknown as PmisApiClient;

    renderWithAuth(mockClient);
    await waitFor(() => expect(screen.getByText('System Overview')).toBeInTheDocument());

    await user.click(screen.getByRole('button', { name: /validation & explanations/i }));
    await user.type(screen.getByLabelText(/target run id/i), 'run-val-1');
    await user.click(screen.getByRole('button', { name: /load validation report/i }));

    await waitFor(() => {
      expect(screen.getByText('VERTICAL QUOTAS MET')).toBeInTheDocument();
      expect(screen.getByText('DEFERRED / NOT ENFORCED')).toBeInTheDocument();
      expect(screen.getByText(/horizontal reservations \(women, pwd\) are deferred/i)).toBeInTheDocument();
    });

    await user.type(screen.getByLabelText(/candidate id/i), 'DEMO-SYNTHETIC-CAND-001');
    await user.click(screen.getByRole('button', { name: /fetch explanation/i }));

    await waitFor(() => {
      expect(screen.getByText(/matched to demo-synthetic-int-tech under gen merit/i)).toBeInTheDocument();
    });
  });
});
