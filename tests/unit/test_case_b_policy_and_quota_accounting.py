"""
Unit & SQLite Integration Tests for Batch 12A Case B Policies & Quota Accounting
================================================================================
Verifies:
- POL-B-01: Production Case B permits 'rematch' only; rejects 'local_refill'/'full_rematch'
  and tampered snapshot overrides deterministically.
- POL-B-02: API -> Snapshot -> Deserialization -> AllocationScenario -> Worker -> AllocationService
  -> DeReservationManager propagation of `enable_case_b_dereservation` (with backward-compatible
  defaults for historical snapshots).
- POL-B-04: DeReservationManager counts actual assigned `AllocationRecord.quota_compartment` rather
  than candidate `social_category`, so merit-admitted GEN holders from reserved categories do NOT
  mask unfilled reserved compartments across GEN, OBC_NCL, SC, ST, and EWS.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from src.allocation.internship_priority import InternshipPriorityEngine, MockCompatibilityProvider
from src.allocation.quota_policy import QuotaDeferredAcceptanceEngine
from src.allocation.replacement import DeReservationManager
from src.allocation.schemas import AllocationScenario, CandidateProfile, InternshipListing, MatchResult
from src.allocation.validators import AllocationValidator
from src.api.app import create_app
from src.api.config import APIConfig
from src.database.config import Base
from src.database.models import AllocationResult, AllocationRun, AllocationSnapshot, ValidationReportRecord
from src.models.inference_service import CompatibilityScoringService
from src.workers.allocation_worker import AllocationWorker
from src.workers.exceptions import PayloadDeserializationError
from src.workers.snapshot_validator import deserialize_snapshot


def _make_cand(
    cand_id: str,
    cat: str = "GEN",
    skills: tuple[str, ...] = ("Python",),
    gpa: float = 80.0,
) -> CandidateProfile:
    return CandidateProfile(
        candidate_id=cand_id,
        age=22,
        annual_family_income_inr=200000.0,
        govt_job_family_member=False,
        highest_education_level="GRADUATE_TECHNICAL",
        social_category=cat,
        primary_skills=skills,
        experience_months=6,
        gpa_or_percentage=gpa,
    )


def _make_int(int_id: str, cap: int, quotas: dict[str, int]) -> InternshipListing:
    return InternshipListing(
        internship_id=int_id,
        organization_name=f"Org {int_id}",
        min_education_tier="GRADUATE_TECHNICAL",
        total_openings=cap,
        social_category_quotas=quotas,
        required_skills=("Python",),
        is_remote=True,
    )


@pytest.fixture
def sqlite_worker_env():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionFactory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    api_key = "test-batch12a-admin-key"
    cfg = APIConfig(
        database_url="sqlite:///:memory:",
        admin_api_key=api_key,
        jwt_secret_key="batch12a-unit-secret-key-min-32-chars!!",
        env="test",
    )
    app = create_app(api_config=cfg, session_factory=SessionFactory)
    client = TestClient(app)

    scoring_service = CompatibilityScoringService(verify_hashes=True)
    worker = AllocationWorker(
        session_factory=SessionFactory,
        worker_id="batch12a-sqlite-worker",
        scoring_service=scoring_service,
    )
    yield {"client": client, "session_factory": SessionFactory, "worker": worker, "admin_key": api_key}
    engine.dispose()


class TestQuotaCompartmentShortfallAccounting:
    """POL-B-04: Quota shortfall must count AllocationRecord.quota_compartment, never social_category."""

    @pytest.mark.parametrize("reserved_cat", ["OBC_NCL", "SC", "ST", "EWS"])
    def test_gen_merit_candidate_from_reserved_category_does_not_mask_reserved_shortfall(
        self, reserved_cat: str
    ) -> None:
        c_merit = _make_cand("C_RES_MERIT", cat=reserved_cat)
        c_gen = _make_cand("C_GEN_SECOND", cat="GEN")
        j1 = _make_int("J1", cap=2, quotas={"GEN": 1, reserved_cat: 1})

        provider = MockCompatibilityProvider(
            override_scores={("C_RES_MERIT", "J1"): 95.0, ("C_GEN_SECOND", "J1"): 82.0}
        )
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        qda = QuotaDeferredAcceptanceEngine(priority_engine=pe)
        scen = AllocationScenario("POL-B-04", "POL-B-04 Test", enforce_social_reservations=True)
        prefs = {"C_RES_MERIT": ["J1"], "C_GEN_SECOND": ["J1"]}
        candidates = {"C_RES_MERIT": c_merit, "C_GEN_SECOND": c_gen}
        internships = {"J1": j1}

        primary = qda.run_matching(prefs, candidates, internships, scen)
        recs_primary = {r.candidate_id: r.quota_compartment for r in primary.allocation_records}
        assert recs_primary == {"C_RES_MERIT": "GEN"}
        assert primary.allocations["C_GEN_SECOND"] is None
        assert primary.vacant_seats["J1"] == 1

        dm = DeReservationManager(priority_engine=pe)
        converted, events = dm.execute_dereservation(primary, prefs, candidates, internships, scen, mode="rematch")

        assert len(events) == 1
        assert events[0].original_category == reserved_cat
        assert events[0].converted_seats == 1
        assert converted.allocations["C_RES_MERIT"] == "J1"
        assert converted.allocations["C_GEN_SECOND"] == "J1"
        assert converted.vacant_seats["J1"] == 0
        assert converted.active_internships["J1"].social_category_quotas == {"GEN": 2, reserved_cat: 0}

        val = AllocationValidator(priority_engine=pe).validate_full_matching(
            converted, prefs, candidates, converted.active_internships, scen, is_quota_mode=True
        )
        assert val.is_valid is True
        assert val.is_stable is True
        assert len(val.blocking_pairs) == 0

    @pytest.mark.parametrize("reserved_cat", ["OBC_NCL", "SC", "ST", "EWS"])
    def test_no_false_dereservation_when_second_reserved_candidate_fills_reserved_seat(
        self, reserved_cat: str
    ) -> None:
        c_merit = _make_cand("C_RES_TOP", cat=reserved_cat)
        c_gen = _make_cand("C_GEN_MID", cat="GEN")
        c_res_2 = _make_cand("C_RES_LOW", cat=reserved_cat)
        j1 = _make_int("J1", cap=2, quotas={"GEN": 1, reserved_cat: 1})

        provider = MockCompatibilityProvider(
            override_scores={
                ("C_RES_TOP", "J1"): 96.0,
                ("C_GEN_MID", "J1"): 85.0,
                ("C_RES_LOW", "J1"): 70.0,
            }
        )
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        scen = AllocationScenario("RESERVE-HOLD", "Reserve Hold", enforce_social_reservations=True)
        prefs = {"C_RES_TOP": ["J1"], "C_GEN_MID": ["J1"], "C_RES_LOW": ["J1"]}
        candidates = {"C_RES_TOP": c_merit, "C_GEN_MID": c_gen, "C_RES_LOW": c_res_2}
        internships = {"J1": j1}

        primary = QuotaDeferredAcceptanceEngine(priority_engine=pe).run_matching(prefs, candidates, internships, scen)
        recs = {r.candidate_id: r.quota_compartment for r in primary.allocation_records}
        assert recs == {"C_RES_TOP": "GEN", "C_RES_LOW": reserved_cat}
        assert primary.vacant_seats["J1"] == 0

        dm = DeReservationManager(priority_engine=pe)
        after, events = dm.execute_dereservation(primary, prefs, candidates, internships, scen, mode="rematch")
        assert events == []
        assert after.allocations["C_GEN_MID"] is None

    def test_multi_compartment_shortfall_and_gen_capacity_conservation(self) -> None:
        """
        Total cap=5: GEN=1, OBC_NCL=1, SC=1, ST=1, EWS=1.
        OBC_NCL candidate wins GEN on merit; second OBC_NCL absent; EWS candidate wins EWS;
        SC and ST absent; GEN candidate waits -> 3 reserved seats (OBC_NCL, SC, ST) must convert -> GEN=4, EWS=1.
        """
        candidates = {
            "C_OBC_MERIT": _make_cand("C_OBC_MERIT", cat="OBC_NCL"),
            "C_EWS": _make_cand("C_EWS", cat="EWS"),
            "C_GEN_1": _make_cand("C_GEN_1", cat="GEN"),
            "C_GEN_2": _make_cand("C_GEN_2", cat="GEN"),
        }
        internships = {
            "J_ALL": _make_int(
                "J_ALL", cap=5, quotas={"GEN": 1, "OBC_NCL": 1, "SC": 1, "ST": 1, "EWS": 1}
            )
        }
        prefs = {cid: ["J_ALL"] for cid in candidates}
        provider = MockCompatibilityProvider(
            override_scores={
                ("C_OBC_MERIT", "J_ALL"): 95.0,
                ("C_GEN_1", "J_ALL"): 88.0,
                ("C_GEN_2", "J_ALL"): 80.0,
                ("C_EWS", "J_ALL"): 72.0,
            }
        )
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        scen = AllocationScenario("MULTI-COMP", "Multi Compartment", enforce_social_reservations=True)

        primary = QuotaDeferredAcceptanceEngine(priority_engine=pe).run_matching(
            prefs, candidates, internships, scen
        )
        assert {r.candidate_id: r.quota_compartment for r in primary.allocation_records} == {
            "C_OBC_MERIT": "GEN",
            "C_EWS": "EWS",
        }
        assert primary.vacant_seats["J_ALL"] == 3

        dm = DeReservationManager(priority_engine=pe)
        converted, events = dm.execute_dereservation(primary, prefs, candidates, internships, scen)
        assert {ev.original_category for ev in events} == {"OBC_NCL", "SC", "ST"}
        assert sum(ev.converted_seats for ev in events) == 3

        eff_quotas = converted.active_internships["J_ALL"].social_category_quotas
        assert eff_quotas == {"GEN": 4, "OBC_NCL": 0, "SC": 0, "ST": 0, "EWS": 1}
        assert sum(eff_quotas.values()) == 5
        assert converted.allocations["C_GEN_1"] == "J_ALL"
        assert converted.allocations["C_GEN_2"] == "J_ALL"
        assert converted.vacant_seats["J_ALL"] == 1

    def test_enable_case_b_false_preserves_unconverted_quotas(self) -> None:
        c_sc = _make_cand("C_SC", cat="SC")
        c_gen = _make_cand("C_GEN", cat="GEN")
        j1 = _make_int("J1", cap=2, quotas={"GEN": 1, "SC": 1})
        provider = MockCompatibilityProvider(override_scores={("C_SC", "J1"): 92.0, ("C_GEN", "J1"): 80.0})
        pe = InternshipPriorityEngine(compatibility_provider=provider)
        scen_off = AllocationScenario(
            "CASE-B-OFF",
            "Case B Disabled",
            enforce_social_reservations=True,
            enable_case_b_dereservation=False,
        )
        prefs = {"C_SC": ["J1"], "C_GEN": ["J1"]}
        candidates = {"C_SC": c_sc, "C_GEN": c_gen}
        internships = {"J1": j1}

        primary = QuotaDeferredAcceptanceEngine(priority_engine=pe).run_matching(
            prefs, candidates, internships, scen_off
        )
        res, events = DeReservationManager(priority_engine=pe).execute_dereservation(
            primary, prefs, candidates, internships, scen_off
        )
        assert events == []
        assert res.allocations == {"C_SC": "J1", "C_GEN": None}
        assert res.vacant_seats["J1"] == 1

    def test_missing_allocation_records_raises_error_instead_of_fallback(self) -> None:
        c_sc = _make_cand("C_SC", cat="SC")
        j1 = _make_int("J1", cap=2, quotas={"GEN": 1, "SC": 1})
        corrupted_result = MatchResult(
            allocations={"C_SC": "J1"},
            internship_allocations={"J1": ["C_SC"]},
            allocation_records=[],  # missing records must NOT fall back silently to social_category
            unmatched_candidates=[],
            vacant_seats={"J1": 1},
            audit_log=[],
            runtime_seconds=0.01,
            rounds_count=1,
            total_proposals=1,
        )
        scen = AllocationScenario("MISSING-REC", "Missing Records", enforce_social_reservations=True)
        with pytest.raises(ValueError, match="does not match AllocationRecord count"):
            DeReservationManager().execute_dereservation(
                corrupted_result, {"C_SC": ["J1"]}, {"C_SC": c_sc}, {"J1": j1}, scen
            )


class TestApiToWorkerCaseBPropagation:
    """POL-B-01 & POL-B-02: End-to-end propagation across API -> Snapshot -> Worker -> DeReservationManager."""

    @staticmethod
    def _market_payload() -> dict:
        return {
            "data_source": "payload",
            "candidates": [
                {
                    "candidate_id": "B12-SC-MERIT",
                    "age": 22,
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "SC",
                    "primary_skills": ["Python", "SQL", "FastAPI"],
                    "annual_family_income_inr": 200000.0,
                    "govt_job_family_member": False,
                    "experience_months": 24,
                    "gpa_or_percentage": 92.0,
                },
                {
                    "candidate_id": "B12-GEN-WAIT",
                    "age": 22,
                    "highest_education_level": "GRADUATE_TECHNICAL",
                    "social_category": "GEN",
                    "primary_skills": ["Python"],
                    "annual_family_income_inr": 220000.0,
                    "govt_job_family_member": False,
                    "experience_months": 2,
                    "gpa_or_percentage": 72.0,
                },
            ],
            "internships": [
                {
                    "internship_id": "B12-INT-1",
                    "organization_name": "Batch12 Org",
                    "min_education_tier": "GRADUATE_TECHNICAL",
                    "total_openings": 2,
                    "is_remote": True,
                    "required_skills": ["Python", "SQL"],
                    "social_category_quotas": {"GEN": 1, "SC": 1},
                }
            ],
            "preferences": [
                {"candidate_id": "B12-SC-MERIT", "internship_id": "B12-INT-1", "preference_rank": 1},
                {"candidate_id": "B12-GEN-WAIT", "internship_id": "B12-INT-1", "preference_rank": 1},
            ],
        }

    def test_pol_b01_rejects_local_refill_full_rematch_and_override(self, sqlite_worker_env) -> None:
        client: TestClient = sqlite_worker_env["client"]
        headers = {"X-API-Key": sqlite_worker_env["admin_key"]}
        base = self._market_payload()

        for bad_mode in ("local_refill", "full_rematch", "unsupported_mode"):
            res = client.post(
                "/api/v1/allocations/runs",
                headers=headers,
                json={"scenario_id": "SCEN-BAD-MODE", "dereservation_mode": bad_mode, **base},
            )
            assert res.status_code == 422
            assert res.json()["error"]["code"] == "VALIDATION_ERROR"

        override_res = client.post(
            "/api/v1/allocations/runs",
            headers=headers,
            json={
                "scenario_id": "SCEN-BAD-OVR",
                "dereservation_mode": "rematch",
                "scenario_overrides": {"dereservation_mode": "local_refill"},
                **base,
            },
        )
        assert override_res.status_code == 422
        assert override_res.json()["error"]["code"] == "VALIDATION_ERROR"

    def test_backward_compatible_deserialization_and_tampered_mode_rejection(self) -> None:
        legacy_snap = AllocationSnapshot(
            snapshot_id="snap-legacy",
            run_id="run-legacy",
            input_sha256="0" * 64,
            candidate_count=1,
            internship_count=1,
            snapshot_payload={
                "candidates": [{"candidate_id": "C1", "highest_education_level": "GRADUATE_TECHNICAL"}],
                "internships": [
                    {
                        "internship_id": "I1",
                        "min_education_tier": "GRADUATE_TECHNICAL",
                        "total_openings": 1,
                        "social_category_quotas": {"GEN": 1},
                    }
                ],
                "preferences": [{"candidate_id": "C1", "internship_id": "I1", "preference_rank": 1}],
                "scenario": {"scenario_id": "LEGACY-SCEN"},
            },
        )
        _, _, _, scen = deserialize_snapshot(legacy_snap)
        assert scen.dereservation_mode == "rematch"
        assert scen.enable_case_b_dereservation is True

        bad_snap = AllocationSnapshot(
            snapshot_id="snap-bad",
            run_id="run-bad",
            input_sha256="0" * 64,
            candidate_count=0,
            internship_count=0,
            snapshot_payload={
                "candidates": [],
                "internships": [],
                "preferences": [],
                "scenario": {"dereservation_mode": "local_refill"},
            },
        )
        with pytest.raises(PayloadDeserializationError, match="Unsupported Case B dereservation_mode"):
            deserialize_snapshot(bad_snap)

    def test_api_to_worker_propagation_of_enable_case_b_flag_and_pol_b04(self, sqlite_worker_env) -> None:
        client: TestClient = sqlite_worker_env["client"]
        Session = sqlite_worker_env["session_factory"]
        worker: AllocationWorker = sqlite_worker_env["worker"]
        headers = {"X-API-Key": sqlite_worker_env["admin_key"]}

        # Run 1: enable_case_b_dereservation=False -> SC merit candidate takes GEN, SC stays vacant, GEN_WAIT unmatched
        sub_off = client.post(
            "/api/v1/allocations/runs",
            headers=headers,
            json={
                "scenario_id": "SCEN-CASE-B-OFF",
                "dereservation_mode": "rematch",
                "enable_case_b_dereservation": False,
                **self._market_payload(),
            },
        )
        assert sub_off.status_code == 202
        assert sub_off.json()["dereservation_mode"] == "rematch"
        assert sub_off.json()["enable_case_b_dereservation"] is False
        run_off_id = sub_off.json()["run_id"]

        status_off = client.get(f"/api/v1/allocations/runs/{run_off_id}", headers=headers)
        assert status_off.status_code == 200
        assert status_off.json()["dereservation_mode"] == "rematch"
        assert status_off.json()["enable_case_b_dereservation"] is False

        claimed_off = worker.claim_next_run(lease_seconds=30)
        assert claimed_off is not None and claimed_off[0] == run_off_id
        worker.execute_run(run_id=claimed_off[0], fencing_token=claimed_off[1], enable_watchdog=False)

        with Session() as db:
            snap_off = db.execute(
                select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_off_id)
            ).scalar_one()
            assert snap_off.snapshot_payload["scenario"]["dereservation_mode"] == "rematch"
            assert snap_off.snapshot_payload["scenario"]["enable_case_b_dereservation"] is False

            run_off = db.get(AllocationRun, run_off_id)
            assert run_off is not None and run_off.status == "COMPLETED"
            assert run_off.summary_statistics["effective_quotas"]["B12-INT-1"] == {"GEN": 1, "SC": 1}
            assert run_off.summary_statistics["vacant_seats"] == 1
            results_off = db.execute(
                select(AllocationResult).where(AllocationResult.run_id == run_off_id)
            ).scalars().all()
            assert [(r.candidate_id, r.allocated_category) for r in results_off] == [("B12-SC-MERIT", "GEN")]
            val_off = db.execute(
                select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_off_id)
            ).scalar_one()
            assert val_off.is_valid is True and val_off.is_stable is True

        # Run 2: enable_case_b_dereservation=True (default) -> POL-B-04 detects unfilled SC seat -> converts SC -> GEN
        sub_on = client.post(
            "/api/v1/allocations/runs",
            headers=headers,
            json={
                "scenario_id": "SCEN-CASE-B-ON",
                "dereservation_mode": "rematch",
                "enable_case_b_dereservation": True,
                **self._market_payload(),
            },
        )
        assert sub_on.status_code == 202
        assert sub_on.json()["dereservation_mode"] == "rematch"
        assert sub_on.json()["enable_case_b_dereservation"] is True
        run_on_id = sub_on.json()["run_id"]

        status_on = client.get(f"/api/v1/allocations/runs/{run_on_id}", headers=headers)
        assert status_on.status_code == 200
        assert status_on.json()["dereservation_mode"] == "rematch"
        assert status_on.json()["enable_case_b_dereservation"] is True

        claimed_on = worker.claim_next_run(lease_seconds=30)
        assert claimed_on is not None and claimed_on[0] == run_on_id
        worker.execute_run(run_id=claimed_on[0], fencing_token=claimed_on[1], enable_watchdog=False)

        with Session() as db:
            snap_on = db.execute(
                select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_on_id)
            ).scalar_one()
            assert snap_on.snapshot_payload["scenario"]["enable_case_b_dereservation"] is True

            run_on = db.get(AllocationRun, run_on_id)
            assert run_on is not None and run_on.status == "COMPLETED"
            assert run_on.summary_statistics["effective_quotas"]["B12-INT-1"] == {"GEN": 2}
            assert run_on.summary_statistics["vacant_seats"] == 0
            results_on = {
                r.candidate_id: r.allocated_category
                for r in db.execute(
                    select(AllocationResult).where(AllocationResult.run_id == run_on_id)
                ).scalars().all()
            }
            assert results_on == {"B12-SC-MERIT": "GEN", "B12-GEN-WAIT": "GEN"}
            val_on = db.execute(
                select(ValidationReportRecord).where(ValidationReportRecord.run_id == run_on_id)
            ).scalar_one()
            assert val_on.is_valid is True and val_on.is_stable is True
