import type {
  AllocationOfferResponse,
  AllocationResultsResponse,
  AllocationRunStatusResponse,
  AllocationRunSubmissionResponse,
  AllocationRunSubmitRequest,
  AllocationValidationResponse,
  AuthSession,
  CandidateExplanationResponse,
  CandidateRegisterRequest,
  CandidateRegisterResponse,
  CompanyInternshipCreateRequest,
  CompanyInternshipListResponse,
  CompanyInternshipUpdateRequest,
  CompanyRegisterRequest,
  CompanyRegisterResponse,
  CompanyRejectRequest,
  EligibilityCheckResponse,
  HealthResponse,
  InternshipListingResponse,
  LoginRequest,
  LoginResponse,
  OfferVacancyListResponse,
  OrganizationListResponse,
  OrganizationSummaryResponse,
  ReadinessResponse,
  ReplacementProcessResponse,
  StudentCatalogResponse,
  StudentPreferenceEntry,
  StudentPreferencesResponse,
  StudentProfileResponse,
  StudentProfileUpsertRequest,
  TokenIssueRequest,
  TokenIssueResponse,
  WhoAmIResponse,
} from '../types/api';

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly correlationId?: string;
  readonly isUnauthorized: boolean;
  readonly isForbidden: boolean;

  constructor(
    message: string,
    status: number,
    code = 'API_ERROR',
    correlationId?: string,
  ) {
    super(message);
    this.name = 'ApiClientError';
    this.status = status;
    this.code = code;
    this.correlationId = correlationId;
    this.isUnauthorized = status === 401;
    this.isForbidden = status === 403;
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === 'string' && configured.trim().length > 0) {
    return configured.replace(/\/+$/, '');
  }
  return '';
}

export function buildAuthHeaders(session: AuthSession | null): Record<string, string> {
  if (!session) {
    return {};
  }
  if (session.method === 'api_key') {
    return {
      'X-API-Key': session.credential,
    };
  }
  return {
    Authorization: `Bearer ${session.credential}`,
  };
}

export interface PmisApiClientOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
  onUnauthorized?: () => void;
}

