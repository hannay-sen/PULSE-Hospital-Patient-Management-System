"""Administrator work: staff, departments and rooms (FR-03, FR-24, FR-25, D13)."""
from __future__ import annotations

from typing import Optional

from ..model import (Department, Doctor, NotFoundError, Nurse, Room, Staff, StaffRole, StateError,
                     ValidationError)
from ..model.common import require_text
from .base import BaseService
from .staff_factory import StaffFactory


class StaffService(BaseService):
    # --- staff --------------------------------------------------------------
    def _require_staff(self, staff_id: str) -> Staff:
        staff = self._hospital.find_staff(staff_id)
        if staff is None:
            raise NotFoundError(f"Staff member {staff_id} not found.")
        return staff

    def _require_department(self, department_id: str) -> Department:
        department = self._hospital.find_department(department_id)
        if department is None:
            raise NotFoundError(f"Department {department_id} not found.")
        return department

    def get_staff(self, staff_id: str) -> Staff:
        return self._require_staff(staff_id)

    def identify(self, staff_id: str, role: StaffRole) -> Staff:
        """Simulated identity selection for Doctor/Nurse menus (D3). Not authentication."""
        staff = self._hospital.find_staff(staff_id)
        if staff is None or staff.get_role() is not role:
            raise NotFoundError(f"No {role.value.lower()} with ID {staff_id}.")
        return staff

    def list_staff(self, role: Optional[StaffRole] = None) -> list[Staff]:
        return [s for s in self._hospital.staff_members() if role is None or s.get_role() is role]

    def create_staff(self, role: StaffRole, name: str, date_of_birth, contact: str,
                     department_id: str, shift: str, specialty: Optional[str] = None,
                     ward: Optional[str] = None) -> Staff:
        role = StaffRole(role)
        department = self._require_department(department_id)
        data = {"id": self._hospital.next_id(StaffFactory.id_prefix(role)), "name": name,
                "date_of_birth": date_of_birth, "contact": contact,
                "department_id": department.department_id, "shift": shift,
                "specialty": specialty, "ward": ward}
        staff = StaffFactory.create_staff(role, data)
        with self._transaction():
            self._hospital.add(staff)
            self._require_department(department.department_id).add_staff(staff.id)
        return staff

    def update_staff(self, staff_id: str, name: Optional[str] = None, contact: Optional[str] = None,
                     shift: Optional[str] = None, department_id: Optional[str] = None,
                     specialty: Optional[str] = None, ward: Optional[str] = None) -> Staff:
        self._require_staff(staff_id)
        if department_id:
            self._require_department(department_id)
        with self._transaction():
            staff = self._require_staff(staff_id)
            staff.update_details(name=name, contact=contact, shift=shift)
            if specialty is not None and isinstance(staff, Doctor):
                staff.set_specialty(specialty)
            if ward is not None and isinstance(staff, Nurse):
                staff.set_ward(ward)
            if department_id:
                new_dep = self._require_department(department_id)
                if new_dep.department_id != staff.department_id:
                    old = self._hospital.find_department(staff.department_id)
                    if old:
                        old.remove_staff(staff.id)
                    new_dep.add_staff(staff.id)
                    staff.move_to_department(new_dep.department_id)
        return self._require_staff(staff_id)

    def remove_staff(self, staff_id: str) -> None:
        staff = self._require_staff(staff_id)
        scheduled = [a for a in self._hospital.appointments_for(staff.id) if a.blocks_slot()]
        if scheduled:                                                         # UC7, D13
            raise StateError(f"{staff.name} still has {len(scheduled)} scheduled appointment(s); "
                             f"cancel or reschedule them first.")
        if any(a.doctor_id == staff.id for a in self._hospital.appointments()):
            # Keep history consistent: a doctor with past appointments stays on record.
            raise StateError(f"{staff.name} has appointment history and cannot be removed.")
        with self._transaction():
            staff = self._require_staff(staff_id)
            department = self._hospital.find_department(staff.department_id)
            if department:
                department.remove_staff(staff.id)
            self._hospital.remove(staff)

    # --- departments ----------------------------------------------------------
    def list_departments(self) -> list[Department]:
        return self._hospital.departments()

    def add_department(self, name: str) -> Department:
        name = require_text(name, "Department name")
        if any(d.name.lower() == name.lower() for d in self._hospital.departments()):
            raise ValidationError(f"A department named {name!r} already exists.")
        with self._transaction():
            department = Department(self._hospital.next_id("DEP", 2), name)
            self._hospital.add(department)
        return department

    def rename_department(self, department_id: str, name: str) -> Department:
        with self._transaction():
            self._require_department(department_id).rename(name)
        return self._require_department(department_id)

    def remove_department(self, department_id: str) -> None:
        department = self._require_department(department_id)
        if department.staff_ids:
            raise StateError(f"Department {department.name} still has {len(department.staff_ids)} "
                             f"staff member(s).")
        with self._transaction():
            self._hospital.remove(self._require_department(department_id))

    # --- rooms ----------------------------------------------------------------
    def _require_room(self, room_number: str) -> Room:
        room = self._hospital.find_room(room_number)
        if room is None:
            raise NotFoundError(f"Room {room_number} not found.")
        return room

    def list_rooms(self) -> list[Room]:
        return self._hospital.rooms()

    def add_room(self, room_number: str, room_type: str, daily_rate) -> Room:
        room = Room(require_text(room_number, "Room number").upper(), room_type, daily_rate)
        with self._transaction():
            self._hospital.add(room)
        return room

    def update_room(self, room_number: str, room_type: Optional[str] = None,
                    daily_rate=None) -> Room:
        with self._transaction():
            self._require_room(room_number).update(room_type=room_type, daily_rate=daily_rate)
        return self._require_room(room_number)

    def remove_room(self, room_number: str) -> None:
        room = self._require_room(room_number)
        if self._hospital.active_admission_in_room(room.room_number):
            raise StateError(f"Room {room.room_number} is occupied.")
        if any(a.room_number == room.room_number for a in self._hospital.admissions()):
            raise StateError(f"Room {room.room_number} has admission history and cannot be removed; "
                             f"set it to Maintenance instead.")
        with self._transaction():
            self._hospital.remove(self._require_room(room_number))
