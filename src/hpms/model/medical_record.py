"""MedicalRecord with its Diagnosis and Prescription entries (FR-08, FR-09, FR-10, D12)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional, Union

from .common import require_text, to_datetime
from .errors import DuplicateIdError


@dataclass(frozen=True)
class Diagnosis:
    diagnosis_id: str
    description: str
    doctor_id: str
    recorded_at: datetime
    appointment_id: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "diagnosis_id", require_text(self.diagnosis_id, "Diagnosis ID"))
        object.__setattr__(self, "description", require_text(self.description, "Diagnosis description"))
        object.__setattr__(self, "doctor_id", require_text(self.doctor_id, "Doctor ID"))

    def to_dict(self) -> dict:
        return {
            "diagnosis_id": self.diagnosis_id,
            "description": self.description,
            "doctor_id": self.doctor_id,
            "recorded_at": self.recorded_at.isoformat(),
            "appointment_id": self.appointment_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Diagnosis":
        return cls(data["diagnosis_id"], data["description"], data["doctor_id"],
                   to_datetime(data["recorded_at"]),
                   data.get("appointment_id"))


@dataclass(frozen=True)
class Prescription:
    prescription_id: str
    medication: str
    dosage: str
    instructions: str
    doctor_id: str
    recorded_at: datetime
    appointment_id: Optional[str] = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "prescription_id",
                           require_text(self.prescription_id, "Prescription ID"))
        object.__setattr__(self, "medication", require_text(self.medication, "Medication"))
        object.__setattr__(self, "dosage", require_text(self.dosage, "Dosage"))
        object.__setattr__(self, "instructions", require_text(self.instructions, "Instructions"))
        object.__setattr__(self, "doctor_id", require_text(self.doctor_id, "Doctor ID"))

    def to_dict(self) -> dict:
        return {
            "prescription_id": self.prescription_id,
            "medication": self.medication,
            "dosage": self.dosage,
            "instructions": self.instructions,
            "doctor_id": self.doctor_id,
            "recorded_at": self.recorded_at.isoformat(),
            "appointment_id": self.appointment_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Prescription":
        return cls(data["prescription_id"], data["medication"], data["dosage"], data["instructions"], data["doctor_id"],
                   to_datetime(data["recorded_at"]), data.get("appointment_id"))


HistoryEntry = Union[Diagnosis, Prescription]


class MedicalRecord:
    """Entries are non-public and can only be appended through validated methods (NFR-05)."""

    def __init__(self, record_id: str, patient_id: str) -> None:
        self._record_id = require_text(record_id, "Record ID")
        self._patient_id = require_text(patient_id, "Patient ID")
        self._diagnoses: list[Diagnosis] = []
        self._prescriptions: list[Prescription] = []

    @property
    def record_id(self) -> str:
        return self._record_id

    @property
    def patient_id(self) -> str:
        return self._patient_id

    def next_diagnosis_id(self) -> str:
        return f"{self._record_id}-DG{len(self._diagnoses) + 1:02d}"

    def next_prescription_id(self) -> str:
        return f"{self._record_id}-RX{len(self._prescriptions) + 1:02d}"

    def _check_new_id(self, entry_id: str, existing) -> None:
        if any(e_id == entry_id for e_id in existing):
            raise DuplicateIdError(f"Entry {entry_id} already exists in this record.")

    def add_diagnosis(self, diagnosis: Diagnosis) -> None:
        if not isinstance(diagnosis, Diagnosis):
            raise TypeError("add_diagnosis expects a Diagnosis")
        self._check_new_id(diagnosis.diagnosis_id, (d.diagnosis_id for d in self._diagnoses))
        self._diagnoses.append(diagnosis)

    def add_prescription(self, prescription: Prescription) -> None:
        if not isinstance(prescription, Prescription):
            raise TypeError("add_prescription expects a Prescription")
        self._check_new_id(prescription.prescription_id,
                           (p.prescription_id for p in self._prescriptions))
        self._prescriptions.append(prescription)

    @property
    def diagnoses(self) -> tuple[Diagnosis, ...]:
        return tuple(self._diagnoses)

    @property
    def prescriptions(self) -> tuple[Prescription, ...]:
        return tuple(self._prescriptions)

    def get_history(self) -> list[HistoryEntry]:
        """All entries, oldest first. Returns a new list so callers cannot change the record."""
        return sorted([*self._diagnoses, *self._prescriptions], key=lambda e: e.recorded_at)

    def to_dict(self) -> dict:
        return {
            "record_id": self._record_id,
            "patient_id": self._patient_id,
            "diagnoses": [d.to_dict() for d in self._diagnoses],
            "prescriptions": [p.to_dict() for p in self._prescriptions],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MedicalRecord":
        record = cls(data["record_id"], data["patient_id"])
        for d in data.get("diagnoses", []):
            record.add_diagnosis(Diagnosis.from_dict(d))
        for p in data.get("prescriptions", []):
            record.add_prescription(Prescription.from_dict(p))
        return record
