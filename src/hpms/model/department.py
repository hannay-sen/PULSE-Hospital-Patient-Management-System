"""Department groups staff members (aggregation by staff ID)."""
from __future__ import annotations

from .common import require_text


class Department:
    def __init__(self, department_id: str, name: str, staff_ids: list[str] | None = None) -> None:
        self._department_id = require_text(department_id, "Department ID")
        self._name = require_text(name, "Department name")
        self._staff_ids: list[str] = list(dict.fromkeys(staff_ids or []))

    @property
    def department_id(self) -> str:
        return self._department_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def staff_ids(self) -> tuple[str, ...]:
        return tuple(self._staff_ids)

    def rename(self, name: str) -> None:
        self._name = require_text(name, "Department name")

    def add_staff(self, staff_id: str) -> None:
        if staff_id not in self._staff_ids:
            self._staff_ids.append(staff_id)

    def remove_staff(self, staff_id: str) -> None:
        if staff_id in self._staff_ids:
            self._staff_ids.remove(staff_id)

    def to_dict(self) -> dict:
        return {"department_id": self._department_id, "name": self._name,
                "staff_ids": list(self._staff_ids)}

    @classmethod
    def from_dict(cls, data: dict) -> "Department":
        return cls(data["department_id"], data["name"], data.get("staff_ids", []))
