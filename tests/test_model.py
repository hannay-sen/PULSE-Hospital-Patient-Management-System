"""Domain classes: abstraction, inheritance, polymorphism, encapsulation (NFR-05, NFR-06)."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from src.hpms.model import (Admission, Appointment, AppointmentStatus, Bill, BillStatus, Doctor,
                            InpatientBill, Nurse, OutpatientBill, Patient, Person,
                            PricingStrategy, Receptionist, Room, RoomStatus, SeniorDiscountPricing,
                            Staff, StandardPricing, StateError, ValidationError)


def test_abstract_classes_cannot_be_instantiated():
    for cls in (Person, Staff, Bill, PricingStrategy):
        with pytest.raises(TypeError):
            cls()  # type: ignore[abstract]


def test_inheritance_tree():
    assert issubclass(Patient, Person) and issubclass(Staff, Person)
    assert all(issubclass(c, Staff) for c in (Doctor, Nurse, Receptionist))
    assert issubclass(OutpatientBill, Bill) and issubclass(InpatientBill, Bill)


def test_get_duties_is_polymorphic():
    args = ("X1", "Test", "1980-01-01", "555", "DEP01", "Day")
    duties = {Doctor(*args, "GP").get_duties()[0], Nurse(*args, "Ward A").get_duties()[0],
              Receptionist(*args).get_duties()[0]}
    assert len(duties) == 3


def test_person_validation_and_age():
    with pytest.raises(ValidationError):
        Patient("P9", "  ", "1990-01-01", "555")
    with pytest.raises(ValidationError):
        Patient("P9", "Ann", "2999-01-01", "555")
    with pytest.raises(ValidationError):
        Patient("P9", "Ann", "01/02/1990", "555")
    p = Patient("P9", "Ann", "1961-12-02", "555")
    assert p.get_age(date(2026, 12, 1)) == 64
    assert p.get_age(date(2026, 12, 2)) == 65


def test_medical_record_is_encapsulated():
    p = Patient("P9", "Ann", "1990-01-01", "555")
    record = p.get_medical_record()
    assert record.patient_id == "P9"
    history = record.get_history()
    history.append("junk")                                  # a copy: the record is unchanged
    assert record.get_history() == []
    assert isinstance(record.diagnoses, tuple)


def test_appointment_states():
    a = Appointment("A1", "P1", "D1", datetime(2026, 12, 1, 10))
    assert a.blocks_slot()
    a.complete()
    assert a.status is AppointmentStatus.COMPLETED and not a.blocks_slot()
    with pytest.raises(StateError):
        a.cancel()
    with pytest.raises(ValidationError):
        Appointment("A2", "P1", "D1", datetime(2026, 12, 1, 10, 30))


def test_room_state_machine():
    room = Room("101", "Ward", "150")
    room.occupy()
    with pytest.raises(StateError):
        room.occupy()
    with pytest.raises(StateError):
        room.set_maintenance(True)                           # D10: occupied cannot be changed
    room.release()
    room.set_maintenance(True)
    assert room.status is RoomStatus.MAINTENANCE
    with pytest.raises(StateError):
        room.occupy()
    with pytest.raises(ValidationError):
        Room("102", "Ward", "-5")


@pytest.mark.parametrize("hours,days", [(0, 1), (5, 1), (24, 1), (25, 2), (72, 3)])
def test_billable_days(hours, days):
    start = datetime(2026, 12, 1, 8)
    adm = Admission("ADM1", "P1", "101", start)
    adm.close(start + timedelta(hours=hours))
    assert adm.billable_days() == days


def test_strategy_pattern_pricing():
    senior = Patient("P1", "Old", "1950-01-01", "555")
    young = Patient("P2", "Young", "2000-01-01", "555")
    today = date(2026, 12, 1)
    assert StandardPricing().apply(Decimal("100"), senior, today) == Decimal("100.00")
    assert SeniorDiscountPricing().apply(Decimal("100"), senior, today) == Decimal("90.00")
    assert SeniorDiscountPricing().apply(Decimal("100"), young, today) == Decimal("100.00")


def test_bill_payment_rules():
    p = Patient("P1", "Ann", "1990-01-01", "555")
    bill = OutpatientBill("B1", "P1", StandardPricing(), "100")
    with pytest.raises(StateError):
        bill.add_payment("10")                               # not finalized yet
    bill.finalize(p, date(2026, 12, 1))
    assert bill.get_balance() == Decimal("100.00") and bill.status is BillStatus.UNPAID
    for bad in ("-5", "0", "100.01", "abc"):
        with pytest.raises(ValidationError):
            bill.add_payment(bad)
        assert bill.get_balance() == Decimal("100.00")       # unchanged after rejection
    bill.add_payment("40")
    assert bill.status is BillStatus.PARTIALLY_PAID and bill.get_balance() == Decimal("60.00")
    bill.add_payment("60")
    assert bill.status is BillStatus.PAID
    with pytest.raises(StateError):
        bill.add_payment("1")


def test_inpatient_bill_formula():
    p = Patient("P1", "Ann", "1990-01-01", "555")
    adm = Admission("ADM1", "P1", "101", datetime(2026, 12, 1, 8))
    bill = InpatientBill("B1", "P1", StandardPricing(), adm, "150")
    with pytest.raises(StateError):
        bill.calculate_base_charge()                         # still admitted
    adm.close(datetime(2026, 12, 3, 8))
    bill.add_treatment_charge("X-ray", "80")
    with pytest.raises(ValidationError):
        bill.add_treatment_charge("Refund", "-10")
    bill.finalize(p, date(2026, 12, 3))
    assert bill.final_amount == Decimal("380.00")            # 150 x 2 + 80 (BR-05)
    with pytest.raises(StateError):
        bill.add_treatment_charge("Late", "5")
