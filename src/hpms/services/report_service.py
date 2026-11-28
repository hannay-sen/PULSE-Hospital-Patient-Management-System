"""Reports (FR-21, FR-22, FR-23)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Optional

from ..model import (Admission, Appointment, AppointmentStatus, Bill, Doctor, NotFoundError,
                     Patient, Room)
from .base import BaseService


@dataclass(frozen=True)
class OccupancyRow:
    room: Room
    admission: Optional[Admission]
    patient: Optional[Patient]


class ReportService(BaseService):
    def unpaid_bills(self) -> list[Bill]:
        return [b for b in self._hospital.bills() if b.is_outstanding()]

    def total_outstanding(self) -> Decimal:
        return sum((b.get_balance() for b in self.unpaid_bills()), Decimal("0.00"))

    def room_occupancy(self) -> list[OccupancyRow]:
        rows = []
        for room in self._hospital.rooms():
            admission = self._hospital.active_admission_in_room(room.room_number)
            patient = self._hospital.find_patient(admission.patient_id) if admission else None
            rows.append(OccupancyRow(room, admission, patient))
        return rows

    def daily_appointments(self, day: date) -> list[Appointment]:
        return self._hospital.appointments_on(day)

    def patients_by_doctor(self, doctor_id: str) -> list[Patient]:
        """UC9: patients with at least one non-cancelled appointment with this doctor."""
        doctor = self._hospital.find_staff(doctor_id)
        if not isinstance(doctor, Doctor):
            raise NotFoundError(f"Doctor {doctor_id} not found.")
        ids = dict.fromkeys(a.patient_id for a in self._hospital.appointments_for(doctor.id)
                            if a.status is not AppointmentStatus.CANCELLED)
        return [p for pid in ids if (p := self._hospital.find_patient(pid))]
