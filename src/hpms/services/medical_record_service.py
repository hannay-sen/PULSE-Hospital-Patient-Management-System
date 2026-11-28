"""Diagnoses, prescriptions and medical history (FR-08-10, BR-08, D12)."""
from __future__ import annotations

from typing import Optional

from ..model import Diagnosis, Doctor, NotFoundError, Prescription, ValidationError
from ..model.medical_record import HistoryEntry
from .base import BaseService


class MedicalRecordService(BaseService):
    def _check_doctor_and_visit(self, doctor_id: str, patient_id: str,
                                appointment_id: Optional[str]) -> tuple[str, Optional[str]]:
        doctor = self._hospital.find_staff(doctor_id)
        if not isinstance(doctor, Doctor):
            raise NotFoundError("Only doctors can record diagnoses and prescriptions.")   # BR-08
        doctor_id = doctor.id
        self._require_patient(patient_id)
        if not appointment_id:
            return doctor_id, None
        appointment = self._hospital.find_appointment(appointment_id)
        if appointment is None:
            raise NotFoundError(f"Appointment {appointment_id} not found.")
        if appointment.patient_id != self._hospital.find_patient(patient_id).id \
                or appointment.doctor_id != doctor_id:
            raise ValidationError("That appointment is not between you and this patient.")
        return doctor_id, appointment.appointment_id

    def record_diagnosis(self, doctor_id: str, patient_id: str, description: str,
                         appointment_id: Optional[str] = None) -> Diagnosis:
        doctor_id, appointment_id = self._check_doctor_and_visit(doctor_id, patient_id, appointment_id)
        record = self._require_patient(patient_id).get_medical_record()
        diagnosis = Diagnosis(record.next_diagnosis_id(), description, doctor_id, self.now(),
                              appointment_id)
        with self._transaction():
            self._require_patient(patient_id).get_medical_record().add_diagnosis(diagnosis)
        return diagnosis

    def write_prescription(self, doctor_id: str, patient_id: str, medication: str, dosage: str,
                           instructions: str, appointment_id: Optional[str] = None) -> Prescription:
        doctor_id, appointment_id = self._check_doctor_and_visit(doctor_id, patient_id, appointment_id)
        record = self._require_patient(patient_id).get_medical_record()
        prescription = Prescription(record.next_prescription_id(), medication, dosage,
                                    instructions, doctor_id, self.now(), appointment_id)
        with self._transaction():
            self._require_patient(patient_id).get_medical_record().add_prescription(prescription)
        return prescription

    def history(self, patient_id: str) -> list[HistoryEntry]:
        return self._require_patient(patient_id).get_medical_record().get_history()