export class PmisApiClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;
  private readonly onUnauthorized?: () => void;

  constructor(options: PmisApiClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? getApiBaseUrl()).replace(/\/+$/, '');
    this.fetchImpl = options.fetchImpl ?? ((...args) => globalThis.fetch(...args));
    this.onUnauthorized = options.onUnauthorized;
  }

  private async request<T>(
    path: string,
    init: RequestInit = {},
    session: AuthSession | null = null,
    allowedNon2xxStatuses: number[] = [],
  ): Promise<T> {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...buildAuthHeaders(session),
      ...(init.headers as Record<string, string> | undefined),
    };

    if (init.body && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }

    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        ...init,
        headers,
      });
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Network error';
      throw new ApiClientError(`Unable to reach backend API: ${msg}`, 0, 'NETWORK_ERROR');
    }

    const correlationId = response.headers.get('X-Correlation-ID') ?? undefined;

    if (!response.ok && !allowedNon2xxStatuses.includes(response.status)) {
      let message = `Request failed with HTTP ${response.status}`;
      let code = `HTTP_${response.status}`;
      try {
        const body = await response.json();
        if (body?.error?.message) {
          message = String(body.error.message);
          code = String(body.error.code || code);
        } else if (Array.isArray(body?.detail)) {
          message = body.detail
            .map((item: { msg?: unknown; loc?: unknown[] }) => {
              const field = Array.isArray(item.loc)
                ? String(item.loc[item.loc.length - 1] ?? '')
                : '';
              const msg = item.msg ? String(item.msg) : JSON.stringify(item);
              return field && field !== 'body' ? `${field}: ${msg}` : msg;
            })
            .join('; ');
        } else if (body?.detail) {
          message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
        }
      } catch {
        // Ignore JSON parse errors on error bodies
      }

      if (response.status === 401 && this.onUnauthorized) {
        this.onUnauthorized();
      }
      throw new ApiClientError(message, response.status, code, correlationId);
    }

    return (await response.json()) as T;
  }

  getHealth(): Promise<HealthResponse> {
    return this.request<HealthResponse>('/health');
  }

  getReadiness(): Promise<ReadinessResponse> {
    return this.request<ReadinessResponse>('/ready', {}, null, [503]);
  }

  whoami(session: AuthSession): Promise<WhoAmIResponse> {
    return this.request<WhoAmIResponse>('/api/v1/auth/me', {}, session);
  }

  issueToken(body: TokenIssueRequest, session: AuthSession): Promise<TokenIssueResponse> {
    return this.request<TokenIssueResponse>(
      '/api/v1/auth/token',
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
      session,
    );
  }

  registerCandidate(body: CandidateRegisterRequest): Promise<CandidateRegisterResponse> {
    return this.request<CandidateRegisterResponse>('/api/v1/auth/register/candidate', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  registerCompany(body: CompanyRegisterRequest): Promise<CompanyRegisterResponse> {
    return this.request<CompanyRegisterResponse>('/api/v1/auth/register/company', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  login(body: LoginRequest): Promise<LoginResponse> {
    return this.request<LoginResponse>('/api/v1/auth/login', {
      method: 'POST',
      body: JSON.stringify(body),
    });
  }

  listRegisteredCompanies(
    session: AuthSession,
    approvalStatus?: string,
  ): Promise<OrganizationListResponse> {
    const qs = approvalStatus
      ? `?approval_status=${encodeURIComponent(approvalStatus)}`
      : '';
    return this.request<OrganizationListResponse>(
      `/api/v1/auth/companies${qs}`,
      {},
      session,
    );
  }

  approveCompany(
    organizationId: string,
    session: AuthSession,
  ): Promise<OrganizationSummaryResponse> {
    return this.request<OrganizationSummaryResponse>(
      `/api/v1/auth/companies/${encodeURIComponent(organizationId)}/approve`,
      { method: 'POST' },
      session,
    );
  }

  rejectCompany(
    organizationId: string,
    body: CompanyRejectRequest,
    session: AuthSession,
  ): Promise<OrganizationSummaryResponse> {
    return this.request<OrganizationSummaryResponse>(
      `/api/v1/auth/companies/${encodeURIComponent(organizationId)}/reject`,
      {
        method: 'POST',
        body: JSON.stringify(body),
      },
      session,
    );
  }

  submitAllocationRun(
    payload: AllocationRunSubmitRequest,
    session: AuthSession,
    idempotencyKey?: string,
  ): Promise<AllocationRunSubmissionResponse> {
    const extraHeaders: Record<string, string> = {};
    if (idempotencyKey) {
      extraHeaders['Idempotency-Key'] = idempotencyKey;
    }
    return this.request<AllocationRunSubmissionResponse>(
      '/api/v1/allocations/runs',
      {
        method: 'POST',
        body: JSON.stringify(payload),
        headers: extraHeaders,
      },
      session,
    );
  }

  getRunStatus(runId: string, session: AuthSession): Promise<AllocationRunStatusResponse> {
    return this.request<AllocationRunStatusResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}`,
      {},
      session,
    );
  }

  getRunResults(
    runId: string,
    session: AuthSession,
    params: {
      page?: number;
      pageSize?: number;
      internshipId?: string;
      quotaCompartment?: string;
    } = {},
  ): Promise<AllocationResultsResponse> {
    const qs = new URLSearchParams();
    if (params.page) qs.set('page', String(params.page));
    if (params.pageSize) qs.set('page_size', String(params.pageSize));
    if (params.internshipId) qs.set('internship_id', params.internshipId);
    if (params.quotaCompartment) qs.set('quota_compartment', params.quotaCompartment);
    const query = qs.toString();
    return this.request<AllocationResultsResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}/results${query ? `?${query}` : ''}`,
      {},
      session,
    );
  }

  getRunValidation(runId: string, session: AuthSession): Promise<AllocationValidationResponse> {
    return this.request<AllocationValidationResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}/validation`,
      {},
      session,
    );
  }

  getCandidateExplanation(
    runId: string,
    candidateId: string,
    session: AuthSession,
  ): Promise<CandidateExplanationResponse> {
    return this.request<CandidateExplanationResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}/candidates/${encodeURIComponent(candidateId)}/explanation`,
      {},
      session,
    );
  }

  getStudentProfile(session: AuthSession): Promise<StudentProfileResponse> {
    return this.request<StudentProfileResponse>('/api/v1/students/me/profile', {}, session);
  }

  upsertStudentProfile(
    payload: StudentProfileUpsertRequest,
    session: AuthSession,
  ): Promise<StudentProfileResponse> {
    return this.request<StudentProfileResponse>(
      '/api/v1/students/me/profile',
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      },
      session,
    );
  }

  getStudentCatalog(
    session: AuthSession,
    params: {
      search?: string;
      state?: string;
      remoteOnly?: boolean;
      eligibleOnly?: boolean;
      page?: number;
      pageSize?: number;
    } = {},
  ): Promise<StudentCatalogResponse> {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.state) qs.set('state', params.state);
    if (params.remoteOnly != null) qs.set('remote_only', String(params.remoteOnly));
    if (params.eligibleOnly != null) qs.set('eligible_only', String(params.eligibleOnly));
    if (params.page) qs.set('page', String(params.page));
    if (params.pageSize) qs.set('page_size', String(params.pageSize));
    const query = qs.toString();
    return this.request<StudentCatalogResponse>(
      `/api/v1/students/me/internships${query ? `?${query}` : ''}`,
      {},
      session,
    );
  }

  checkStudentEligibility(
    internshipId: string,
    session: AuthSession,
  ): Promise<EligibilityCheckResponse> {
    return this.request<EligibilityCheckResponse>(
      `/api/v1/students/me/eligibility/${encodeURIComponent(internshipId)}`,
      {},
      session,
    );
  }

  getStudentPreferences(session: AuthSession): Promise<StudentPreferencesResponse> {
    return this.request<StudentPreferencesResponse>('/api/v1/students/me/preferences', {}, session);
  }

  saveStudentPreferences(
    preferences: StudentPreferenceEntry[],
    session: AuthSession,
  ): Promise<StudentPreferencesResponse> {
    return this.request<StudentPreferencesResponse>(
      '/api/v1/students/me/preferences',
      {
        method: 'PUT',
        body: JSON.stringify({ preferences }),
      },
      session,
    );
  }

  listCompanyInternships(
    session: AuthSession,
    params: { includeInactive?: boolean; page?: number; pageSize?: number } = {},
  ): Promise<CompanyInternshipListResponse> {
    const qs = new URLSearchParams();
    if (params.includeInactive != null) qs.set('include_inactive', String(params.includeInactive));
    if (params.page) qs.set('page', String(params.page));
    if (params.pageSize) qs.set('page_size', String(params.pageSize));
    const query = qs.toString();
    return this.request<CompanyInternshipListResponse>(
      `/api/v1/companies/me/internships${query ? `?${query}` : ''}`,
      {},
      session,
    );
  }

  createCompanyInternship(
    payload: CompanyInternshipCreateRequest,
    session: AuthSession,
  ): Promise<InternshipListingResponse> {
    return this.request<InternshipListingResponse>(
      '/api/v1/companies/me/internships',
      {
        method: 'POST',
        body: JSON.stringify(payload),
      },
      session,
    );
  }

  updateCompanyInternship(
    internshipId: string,
    payload: CompanyInternshipUpdateRequest,
    session: AuthSession,
  ): Promise<InternshipListingResponse> {
    return this.request<InternshipListingResponse>(
      `/api/v1/companies/me/internships/${encodeURIComponent(internshipId)}`,
      {
        method: 'PUT',
        body: JSON.stringify(payload),
      },
      session,
    );
  }

  getStudentOffer(runId: string, session: AuthSession): Promise<AllocationOfferResponse> {
    return this.request<AllocationOfferResponse>(
      `/api/v1/students/me/allocations/${encodeURIComponent(runId)}/offer`,
      {},
      session,
    );
  }

  acceptStudentOffer(runId: string, session: AuthSession): Promise<AllocationOfferResponse> {
    return this.request<AllocationOfferResponse>(
      `/api/v1/students/me/allocations/${encodeURIComponent(runId)}/offer/accept`,
      { method: 'POST' },
      session,
    );
  }

  declineStudentOffer(
    runId: string,
    session: AuthSession,
    reason?: string,
  ): Promise<AllocationOfferResponse> {
    return this.request<AllocationOfferResponse>(
      `/api/v1/students/me/allocations/${encodeURIComponent(runId)}/offer/decline`,
      {
        method: 'POST',
        body: JSON.stringify({ reason: reason || null }),
      },
      session,
    );
  }

  getRunVacancies(runId: string, session: AuthSession): Promise<OfferVacancyListResponse> {
    return this.request<OfferVacancyListResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}/vacancies`,
      {},
      session,
    );
  }

  processRunReplacements(
    runId: string,
    session: AuthSession,
    enableOnboardingRecheck = false,
  ): Promise<ReplacementProcessResponse> {
    return this.request<ReplacementProcessResponse>(
      `/api/v1/allocations/runs/${encodeURIComponent(runId)}/replacement/process`,
      {
        method: 'POST',
        body: JSON.stringify({ enable_onboarding_recheck: enableOnboardingRecheck }),
      },
      session,
    );
  }
}
