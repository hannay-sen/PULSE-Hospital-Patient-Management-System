"""Inpatient stay of one patient in one room (FR-11, FR-12, D6, D7)."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Optional

from .common import optional_datetime, require_text, to_datetime
from .errors import StateError, ValidationError

SECONDS_PER_DAY = 24 * 60 * 60


class Admission:
    def __init__(self, admission_id: str, patient_id: str, room_number: str, admitted_at: datetime,
                 discharged_at: Optional[datetime] = None) -> None:
        self._admission_id = require_text(admission_id, "Admission ID")
        self._patient_id = require_text(patient_id, "Patient ID")
        self._room_number = require_text(room_number, "Room number")
        self._admitted_at = to_datetime(admitted_at, "Admission time")
        self._discharged_at = None
        if discharged_at is not None:
            self.close(discharged_at)

    @property
    def admission_id(self) -> str:
        return self._admission_id

    @property
    def patient_id(self) -> str:
        return self._patient_id

    @property
    def room_number(self) -> str:
        return self._room_number

    @property
    def admitted_at(self) -> datetime:
        return self._admitted_at

    @property
    def discharged_at(self) -> Optional[datetime]:
        return self._discharged_at

    def is_active(self) -> bool:
        return self._discharged_at is None

    def close(self, discharged_at: datetime) -> None:
        if not self.is_active():
            raise StateError("This admission is already closed.")
        discharged_at = to_datetime(discharged_at, "Discharge time")
        if discharged_at < self._admitted_at:
            raise ValidationError("Discharge time cannot be before the admission time.")
        self._discharged_at = discharged_at

    def billable_days(self) -> int:
        """max(1, ceil((discharge - admission) / 24 h)) (D7)."""
        if self.is_active():
            raise StateError("Billable days are known only after discharge.")
        seconds = (self._discharged_at - self._admitted_at).total_seconds()
        return max(1, math.ceil(seconds / SECONDS_PER_DAY))

    def to_dict(self) -> dict:
        return {"admission_id": self._admission_id, "patient_id": self._patient_id,
                "room_number": self._room_number, "admitted_at": self._admitted_at.isoformat(),
                "discharged_at": self._discharged_at.isoformat() if self._discharged_at else None}

    @classmethod
    def from_dict(cls, data: dict) -> "Admission":
        return cls(data["admission_id"], data["patient_id"], data["room_number"],
                   to_datetime(data["admitted_at"]), optional_datetime(data.get("discharged_at")))
