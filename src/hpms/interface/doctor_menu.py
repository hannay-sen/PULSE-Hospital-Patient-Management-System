"""Doctor: assigned appointments, medical history, diagnoses, prescriptions (UC4)."""
from __future__ import annotations

from .console import Console
from .menu import RoleMenu, show_appointments, show_history


class DoctorMenu(RoleMenu):
    def __init__(self, services, console: Console, doctor_id: str) -> None:
        super().__init__(services, console)
        self._doctor = services.appointments.get_doctor(doctor_id)
        self.title = f"Doctor - {self._doctor.name} ({self._doctor.id})"

    @property
    def doctor_id(self) -> str:
        return self._doctor.id

    def options(self):
        return [
            ("Today's appointments", self.today),
            ("Appointments on a date", self.on_date),
            ("All my appointments", self.all_appointments),
            ("View patient medical history", self.history),
            ("Record diagnosis", self.diagnosis),
            ("Write prescription", self.prescription),
            ("Mark appointment completed", self.complete),
        ]

    def today(self):
        appts = self.services.appointments.appointments_for_doctor(
            self.doctor_id, self.services.appointments.today())
        show_appointments(self.console, self.services, appts, "No appointments today.")

    def on_date(self):
        day = self.console.ask_date()
        show_appointments(self.console, self.services,
                          self.services.appointments.appointments_for_doctor(self.doctor_id, day))

    def all_appointments(self):
        show_appointments(self.console, self.services,
                          self.services.appointments.appointments_for_doctor(self.doctor_id))

    def history(self):
        patient = self.services.patients.get(self.console.ask_id("Patient ID"))
        self.console.say(f"  Medical history for {patient.name} ({patient.id})")
        show_history(self.console, self.services.records.history(patient.id))

    def diagnosis(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        description = c.ask("Diagnosis")
        appointment_id = c.ask_id("Related appointment ID", required=False)
        self.services.records.record_diagnosis(self.doctor_id, patient.id, description,
                                               appointment_id)
        c.success(f"Diagnosis added to {patient.name}'s medical record.")

    def prescription(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        medication = c.ask("Medication")
        dosage = c.ask("Dosage (e.g. 500 mg)")
        instructions = c.ask("Instructions (e.g. twice daily after meals)")
        appointment_id = c.ask_id("Related appointment ID", required=False)
        self.services.records.write_prescription(self.doctor_id, patient.id, medication, dosage,
                                                 instructions, appointment_id)
        c.success(f"Prescription for {medication} added to {patient.name}'s medical record.")

    def complete(self):
        scheduled = self.services.appointments.appointments_for_doctor(self.doctor_id,
                                                                       scheduled_only=True)
        show_appointments(self.console, self.services, scheduled, "No scheduled appointments.")
        if not scheduled:
            return
        appt = self.services.appointments.complete(self.console.ask_id("Appointment ID"),
                                                   self.doctor_id)
        self.console.success(f"Appointment {appt.appointment_id} marked Completed.")
