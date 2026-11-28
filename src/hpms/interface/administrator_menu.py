"""Administrator: staff, departments, rooms and reports (UC7, UC8, UC9)."""
from __future__ import annotations

from ..model import Doctor, Nurse, StaffRole
from .console import money, when
from .menu import RoleMenu, SubMenu, show_appointments, show_patients


class AdministratorMenu(RoleMenu):
    title = "Administrator"

    def options(self):
        s, c = self.services, self.console
        return [
            ("Manage staff", SubMenu(s, c, "Manage staff", [
                ("List staff", self.list_staff),
                ("Add staff member", self.add_staff),
                ("Update staff member", self.update_staff),
                ("Remove staff member", self.remove_staff),
            ]).show),
            ("Manage departments", SubMenu(s, c, "Manage departments", [
                ("List departments", self.list_departments),
                ("Add department", self.add_department),
                ("Rename department", self.rename_department),
                ("Remove department", self.remove_department),
            ]).show),
            ("Manage rooms", SubMenu(s, c, "Manage rooms", [
                ("List rooms", self.list_rooms),
                ("Add room", self.add_room),
                ("Update room", self.update_room),
                ("Remove room", self.remove_room),
            ]).show),
            ("Reports", SubMenu(s, c, "Reports", [
                ("Unpaid bills", self.report_unpaid),
                ("Room occupancy", self.report_occupancy),
                ("Daily appointments", self.report_daily),
                ("Patients by doctor", self.report_by_doctor),
            ]).show),
        ]

    # --- staff ----------------------------------------------------------------
    def list_staff(self):
        rows = []
        for m in self.services.staff.list_staff():
            extra = m.specialty if isinstance(m, Doctor) else m.ward if isinstance(m, Nurse) else ""
            rows.append([m.id, m.name, m.get_role().value.title(), m.department_id, m.shift, extra,
                         "; ".join(m.get_duties())])
        self.console.table(["ID", "Name", "Role", "Dept", "Shift", "Specialty/Ward", "Duties"], rows)

    def add_staff(self):
        c = self.console
        role = {"1": StaffRole.DOCTOR, "2": StaffRole.NURSE, "3": StaffRole.RECEPTIONIST}[
            c.ask_choice("Role", [("1", "Doctor"), ("2", "Nurse"), ("3", "Receptionist")])]
        name = c.ask("Full name")
        dob = c.ask_date("Date of birth (YYYY-MM-DD)")
        contact = c.ask("Contact")
        self.list_departments()
        department = c.ask_id("Department ID")
        shift = c.ask("Shift (e.g. Day, Evening, Night)")
        specialty = c.ask("Specialty") if role is StaffRole.DOCTOR else None
        ward = c.ask("Ward") if role is StaffRole.NURSE else None
        member = self.services.staff.create_staff(role, name, dob, contact, department, shift,
                                                  specialty=specialty, ward=ward)
        c.success(f"Created {member.get_role().value.title()} {member.name} with ID {member.id}.")

    def update_staff(self):
        c = self.console
        member = self.services.staff.get_staff(c.ask_id("Staff ID"))
        c.say(f"  {member.name} | {member.contact} | {member.department_id} | {member.shift}")
        kwargs = {"name": c.ask("New name", required=False),
                  "contact": c.ask("New contact", required=False),
                  "shift": c.ask("New shift", required=False),
                  "department_id": c.ask_id("New department ID", required=False)}
        if isinstance(member, Doctor):
            kwargs["specialty"] = c.ask("New specialty", required=False)
        if isinstance(member, Nurse):
            kwargs["ward"] = c.ask("New ward", required=False)
        updated = self.services.staff.update_staff(member.id, **kwargs)
        c.success(f"Updated {updated.id}.")

    def remove_staff(self):
        c = self.console
        member = self.services.staff.get_staff(c.ask_id("Staff ID"))
        if c.confirm(f"Remove {member.name} ({member.id})?"):
            self.services.staff.remove_staff(member.id)
            c.success(f"Removed {member.id}.")

    # --- departments ------------------------------------------------------------
    def list_departments(self):
        self.console.table(["ID", "Name", "Staff"],
                           [[d.department_id, d.name, ", ".join(d.staff_ids) or "-"]
                            for d in self.services.staff.list_departments()])

    def add_department(self):
        d = self.services.staff.add_department(self.console.ask("Department name"))
        self.console.success(f"Created department {d.department_id} {d.name}.")

    def rename_department(self):
        dep_id = self.console.ask_id("Department ID")
        d = self.services.staff.rename_department(dep_id, self.console.ask("New name"))
        self.console.success(f"Department {d.department_id} is now {d.name}.")

    def remove_department(self):
        dep_id = self.console.ask_id("Department ID")
        self.services.staff.remove_department(dep_id)
        self.console.success(f"Removed department {dep_id}.")

    # --- rooms --------------------------------------------------------------------
    def list_rooms(self):
        self.console.table(["Room", "Type", "Daily rate", "Status"],
                           [[r.room_number, r.room_type, money(r.daily_rate), r.status.value.title()]
                            for r in self.services.staff.list_rooms()])

    def add_room(self):
        c = self.console
        room = self.services.staff.add_room(c.ask("Room number"), c.ask("Room type"),
                                            c.ask_money("Daily rate"))
        c.success(f"Added room {room.room_number} ({room.room_type}, {money(room.daily_rate)}/day).")

    def update_room(self):
        c = self.console
        number = c.ask_id("Room number")
        room = self.services.staff.update_room(number, c.ask("New room type", required=False),
                                               c.ask_money("New daily rate", required=False))
        c.success(f"Room {room.room_number}: {room.room_type}, {money(room.daily_rate)}/day.")

    def remove_room(self):
        number = self.console.ask_id("Room number")
        self.services.staff.remove_room(number)
        self.console.success(f"Removed room {number}.")

    # --- reports --------------------------------------------------------------------
    def report_unpaid(self):
        bills = self.services.reports.unpaid_bills()
        h = self.services.patients.hospital
        self.console.table(["Bill", "Patient", "Name", "Total", "Balance", "Status"],
                           [[b.bill_id, b.patient_id, h.find_patient(b.patient_id).name,
                             money(b.final_amount), money(b.get_balance()),
                             b.status.value.replace("_", " ").title()] for b in bills],
                           "No unpaid bills.")
        if bills:
            self.console.say(f"  Total outstanding: {money(self.services.reports.total_outstanding())}")

    def report_occupancy(self):
        rows = self.services.reports.room_occupancy()
        self.console.table(["Room", "Type", "Status", "Patient", "Since"],
                           [[r.room.room_number, r.room.room_type, r.room.status.value.title(),
                             f"{r.patient.id} {r.patient.name}" if r.patient else "-",
                             when(r.admission.admitted_at) if r.admission else "-"] for r in rows])
        occupied = sum(1 for r in rows if r.admission)
        self.console.say(f"  {occupied} of {len(rows)} rooms occupied.")

    def report_daily(self):
        day = self.console.ask_date()
        show_appointments(self.console, self.services, self.services.reports.daily_appointments(day),
                          f"No appointments on {day.isoformat()}.")

    def report_by_doctor(self):
        c = self.console
        c.table(["Doctor ID", "Name", "Specialty"],
                [[d.id, d.name, d.specialty] for d in self.services.staff.list_staff(StaffRole.DOCTOR)])
        doctor = self.services.appointments.get_doctor(c.ask_id("Doctor ID"))
        patients = self.services.reports.patients_by_doctor(doctor.id)
        c.say(f"  {doctor.name} ({doctor.specialty}) - {len(patients)} patient(s)")
        show_patients(c, self.services, patients, "No patients with this doctor yet.")
