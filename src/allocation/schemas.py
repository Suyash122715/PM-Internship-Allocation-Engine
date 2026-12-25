"""
PMIS Allocation Schemas and Data Transfer Objects
=================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Defines typed domain entities, configurations, and result containers.
"""

from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timezone


class EducationTier(str, Enum):
    """Standardized PMIS Education Tiers in ascending order of hierarchy."""
    TENTH_PASS = "10th_Pass"
    TWELFTH_PASS = "12th_Pass"
    ITI = "ITI"
    POLYTECHNIC_DIPLOMA = "Polytechnic_Diploma"
    GRADUATE_GENERAL = "Graduate_General"
    GRADUATE_TECHNICAL = "Graduate_Technical"

    @classmethod
    def tier_rank(cls, tier: str | EducationTier) -> int:
        hierarchy = {
            cls.TENTH_PASS.value: 1,
            cls.TWELFTH_PASS.value: 2,
            cls.ITI.value: 3,
            cls.POLYTECHNIC_DIPLOMA.value: 4,
            cls.GRADUATE_GENERAL.value: 5,
            cls.GRADUATE_TECHNICAL.value: 6,
        }
        val = tier.value if isinstance(tier, EducationTier) else str(tier)
        return hierarchy.get(val, 0)

    @classmethod
    def satisfies_floor(cls, candidate_tier: str | EducationTier, required_floor: str | EducationTier) -> bool:
        """Returns True if candidate tier meets or exceeds the required floor."""
        return cls.tier_rank(candidate_tier) >= cls.tier_rank(required_floor)


class SocialCategory(str, Enum):
    GEN = "GEN"
    OBC_NCL = "OBC_NCL"
    SC = "SC"
    ST = "ST"
    EWS = "EWS"

    @classmethod
    def normalize(cls, cat: str) -> str:
        s = str(cat).upper().strip().replace("-", "_").replace(" ", "_")
        if "OBC" in s:
            return cls.OBC_NCL.value
        if "SC" in s:
            return cls.SC.value
        if "ST" in s:
            return cls.ST.value
        if "EWS" in s:
            return cls.EWS.value
        return cls.GEN.value


class ReplacementMode(str, Enum):
    """Execution mode for Case C candidate replacement."""
    LOCAL_REFILL = "LOCAL_REFILL"  # Mode A: Refills from local waitlist, no global stability guarantee
    FULL_REMATCH = (
        "FULL_REMATCH"  # Mode B: Re-runs DA without departing candidate, guarantees stability
    )


@dataclass(frozen=True)
class CandidateProfile:
    candidate_id: str
    age: int
    annual_family_income_inr: float
    govt_job_family_member: bool
    highest_education_level: str
    institution_type: Optional[str] = "Normal"
    degree_name: Optional[str] = None
    social_category: str = "GEN"
    is_aspirational_district: bool = False
    willing_to_relocate: bool = True
    home_state: Optional[str] = None
    home_district: Optional[str] = None
    gender: Optional[str] = "Male"
    pwd_status: bool = False
    pwd_type: Optional[str] = None
    primary_skills: Tuple[str, ...] = field(default_factory=tuple)
    experience_months: int = 0
    gpa_or_percentage: Optional[float] = None
    role_family_preference: Optional[str] = None
    prior_nats_naps: Optional[bool] = None
    active_govt_skill_training: Optional[bool] = None
    rule07_declaration_source: Optional[str] = None


@dataclass(frozen=True)
class InternshipListing:
    internship_id: str
    organization_name: str
    min_education_tier: str
    total_openings: int
    work_location_district: Optional[str] = None
    work_location_state: Optional[str] = None
    is_remote: bool = False
    required_skills: Tuple[str, ...] = field(default_factory=tuple)
    social_category_quotas: Dict[str, int] = field(default_factory=dict)
    women_reservation_pct: float = 33.0
    pwd_reservation_pct: float = 4.0
    monthly_stipend_inr: float = 5000.0
    role_family: Optional[str] = None


@dataclass(frozen=True)
class CompanyVeto:
    veto_id: str
    internship_id: Optional[str]
    rule_type: str
    rule_parameters: Dict[str, Any]
    is_hard_veto: bool = True
    legal_justification: str = ""


@dataclass(frozen=True)
class AllocationScenario:
    scenario_id: str
    scenario_name: str
    enforce_social_reservations: bool = True
    enforce_gender_reservations: bool = False
    enforce_horizontal_reservations: bool = False
    enforce_district_priority: bool = True
    min_compatibility_cutoff: float = 0.0
    objective_weight_compatibility: float = 0.5
    objective_weight_diversity: float = 0.3
    objective_weight_preference: float = 0.2
    max_allocations_per_candidate: int = 1
    dereservation_mode: str = "rematch"
    enable_case_b_dereservation: bool = True


@dataclass(frozen=True)
class CandidatePreference:
    candidate_id: str
    internship_id: str
    preference_rank: int


@dataclass
class AllocationRecord:
    candidate_id: str
    internship_id: str
    preference_rank: int
    priority_score: float
    compatibility_score: float
    quota_compartment: str = "GEN"
    is_aspirational: bool = False
    allocated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class AuditLogEntry:
    step: int
    round_num: int
    event_type: str  # PROPOSAL, TENTATIVE_HOLD, REJECTION, DISPLACEMENT, DE_RESERVATION, REPLACEMENT
    candidate_id: str
    internship_id: Optional[str]
    details: str
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class MatchResult:
    allocations: Dict[str, Optional[str]]  # candidate_id -> internship_id or None
    internship_allocations: Dict[str, List[str]]  # internship_id -> list of candidate_ids
    allocation_records: List[AllocationRecord]
    unmatched_candidates: List[str]
    vacant_seats: Dict[str, int]
    audit_log: List[AuditLogEntry]
    runtime_seconds: float
    rounds_count: int
    total_proposals: int
    category_counts: Dict[str, int] = field(default_factory=dict)
    active_internships: Dict[str, InternshipListing] = field(default_factory=dict)
    horizontal_quota_audit: Dict[str, Any] = field(default_factory=dict)
