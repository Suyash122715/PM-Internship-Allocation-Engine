import type {
  AllocationResultsResponse,
  AllocationRunStatusResponse,
  AllocationRunSubmissionResponse,
  AllocationRunSubmitRequest,
  AllocationValidationResponse,
  AuthSession,
  CandidateExplanationResponse,
  HealthResponse,
  ReadinessResponse,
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
}
