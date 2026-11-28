"""Outpatient and inpatient bills, pricing rules and payments (FR-13-16, BR-05-07, D8, D9)."""
from __future__ import annotations

from typing import Iterable, Optional

from .. import config
from ..model import (AppointmentStatus, Bill, InpatientBill, NotFoundError, OutpatientBill,
                     Payment, SeniorDiscountPricing, StateError, ValidationError, pricing_from_name)
from .base import BaseService


class BillingService(BaseService):
    def _pricing_for(self, pricing_type: str, patient):
        pricing = pricing_from_name(pricing_type)
        if isinstance(pricing, SeniorDiscountPricing) and not pricing.is_eligible(patient, self.today()):
            raise ValidationError(f"Senior discount requires age {pricing.AGE_THRESHOLD}+; "
                                  f"patient {patient.id} is {patient.get_age(self.today())}.")
        return pricing

    def _require_bill(self, bill_id: str) -> Bill:
        bill = self._hospital.find_bill(bill_id)
        if bill is None:
            raise NotFoundError(f"Bill {bill_id} not found.")
        return bill

    def generate_outpatient_bill(self, patient_id: str, appointment_id: Optional[str] = None,
                                 pricing_type: str = "standard") -> OutpatientBill:
        patient = self._require_patient(patient_id)
        if appointment_id:
            appointment = self._hospital.find_appointment(appointment_id)
            if appointment is None or appointment.patient_id != patient.id:
                raise NotFoundError(f"Appointment {appointment_id} not found for patient {patient.id}.")
            if appointment.status is AppointmentStatus.CANCELLED:
                raise StateError("A cancelled appointment cannot be billed.")
            appointment_id = appointment.appointment_id
            if any(isinstance(b, OutpatientBill) and b.appointment_id == appointment_id
                   for b in self._hospital.bills()):
                raise StateError(f"Appointment {appointment_id} has already been billed.")
        pricing = self._pricing_for(pricing_type, patient)
        with self._transaction():
            bill = OutpatientBill(self._hospital.next_id("B", 4), patient.id, pricing,
                                  config.CONSULTATION_FEE, appointment_id)
            bill.finalize(patient, self.today())
            self._hospital.add(bill)
        return bill

    def discharged_unbilled_admissions(self):
        billed = {b.admission.admission_id for b in self._hospital.bills()
                  if isinstance(b, InpatientBill)}
        return [a for a in self._hospital.admissions()
                if not a.is_active() and a.admission_id not in billed]

    def generate_inpatient_bill(self, admission_id: str,
                                charges: Iterable[tuple[str, object]] = (),
                                pricing_type: str = "standard") -> InpatientBill:
        admission = self._hospital.find_admission(admission_id)
        if admission is None:
            raise NotFoundError(f"Admission {admission_id} not found.")
        if admission.is_active():
            raise StateError("Patient must be discharged first.")
        if admission not in self.discharged_unbilled_admissions():
            raise StateError(f"Admission {admission.admission_id} has already been billed.")
        patient = self._require_patient(admission.patient_id)
        room = self._hospital.find_room(admission.room_number)
        if room is None:
            raise NotFoundError(f"Room {admission.room_number} no longer exists.")
        pricing = self._pricing_for(pricing_type, patient)
        bill = InpatientBill(self._hospital.next_id("B", 4), patient.id, pricing, admission,
                             room.daily_rate)
        for description, amount in charges:
            bill.add_treatment_charge(description, amount)        # validates before anything is saved
        with self._transaction():
            bill.finalize(patient, self.today())
            self._hospital.add(bill)
        return bill

    def record_payment(self, bill_id: str, amount) -> Payment:
        with self._transaction():
            payment = self._require_bill(bill_id).add_payment(amount, self.now())
        return payment

    def get_bill(self, bill_id: str) -> Bill:
        return self._require_bill(bill_id)

    def bills_for_patient(self, patient_id: str) -> list[Bill]:
        return self._hospital.bills_for_patient(self._require_patient(patient_id).id)
