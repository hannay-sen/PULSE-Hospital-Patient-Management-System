"""JSON persistence (FR-17): one versioned snapshot, validated on load, written atomically."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from ..model import (Admission, Appointment, Department, Doctor, Hospital, HPMSError, Patient,
                     PersistenceError, Room, staff_from_dict)
from ..model.billing import bill_from_dict

SCHEMA_VERSION = 2


class JsonRepository:
    def __init__(self, path: str | os.PathLike) -> None:
        self._path = Path(path)

    @property
    def path(self) -> Path:
        return self._path

    def exists(self) -> bool:
        return self._path.exists()

    # --- public API -------------------------------------------------------
    def load(self) -> Hospital:
        """Read and validate the snapshot. Never resets or overwrites a malformed file."""
        try:
            with self._path.open(encoding="utf-8") as fh:
                data = json.load(fh)
        except FileNotFoundError:
            raise PersistenceError(f"Data file {self._path} does not exist.") from None
        except (OSError, json.JSONDecodeError) as exc:
            raise PersistenceError(f"Could not read {self._path}: {exc}") from None
        return self.from_snapshot(data)

    def save(self, hospital: Hospital) -> None:
        """Write to a temporary file in the same folder, then atomically replace the old file."""
        snapshot = self.to_snapshot(hospital)
        directory = self._path.parent if str(self._path.parent) else Path(".")
        tmp_name = None
        try:
            directory.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(prefix=".hpms-", suffix=".tmp", dir=directory)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(snapshot, fh, indent=2)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp_name, self._path)
        except OSError as exc:
            if tmp_name and os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise PersistenceError(f"Could not save data to {self._path}: {exc}") from None

    # --- conversion -------------------------------------------------------
    @staticmethod
    def to_snapshot(hospital: Hospital) -> dict:
        return {
            "schema_version": SCHEMA_VERSION,
            "patients": [p.to_dict() for p in hospital.patients()],
            "staff": [s.to_dict() for s in hospital.staff_members()],
            "departments": [d.to_dict() for d in hospital.departments()],
            "rooms": [r.to_dict() for r in hospital.rooms()],
            "appointments": [a.to_dict() for a in hospital.appointments()],
            "admissions": [a.to_dict() for a in hospital.admissions()],
            "bills": [b.to_dict() for b in hospital.bills()],
        }

    @staticmethod
    def from_snapshot(data: dict) -> Hospital:
        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            raise PersistenceError("Data file has an unknown format or schema version.")
        hospital = Hospital()
        try:
            for d in data.get("departments", []):
                hospital.add(Department.from_dict(d))
            for s in data.get("staff", []):
                hospital.add(staff_from_dict(s))
            for p in data.get("patients", []):
                hospital.add(Patient.from_dict(p))
            for r in data.get("rooms", []):
                hospital.add(Room.from_dict(r))
            for a in data.get("appointments", []):
                hospital.add(Appointment.from_dict(a))
            for a in data.get("admissions", []):
                hospital.add(Admission.from_dict(a))
            admissions = hospital.admissions_by_id()
            for b in data.get("bills", []):
                hospital.add(bill_from_dict(b, admissions))
        except (KeyError, TypeError, ValueError, HPMSError) as exc:
            raise PersistenceError(f"Data file is invalid: {exc}") from None
        JsonRepository._check_references(hospital)
        return hospital

    @staticmethod
    def _check_references(h: Hospital) -> None:
        problems = []
        for s in h.staff_members():
            if not h.find_department(s.department_id):
                problems.append(f"staff {s.id} has unknown department {s.department_id}")
        for a in h.appointments():
            if not h.find_patient(a.patient_id):
                problems.append(f"appointment {a.appointment_id} has unknown patient")
            if not isinstance(h.find_staff(a.doctor_id), Doctor):
                problems.append(f"appointment {a.appointment_id} has unknown doctor")
        for adm in h.admissions():
            if not h.find_patient(adm.patient_id):
                problems.append(f"admission {adm.admission_id} has unknown patient")
            if not h.find_room(adm.room_number):
                problems.append(f"admission {adm.admission_id} has unknown room")
        for b in h.bills():
            if not h.find_patient(b.patient_id):
                problems.append(f"bill {b.bill_id} has unknown patient")
        if problems:
            raise PersistenceError("Data file is inconsistent: " + "; ".join(problems))
