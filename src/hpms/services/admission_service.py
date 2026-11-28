"""Admit and discharge inpatients, room status (FR-11, FR-12, FR-26, BR-04, D6, D10)."""
from __future__ import annotations

from ..model import Admission, NotFoundError, Room, StateError
from .base import BaseService


class AdmissionService(BaseService):
    def _require_room(self, room_number: str) -> Room:
        room = self._hospital.find_room(room_number)
        if room is None:
            raise NotFoundError(f"Room {room_number} not found.")
        return room

    def admit(self, patient_id: str, room_number: str) -> Admission:
        patient = self._require_patient(patient_id)                          # BR-01
        patient.require_active()                                             # STD-01
        if self._hospital.active_admission_for(patient.id):                  # D6
            raise StateError(f"Patient {patient.id} is already admitted.")
        room = self._require_room(room_number)
        if not room.is_available():                                          # BR-04
            raise StateError(f"Room {room.room_number} is not available "
                             f"({room.status.value.title()}).")
        with self._transaction():
            admission = Admission(self._hospital.next_id("ADM"), patient.id, room.room_number,
                                  self.now())
            self._require_room(room_number).occupy()
            self._hospital.add(admission)
        return admission

    def discharge(self, patient_id: str) -> Admission:
        patient = self._require_patient(patient_id)
        active = self._hospital.active_admission_for(patient.id)
        if active is None:
            raise StateError(f"Patient {patient.id} is not admitted.")
        admission_id = active.admission_id
        with self._transaction():
            admission = self._hospital.find_admission(admission_id)
            admission.close(self.now())
            self._require_room(admission.room_number).release()
        return self._hospital.find_admission(admission_id)

    def set_room_maintenance(self, room_number: str, on: bool) -> Room:
        with self._transaction():
            self._require_room(room_number).set_maintenance(on)
        return self._require_room(room_number)

    def rooms(self) -> list[Room]:
        return self._hospital.rooms()

    def available_rooms(self) -> list[Room]:
        return [r for r in self._hospital.rooms() if r.is_available()]

    def active_admissions(self) -> list[Admission]:
        return [a for a in self._hospital.admissions() if a.is_active()]

    def get_admission(self, admission_id: str) -> Admission:
        admission = self._hospital.find_admission(admission_id)
        if admission is None:
            raise NotFoundError(f"Admission {admission_id} not found.")
        return admission
