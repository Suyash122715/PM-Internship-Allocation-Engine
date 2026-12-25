"""
Allocation Domain Request and Response Schemas
==============================================
Pydantic v2 schemas validating incoming run submissions and structuring
outgoing run lifecycle, result, explanation, and validation payloads.
"""

from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

from src.api.schemas.common import PaginationMetadata


class AllocationRunSubmitRequest(BaseModel):
    """Payload for submitting a new allocation run."""
    scenario_id: str = Field(default="SCEN-NATIONAL-2026", description="Identifier of the policy scenario")
    scenario_overrides: Optional[Dict[str, Any]] = Field(default=None, description="Dynamic policy parameter overrides")
    dereservation_mode: str = Field(
        default="rematch",
        description="Permitted Case B de-reservation mode: 'rematch' only (POL-B-01)",
    )
    enable_case_b_dereservation: bool = Field(
        default=True,
        description=(
            "Whether immediate post-Round-1 DA Case B de-reservation runs when unfilled "
            "reserved compartments remain (POL-B-02)."
        ),
    )
    enforce_horizontal_reservations: bool = Field(
        default=False,
        description=(
            "Whether compartmentalized Women & PwD horizontal reservations are enforced "
            "inside each vertical compartment (disabled by default for backward compatibility)."
        ),
    )
    generate_explanations: bool = Field(default=True, description="Whether to generate candidate-facing explanations")
    validate_matching: bool = Field(default=True, description="Whether to run post-matching validation checks")
    candidate_ids_filter: Optional[List[str]] = Field(default=None, description="Optional candidate filter subset")
    internship_ids_filter: Optional[List[str]] = Field(default=None, description="Optional internship filter subset")
    master_seed: Optional[int] = Field(default=42, description="RNG master seed for tie-breaking reproducibility")
    min_compatibility_cutoff: float = Field(
        default=0.0, ge=0.0, le=100.0, description="Minimum compatibility score threshold"
    )
    objective_weight_compatibility: float = Field(default=0.5, ge=0.0, le=1.0)
    objective_weight_diversity: float = Field(default=0.3, ge=0.0, le=1.0)
    objective_weight_preference: float = Field(default=0.2, ge=0.0, le=1.0)

    # Optional self-contained market data payload for testing or batch submission
    data_source: str = Field(
        default="auto",
        description=(
            "Market data source: 'auto' (payload if provided else persisted DB tables), "
            "'database', or 'payload'."
        ),
    )
    candidates: Optional[List[Dict[str, Any]]] = Field(default=None, description="Candidate profiles")
    internships: Optional[List[Dict[str, Any]]] = Field(default=None, description="Internship listings")
    preferences: Optional[List[Dict[str, Any]]] = Field(default=None, description="Candidate preference rankings")

    # Case C Constrained Quota-Aware Replacement configuration (disabled by default per ADR-ALLOC-11)
    replacement_mode: str = Field(
        default="DISABLED",
        description="Case C replacement mode: 'DISABLED' (default) or 'CONSTRAINED_QUOTA_REFILL'",
    )
    max_replacement_waves: int = Field(
        default=2,
        ge=1,
        le=5,
        description="Approved POL-C-03 wave limit (initial wave 1; wave 2 permitted at default 2)",
    )
    replacement_ttl_hours: int = Field(
        default=72,
        ge=1,
        le=720,
        description="Approved POL-C-03 acceptance window (hours) for replacement offers",
    )
    replacement_cutoff_at: Optional[datetime] = Field(
        default=None,
        description=(
            "Explicit UTC cutoff timestamp required when "
            "replacement_mode='CONSTRAINED_QUOTA_REFILL' (POL-C-03)"
        ),
    )

    @field_validator("dereservation_mode")
    @classmethod
    def validate_dereservation_mode(cls, v: str) -> str:
        mode = v.lower().strip()
        if mode != "rematch":
            raise ValueError(
                f"Invalid dereservation_mode '{v}'. Only 'rematch' is permitted in production (POL-B-01)."
            )
        return mode

    @field_validator("scenario_overrides")
    @classmethod
    def validate_scenario_overrides(cls, v: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if v is None:
            return None
        cleaned = dict(v)
        if "dereservation_mode" in cleaned and cleaned["dereservation_mode"] is not None:
            raw_mode = str(cleaned["dereservation_mode"]).lower().strip()
            if raw_mode != "rematch":
                raise ValueError(
                    f"Invalid scenario_overrides.dereservation_mode '{cleaned['dereservation_mode']}'. "
                    "Only 'rematch' is permitted in production (POL-B-01)."
                )
            cleaned["dereservation_mode"] = raw_mode
        if "enable_case_b_dereservation" in cleaned and cleaned["enable_case_b_dereservation"] is not None:
            if not isinstance(cleaned["enable_case_b_dereservation"], bool):
                raise ValueError("scenario_overrides.enable_case_b_dereservation must be a boolean.")
        if "enforce_horizontal_reservations" in cleaned and cleaned["enforce_horizontal_reservations"] is not None:
            if not isinstance(cleaned["enforce_horizontal_reservations"], bool):
                raise ValueError("scenario_overrides.enforce_horizontal_reservations must be a boolean.")
        return cleaned

    @field_validator("replacement_mode")
    @classmethod
    def validate_replacement_mode(cls, v: str) -> str:
        mode = v.upper().strip()
        if mode not in ("DISABLED", "CONSTRAINED_QUOTA_REFILL"):
            raise ValueError(
                f"Invalid replacement_mode '{v}'. Must be 'DISABLED' or 'CONSTRAINED_QUOTA_REFILL'."
            )
        return mode

    @model_validator(mode="after")
    def validate_case_c_cutoff_requirement(self) -> AllocationRunSubmitRequest:
        if self.replacement_mode == "CONSTRAINED_QUOTA_REFILL":
            if self.replacement_cutoff_at is None:
                raise ValueError(
                    "POL-C-03 requires an explicit future replacement_cutoff_at timestamp when "
                    "replacement_mode is 'CONSTRAINED_QUOTA_REFILL'."
                )
            cutoff = (
                self.replacement_cutoff_at.replace(tzinfo=timezone.utc)
                if self.replacement_cutoff_at.tzinfo is None
                else self.replacement_cutoff_at.astimezone(timezone.utc)
            )
            if cutoff <= datetime.now(timezone.utc):
                raise ValueError("replacement_cutoff_at must be in the future (UTC).")
            self.replacement_cutoff_at = cutoff
        elif self.replacement_cutoff_at is not None and self.replacement_cutoff_at.tzinfo is None:
            self.replacement_cutoff_at = self.replacement_cutoff_at.replace(tzinfo=timezone.utc)
        return self

    @model_validator(mode="after")
    def validate_objective_weights_sum(self) -> AllocationRunSubmitRequest:
        total = (
            self.objective_weight_compatibility
            + self.objective_weight_diversity
            + self.objective_weight_preference
        )
        if abs(total - 1.0) > 1e-4:
            raise ValueError(
                f"Sum of objective weights must equal 1.0 ± 1e-4. Current sum: {total:.6f}"
            )
        return self


class AllocationRunSubmissionResponse(BaseModel):
    """Response returned upon successful acceptance of an allocation run."""
    run_id: str
    status: str
    submitted_at: str
    status_url: str
    idempotency_key: Optional[str] = None
    dereservation_mode: str = "rematch"
    enable_case_b_dereservation: bool = True


class AllocationRunStatusResponse(BaseModel):
    """Status report for an allocation run."""
    run_id: str
    status: str
    progress_percent: int
    submitted_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    dereservation_mode: str = "rematch"
    enable_case_b_dereservation: bool = True
    phase_progress: Optional[Dict[str, Any]] = None
    timing_metrics: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None


class AllocationResultItem(BaseModel):
    """An individual candidate allocation outcome."""
    candidate_id: str
    internship_id: Optional[str] = None
    preference_rank: Optional[int] = None
    priority_score: Optional[float] = None
    compatibility_score: Optional[float] = None
    quota_compartment: Optional[str] = None
    is_reassigned: bool = False
    allocated_at: Optional[str] = None
    offer_id: Optional[str] = None
    offer_status: Optional[str] = None
    offer_expires_at: Optional[str] = None
    offer_decided_at: Optional[str] = None
    offer_wave_number: Optional[int] = None
    replaced_from_offer_id: Optional[str] = None


class AllocationResultsResponse(BaseModel):
    """Committed allocation results with summary statistics and pagination."""
    run_id: str
    total_candidates: int
    matched_candidates: int
    unmatched_candidates: int
    total_openings: int
    vacant_seats: int
    offer_summary: Optional[Dict[str, int]] = None
    results: List[AllocationResultItem]
    pagination: PaginationMetadata


class CandidateExplanationResponse(BaseModel):
    """Candidate-facing allocation explanation."""
    candidate_id: str
    run_id: str
    is_matched: bool
    assigned_internship_id: Optional[str] = None
    assigned_organization: Optional[str] = None
    assigned_preference_rank: Optional[int] = None
    quota_compartment: Optional[str] = None
    priority_score: Optional[float] = None
    compatibility_score: Optional[float] = None
    offer_id: Optional[str] = None
    offer_status: Optional[str] = None
    offer_expires_at: Optional[str] = None
    offer_decided_at: Optional[str] = None
    offer_wave_number: Optional[int] = None
    replaced_from_offer_id: Optional[str] = None
    offer_decision_reason: Optional[str] = None
    narrative: str
    rejection_details: List[Dict[str, Any]] = Field(default_factory=list)


class AllocationOfferResponse(BaseModel):
    """Detailed offer lifecycle representation for a candidate allocation."""
    offer_id: str
    run_id: str
    candidate_id: str
    internship_id: str
    organization_name: Optional[str] = None
    allocated_category: str
    status: str
    expires_at: Optional[str] = None
    decided_at: Optional[str] = None
    decision_reason: Optional[str] = None
    superseded_by_offer_id: Optional[str] = None
    wave_number: int = 1
    replaced_from_offer_id: Optional[str] = None
    version: int
    created_at: str
    updated_at: str


class OfferDeclineRequest(BaseModel):
    """Optional candidate reason when declining an actionable allocation offer."""
    reason: Optional[str] = Field(default=None, max_length=500)


class OfferAuditEventResponse(BaseModel):
    """Single immutable audit event for an allocation offer transition."""
    audit_id: int
    offer_id: str
    run_id: str
    candidate_id: str
    internship_id: str
    event_type: str
    previous_status: Optional[str] = None
    new_status: str
    actor_role: str
    actor_user_id: str
    reason: Optional[str] = None
    metadata_json: Optional[Dict[str, Any]] = None
    created_at: str


class OfferAuditTrailResponse(BaseModel):
    """Ordered audit trail for a candidate offer within a run."""
    run_id: str
    candidate_id: str
    events: List[OfferAuditEventResponse]


class OfferExpirySweepResponse(BaseModel):
    """Summary returned when expiring overdue actionable offers for a run."""
    run_id: str
    expired_count: int
    expired_offer_ids: List[str]


class OfferVacancyResponse(BaseModel):
    """Audited Case C vacancy ledger item."""
    vacancy_id: str
    run_id: str
    source_offer_id: str
    internship_id: str
    allocated_category: str
    trigger_event: str
    wave_number: int
    status: str
    replacement_offer_id: Optional[str] = None
    exhaustion_reason: Optional[str] = None
    opened_at: str
    resolved_at: Optional[str] = None


class OfferVacancyListResponse(BaseModel):
    """All Case C vacancies and replacement configuration for an allocation run."""
    run_id: str
    replacement_mode: str
    max_replacement_waves: int
    replacement_ttl_hours: int
    replacement_cutoff_at: Optional[str] = None
    vacancies: List[OfferVacancyResponse]


class ReplacementProcessRequest(BaseModel):
    """Optional parameters for admin-triggered Case C batch replacement processing."""
    enable_onboarding_recheck: bool = Field(
        default=False,
        description="Optional POL-C-05 live student profile statutory check without modifying frozen snapshot",
    )


class ReplacementProcessResponse(BaseModel):
    """Summary returned by constrained quota-aware Case C vacancy processing."""
    run_id: str
    replacement_mode: str
    processed_vacancies: int
    filled_count: int
    exhausted_count: int
    issued_offer_ids: List[str] = Field(default_factory=list)
    filled_vacancy_ids: List[str] = Field(default_factory=list)
    exhausted_vacancy_ids: List[str] = Field(default_factory=list)


class AllocationValidationResponse(BaseModel):
    """Validation report certifying matching correctness and quota compliance."""
    run_id: str
    is_valid: bool
    is_quota_compliant: bool
    is_stable: bool
    has_blocking_pairs: bool
    blocking_pair_count: int
    quota_violations_count: int
    statutory_reservation_scope: str = Field(
        default=(
            "Vertical Social Category Quotas (GEN/SC/ST/OBC_NCL/EWS) only. "
            "Horizontal reservations (Women, PwD) are deferred and not yet operationalized."
        ),
        description="Explicit scope of statutory reservations enforced",
    )
    validation_details: Optional[Dict[str, Any]] = None
