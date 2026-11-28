"""Hospital: in-memory registry of every record, with lookups and unique-ID enforcement (NFR-04)."""
from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Optional

from .admission import Admission
from .appointment import Appointment
from .billing import Bill
from .department import Department
from .errors import DuplicateIdError, NotFoundError
from .person import Patient, PatientStatus, Staff
from .room import Room


class Hospital:
    def __init__(self) -> None:
        self._patients: dict[str, Patient] = {}
        self._staff: dict[str, Staff] = {}
        self._departments: dict[str, Department] = {}
        self._rooms: dict[str, Room] = {}
        self._appointments: dict[str, Appointment] = {}
        self._admissions: dict[str, Admission] = {}
        self._bills: dict[str, Bill] = {}

    # --- adding and removing ---------------------------------------------
    def _collection_for(self, entity) -> tuple[dict, str, str]:
        if isinstance(entity, Patient):
            return self._patients, entity.id, "Patient"
        if isinstance(entity, Staff):
            return self._staff, entity.id, "Staff member"
        if isinstance(entity, Department):
            return self._departments, entity.department_id, "Department"
        if isinstance(entity, Room):
            return self._rooms, entity.room_number, "Room"
        if isinstance(entity, Appointment):
            return self._appointments, entity.appointment_id, "Appointment"
        if isinstance(entity, Admission):
            return self._admissions, entity.admission_id, "Admission"
        if isinstance(entity, Bill):
            return self._bills, entity.bill_id, "Bill"
        raise TypeError(f"Hospital cannot store {type(entity).__name__}")

    def add(self, entity) -> None:
        collection, key, label = self._collection_for(entity)
        if key in collection or (isinstance(entity, (Patient, Staff))
                                 and (key in self._patients or key in self._staff)):
            raise DuplicateIdError(f"{label} ID {key} already exists.")
        collection[key] = entity

    def remove(self, entity) -> None:
        collection, key, label = self._collection_for(entity)
        if collection.pop(key, None) is None:
            raise NotFoundError(f"{label} {key} not found.")

    def next_id(self, prefix: str, width: int = 3) -> str:
        """Next free ID such as P004. Looks at every collection, so IDs never collide."""
        pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$")
        used = [int(m.group(1)) for key in self._all_keys() if (m := pattern.match(key))]
        return f"{prefix}{(max(used) + 1 if used else 1):0{width}d}"

    def _all_keys(self) -> Iterable[str]:
        for collection in (self._patients, self._staff, self._departments, self._rooms,
                           self._appointments, self._admissions, self._bills):
            yield from collection

    # --- lookups ----------------------------------------------------------
    def find_patient(self, patient_id: str) -> Optional[Patient]:
        return self._patients.get(str(patient_id).strip().upper())

    def search_patients(self, term: str) -> list[Patient]:
        """Exact ID match, or name contains the term (case-insensitive)."""
        term = str(term).strip()
        if not term:
            return []
        exact = self.find_patient(term)
        if exact:
            return [exact]
        lowered = term.lower()
        return sorted((p for p in self._patients.values() if lowered in p.name.lower()),
                      key=lambda p: (p.name.lower(), p.id))

    def find_staff(self, staff_id: str) -> Optional[Staff]:
        return self._staff.get(str(staff_id).strip().upper())

    def find_department(self, department_id: str) -> Optional[Department]:
        return self._departments.get(str(department_id).strip().upper())

    def find_room(self, room_number: str) -> Optional[Room]:
        return self._rooms.get(str(room_number).strip().upper())

    def find_appointment(self, appointment_id: str) -> Optional[Appointment]:
        return self._appointments.get(str(appointment_id).strip().upper())

    def find_admission(self, admission_id: str) -> Optional[Admission]:
        return self._admissions.get(str(admission_id).strip().upper())

    def find_bill(self, bill_id: str) -> Optional[Bill]:
        return self._bills.get(str(bill_id).strip().upper())

    def appointments_for(self, doctor_id: str, day: Optional[date] = None) -> list[Appointment]:
        return sorted((a for a in self._appointments.values()
                       if a.doctor_id == doctor_id and (day is None or a.slot.date() == day)),
                      key=lambda a: a.slot)

    def appointments_for_patient(self, patient_id: str) -> list[Appointment]:
        return sorted((a for a in self._appointments.values() if a.patient_id == patient_id),
                      key=lambda a: a.slot)

    def appointments_on(self, day: date) -> list[Appointment]:
        return sorted((a for a in self._appointments.values() if a.slot.date() == day),
                      key=lambda a: (a.slot, a.doctor_id))

    def active_admission_for(self, patient_id: str) -> Optional[Admission]:
        return next((a for a in self._admissions.values()
                     if a.patient_id == patient_id and a.is_active()), None)

    def active_admission_in_room(self, room_number: str) -> Optional[Admission]:
        return next((a for a in self._admissions.values()
                     if a.room_number == room_number and a.is_active()), None)

    def patient_status(self, patient_id: str) -> PatientStatus:
        patient = self.find_patient(patient_id)
        if patient is None:
            raise NotFoundError(f"Patient {patient_id} not found.")
        if not patient.is_active():
            return PatientStatus.INACTIVE
        if self.active_admission_for(patient.id):
            return PatientStatus.INPATIENT
        return PatientStatus.OUTPATIENT

    def bills_for_patient(self, patient_id: str) -> list[Bill]:
        return [b for b in self._bills.values() if b.patient_id == patient_id]

    # --- listings (copies, so callers cannot change the registry) ----------
    def patients(self) -> list[Patient]:
        return sorted(self._patients.values(), key=lambda p: p.id)

    def staff_members(self) -> list[Staff]:
        return sorted(self._staff.values(), key=lambda s: s.id)

    def departments(self) -> list[Department]:
        return sorted(self._departments.values(), key=lambda d: d.department_id)

    def rooms(self) -> list[Room]:
        return sorted(self._rooms.values(), key=lambda r: r.room_number)

    def appointments(self) -> list[Appointment]:
        return sorted(self._appointments.values(), key=lambda a: (a.slot, a.appointment_id))

    def admissions(self) -> list[Admission]:
        return sorted(self._admissions.values(), key=lambda a: a.admission_id)

    def bills(self) -> list[Bill]:
        return sorted(self._bills.values(), key=lambda b: b.bill_id)

    def admissions_by_id(self) -> dict[str, Admission]:
        return dict(self._admissions)

    def restore_from(self, other: "Hospital") -> None:
        """Replace all records with another hospital's (used to roll back a failed change)."""
        for attr in ("_patients", "_staff", "_departments", "_rooms", "_appointments",
                     "_admissions", "_bills"):
            setattr(self, attr, getattr(other, attr))
