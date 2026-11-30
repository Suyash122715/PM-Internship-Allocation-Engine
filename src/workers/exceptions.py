"""
PMIS M6 Background Worker & Execution Exceptions
================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Defines formal domain exceptions for worker execution, snapshot integrity,
lease loss, and fencing violations.
"""


class WorkerError(Exception):
    """Base exception for all background worker errors."""
    pass


class SnapshotIntegrityError(WorkerError):
    """Raised when a snapshot payload hash does not match its recorded SHA-256 digest."""
    pass


class SnapshotImmutabilityError(WorkerError):
    """Raised when any code attempts to update an immutable AllocationSnapshot record."""
    pass


class StaleWorkerError(WorkerError):
    """Raised when an allocation worker loses its lease or has its fencing token rejected."""
    pass


class PayloadDeserializationError(WorkerError):
    """Raised when snapshot payload data cannot be converted into domain entity schemas."""
    pass


class LeaseRenewalError(WorkerError):
    """Raised when lease renewal fails during execution."""
    pass
