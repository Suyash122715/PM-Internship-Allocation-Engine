export type UserRole = 'SCHEME_ADMIN' | 'SYSTEM_AUDITOR' | 'EMPLOYER' | 'APPLICANT';

export type AuthMethod = 'api_key' | 'bearer_jwt';

export interface WhoAmIResponse {
  user_id: string;
  role: UserRole;
  organization_id: string | null;
  approval_status?: string | null;
}

export interface TokenIssueRequest {
  user_id: string;
  role: UserRole;
  organization_id?: string | null;
  expires_in_seconds?: number;
}

export interface TokenIssueResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user_id: string;
  role: UserRole;
  organization_id: string | null;
}

export interface CandidateRegisterRequest {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  phone_number: string;
  college_university: string;
  degree_name: string;
  branch: string;
  graduation_year: number;
}

export interface CandidateRegisterResponse {
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  account_status: string;
  profile_completed: boolean;
  college_university: string;
  degree_name: string;
  branch: string;
  graduation_year: number;
  message: string;
}

export interface CompanyRegisterRequest {
  company_name: string;
  official_email: string;
  password: string;
  confirm_password: string;
  contact_person: string;
  phone_number: string;
  industry: string;
  website: string;
  description: string;
}

export interface CompanyRegisterResponse {
  user_id: string;
  organization_id: string;
  company_name: string;
  official_email: string;
  contact_person: string;
  industry: string;
  website: string;
  role: UserRole;
  approval_status: string;
  account_status: string;
  message: string;
}

export interface LoginRequest {
  email: string;
  password: string;
  expires_in_seconds?: number;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  organization_id: string | null;
  approval_status?: string | null;
}

export interface OrganizationSummaryResponse {
  organization_id: string;
  company_name: string;
  official_email: string;
  contact_person: string;
  phone_number: string;
  industry: string;
  website: string;
  description: string;
  approval_status: string;
  rejection_reason?: string | null;
  created_at: string;
  approved_at?: string | null;
}

export interface OrganizationListResponse {
  organizations: OrganizationSummaryResponse[];
}

export interface CompanyRejectRequest {
  reason?: string | null;
}

export interface AuthSession {
  method: AuthMethod;
  role: UserRole;
  userId: string;
  organizationId?: string;
  approvalStatus?: string;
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
  dereservation_mode: 'rematch';
  enable_case_b_dereservation?: boolean;
  enforce_horizontal_reservations?: boolean;
  generate_explanations: boolean;
  validate_matching: boolean;
  master_seed?: number | null;
  min_compatibility_cutoff: number;
  objective_weight_compatibility: number;
  objective_weight_diversity: number;
  objective_weight_preference: number;
  data_source?: 'auto' | 'database' | 'payload';
  candidates?: Array<Record<string, unknown>> | null;
  internships?: Array<Record<string, unknown>> | null;
  preferences?: Array<Record<string, unknown>> | null;
  replacement_mode?: 'DISABLED' | 'CONSTRAINED_QUOTA_REFILL';
  max_replacement_waves?: number;
  replacement_ttl_hours?: number;
  replacement_cutoff_at?: string | null;
}

export interface AllocationRunSubmissionResponse {
  run_id: string;
  status: string;
  submitted_at: string;
  status_url: string;
  idempotency_key: string | null;
  dereservation_mode?: 'rematch' | string;
  enable_case_b_dereservation?: boolean;
}

export interface AllocationRunStatusResponse {
  run_id: string;
  status: 'PENDING' | 'QUEUED' | 'RUNNING' | 'COMPLETED' | 'FAILED' | string;
  progress_percent: number;
  submitted_at: string;
  started_at: string | null;
  completed_at: string | null;
  dereservation_mode?: 'rematch' | string;
  enable_case_b_dereservation?: boolean;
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
  offer_id?: string | null;
  offer_status?: string | null;
  offer_expires_at?: string | null;
  offer_decided_at?: string | null;
  offer_wave_number?: number | null;
  replaced_from_offer_id?: string | null;
}

export interface AllocationResultsResponse {
  run_id: string;
  total_candidates: number;
  matched_candidates: number;
  unmatched_candidates: number;
  total_openings: number;
  vacant_seats: number;
  offer_summary?: Record<string, number> | null;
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
  offer_id?: string | null;
  offer_status?: string | null;
  offer_expires_at?: string | null;
  offer_decided_at?: string | null;
  offer_wave_number?: number | null;
  replaced_from_offer_id?: string | null;
  offer_decision_reason?: string | null;
  narrative: string;
  rejection_details: Array<Record<string, unknown>>;
}

