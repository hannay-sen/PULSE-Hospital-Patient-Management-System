"""Patient registration, search, update and deactivation (FR-01, FR-02, FR-18, STD-01)."""
from __future__ import annotations

import re
from typing import Optional

from ..model import DuplicateIdError, Patient, PatientStatus, StateError, ValidationError
from .base import BaseService

ID_PATTERN = re.compile(r"^[A-Z0-9-]{2,12}$")


class PatientService(BaseService):
    def register_patient(self, name: str, date_of_birth, contact: str,
                         patient_id: Optional[str] = None) -> Patient:
        """UC1: the receptionist may enter the ID; if left blank the next free P### is used."""
        if patient_id is None or not str(patient_id).strip():
            patient_id = self._hospital.next_id("P")
        else:
            patient_id = str(patient_id).strip().upper()
            if not ID_PATTERN.match(patient_id):
                raise ValidationError("Patient ID must be 2-12 letters, digits or dashes.")
            if self._hospital.find_patient(patient_id) or self._hospital.find_staff(patient_id):
                raise DuplicateIdError(f"ID {patient_id} is already in use.")       # NFR-04
        patient = Patient(patient_id, name, date_of_birth, contact)
        with self._transaction():
            self._hospital.add(patient)
        return patient

    def search_patients(self, term: str) -> list[Patient]:
        if not str(term or "").strip():
            raise ValidationError("Enter a name or patient ID.")
        return self._hospital.search_patients(term)

    def get(self, patient_id: str) -> Patient:
        return self._require_patient(patient_id)

    def status(self, patient_id: str) -> PatientStatus:
        return self._hospital.patient_status(self._require_patient(patient_id).id)

    def update_patient(self, patient_id: str, name: Optional[str] = None,
                       contact: Optional[str] = None) -> Patient:
        if name is None and contact is None:
            raise ValidationError("Nothing to update.")
        with self._transaction():
            self._require_patient(patient_id).update_details(name=name, contact=contact)
        return self._require_patient(patient_id)

    def deactivate_patient(self, patient_id: str) -> Patient:
        """STD-01: only an Outpatient can be deactivated; Inactive is final. Records are kept."""
        patient = self._require_patient(patient_id)
        status = self._hospital.patient_status(patient.id)
        if status is PatientStatus.INPATIENT:
            raise StateError(f"Patient {patient.id} is admitted; discharge them first.")
        scheduled = [a for a in self._hospital.appointments_for_patient(patient.id)
                     if a.blocks_slot()]
        if scheduled:
            raise StateError(f"Patient {patient.id} has {len(scheduled)} scheduled appointment(s); "
                             f"cancel them first.")
        with self._transaction():
            self._require_patient(patient_id).deactivate()
        return self._require_patient(patient_id)

    def list_all(self) -> list[Patient]:
        return self._hospital.patients()
