"""Person hierarchy: Person -> Patient, Person -> Staff -> Doctor / Nurse / Receptionist."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from enum import Enum
from typing import Optional

from .common import require_text, to_date
from .errors import StateError, ValidationError
from .medical_record import MedicalRecord


class Person(ABC):
    """Common identity data. Abstract: only Patient and the Staff subtypes can be created (NFR-06)."""

    def __init__(self, person_id: str, name: str, date_of_birth, contact: str) -> None:
        self._id = require_text(person_id, "ID")
        self._name = require_text(name, "Name")
        self._date_of_birth = to_date(date_of_birth, "Date of birth")
        self._contact = require_text(contact, "Contact")
        self.validate()

    @property
    def id(self) -> str:
        return self._id

    @property
    def name(self) -> str:
        return self._name

    @property
    def date_of_birth(self) -> date:
        return self._date_of_birth

    @property
    def contact(self) -> str:
        return self._contact

    def get_age(self, on_date: date) -> int:
        dob = self._date_of_birth
        before_birthday = (on_date.month, on_date.day) < (dob.month, dob.day)
        return on_date.year - dob.year - (1 if before_birthday else 0)

    def validate(self) -> None:
        if self._date_of_birth > date.today():
            raise ValidationError("Date of birth cannot be in the future.")
        if self._date_of_birth.year < 1900:
            raise ValidationError("Date of birth must be after 1900.")

    def _update_common(self, name: Optional[str] = None, contact: Optional[str] = None) -> None:
        new_name = self._name if name is None else require_text(name, "Name")
        new_contact = self._contact if contact is None else require_text(contact, "Contact")
        self._name, self._contact = new_name, new_contact

    def _base_dict(self) -> dict:
        return {
            "id": self._id,
            "name": self._name,
            "date_of_birth": self._date_of_birth.isoformat(),
            "contact": self._contact,
        }

    @abstractmethod
    def to_dict(self) -> dict:
        """Serialize to plain JSON-ready data."""

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._id!r}, {self._name!r})"


class PatientStatus(Enum):
    """STD-01 Patient. Inpatient is derived from an active Admission (D1); Inactive is stored."""
    OUTPATIENT = "OUTPATIENT"
    INPATIENT = "INPATIENT"
    INACTIVE = "INACTIVE"


class Patient(Person):
    """One concrete patient class. Inpatient status is an active Admission, not a subclass (D1)."""

    def __init__(self, person_id: str, name: str, date_of_birth, contact: str,
                 medical_record: Optional[MedicalRecord] = None, active: bool = True) -> None:
        super().__init__(person_id, name, date_of_birth, contact)
        self._medical_record = medical_record or MedicalRecord(f"MR-{self._id}", self._id)
        if self._medical_record.patient_id != self._id:
            raise ValidationError("Medical record belongs to a different patient.")
        self._active = bool(active)

    def is_active(self) -> bool:
        return self._active

    def deactivate(self) -> None:
        """Outpatient -> Inactive (final state). The service checks there is no active admission."""
        if not self._active:
            raise StateError(f"Patient {self._id} is already inactive.")
        self._active = False

    def require_active(self) -> None:
        if not self._active:
            raise StateError(f"Patient {self._id} is inactive and cannot be booked or admitted.")

    def get_medical_record(self) -> MedicalRecord:
        return self._medical_record

    def update_details(self, name: Optional[str] = None, contact: Optional[str] = None) -> None:
        if not self._active:
            raise StateError(f"Patient {self._id} is inactive and cannot be updated.")
        self._update_common(name, contact)

    def to_dict(self) -> dict:
        return {**self._base_dict(), "active": self._active,
                "medical_record": self._medical_record.to_dict()}

    @classmethod
    def from_dict(cls, data: dict) -> "Patient":
        record = MedicalRecord.from_dict(data["medical_record"]) if data.get("medical_record") else None
        return cls(data["id"], data["name"], data["date_of_birth"], data["contact"], record,
                   data.get("active", True))


class StaffRole(Enum):
    DOCTOR = "DOCTOR"
    NURSE = "NURSE"
    RECEPTIONIST = "RECEPTIONIST"


class Staff(Person):
    """Abstract staff member. Subclasses differ in get_duties() (polymorphism)."""

    ROLE: StaffRole

    def __init__(self, person_id: str, name: str, date_of_birth, contact: str,
                 department_id: str, shift: str) -> None:
        super().__init__(person_id, name, date_of_birth, contact)
        self._department_id = require_text(department_id, "Department ID")
        self._shift = require_text(shift, "Shift")

    @property
    def department_id(self) -> str:
        return self._department_id

    @property
    def shift(self) -> str:
        return self._shift

    def get_role(self) -> StaffRole:
        return self.ROLE

    @abstractmethod
    def get_duties(self) -> list[str]:
        """What this kind of staff member does."""

    def update_details(self, name: Optional[str] = None, contact: Optional[str] = None,
                       shift: Optional[str] = None) -> None:
        new_shift = self._shift if shift is None else require_text(shift, "Shift")
        self._update_common(name, contact)
        self._shift = new_shift

    def move_to_department(self, department_id: str) -> None:
        self._department_id = require_text(department_id, "Department ID")

    def _extra_fields(self) -> dict:
        return {}

    def to_dict(self) -> dict:
        return {**self._base_dict(), "role": self.ROLE.value, "department_id": self._department_id,
                "shift": self._shift, **self._extra_fields()}


class Doctor(Staff):
    ROLE = StaffRole.DOCTOR

    def __init__(self, person_id, name, date_of_birth, contact, department_id, shift,
                 specialty: str) -> None:
        super().__init__(person_id, name, date_of_birth, contact, department_id, shift)
        self._specialty = require_text(specialty, "Specialty")

    @property
    def specialty(self) -> str:
        return self._specialty

    def set_specialty(self, specialty: str) -> None:
        self._specialty = require_text(specialty, "Specialty")

    def get_duties(self) -> list[str]:
        return ["Consult patients", "Record diagnoses", "Write prescriptions",
                "Complete appointments"]

    def _extra_fields(self) -> dict:
        return {"specialty": self._specialty}

    @classmethod
    def from_dict(cls, d: dict) -> "Doctor":
        return cls(d["id"], d["name"], d["date_of_birth"], d["contact"], d["department_id"],
                   d["shift"], d.get("specialty"))


class Nurse(Staff):
    ROLE = StaffRole.NURSE

    def __init__(self, person_id, name, date_of_birth, contact, department_id, shift,
                 ward: str) -> None:
        super().__init__(person_id, name, date_of_birth, contact, department_id, shift)
        self._ward = require_text(ward, "Ward")

    @property
    def ward(self) -> str:
        return self._ward

    def set_ward(self, ward: str) -> None:
        self._ward = require_text(ward, "Ward")

    def get_duties(self) -> list[str]:
        return ["View medical history", "Admit inpatients", "Discharge inpatients",
                "Update room status"]

    def _extra_fields(self) -> dict:
        return {"ward": self._ward}

    @classmethod
    def from_dict(cls, d: dict) -> "Nurse":
        return cls(d["id"], d["name"], d["date_of_birth"], d["contact"], d["department_id"],
                   d["shift"], d.get("ward"))


class Receptionist(Staff):
    ROLE = StaffRole.RECEPTIONIST

    def get_duties(self) -> list[str]:
        return ["Register patients", "Book, cancel and reschedule appointments",
                "Generate bills", "Record payments"]

    @classmethod
    def from_dict(cls, d: dict) -> "Receptionist":
        return cls(d["id"], d["name"], d["date_of_birth"], d["contact"], d["department_id"],
                   d["shift"])


STAFF_CLASSES: dict[StaffRole, type[Staff]] = {
    StaffRole.DOCTOR: Doctor, StaffRole.NURSE: Nurse, StaffRole.RECEPTIONIST: Receptionist,
}


def staff_from_dict(data: dict) -> Staff:
    """Rebuild a saved staff member from its stored role (used by the storage layer)."""
    try:
        role = StaffRole(data["role"])
    except (KeyError, ValueError):
        raise ValidationError(f"Unknown staff role {data.get('role')!r}.") from None
    return STAFF_CLASSES[role].from_dict(data)