export interface AllocationOfferResponse {
  offer_id: string;
  run_id: string;
  candidate_id: string;
  internship_id: string;
  organization_name: string | null;
  allocated_category: string;
  status: 'OFFERED' | 'ACCEPTED' | 'DECLINED' | 'EXPIRED' | 'REPLACED' | string;
  expires_at: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  superseded_by_offer_id: string | null;
  wave_number?: number;
  replaced_from_offer_id?: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface OfferVacancyResponse {
  vacancy_id: string;
  run_id: string;
  source_offer_id: string;
  internship_id: string;
  allocated_category: string;
  trigger_event: string;
  wave_number: number;
  status: 'PENDING' | 'FILLED' | 'EXHAUSTED' | 'CANCELLED' | string;
  replacement_offer_id: string | null;
  exhaustion_reason: string | null;
  opened_at: string;
  resolved_at: string | null;
}

export interface OfferVacancyListResponse {
  run_id: string;
  replacement_mode: string;
  max_replacement_waves: number;
  replacement_ttl_hours: number;
  replacement_cutoff_at: string | null;
  vacancies: OfferVacancyResponse[];
}

export interface ReplacementProcessResponse {
  run_id: string;
  replacement_mode: string;
  processed_vacancies: number;
  filled_count: number;
  exhausted_count: number;
  issued_offer_ids: string[];
  filled_vacancy_ids: string[];
  exhausted_vacancy_ids: string[];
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

export interface StudentProfileUpsertRequest {
  full_name: string;
  age: number;
  annual_family_income_inr: number;
  govt_job_family_member: boolean;
  highest_education_level: string;
  institution_type?: string | null;
  degree_name?: string | null;
  social_category: string;
  home_state?: string | null;
  home_district?: string | null;
  willing_to_relocate: boolean;
  primary_skills: string[];
  experience_months: number;
  gpa_or_percentage?: number | null;
  role_family_preference?: string | null;
  prior_nats_naps: boolean;
  active_govt_skill_training: boolean;
  gender?: string | null;
  pwd_status?: boolean;
  pwd_type?: string | null;
}

export interface StudentProfileResponse
  extends Omit<
    StudentProfileUpsertRequest,
    'age' | 'annual_family_income_inr' | 'highest_education_level' | 'prior_nats_naps' | 'active_govt_skill_training'
  > {
  student_id: string;
  age: number | null;
  annual_family_income_inr: number | null;
  highest_education_level: string | null;
  prior_nats_naps?: boolean | null;
  active_govt_skill_training?: boolean | null;
  rule07_declaration_source?: string | null;
  rule07_requires_declaration?: boolean;
  email?: string | null;
  phone_number?: string | null;
  college_university?: string | null;
  branch?: string | null;
  graduation_year?: number | null;
  profile_completed?: boolean;
  statutory_eligible: boolean;
  statutory_failure_reasons: string[];
  updated_at: string;
}

export interface StudentCatalogItemResponse {
  internship_id: string;
  organization_name: string;
  title: string;
  description: string;
  role_family?: string | null;
  min_education_tier: string;
  total_openings: number;
  work_location_district: string | null;
  work_location_state: string | null;
  is_remote: boolean;
  required_skills: string[];
  monthly_stipend_inr: number;
  duration_months: number;
  is_eligible: boolean | null;
  eligibility_reasons: string[];
}

export interface StudentCatalogResponse {
  profile_complete: boolean;
  internships: StudentCatalogItemResponse[];
  pagination: PaginationMetadata;
}

export interface EligibilityCheckResponse {
  student_id: string;
  internship_id: string;
  is_eligible: boolean;
  failure_reasons: string[];
  statutory_scope: string;
}

export interface StudentPreferenceEntry {
  internship_id: string;
  preference_rank: number;
}

export interface StudentPreferenceItemResponse {
  preference_rank: number;
  internship_id: string;
  title: string;
  organization_name: string;
  role_family?: string | null;
  work_location_district: string | null;
  work_location_state: string | null;
  is_remote: boolean;
  min_education_tier: string;
  monthly_stipend_inr: number;
  duration_months: number;
  is_active: boolean;
  is_eligible: boolean;
  eligibility_reasons: string[];
}

export interface StudentPreferencesResponse {
  student_id: string;
  max_preferences: number;
  locked_by_run_id?: string | null;
  preferences: StudentPreferenceItemResponse[];
}

export interface CompanyInternshipCreateRequest {
  internship_id?: string;
  organization_name: string;
  title: string;
  description?: string;
  role_family?: string | null;
  min_education_tier: string;
  total_openings: number;
  work_location_district?: string | null;
  work_location_state?: string | null;
  is_remote: boolean;
  required_skills: string[];
  social_category_quotas: Record<string, number>;
  women_reservation_pct?: number;
  pwd_reservation_pct?: number;
  monthly_stipend_inr: number;
  duration_months: number;
  is_active: boolean;
}

export interface CompanyInternshipUpdateRequest {
  organization_name?: string;
  title?: string;
  description?: string;
  role_family?: string | null;
  min_education_tier?: string;
  total_openings?: number;
  work_location_district?: string | null;
  work_location_state?: string | null;
  is_remote?: boolean;
  required_skills?: string[];
  social_category_quotas?: Record<string, number>;
  women_reservation_pct?: number;
  pwd_reservation_pct?: number;
  monthly_stipend_inr?: number;
  duration_months?: number;
  is_active?: boolean;
}

export interface InternshipListingResponse {
  internship_id: string;
  organization_id: string;
  organization_name: string;
  title: string;
  description: string;
  role_family?: string | null;
  min_education_tier: string;
  total_openings: number;
  work_location_district: string | null;
  work_location_state: string | null;
  is_remote: boolean;
  required_skills: string[];
  social_category_quotas: Record<string, number>;
  women_reservation_pct?: number;
  pwd_reservation_pct?: number;
  monthly_stipend_inr: number;
  duration_months: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CompanyInternshipListResponse {
  organization_id: string;
  internships: InternshipListingResponse[];
  pagination: PaginationMetadata;
}
