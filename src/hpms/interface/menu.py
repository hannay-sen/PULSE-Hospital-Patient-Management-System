"""Menu base classes and display helpers shared by the role menus."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Callable, Iterable

from ..model import (Appointment, Bill, ConflictError, Diagnosis, HPMSError, InpatientBill,
                     OutpatientBill, Patient)
from ..services import Services
from .console import Console, InputCancelled, money, when

MenuOption = tuple[str, Callable[[], None]]


class RoleMenu(ABC):
    """A numbered menu loop. Each command validates input, calls a service, shows the result."""

    title: str = ""

    def __init__(self, services: Services, console: Console) -> None:
        self.services = services
        self.console = console

    @abstractmethod
    def options(self) -> list[MenuOption]:
        """(label, handler) pairs, numbered from 1. 0 is always Back."""

    def show(self) -> None:
        while True:
            self.console.heading(self.title)
            opts = self.options()
            for number, (label, _) in enumerate(opts, start=1):
                self.console.say(f"  [{number}] {label}")
            self.console.say("  [0] Back")
            try:
                choice = self.console.ask("Choose")
            except InputCancelled:
                continue
            if choice == "0":
                return
            if not choice.isdigit() or not 1 <= int(choice) <= len(opts):
                self.console.error("Please choose a number from the menu.")
                continue
            self.run(opts[int(choice) - 1][1])

    def run(self, handler: Callable[[], None]) -> None:
        try:
            handler()
        except InputCancelled:
            self.console.say("  Cancelled.")
        except ConflictError as exc:
            self.console.error(str(exc))
        except HPMSError as exc:
            self.console.error(str(exc))


class SubMenu(RoleMenu):
    """A titled group of options inside a role menu (used by the administrator)."""

    def __init__(self, services: Services, console: Console, title: str,
                 options: list[MenuOption]) -> None:
        super().__init__(services, console)
        self.title = title
        self._options = options

    def options(self) -> list[MenuOption]:
        return self._options


# --- shared display helpers --------------------------------------------------
def show_patients(console: Console, services: Services, patients: Iterable[Patient],
                  empty: str = "No patients.") -> None:
    h = services.patients.hospital
    console.table(["ID", "Name", "Date of birth", "Contact", "Status"],
                  [[p.id, p.name, p.date_of_birth.isoformat(), p.contact,
                    h.patient_status(p.id).value.title()] for p in patients], empty)


def show_appointments(console: Console, services: Services, appointments: Iterable[Appointment],
                      empty: str = "No appointments.") -> None:
    h = services.patients.hospital
    rows = []
    for a in appointments:
        patient, doctor = h.find_patient(a.patient_id), h.find_staff(a.doctor_id)
        rows.append([a.appointment_id, when(a.slot), f"{a.patient_id} {patient.name if patient else ''}",
                     f"{a.doctor_id} {doctor.name if doctor else ''}", a.status.value.title()])
    console.table(["ID", "Time", "Patient", "Doctor", "Status"], rows, empty)


def show_slots(console: Console, slots) -> None:
    if slots:
        console.say("  Free slots that day: " + ", ".join(s.strftime("%H:%M") for s in slots))
    else:
        console.say("  The doctor has no free slots left that day.")


def show_history(console: Console, entries) -> None:
    rows = []
    for e in entries:
        if isinstance(e, Diagnosis):
            rows.append([when(e.recorded_at), "Diagnosis", e.description, e.doctor_id,
                         e.appointment_id or "-"])
        else:
            rows.append([when(e.recorded_at), "Prescription",
                         f"{e.medication} {e.dosage} - {e.instructions}", e.doctor_id,
                         e.appointment_id or "-"])
    console.table(["Recorded", "Type", "Details", "Doctor", "Visit"], rows,
                  "No medical history recorded.")


def show_bill(console: Console, bill: Bill) -> None:
    kind = "Inpatient" if isinstance(bill, InpatientBill) else "Outpatient"
    console.say(f"  Bill {bill.bill_id} ({kind}) for patient {bill.patient_id} - "
                f"{bill.status.value.replace('_', ' ').title()}")
    if isinstance(bill, OutpatientBill):
        visit = f" (appointment {bill.appointment_id})" if bill.appointment_id else ""
        console.say(f"    Consultation fee{visit}: {money(bill.consultation_fee)}")
    else:
        adm = bill.admission
        days = adm.billable_days()
        console.say(f"    Room {adm.room_number}: {money(bill.daily_rate)} x {days} day(s) = "
                    f"{money(bill.room_charge())}")
        console.say(f"    Stay: {when(adm.admitted_at)} to {when(adm.discharged_at)}")
        for c in bill.treatment_charges:
            console.say(f"    {c.description}: {money(c.amount)}")
    console.say(f"    Base charge: {money(bill.base_amount)}")
    if bill.discount_rate:
        console.say(f"    {bill.pricing.label} ({bill.discount_rate * 100:.0f}% off)")
    console.say(f"    Total: {money(bill.final_amount)}    Paid: "
                f"{money(sum((p.amount for p in bill.payments), 0))}    "
                f"Balance: {money(bill.get_balance())}")
