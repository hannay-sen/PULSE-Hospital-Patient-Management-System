"""Receptionist: patients, appointments, bills and payments (UC1, UC2, UC3, UC6)."""
from __future__ import annotations

from ..model import AppointmentStatus, ConflictError, StaffRole, ValidationError
from .console import money, when
from .menu import (RoleMenu, show_appointments, show_bill, show_patients, show_slots)


class ReceptionistMenu(RoleMenu):
    title = "Receptionist"

    def options(self):
        return [
            ("Register patient", self.register_patient),
            ("Search patients", self.search_patients),
            ("Update patient", self.update_patient),
            ("List all patients", self.list_patients),
            ("Deactivate patient record", self.deactivate_patient),
            ("Book appointment", self.book_appointment),
            ("Cancel appointment", self.cancel_appointment),
            ("Reschedule appointment", self.reschedule_appointment),
            ("View a patient's appointments", self.patient_appointments),
            ("Generate outpatient bill", self.outpatient_bill),
            ("Generate inpatient bill", self.inpatient_bill),
            ("Record payment", self.record_payment),
            ("View a patient's bills", self.patient_bills),
        ]

    # --- patients ----------------------------------------------------------
    def register_patient(self):
        c = self.console
        c.say("  (Leave a required field blank to cancel. Skip the ID to get the next free one.)")
        patient_id = c.ask_id("Patient ID", required=False)
        name = c.ask("Full name")
        dob = c.ask_date("Date of birth (YYYY-MM-DD)")
        contact = c.ask("Contact (phone or email)")
        patient = self.services.patients.register_patient(name, dob, contact, patient_id)
        c.success(f"Registered {patient.name} with patient ID {patient.id}.")

    def search_patients(self):
        term = self.console.ask("Name or patient ID")
        show_patients(self.console, self.services, self.services.patients.search_patients(term),
                      "No patient matches the search.")

    def update_patient(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        c.say(f"  Current: {patient.name}, {patient.contact}")
        name = c.ask("New name", required=False)
        contact = c.ask("New contact", required=False)
        updated = self.services.patients.update_patient(patient.id, name=name, contact=contact)
        c.success(f"Updated {updated.id}: {updated.name}, {updated.contact}.")

    def list_patients(self):
        show_patients(self.console, self.services, self.services.patients.list_all())

    def deactivate_patient(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        c.say("  An inactive patient cannot be booked, admitted or updated. "
              "Their records and bills are kept. This cannot be undone.")
        if c.confirm(f"Deactivate {patient.name} ({patient.id})?"):
            self.services.patients.deactivate_patient(patient.id)
            c.success(f"Patient {patient.id} is now Inactive.")

    # --- appointments -----------------------------------------------------
    def _show_doctors(self):
        doctors = self.services.staff.list_staff(StaffRole.DOCTOR)
        self.console.table(["Doctor ID", "Name", "Specialty"],
                           [[d.id, d.name, d.specialty] for d in doctors])

    def book_appointment(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        self._show_doctors()
        doctor_id = c.ask_id("Doctor ID")
        self.services.appointments.get_doctor(doctor_id)
        slot = c.ask_slot()
        while True:
            try:
                appt = self.services.appointments.book(patient.id, doctor_id, slot)
            except ConflictError as exc:
                c.error(str(exc))
                show_slots(c, exc.free_slots)
                if not exc.free_slots or not c.confirm("Pick another slot that day?"):
                    return
                slot = slot.replace(hour=c.ask_hour("Hour of a free slot"))
                continue
            c.success(f"Booked {appt.appointment_id}: {patient.name} with {doctor_id} at "
                      f"{when(appt.slot)} (Scheduled).")
            return

    def cancel_appointment(self):
        appt = self.services.appointments.cancel(self.console.ask_id("Appointment ID"))
        self.console.success(f"Appointment {appt.appointment_id} cancelled; the slot is free again.")

    def reschedule_appointment(self):
        c = self.console
        current = self.services.appointments.get(c.ask_id("Appointment ID"))
        show_appointments(c, self.services, [current])
        c.say("  Enter the new date and time:")
        slot = c.ask_slot()
        try:
            new = self.services.appointments.reschedule(current.appointment_id, slot)
        except ConflictError as exc:
            c.error(str(exc) + " The original appointment is unchanged.")
            show_slots(c, exc.free_slots)
            return
        c.success(f"Rescheduled: {current.appointment_id} cancelled, new appointment "
                  f"{new.appointment_id} at {when(new.slot)}.")

    def patient_appointments(self):
        appts = self.services.appointments.appointments_for_patient(self.console.ask_id("Patient ID"))
        show_appointments(self.console, self.services, appts)

    # --- billing ------------------------------------------------------------
    def _ask_pricing(self) -> str:
        choice = self.console.ask_choice("Pricing rule", [("1", "Standard"),
                                                          ("2", "Senior Discount (65+, 10% off)")])
        return {"1": "standard", "2": "senior"}[choice]

    def outpatient_bill(self):
        c = self.console
        patient = self.services.patients.get(c.ask_id("Patient ID"))
        billable = [a for a in self.services.appointments.appointments_for_patient(patient.id)
                    if a.status is not AppointmentStatus.CANCELLED]
        show_appointments(c, self.services, billable, "No appointments to link.")
        appointment_id = c.ask_id("Appointment ID to bill", required=False)
        bill = self.services.billing.generate_outpatient_bill(patient.id, appointment_id,
                                                              self._ask_pricing())
        c.success(f"Created bill {bill.bill_id}.")
        show_bill(c, bill)
        self._offer_payment(bill)

    def inpatient_bill(self):
        c = self.console
        pending = self.services.billing.discharged_unbilled_admissions()
        if not pending:
            c.say("  No discharged admissions are waiting for a bill.")
            return
        c.table(["Admission", "Patient", "Room", "Admitted", "Discharged"],
                [[a.admission_id, a.patient_id, a.room_number, when(a.admitted_at),
                  when(a.discharged_at)] for a in pending])
        admission_id = c.ask_id("Admission ID")
        charges = []
        c.say("  Add treatment charges (blank description to finish).")
        while True:
            description = c.ask("Charge description", required=False)
            if description is None:
                break
            amount = c.ask_money("Amount")
            if amount < 0:
                c.error("Treatment charge cannot be negative.")
                continue
            charges.append((description, amount))
        bill = self.services.billing.generate_inpatient_bill(admission_id, charges,
                                                             self._ask_pricing())
        c.success(f"Created bill {bill.bill_id}.")
        show_bill(c, bill)
        self._offer_payment(bill)

    def _offer_payment(self, bill):
        if bill.is_outstanding() and self.console.confirm("Record a payment now?"):
            self._pay(bill.bill_id)

    def _pay(self, bill_id: str):
        c = self.console
        while True:
            bill = self.services.billing.get_bill(bill_id)
            c.say(f"  Outstanding balance: {money(bill.get_balance())}")
            amount = c.ask_money("Payment amount")
            try:
                self.services.billing.record_payment(bill_id, amount)
            except ValidationError as exc:  # re-ask; the balance is unchanged (BR-07)
                c.error(f"{exc} Balance unchanged.")
                continue
            bill = self.services.billing.get_bill(bill_id)
            c.success(f"Payment recorded. New balance {money(bill.get_balance())} "
                      f"({bill.status.value.replace('_', ' ').title()}).")
            return

    def record_payment(self):
        self._pay(self.services.billing.get_bill(self.console.ask_id("Bill ID")).bill_id)

    def patient_bills(self):
        bills = self.services.billing.bills_for_patient(self.console.ask_id("Patient ID"))
        if not bills:
            self.console.say("  No bills for this patient.")
        for bill in bills:
            show_bill(self.console, bill)

