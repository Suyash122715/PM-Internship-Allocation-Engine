export type UserRole = 'SCHEME_ADMIN' | 'SYSTEM_AUDITOR' | 'EMPLOYER' | 'APPLICANT';

export type AuthMethod = 'api_key' | 'bearer_role';

export interface AuthSession {
  method: AuthMethod;
  role: UserRole;
  userId: string;
  organizationId?: string;
  /** Stored only in memory / sessionStorage; never logged or hardcoded. */
  credential: string;
}

export interface HealthResponse {
  status: 'HEALTHY' | 'DEGRADED' | string;
  database_connected: boolean;
  dialect: string | null;
  timestamp: string;
  version: string;
}

export interface ReadinessResponse {
  ready: boolean;
  timestamp: string;
  version: string;
  reason?: string;
  components: {
    database: {
      status: 'UP' | 'DOWN' | string;
      dialect: string | null;
      schema_ok: boolean;
      missing_tables: string[];
    };
    outbox_queue: {
      status: 'UP' | 'UNKNOWN' | string;
      pending_events: number | null;
      oldest_pending_seconds: number | null;
    };
  };
}

export interface AllocationRunSubmitRequest {
  scenario_id: string;
  scenario_overrides?: Record<string, unknown> | null;
  dereservation_mode: 'rematch' | 'local_refill' | 'full_rematch';
  generate_explanations: boolean;
  validate_matching: boolean;
  master_seed?: number | null;
  min_compatibility_cutoff: number;
  objective_weight_compatibility: number;
  objective_weight_diversity: number;
  objective_weight_preference: number;
  candidates?: Array<Record<string, unknown>> | null;
  internships?: Array<Record<string, unknown>> | null;
  preferences?: Array<Record<string, unknown>> | null;
}

export interface AllocationRunSubmissionResponse {
  run_id: string;
  status: string;
  submitted_at: string;
  status_url: string;
  idempotency_key: string | null;
}

export interface AllocationRunStatusResponse {
  run_id: string;
  status: 'PENDING' | 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | string;
  progress_percent: number;
  submitted_at: string;
  started_at: string | null;
  completed_at: string | null;
  phase_progress: Record<string, unknown> | null;
  timing_metrics: Record<string, unknown> | null;
  error_message: string | null;
}

export interface PaginationMetadata {
  total_items: number;
  total_pages: number;
  current_page: number;
  page_size: number;
  has_next: boolean;
  has_previous: boolean;
}

export interface AllocationResultItem {
  candidate_id: string;
  internship_id: string | null;
  preference_rank: number | null;
  priority_score: number | null;
  compatibility_score: number | null;
  quota_compartment: string | null;
  is_reassigned: boolean;
  allocated_at: string | null;
}

export interface AllocationResultsResponse {
  run_id: string;
  total_candidates: number;
  matched_candidates: number;
  unmatched_candidates: number;
  total_openings: number;
  vacant_seats: number;
  results: AllocationResultItem[];
  pagination: PaginationMetadata;
}

export interface CandidateExplanationResponse {
  candidate_id: string;
  run_id: string;
  is_matched: boolean;
  assigned_internship_id: string | null;
  assigned_organization: string | null;
  assigned_preference_rank: number | null;
  quota_compartment: string | null;
  priority_score: number | null;
  compatibility_score: number | null;
  narrative: string;
  rejection_details: Array<Record<string, unknown>>;
}

export interface AllocationValidationResponse {
  run_id: string;
  is_valid: boolean;
  is_quota_compliant: boolean;
  is_stable: boolean;
  has_blocking_pairs: boolean;
  blocking_pair_count: number;
  quota_violations_count: number;
  statutory_reservation_scope: string;
  validation_details: Record<string, unknown> | null;
}
