"""Nurse: medical history, admission, discharge and room status (UC5)."""
from __future__ import annotations

from ..model import StaffRole
from .console import Console, money, when
from .menu import RoleMenu, show_history


class NurseMenu(RoleMenu):
    def __init__(self, services, console: Console, nurse_id: str) -> None:
        super().__init__(services, console)
        self._nurse = services.staff.identify(nurse_id, StaffRole.NURSE)
        self.title = f"Nurse - {self._nurse.name} ({self._nurse.id})"

    @property
    def nurse_id(self) -> str:
        return self._nurse.id

    def options(self):
        return [
            ("View patient medical history", self.history),
            ("Admit patient", self.admit),
            ("Discharge patient", self.discharge),
            ("Update room status", self.room_status),
            ("View rooms", self.view_rooms),
            ("View current inpatients", self.inpatients),
        ]

    def history(self):
        patient = self.services.patients.get(self.console.ask_id("Patient ID"))
        self.console.say(f"  Medical history for {patient.name} ({patient.id})")
        show_history(self.console, self.services.records.history(patient.id))

    def _room_rows(self, rooms):
        return [[r.room_number, r.room_type, money(r.daily_rate), r.status.value.title()]
                for r in rooms]

    def admit(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        available = self.services.admissions.available_rooms()
        c.table(["Room", "Type", "Daily rate", "Status"], self._room_rows(available),
                "No rooms are available.")
        if not available:
            return
        admission = self.services.admissions.admit(patient.id, c.ask_id("Room number"))
        c.success(f"{patient.name} admitted to room {admission.room_number} "
                  f"(admission {admission.admission_id}).")

    def discharge(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        admission = self.services.admissions.discharge(patient.id)
        c.success(f"{patient.name} discharged from room {admission.room_number} after "
                  f"{admission.billable_days()} billable day(s). The room is available. "
                  f"Reception can now generate the inpatient bill.")

    def room_status(self):
        c = self.console
        room = c.ask_id("Room number")
        choice = c.ask_choice("New status", [("1", "Available"), ("2", "Maintenance")])
        updated = self.services.admissions.set_room_maintenance(room, on=choice == "2")
        c.success(f"Room {updated.room_number} is now {updated.status.value.title()}.")

    def view_rooms(self):
        self.console.table(["Room", "Type", "Daily rate", "Status"],
                           self._room_rows(self.services.admissions.rooms()))

    def inpatients(self):
        h = self.services.patients.hospital
        rows = [[a.admission_id, a.patient_id, h.find_patient(a.patient_id).name, a.room_number,
                 when(a.admitted_at)] for a in self.services.admissions.active_admissions()]
        self.console.table(["Admission", "Patient", "Name", "Room", "Admitted"], rows,
                           "No patients are currently admitted.")

