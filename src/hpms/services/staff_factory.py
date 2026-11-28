"""Factory pattern: creates the right Staff subclass for a role (FR-03, NFR-07)."""
from __future__ import annotations

from ..model import Staff, StaffRole, ValidationError
from ..model.person import STAFF_CLASSES


class StaffFactory:
    REQUIRED = ("id", "name", "date_of_birth", "contact", "department_id", "shift")

    @staticmethod
    def create_staff(role: StaffRole, data: dict) -> Staff:
        try:
            role = StaffRole(role)
        except ValueError:
            raise ValidationError(f"Unknown staff role {role!r}.") from None
        missing = [k for k in StaffFactory.REQUIRED if k not in data]
        if missing:
            raise ValidationError(f"Missing staff fields: {', '.join(missing)}.")
        return STAFF_CLASSES[role].from_dict(data)

    @staticmethod
    def id_prefix(role: StaffRole) -> str:
        return {StaffRole.DOCTOR: "D", StaffRole.NURSE: "N", StaffRole.RECEPTIONIST: "R"}[role]
