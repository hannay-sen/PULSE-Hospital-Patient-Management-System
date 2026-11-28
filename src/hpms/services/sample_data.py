"""Fictional reference data, loaded only when no data file exists yet."""
from __future__ import annotations

from ..model import Department, Hospital, Patient, Room, StaffRole
from .staff_factory import StaffFactory


def build_sample_hospital() -> Hospital:
    h = Hospital()
    departments = [("DEP01", "General Medicine"), ("DEP02", "Pediatrics"), ("DEP03", "Cardiology"),
                   ("DEP04", "Front Desk")]
    for dep_id, name in departments:
        h.add(Department(dep_id, name))

    staff = [
        (StaffRole.DOCTOR, "D001", "Dr. Maya Lin", "1980-04-12", "555-0101", "DEP01", "Day",
         {"specialty": "General Practice"}),
        (StaffRole.DOCTOR, "D002", "Dr. Omar Haddad", "1975-09-30", "555-0102", "DEP03", "Day",
         {"specialty": "Cardiology"}),
        (StaffRole.DOCTOR, "D003", "Dr. Priya Raman", "1986-01-22", "555-0103", "DEP02", "Evening",
         {"specialty": "Pediatrics"}),
        (StaffRole.NURSE, "N001", "Grace Kim", "1990-06-05", "555-0201", "DEP01", "Day",
         {"ward": "Ward A"}),
        (StaffRole.NURSE, "N002", "Luis Ortega", "1988-11-17", "555-0202", "DEP03", "Night",
         {"ward": "Ward B"}),
        (StaffRole.RECEPTIONIST, "R001", "Ana Silva", "1995-03-08", "555-0301", "DEP04", "Day", {}),
    ]
    for role, sid, name, dob, contact, dep, shift, extra in staff:
        member = StaffFactory.create_staff(role, {"id": sid, "name": name, "date_of_birth": dob,
                                                  "contact": contact, "department_id": dep,
                                                  "shift": shift, **extra})
        h.add(member)
        h.find_department(dep).add_staff(sid)

    for number, kind, rate in [("101", "General Ward", "150.00"), ("102", "General Ward", "150.00"),
                               ("201", "Private", "300.00"), ("301", "ICU", "800.00")]:
        h.add(Room(number, kind, rate))

    for pid, name, dob, contact in [("P001", "John Carter", "1955-02-14", "555-1001"),
                                    ("P002", "Emily Nguyen", "1992-07-21", "555-1002"),
                                    ("P003", "Samuel Okafor", "2015-10-03", "555-1003")]:
        h.add(Patient(pid, name, dob, contact))
    return h
