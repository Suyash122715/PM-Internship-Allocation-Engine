"""
PMIS Allocation Offer Repository & Concurrency-Safe State Transitions
=====================================================================
Provides transactional row-locked (`FOR UPDATE` on PostgreSQL) offer lookup,
acceptance with capacity invariants, decline, expiry sweeps, and append-only audit trails.
"""

from __future__ import annotations
from datetime import datetime, timezone
from http import HTTPStatus
from typing import Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database.errors import APIError
from src.database.models import (
    AllocationOffer,
    AllocationRun,
    AllocationSnapshot,
    InternshipListingRecord,
    OfferAuditEvent,
    OfferVacancy,
    OutboxEvent,
    generate_uuid,
    utc_now,
)


def _ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _snapshot_internship_capacity(session: Session, run_id: str, internship_id: str) -> Optional[int]:
    snap = session.execute(
        select(AllocationSnapshot).where(AllocationSnapshot.run_id == run_id)
    ).scalar_one_or_none()
    if snap and isinstance(snap.snapshot_payload, dict):
        for item in snap.snapshot_payload.get("internships") or []:
            if isinstance(item, dict) and item.get("internship_id") == internship_id:
                raw_cap = item.get("total_openings")
                if raw_cap is None:
                    raw_cap = item.get("capacity")
                if raw_cap is not None:
                    return int(raw_cap)

    listing = session.execute(
        select(InternshipListingRecord).where(InternshipListingRecord.internship_id == internship_id)
    ).scalar_one_or_none()
    if listing is not None:
        return int(listing.total_openings)
    return None


