"""
PMIS M6 Background Workers Package
==================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Exposes AllocationWorker, LeaseWatchdog, RecoverySweeper, OutboxRelay,
and snapshot integrity validation tools.
"""

from src.workers.exceptions import (
    WorkerError,
    SnapshotIntegrityError,
    SnapshotImmutabilityError,
    StaleWorkerError,
    PayloadDeserializationError,
    LeaseRenewalError,
)
from src.workers.snapshot_validator import (
    compute_payload_sha256,
    verify_snapshot_integrity,
    attach_snapshot_immutability_guard,
    deserialize_snapshot,
)
from src.workers.allocation_worker import AllocationWorker, generate_worker_id
from src.workers.lease_manager import LeaseWatchdog, RecoverySweeper
from src.workers.outbox_relay import OutboxRelay

__all__ = [
    "WorkerError",
    "SnapshotIntegrityError",
    "SnapshotImmutabilityError",
    "StaleWorkerError",
    "PayloadDeserializationError",
    "LeaseRenewalError",
    "compute_payload_sha256",
    "verify_snapshot_integrity",
    "attach_snapshot_immutability_guard",
    "deserialize_snapshot",
    "AllocationWorker",
    "generate_worker_id",
    "LeaseWatchdog",
    "RecoverySweeper",
    "OutboxRelay",
]
