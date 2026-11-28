"""Exceptions shared by every layer. The interface catches HPMSError and shows its message (NFR-03)."""
from __future__ import annotations


class HPMSError(Exception):
    """Base class for all expected, user-facing errors."""


class ValidationError(HPMSError):
    """Input is missing or invalid (NFR-02)."""


class NotFoundError(HPMSError):
    """A referenced ID does not exist."""


class DuplicateIdError(HPMSError):
    """An entity with the same ID already exists (NFR-04)."""


class StateError(HPMSError):
    """The requested change is not allowed in the entity's current state."""


class ConflictError(HPMSError):
    """A doctor is already booked in the requested slot (BR-02). Carries the free slots (FR-05)."""

    def __init__(self, message: str, free_slots: list | None = None) -> None:
        super().__init__(message)
        self.free_slots = list(free_slots or [])


class PersistenceError(HPMSError):
    """The JSON store could not be read or written."""
