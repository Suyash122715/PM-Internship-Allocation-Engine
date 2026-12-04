"""
PMIS M6 Transactional Outbox Relay
==================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Processes pending outbox events with at-least-once delivery guarantees,
idempotent task claiming, retry tracking, and dead-letter routing.
"""

from __future__ import annotations
from datetime import datetime
from typing import Callable, Dict, List, Optional, Any

from sqlalchemy.orm import sessionmaker

from src.database.models import OutboxEvent, DeadLetterEvent, utc_now
from src.database.repository import OutboxRepository


class OutboxRelay:
    """
    Relay daemon polling and dispatching events from the transactional outbox table.
    Guarantees at-least-once delivery and supports dialect-aware locking (FOR UPDATE SKIP LOCKED).
    """

    def __init__(
        self,
        session_factory: sessionmaker,
        max_retries: int = 3,
        batch_size: int = 10,
        lease_seconds: int = 30,
    ):
        self.session_factory = session_factory
        self.max_retries = max_retries
        self.batch_size = batch_size
        self.lease_seconds = lease_duration_seconds = lease_seconds
        self._handlers: Dict[str, Callable[[Dict[str, Any]], bool]] = {}

    def register_handler(self, event_type: str, handler: Callable[[Dict[str, Any]], bool]) -> None:
        """Registers a callback handler for a specific outbox event type."""
        self._handlers[event_type] = handler

    def claim_batch(self, now: Optional[datetime] = None) -> List[OutboxEvent]:
        """
        Claims a batch of pending or expired outbox events.
        Delegates to OutboxRepository which utilizes PostgreSQL 'FOR UPDATE SKIP LOCKED'
        and database-authoritative clock_timestamp() when running on PostgreSQL;
        otherwise uses atomic update for SQLite.
        """
        with self.session_factory() as session:
            repo = OutboxRepository(session)
            events = repo.claim_pending_events(
                batch_size=self.batch_size,
                lease_seconds=self.lease_seconds,
                now=now,
            )
            session.commit()
            return events

    def process_events_once(
        self,
        now: Optional[datetime] = None,
        custom_dispatcher: Optional[Callable[[OutboxEvent], bool]] = None,
    ) -> Dict[str, int]:
        """
        Polls a batch of events and dispatches them through registered handlers.
        Returns a dictionary with counts of dispatched, retried, and failed events.
        """
        current_time = now or utc_now()
        events = self.claim_batch(now=current_time)

        dispatched_count = 0
        retried_count = 0
        failed_count = 0

        for event in events:
            success = False
            error_reason: Optional[str] = None

            try:
                if custom_dispatcher:
                    success = custom_dispatcher(event)
                elif event.event_type in self._handlers:
                    success = self._handlers[event.event_type](event.payload)
                else:
                    # Default dispatcher: acknowledged
                    success = True
            except Exception as e:
                success = False
                error_reason = str(e)

            with self.session_factory() as session:
                ev_to_update = session.get(OutboxEvent, event.event_id)
                if not ev_to_update:
                    continue

                if success:
                    ev_to_update.status = "DISPATCHED"
                    ev_to_update.dispatched_at = current_time
                    dispatched_count += 1
                else:
                    # Retry or dead letter
                    if ev_to_update.retry_count <= self.max_retries:
                        ev_to_update.status = "PENDING"
                        ev_to_update.leased_until = None
                        retried_count += 1
                    else:
                        ev_to_update.status = "FAILED"
                        session.add(
                            DeadLetterEvent(
                                event_id=ev_to_update.event_id,
                                run_id=ev_to_update.run_id,
                                failure_reason=(
                                    error_reason or "Max retry attempts exhausted without successful dispatch"
                                ),
                                retry_attempts=ev_to_update.retry_count,
                                payload=ev_to_update.payload,
                                failed_at=current_time,
                            )
                        )
                        failed_count += 1
                session.commit()

        return {
            "claimed": len(events),
            "dispatched": dispatched_count,
            "retried": retried_count,
            "failed": failed_count,
        }
