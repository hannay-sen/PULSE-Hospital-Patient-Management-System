"""Appointment in a fixed one-hour slot (FR-04, FR-06, FR-20, BR-03)."""
from __future__ import annotations

from datetime import datetime
from enum import Enum

from .common import require_text, to_datetime
from .errors import StateError, ValidationError


class AppointmentStatus(Enum):
    SCHEDULED = "SCHEDULED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class Appointment:
    def __init__(self, appointment_id: str, patient_id: str, doctor_id: str, slot: datetime,
                 status: AppointmentStatus = AppointmentStatus.SCHEDULED) -> None:
        self._appointment_id = require_text(appointment_id, "Appointment ID")
        self._patient_id = require_text(patient_id, "Patient ID")
        self._doctor_id = require_text(doctor_id, "Doctor ID")
        slot = to_datetime(slot, "Appointment time")
        if slot.minute or slot.second or slot.microsecond:
            raise ValidationError("Appointments start on the hour (one-hour slots).")
        self._slot = slot
        self._status = AppointmentStatus(status)

    @property
    def appointment_id(self) -> str:
        return self._appointment_id

    @property
    def patient_id(self) -> str:
        return self._patient_id

    @property
    def doctor_id(self) -> str:
        return self._doctor_id

    @property
    def slot(self) -> datetime:
        return self._slot

    @property
    def status(self) -> AppointmentStatus:
        return self._status

    def blocks_slot(self) -> bool:
        """Only Scheduled appointments occupy a slot (D4)."""
        return self._status is AppointmentStatus.SCHEDULED

    def _require_scheduled(self, action: str) -> None:
        if self._status is not AppointmentStatus.SCHEDULED:
            raise StateError(f"Only a Scheduled appointment can be {action} "
                             f"(this one is {self._status.value.title()}).")

    def cancel(self) -> None:
        self._require_scheduled("cancelled")
        self._status = AppointmentStatus.CANCELLED

    def complete(self) -> None:
        self._require_scheduled("completed")
        self._status = AppointmentStatus.COMPLETED

    def to_dict(self) -> dict:
        return {"appointment_id": self._appointment_id, "patient_id": self._patient_id,
                "doctor_id": self._doctor_id, "slot": self._slot.isoformat(),
                "status": self._status.value}

    @classmethod
    def from_dict(cls, data: dict) -> "Appointment":
        return cls(data["appointment_id"], data["patient_id"], data["doctor_id"],
                   to_datetime(data["slot"]), AppointmentStatus(data["status"]))
