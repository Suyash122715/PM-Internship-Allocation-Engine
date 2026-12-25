"""
PMIS M6 Snapshot Integrity & Immutability Validator
===================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Enforces cryptographic integrity checks, immutable snapshot guarantees,
and deterministic schema deserialization for allocation worker runs.
"""

from __future__ import annotations
import hashlib
import json
import math
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import event, Engine
from sqlalchemy.sql import Update

from src.database.models import AllocationSnapshot
from src.allocation.schemas import (
    CandidateProfile,
    InternshipListing,
    CandidatePreference,
    AllocationScenario,
)
from src.workers.exceptions import (
    SnapshotIntegrityError,
    SnapshotImmutabilityError,
    PayloadDeserializationError,
)


def compute_payload_sha256(payload: Dict[str, Any]) -> str:
    """Computes deterministic canonical SHA-256 digest of a JSON dictionary."""
    canonical_json = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def verify_snapshot_integrity(snapshot: AllocationSnapshot) -> str:
    """
    Recomputes the cryptographic SHA-256 digest of the snapshot payload and
    verifies it against the stored input_sha256 digest.
    Raises SnapshotIntegrityError if any discrepancy is detected.
    """
    if not snapshot or not snapshot.snapshot_payload:
        raise SnapshotIntegrityError("Cannot verify integrity: snapshot payload is empty or missing.")

    actual_hash = compute_payload_sha256(snapshot.snapshot_payload)
    if actual_hash != snapshot.input_sha256:
        raise SnapshotIntegrityError(
            f"Snapshot integrity violation for snapshot '{snapshot.snapshot_id}'! "
            f"Expected SHA-256: {snapshot.input_sha256}, actual payload digest: {actual_hash}. "
            f"Input data has been corrupted or tampered with."
        )
    return actual_hash


def _block_orm_snapshot_update(mapper, connection, target):
    """ORM-level listener blocking any modification to an AllocationSnapshot instance."""
    raise SnapshotImmutabilityError(
        f"AllocationSnapshot records are immutable. Modification attempt on snapshot "
        f"'{getattr(target, 'snapshot_id', 'unknown')}' was blocked."
    )


def _block_sql_snapshot_update(conn, clauseelement, multiparams, params, execution_options):
    """SQL-level listener intercepting programmatic and text UPDATE statements."""
    if isinstance(clauseelement, Update):
        table = getattr(clauseelement, "table", None)
        if table is not None and getattr(table, "name", None) == "allocation_snapshots":
            raise SnapshotImmutabilityError(
                "Direct SQL UPDATE statement on 'allocation_snapshots' table is prohibited."
            )
    elif hasattr(clauseelement, "text"):
        sql_text = clauseelement.text.lower()
        if "update" in sql_text and "allocation_snapshots" in sql_text:
            raise SnapshotImmutabilityError(
                "Raw SQL text UPDATE statement on 'allocation_snapshots' is prohibited."
            )
    elif isinstance(clauseelement, str):
        sql_str = clauseelement.lower()
        if "update" in sql_str and "allocation_snapshots" in sql_str:
            raise SnapshotImmutabilityError(
                "Raw string UPDATE statement on 'allocation_snapshots' is prohibited."
            )


def attach_snapshot_immutability_guard(engine: Engine) -> None:
    """
    Attaches application-level event listeners to guarantee that AllocationSnapshot
    records cannot be modified after initial insert.
    Idempotent: guarantees listeners are attached exactly once per engine and class.
    """
    # 1. Class-level ORM guard (registered once globally)
    if not event.contains(AllocationSnapshot, "before_update", _block_orm_snapshot_update):
        event.listen(AllocationSnapshot, "before_update", _block_orm_snapshot_update)

    # 2. Engine-level statement guard (registered once per engine instance)
    if not getattr(engine, "_snapshot_guard_attached", False):
        event.listen(engine, "before_execute", _block_sql_snapshot_update)
        setattr(engine, "_snapshot_guard_attached", True)