class OfferRepository:
    """Encapsulates atomic, auditable AllocationOffer state transitions."""

    def __init__(self, session: Session):
        self.session = session

    def _is_postgresql(self) -> bool:
        bind = self.session.get_bind()
        return bind is not None and getattr(getattr(bind, "dialect", None), "name", None) == "postgresql"

    def get_offer(
        self,
        run_id: str,
        candidate_id: str,
        *,
        for_update: bool = False,
    ) -> Optional[AllocationOffer]:
        stmt = select(AllocationOffer).where(
            AllocationOffer.run_id == run_id,
            AllocationOffer.candidate_id == candidate_id,
        )
        if for_update and self._is_postgresql():
            stmt = stmt.with_for_update()
        return self.session.execute(stmt).scalar_one_or_none()

    def get_offers_for_run(self, run_id: str) -> List[AllocationOffer]:
        stmt = select(AllocationOffer).where(AllocationOffer.run_id == run_id).order_by(AllocationOffer.offer_id.asc())
        return list(self.session.execute(stmt).scalars().all())

    def get_audit_trail(self, run_id: str, candidate_id: str) -> List[OfferAuditEvent]:
        stmt = (
            select(OfferAuditEvent)
            .where(
                OfferAuditEvent.run_id == run_id,
                OfferAuditEvent.candidate_id == candidate_id,
            )
            .order_by(OfferAuditEvent.audit_id.asc())
        )
        return list(self.session.execute(stmt).scalars().all())

    def _record_transition_events(
        self,
        *,
        offer: AllocationOffer,
        event_type: str,
        previous_status: Optional[str],
        new_status: str,
        actor_role: str,
        actor_user_id: str,
        reason: Optional[str],
        now: datetime,
    ) -> None:
        self.session.add(
            OfferAuditEvent(
                offer_id=offer.offer_id,
                run_id=offer.run_id,
                candidate_id=offer.candidate_id,
                internship_id=offer.internship_id,
                event_type=event_type,
                previous_status=previous_status,
                new_status=new_status,
                actor_role=actor_role,
                actor_user_id=actor_user_id,
                reason=reason,
                metadata_json={
                    "allocated_category": offer.allocated_category,
                    "version": offer.version,
                    "wave_number": getattr(offer, "wave_number", 1),
                    "replaced_from_offer_id": getattr(offer, "replaced_from_offer_id", None),
                    "superseded_by_offer_id": offer.superseded_by_offer_id,
                },
                created_at=now,
            )
        )
        self.session.add(
            OutboxEvent(
                event_id=generate_uuid(),
                run_id=offer.run_id,
                event_type=event_type,
                payload={
                    "offer_id": offer.offer_id,
                    "run_id": offer.run_id,
                    "candidate_id": offer.candidate_id,
                    "internship_id": offer.internship_id,
                    "previous_status": previous_status,
                    "new_status": new_status,
                    "actor_role": actor_role,
                    "actor_user_id": actor_user_id,
                    "reason": reason,
                    "occurred_at": now.isoformat(),
                },
                status="PENDING",
                created_at=now,
            )
        )

    def _emit_vacancy_if_case_c(
        self,
        offer: AllocationOffer,
        *,
        trigger_event: str,
        now: datetime,
    ) -> Optional[OfferVacancy]:
        """
        Records an idempotent OfferVacancy inside Transaction T1 when the owning
        AllocationRun enables Case C (`CONSTRAINED_QUOTA_REFILL`).
        Reads AllocationRun without locking it to preserve strict T1/T2 lock DAG order.
        """
        run_meta = self.session.execute(
            select(
                AllocationRun.replacement_mode,
                AllocationRun.max_replacement_waves,
                AllocationRun.replacement_cutoff_at,
            ).where(AllocationRun.run_id == offer.run_id)
        ).first()
        if run_meta is None:
            return None

        rep_mode, max_waves, cutoff_raw = run_meta
        if str(rep_mode or "DISABLED").upper() != "CONSTRAINED_QUOTA_REFILL":
            return None

        existing = self.session.execute(
            select(OfferVacancy).where(OfferVacancy.source_offer_id == offer.offer_id)
        ).scalar_one_or_none()
        if existing is not None:
            return existing

        next_wave = int(getattr(offer, "wave_number", 1) or 1) + 1
        cutoff = _ensure_utc(cutoff_raw)
        max_allowed_waves = int(max_waves if max_waves is not None else 2)

        vacancy_status = "PENDING"
        exhaustion_reason: Optional[str] = None
        resolved_at: Optional[datetime] = None

        if cutoff is None:
            vacancy_status = "EXHAUSTED"
            exhaustion_reason = "MISSING_CUTOFF"
            resolved_at = now
        elif now >= cutoff:
            vacancy_status = "EXHAUSTED"
            exhaustion_reason = "CUTOFF_ELAPSED"
            resolved_at = now
        elif next_wave > max_allowed_waves:
            vacancy_status = "EXHAUSTED"
            exhaustion_reason = "MAX_WAVES_REACHED"
            resolved_at = now

        vacancy = OfferVacancy(
            vacancy_id=generate_uuid(),
            run_id=offer.run_id,
            source_offer_id=offer.offer_id,
            internship_id=offer.internship_id,
            allocated_category=offer.allocated_category,
            trigger_event=trigger_event,
            wave_number=next_wave,
            status=vacancy_status,
            exhaustion_reason=exhaustion_reason,
            opened_at=now,
            resolved_at=resolved_at,
        )
        self.session.add(vacancy)

        if vacancy_status == "PENDING":
            self.session.add(
                OutboxEvent(
                    event_id=generate_uuid(),
                    run_id=offer.run_id,
                    event_type="CASE_C_VACANCY_OPENED",
                    payload={
                        "vacancy_id": vacancy.vacancy_id,
                        "run_id": offer.run_id,
                        "source_offer_id": offer.offer_id,
                        "internship_id": offer.internship_id,
                        "allocated_category": offer.allocated_category,
                        "trigger_event": trigger_event,
                        "wave_number": next_wave,
                        "opened_at": now.isoformat(),
                    },
                    status="PENDING",
                    created_at=now,
                )
            )
        else:
            self.session.add(
                OutboxEvent(
                    event_id=generate_uuid(),
                    run_id=offer.run_id,
                    event_type="REPLACEMENT_EXHAUSTED",
                    payload={
                        "vacancy_id": vacancy.vacancy_id,
                        "run_id": offer.run_id,
                        "source_offer_id": offer.offer_id,
                        "internship_id": offer.internship_id,
                        "allocated_category": offer.allocated_category,
                        "reason": exhaustion_reason,
                        "wave_number": next_wave,
                    },
                    status="PENDING",
                    created_at=now,
                )
            )
        return vacancy

    def sync_expiry_if_overdue(
        self,
        offer: AllocationOffer,
        *,
        actor_role: str = "SYSTEM_EXPIRY",
        actor_user_id: str = "offer-expiry-check",
        now: Optional[datetime] = None,
    ) -> bool:
        """
        Transitions an actionable OFFERED offer to EXPIRED if expires_at <= now.
        Returns True if expiration transition was committed.
        """
        current_time = _ensure_utc(now) or utc_now()
        exp = _ensure_utc(offer.expires_at)
        if offer.status != "OFFERED" or exp is None or current_time < exp:
            return False

        if self._is_postgresql():
            locked = self.session.execute(
                select(AllocationOffer)
                .where(AllocationOffer.offer_id == offer.offer_id)
                .with_for_update()
            ).scalar_one_or_none()
            if locked is None:
                return False
            offer = locked
            exp = _ensure_utc(offer.expires_at)
            if offer.status != "OFFERED" or exp is None or current_time < exp:
                return False

        prev = offer.status
        offer.status = "EXPIRED"
        offer.decision_reason = offer.decision_reason or "Offer acceptance deadline elapsed."
        offer.updated_at = current_time
        offer.version += 1
        self._record_transition_events(
            offer=offer,
            event_type="OFFER_EXPIRED",
            previous_status=prev,
            new_status="EXPIRED",
            actor_role=actor_role,
            actor_user_id=actor_user_id,
            reason=offer.decision_reason,
            now=current_time,
        )
        self._emit_vacancy_if_case_c(offer, trigger_event="OFFER_EXPIRED", now=current_time)
        self.session.commit()
        self.session.refresh(offer)
        return True

    def expire_overdue_offers(
        self,
        run_id: str,
        *,
        actor_role: str = "SCHEME_ADMIN",
        actor_user_id: str = "admin",
        now: Optional[datetime] = None,
    ) -> List[AllocationOffer]:
        current_time = _ensure_utc(now) or utc_now()
        stmt = (
            select(AllocationOffer)
            .where(
                AllocationOffer.run_id == run_id,
                AllocationOffer.status == "OFFERED",
                AllocationOffer.expires_at.is_not(None),
                AllocationOffer.expires_at <= current_time,
            )
            .order_by(AllocationOffer.offer_id.asc())
        )
        if self._is_postgresql():
            stmt = stmt.with_for_update()

        overdue = list(self.session.execute(stmt).scalars().all())
        for offer in overdue:
            prev = offer.status
            offer.status = "EXPIRED"
            offer.decision_reason = offer.decision_reason or "Offer acceptance deadline elapsed."
            offer.updated_at = current_time
            offer.version += 1
            self._record_transition_events(
                offer=offer,
                event_type="OFFER_EXPIRED",
                previous_status=prev,
                new_status="EXPIRED",
                actor_role=actor_role,
                actor_user_id=actor_user_id,
                reason=offer.decision_reason,
                now=current_time,
            )
            self._emit_vacancy_if_case_c(offer, trigger_event="OFFER_EXPIRED", now=current_time)

        if overdue:
            self.session.commit()
        return overdue

    def _lock_internship_offers_for_candidate(
        self,
        run_id: str,
        candidate_id: str,
    ) -> Tuple[AllocationOffer, List[AllocationOffer]]:
        """
        Loads all AllocationOffer rows for the candidate's (run_id, internship_id) in
        deterministic offer_id order with FOR UPDATE on PostgreSQL, preventing lock-order
        deadlocks when multiple concurrent candidates act on the same internship.
        """
        internship_id = self.session.execute(
            select(AllocationOffer.internship_id).where(
                AllocationOffer.run_id == run_id,
                AllocationOffer.candidate_id == candidate_id,
            )
        ).scalar_one_or_none()
        if internship_id is None:
            raise APIError(
                message=f"No offer found for candidate '{candidate_id}' in run '{run_id}'.",
                status_code=int(HTTPStatus.NOT_FOUND),
                code="OFFER_NOT_FOUND",
            )

        int_stmt = (
            select(AllocationOffer)
            .where(
                AllocationOffer.run_id == run_id,
                AllocationOffer.internship_id == internship_id,
            )
            .order_by(AllocationOffer.offer_id.asc())
        )
        if self._is_postgresql():
            int_stmt = int_stmt.with_for_update()

        internship_offers = list(self.session.execute(int_stmt).scalars().all())
        offer = next((o for o in internship_offers if o.candidate_id == candidate_id), None)
        if offer is None:
            raise APIError(
                message=f"No offer found for candidate '{candidate_id}' in run '{run_id}'.",
                status_code=int(HTTPStatus.NOT_FOUND),
                code="OFFER_NOT_FOUND",
            )
        return offer, internship_offers

    def accept_offer(
        self,
        run_id: str,
        candidate_id: str,
        *,
        actor_role: str,
        actor_user_id: str,
        now: Optional[datetime] = None,
    ) -> Tuple[AllocationOffer, bool]:
        """
        Atomically accepts an actionable OFFERED offer for `(run_id, candidate_id)`.
        Returns `(offer, idempotent)` where `idempotent=True` if already ACCEPTED.
        Enforces expiry, state-transition rules, and internship seat capacity under PG row locks.
        """
        current_time = _ensure_utc(now) or utc_now()
        offer, internship_offers = self._lock_internship_offers_for_candidate(run_id, candidate_id)

        if self.sync_expiry_if_overdue(offer, now=current_time):
            exp_txt = offer.expires_at.isoformat() if offer.expires_at else "deadline"
            raise APIError(
                message=f"Offer '{offer.offer_id}' expired at {exp_txt}.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_EXPIRED",
            )

        if offer.status == "ACCEPTED":
            return offer, True
        if offer.status == "DECLINED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' was already declined and cannot be accepted.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_ALREADY_DECLINED",
            )
        if offer.status == "EXPIRED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' has expired and cannot be accepted.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_EXPIRED",
            )
        if offer.status == "REPLACED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' has been superseded/replaced and cannot be accepted.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_SUPERSEDED",
            )
        if offer.status != "OFFERED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' is in non-actionable state '{offer.status}'.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_NOT_ACTIONABLE",
            )

        capacity = _snapshot_internship_capacity(self.session, run_id, offer.internship_id)
        if capacity is not None:
            accepted_count = sum(1 for o in internship_offers if o.status == "ACCEPTED")
            if accepted_count >= capacity:
                self.session.rollback()
                raise APIError(
                    message=(
                        f"Capacity limit reached for internship '{offer.internship_id}' "
                        f"({accepted_count}/{capacity} seats already accepted)."
                    ),
                    status_code=int(HTTPStatus.CONFLICT),
                    code="CAPACITY_EXCEEDED",
                )

        prev = offer.status
        offer.status = "ACCEPTED"
        offer.decided_at = current_time
        offer.updated_at = current_time
        offer.version += 1
        self._record_transition_events(
            offer=offer,
            event_type="OFFER_ACCEPTED",
            previous_status=prev,
            new_status="ACCEPTED",
            actor_role=actor_role,
            actor_user_id=actor_user_id,
            reason=None,
            now=current_time,
        )
        self.session.commit()
        self.session.refresh(offer)
        return offer, False

    def decline_offer(
        self,
        run_id: str,
        candidate_id: str,
        *,
        actor_role: str,
        actor_user_id: str,
        reason: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> Tuple[AllocationOffer, bool]:
        """
        Atomically declines an actionable OFFERED offer for `(run_id, candidate_id)`.
        Returns `(offer, idempotent)` where `idempotent=True` if already DECLINED.
        """
        current_time = _ensure_utc(now) or utc_now()
        offer, _ = self._lock_internship_offers_for_candidate(run_id, candidate_id)

        if self.sync_expiry_if_overdue(offer, now=current_time):
            exp_txt = offer.expires_at.isoformat() if offer.expires_at else "deadline"
            raise APIError(
                message=f"Offer '{offer.offer_id}' expired at {exp_txt}.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_EXPIRED",
            )

        if offer.status == "DECLINED":
            return offer, True
        if offer.status == "ACCEPTED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' was already accepted and cannot be declined.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_ALREADY_ACCEPTED",
            )
        if offer.status == "EXPIRED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' has expired and cannot be declined.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_EXPIRED",
            )
        if offer.status == "REPLACED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' has been superseded/replaced and cannot be declined.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_SUPERSEDED",
            )
        if offer.status != "OFFERED":
            raise APIError(
                message=f"Offer '{offer.offer_id}' is in non-actionable state '{offer.status}'.",
                status_code=int(HTTPStatus.CONFLICT),
                code="OFFER_NOT_ACTIONABLE",
            )

        clean_reason = reason.strip() if reason else None
        prev = offer.status
        offer.status = "DECLINED"
        offer.decided_at = current_time
        offer.decision_reason = clean_reason
        offer.updated_at = current_time
        offer.version += 1
        self._record_transition_events(
            offer=offer,
            event_type="OFFER_DECLINED",
            previous_status=prev,
            new_status="DECLINED",
            actor_role=actor_role,
            actor_user_id=actor_user_id,
            reason=clean_reason,
            now=current_time,
        )
        self._emit_vacancy_if_case_c(offer, trigger_event="OFFER_DECLINED", now=current_time)
        self.session.commit()
        self.session.refresh(offer)
        return offer, False

    @staticmethod
    def summarize_statuses(offers: List[AllocationOffer]) -> Dict[str, int]:
        counts: Dict[str, int] = {
            "OFFERED": 0,
            "ACCEPTED": 0,
            "DECLINED": 0,
            "EXPIRED": 0,
            "REPLACED": 0,
        }
        for offer in offers:
            key = offer.status if offer.status in counts else offer.status
            counts[key] = counts.get(key, 0) + 1
        return counts
