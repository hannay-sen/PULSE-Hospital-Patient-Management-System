"""Booking, conflicts, cancel, reschedule and completion (FR-04-07, FR-19, FR-20, BR-01-03, D4, D5)."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import Optional

from .. import config
from ..model import (Appointment, AppointmentStatus, ConflictError, Doctor, NotFoundError,
                     StateError, ValidationError)
from ..model.common import to_datetime
from .base import BaseService


class AppointmentService(BaseService):
    # --- validation helpers ----------------------------------------------
    def _require_doctor(self, doctor_id: str) -> Doctor:
        staff = self._hospital.find_staff(doctor_id)
        if not isinstance(staff, Doctor):
            raise NotFoundError(f"Doctor {doctor_id} not found.")
        return staff

    def _require_appointment(self, appointment_id: str) -> Appointment:
        appointment = self._hospital.find_appointment(appointment_id)
        if appointment is None:
            raise NotFoundError(f"Appointment {appointment_id} not found.")
        return appointment

    def _check_slot(self, slot) -> datetime:
        slot = to_datetime(slot, "Appointment time")
        if slot.minute or slot.second or slot.microsecond:
            raise ValidationError("Appointments start on the hour (e.g. 10:00).")
        if not config.OPEN_HOUR <= slot.hour < config.CLOSE_HOUR:
            raise ValidationError(f"Appointments run from {config.OPEN_HOUR}:00 to "
                                  f"{config.CLOSE_HOUR}:00 (last slot {config.CLOSE_HOUR - 1}:00).")
        if slot < self.now():
            raise ValidationError("Appointment time cannot be in the past.")
        return slot

    def _doctor_busy(self, doctor_id: str, slot: datetime) -> bool:
        return any(a.blocks_slot() and a.slot == slot
                   for a in self._hospital.appointments_for(doctor_id, slot.date()))

    def _patient_busy(self, patient_id: str, slot: datetime, ignore_id: Optional[str] = None) -> bool:
        return any(a.blocks_slot() and a.slot == slot and a.appointment_id != ignore_id
                   for a in self._hospital.appointments_for_patient(patient_id))

    def _validate_new_booking(self, patient_id: str, doctor_id: str, slot,
                              ignore_id: Optional[str] = None) -> datetime:
        self._require_patient(patient_id).require_active()        # BR-01, STD-01
        self._require_doctor(doctor_id)
        slot = self._check_slot(slot)
        if self._doctor_busy(doctor_id, slot):                    # BR-02
            free = self.available_slots(doctor_id, slot.date())
            raise ConflictError(f"Doctor {doctor_id} is already booked at "
                                f"{slot:%Y-%m-%d %H:%M}.", free)
        if self._patient_busy(patient_id, slot, ignore_id):       # D4
            raise ValidationError(f"Patient {patient_id} already has an appointment at "
                                  f"{slot:%Y-%m-%d %H:%M}.")
        return slot

    # --- queries ----------------------------------------------------------
    def available_slots(self, doctor_id: str, day: date) -> list[datetime]:
        self._require_doctor(doctor_id)
        now = self.now()
        slots = [datetime.combine(day, time(hour)) for hour in range(config.OPEN_HOUR,
                                                                     config.CLOSE_HOUR)]
        return [s for s in slots if s >= now and not self._doctor_busy(doctor_id, s)]

    def get_doctor(self, doctor_id: str) -> Doctor:
        return self._require_doctor(doctor_id)

    def get(self, appointment_id: str) -> Appointment:
        return self._require_appointment(appointment_id)

    def appointments_for_doctor(self, doctor_id: str, day: Optional[date] = None,
                                scheduled_only: bool = False) -> list[Appointment]:
        self._require_doctor(doctor_id)
        found = self._hospital.appointments_for(doctor_id, day)
        return [a for a in found if a.blocks_slot()] if scheduled_only else found

    def appointments_for_patient(self, patient_id: str) -> list[Appointment]:
        self._require_patient(patient_id)
        return self._hospital.appointments_for_patient(patient_id)

    # --- commands ---------------------------------------------------------
    def book(self, patient_id: str, doctor_id: str, slot) -> Appointment:
        slot = self._validate_new_booking(patient_id, doctor_id, slot)
        with self._transaction():
            appointment = Appointment(self._hospital.next_id("A", 4),
                                      self._hospital.find_patient(patient_id).id,
                                      self._hospital.find_staff(doctor_id).id, slot)
            self._hospital.add(appointment)
        return appointment

    def cancel(self, appointment_id: str) -> Appointment:
        with self._transaction():
            appointment = self._require_appointment(appointment_id)
            appointment.cancel()
        return self._require_appointment(appointment_id)

    def reschedule(self, appointment_id: str, new_slot, doctor_id: Optional[str] = None) -> Appointment:
        """Check the new slot first; the original is cancelled only if the new booking succeeds (D5)."""
        original = self._require_appointment(appointment_id)
        if original.status is not AppointmentStatus.SCHEDULED:
            raise StateError("Only a Scheduled appointment can be rescheduled.")
        doctor_id = doctor_id or original.doctor_id
        new_slot = to_datetime(new_slot, "New appointment time")
        if new_slot == original.slot and doctor_id == original.doctor_id:
            raise ValidationError("The new time is the same as the current one.")
        new_slot = self._validate_new_booking(original.patient_id, doctor_id, new_slot,
                                              ignore_id=original.appointment_id)
        with self._transaction():
            original = self._require_appointment(appointment_id)
            original.cancel()
            replacement = Appointment(self._hospital.next_id("A", 4), original.patient_id,
                                      self._hospital.find_staff(doctor_id).id, new_slot)
            self._hospital.add(replacement)
        return self._require_appointment(replacement.appointment_id)

    def complete(self, appointment_id: str, doctor_id: str) -> Appointment:
        appointment = self._require_appointment(appointment_id)
        if appointment.doctor_id != doctor_id:
            raise StateError("You can only complete your own appointments.")
        with self._transaction():
            self._require_appointment(appointment_id).complete()
        return self._require_appointment(appointment_id)