def deserialize_snapshot(
    snapshot: AllocationSnapshot,
) -> Tuple[Dict[str, CandidateProfile], Dict[str, InternshipListing], List[CandidatePreference], AllocationScenario]:
    """
    Converts raw snapshot JSON dictionaries into strongly-typed domain entity dataclasses
    ready for execution by AllocationService.
    """
    payload = snapshot.snapshot_payload
    try:
        # 1. Deserialise Candidates
        candidates_raw = payload.get("candidates", [])
        candidates: Dict[str, CandidateProfile] = {}
        for c in candidates_raw:
            edu_tier = c.get("highest_education_level") or c.get("education_tier", "GRADUATE_TECHNICAL")
            if hasattr(edu_tier, "value"):
                edu_tier = edu_tier.value

            soc_cat = c.get("social_category", "GEN")
            if hasattr(soc_cat, "value"):
                soc_cat = soc_cat.value

            skills = c.get("primary_skills", [])
            if isinstance(skills, list):
                skills = tuple(skills)

            raw_gpa = c.get("gpa_or_percentage")
            if raw_gpa is None and "gpa" in c:
                raw_gpa = c.get("gpa")
            if raw_gpa is None:
                gpa_val: Optional[float] = None
            else:
                parsed_gpa = float(raw_gpa)
                gpa_val = None if math.isnan(parsed_gpa) else parsed_gpa

            raw_rf_pref = c.get("role_family_preference")
            if raw_rf_pref is None:
                raw_rf_pref = c.get("profile_role_family")
            if raw_rf_pref is None or (isinstance(raw_rf_pref, float) and math.isnan(raw_rf_pref)):
                rf_pref: Optional[str] = None
            else:
                rf_pref = str(raw_rf_pref).strip().lower() or None

            profile = CandidateProfile(
                candidate_id=c["candidate_id"],
                age=int(c.get("age", 22)),
                annual_family_income_inr=float(c.get("annual_family_income_inr", 250000.0)),
                govt_job_family_member=bool(c.get("govt_job_family_member", False)),
                highest_education_level=str(edu_tier),
                institution_type=str(c.get("institution_type", "Normal")),
                degree_name=c.get("degree_name"),
                social_category=str(soc_cat),
                is_aspirational_district=bool(c.get("is_aspirational_district", False)),
                willing_to_relocate=bool(c.get("willing_to_relocate", True)),
                home_state=c.get("home_state"),
                home_district=c.get("home_district"),
                gender=c.get("gender"),
                pwd_status=bool(c.get("pwd_status", False)),
                pwd_type=c.get("pwd_type"),
                primary_skills=skills,
                experience_months=int(c.get("experience_months", 0)),
                gpa_or_percentage=gpa_val,
                role_family_preference=rf_pref,
                prior_nats_naps=c.get("prior_nats_naps"),
                active_govt_skill_training=c.get("active_govt_skill_training"),
                rule07_declaration_source=c.get("rule07_declaration_source"),
            )
            candidates[profile.candidate_id] = profile

        # 2. Deserialise Internships
        internships_raw = payload.get("internships", [])
        internships: Dict[str, InternshipListing] = {}
        for i in internships_raw:
            min_edu = i.get("min_education_tier", "GRADUATE_TECHNICAL")
            if hasattr(min_edu, "value"):
                min_edu = min_edu.value

            req_skills = i.get("required_skills", [])
            if isinstance(req_skills, list):
                req_skills = tuple(req_skills)

            raw_rf = i.get("role_family")
            if raw_rf is None:
                raw_rf = i.get("job_role_family")
            if raw_rf is None or (isinstance(raw_rf, float) and math.isnan(raw_rf)):
                int_rf: Optional[str] = None
            else:
                int_rf = str(raw_rf).strip().lower() or None

            listing = InternshipListing(
                internship_id=i["internship_id"],
                organization_name=str(i.get("organization_name") or i.get("organization_id", "ORG-001")),
                min_education_tier=str(min_edu),
                total_openings=int(i.get("total_openings") or i.get("capacity", 1)),
                work_location_district=i.get("work_location_district") or i.get("district"),
                work_location_state=i.get("work_location_state") or i.get("state"),
                is_remote=bool(i.get("is_remote", False)),
                required_skills=req_skills,
                social_category_quotas=dict(i.get("social_category_quotas") or i.get("category_quotas", {})),
                women_reservation_pct=float(
                    33.0 if i.get("women_reservation_pct") is None else i["women_reservation_pct"]
                ),
                pwd_reservation_pct=float(
                    4.0 if i.get("pwd_reservation_pct") is None else i["pwd_reservation_pct"]
                ),
                monthly_stipend_inr=float(i.get("monthly_stipend_inr", 5000.0)),
                role_family=int_rf,
            )
            internships[listing.internship_id] = listing

        # 3. Deserialise Preferences
        prefs_raw = payload.get("preferences", [])
        preferences: List[CandidatePreference] = []
        for p in prefs_raw:
            pref = CandidatePreference(
                candidate_id=p["candidate_id"],
                internship_id=p["internship_id"],
                preference_rank=int(p["preference_rank"]),
            )
            preferences.append(pref)

        # 4. Deserialise Scenario
        scen_raw = payload.get("scenario", {})
        raw_deres_mode = scen_raw.get("dereservation_mode")
        deres_mode = str(raw_deres_mode if raw_deres_mode is not None else "rematch").lower().strip()
        if deres_mode != "rematch":
            raise PayloadDeserializationError(
                f"Unsupported Case B dereservation_mode '{deres_mode}' in snapshot. "
                "Only 'rematch' is permitted (POL-B-01)."
            )
        raw_enable_case_b = scen_raw.get("enable_case_b_dereservation")
        enable_case_b = True if raw_enable_case_b is None else bool(raw_enable_case_b)
        raw_enforce_horiz = scen_raw.get("enforce_horizontal_reservations")
        enforce_horiz = False if raw_enforce_horiz is None else bool(raw_enforce_horiz)
        scenario = AllocationScenario(
            scenario_id=str(scen_raw.get("scenario_id", "DEFAULT_SCENARIO")),
            scenario_name=str(scen_raw.get("scenario_name", "Default Scenario")),
            enforce_social_reservations=bool(scen_raw.get("enforce_social_reservations", True)),
            enforce_horizontal_reservations=enforce_horiz,
            min_compatibility_cutoff=float(scen_raw.get("min_compatibility_cutoff", 0.0)),
            max_allocations_per_candidate=int(scen_raw.get("max_allocations_per_candidate", 1)),
            dereservation_mode=deres_mode,
            enable_case_b_dereservation=enable_case_b,
        )

        return candidates, internships, preferences, scenario

    except Exception as e:
        raise PayloadDeserializationError(f"Failed to deserialize snapshot payload into domain schemas: {e}") from e
