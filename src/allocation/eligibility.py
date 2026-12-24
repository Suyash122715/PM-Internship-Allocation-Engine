"""
PMIS Statutory Eligibility and Veto Validation Engine
=====================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Implements Rule-by-Rule statutory qualification and hard veto verification.
"""

from __future__ import annotations
import re
from typing import List, Tuple, Optional, Dict, Any, Sequence
from dataclasses import dataclass, field

from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    CompanyVeto,
    EducationTier,
)

PREMIER_INSTITUTIONS = {
    "IIT", "IIM", "IISER", "NIT", "IIIT", "NLU", "NID",
    "INDIAN INSTITUTE OF TECHNOLOGY", "INDIAN INSTITUTE OF MANAGEMENT",
    "NATIONAL INSTITUTE OF TECHNOLOGY"
}

EXCLUDED_DEGREE_KEYWORDS = [
    r"\bCA\b", r"\bCMA\b", r"\bCS\b", r"\bMBBS\b", r"\bBDS\b",
    r"\bMBA\b", r"\bMCA\b", r"\bM\.?TECH\b", r"\bM\.?E\b",
    r"\bM\.?SC\b", r"\bM\.?COM\b", r"\bM\.?A\b", r"\bPH\.?D\b",
    r"\bMASTER\b", r"\bPOST\s*GRADUAT\w*"
]


@dataclass(frozen=True)
class EligibilityResult:
    is_eligible: bool
    failure_reasons: Tuple[str, ...] = field(default_factory=tuple)

    def __bool__(self) -> bool:
        return self.is_eligible


class EligibilityEngine:
    """Evaluates statutory compliance and company vetoes for candidate-internship pairs."""

    def __init__(self, vetoes: Optional[Sequence[CompanyVeto]] = None):
        self.vetoes: List[CompanyVeto] = list(vetoes) if vetoes is not None else []

    def check_candidate_statutory_eligibility(
        self,
        candidate: CandidateProfile,
        *,
        require_rule07_declaration: bool = False,
    ) -> EligibilityResult:
        """Evaluates scheme-level statutory eligibility (Rules 1, 3, 4, 5, 6, 7)."""
        reasons: List[str] = []

        # RULE-01: Age 21 to 24 years
        if not (21 <= candidate.age <= 24):
            reasons.append(f"Age {candidate.age} outside statutory range [21, 24] (RULE-01)")

        # RULE-06: Annual family income <= 8,00,000 INR
        if candidate.annual_family_income_inr > 800000.0:
            reasons.append(
                f"Annual family income ₹{candidate.annual_family_income_inr:,.0f} exceeds ₹8,00,000 ceiling (RULE-06)"
            )

        # RULE-05: No permanent government employee in family
        if candidate.govt_job_family_member:
            reasons.append("Family member in permanent government employment (RULE-05)")

        # RULE-03: Premier institution graduation bar
        if candidate.institution_type:
            inst = candidate.institution_type.upper().strip()
            if any(p in inst for p in PREMIER_INSTITUTIONS):
                reasons.append(f"Graduated from excluded premier institution type '{candidate.institution_type}' (RULE-03)")

        # RULE-04: Excluded postgraduate or professional degrees
        if candidate.degree_name:
            deg = candidate.degree_name.upper().strip()
            for pattern in EXCLUDED_DEGREE_KEYWORDS:
                if re.search(pattern, deg, re.IGNORECASE):
                    reasons.append(f"Possesses excluded higher/professional degree '{candidate.degree_name}' (RULE-04)")
                    break

        # RULE-07: Prior NATS/NAPS apprenticeship and active government skill training
        if candidate.prior_nats_naps is True:
            reasons.append("Completed prior NATS/NAPS apprenticeship or training (RULE-07)")
        elif require_rule07_declaration and candidate.prior_nats_naps is None:
            reasons.append(
                "RULE-07 declaration required: prior NATS/NAPS apprenticeship status is unknown"
            )

        if candidate.active_govt_skill_training is True:
            reasons.append("Currently enrolled in government skill training scheme (RULE-07)")
        elif require_rule07_declaration and candidate.active_govt_skill_training is None:
            reasons.append(
                "RULE-07 declaration required: active government skill training status is unknown"
            )

        return EligibilityResult(is_eligible=len(reasons) == 0, failure_reasons=tuple(reasons))

    def check_pair_eligibility(
        self,
        candidate: CandidateProfile,
        internship: InternshipListing,
        *,
        require_rule07_declaration: bool = False,
    ) -> EligibilityResult:
        """Evaluates pair-specific eligibility including education tier floor and company vetoes."""
        reasons: List[str] = []

        # 1. Scheme-level statutory checks first
        cand_statutory = self.check_candidate_statutory_eligibility(
            candidate,
            require_rule07_declaration=require_rule07_declaration,
        )
        if not cand_statutory.is_eligible:
            reasons.extend(cand_statutory.failure_reasons)

        # 2. RULE-02: Education tier floor (Candidate Tier >= Internship Required Tier)
        if not EducationTier.satisfies_floor(candidate.highest_education_level, internship.min_education_tier):
            reasons.append(
                f"Candidate education tier '{candidate.highest_education_level}' does not satisfy "
                f"required minimum tier floor '{internship.min_education_tier}' (RULE-02)"
            )

        # 3. Company Exclusions & Vetoes
        for veto in self.vetoes:
            if not veto.is_hard_veto:
                continue
            # Check if veto applies globally (internship_id is None) or specifically to this internship
            if veto.internship_id is not None and veto.internship_id != internship.internship_id:
                continue

            if veto.rule_type == "education_tier_hard_floor":
                if not EducationTier.satisfies_floor(candidate.highest_education_level, internship.min_education_tier):
                    reasons.append(f"Company veto: {veto.legal_justification}")
            elif veto.rule_type == "premier_institute_statutory_exclusion":
                if candidate.institution_type and any(p in candidate.institution_type.upper() for p in PREMIER_INSTITUTIONS):
                    reasons.append(f"Company veto: {veto.legal_justification}")
            elif veto.rule_type == "govt_employee_family_exclusion":
                if candidate.govt_job_family_member:
                    reasons.append(f"Company veto: {veto.legal_justification}")
            elif veto.rule_type == "annual_income_ceiling":
                if candidate.annual_family_income_inr > 800000.0:
                    reasons.append(f"Company veto: {veto.legal_justification}")

        return EligibilityResult(is_eligible=len(reasons) == 0, failure_reasons=tuple(reasons))
