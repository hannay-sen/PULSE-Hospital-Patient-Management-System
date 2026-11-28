"""Business rules through the service layer, one group per functional requirement."""
from datetime import date, datetime
from decimal import Decimal

import pytest

from src.hpms.model import (AppointmentStatus, PatientStatus, BillStatus, ConflictError, Doctor,
                            DuplicateIdError, Nurse, NotFoundError, Receptionist, RoomStatus,
                            StaffRole, StateError, ValidationError)
from src.hpms.services import StaffFactory


# --- FR-01, FR-02, FR-18: patients ---------------------------------------------
def test_register_patient_assigns_unique_id(services):
    a = services.patients.register_patient("Lena Park", "1999-05-05", "555-2000")
    b = services.patients.register_patient("Lena Park", "1999-05-05", "555-2000")
    assert a.id == "P004" and b.id == "P005"


def test_register_rejects_missing_fields(services):
    with pytest.raises(ValidationError):
        services.patients.register_patient("", "1999-05-05", "555")
    assert len(services.patients.list_all()) == 3


def test_search_by_id_and_name(services):
    assert [p.id for p in services.patients.search_patients("p002")] == ["P002"]
    assert [p.id for p in services.patients.search_patients("carter")] == ["P001"]
    assert services.patients.search_patients("nobody") == []
    with pytest.raises(ValidationError):
        services.patients.search_patients("  ")


def test_register_with_entered_id(services):
    p = services.patients.register_patient("Kai Lee", "2001-01-01", "555", patient_id="pt-77")
    assert p.id == "PT-77"
    with pytest.raises(DuplicateIdError):
        services.patients.register_patient("Kai Lee", "2001-01-01", "555", patient_id="P001")
    with pytest.raises(DuplicateIdError):
        services.patients.register_patient("Kai Lee", "2001-01-01", "555", patient_id="D001")
    with pytest.raises(ValidationError):
        services.patients.register_patient("Kai Lee", "2001-01-01", "555", patient_id="bad id!")


# --- STD-01: patient states ---------------------------------------------------------
def test_patient_status_follows_admission(services, clock):
    assert services.patients.status("P002") is PatientStatus.OUTPATIENT
    services.admissions.admit("P002", "101")
    assert services.patients.status("P002") is PatientStatus.INPATIENT
    with pytest.raises(StateError):
        services.patients.deactivate_patient("P002")               # only from Outpatient
    clock.now = datetime(2026, 12, 2, 8)
    services.admissions.discharge("P002")
    assert services.patients.status("P002") is PatientStatus.OUTPATIENT


def test_deactivated_patient_is_final(services, slot, repo):
    a = services.appointments.book("P003", "D003", slot(10))
    with pytest.raises(StateError):
        services.patients.deactivate_patient("P003")               # has a Scheduled visit
    services.appointments.cancel(a.appointment_id)
    services.patients.deactivate_patient("P003")
    assert services.patients.status("P003") is PatientStatus.INACTIVE
    for action in (lambda: services.appointments.book("P003", "D003", slot(11)),
                   lambda: services.admissions.admit("P003", "101"),
                   lambda: services.patients.update_patient("P003", contact="x"),
                   lambda: services.patients.deactivate_patient("P003")):
        with pytest.raises(StateError):
            action()
    assert repo.load().patient_status("P003") is PatientStatus.INACTIVE
    services.billing.generate_outpatient_bill("P003")              # old visits can still be billed


def test_update_patient(services):
    services.patients.update_patient("P002", contact="emily@example.com")
    assert services.patients.get("P002").contact == "emily@example.com"


def test_duplicate_ids_rejected(services, hospital):
    from src.hpms.model import Patient
    with pytest.raises(DuplicateIdError):
        hospital.add(Patient("P001", "Copy", "1990-01-01", "555"))
    with pytest.raises(DuplicateIdError):
        hospital.add(Patient("D001", "Clash with doctor", "1990-01-01", "555"))


# --- FR-03: StaffFactory --------------------------------------------------------
def test_staff_factory_creates_by_role():
    base = {"id": "X1", "name": "A", "date_of_birth": "1980-01-01", "contact": "1",
            "department_id": "DEP01", "shift": "Day"}
    assert isinstance(StaffFactory.create_staff(StaffRole.DOCTOR, {**base, "specialty": "GP"}), Doctor)
    assert isinstance(StaffFactory.create_staff(StaffRole.NURSE, {**base, "ward": "A"}), Nurse)
    assert isinstance(StaffFactory.create_staff(StaffRole.RECEPTIONIST, base), Receptionist)
    with pytest.raises(ValidationError):
        StaffFactory.create_staff(StaffRole.DOCTOR, base)          # doctor needs a specialty


def test_create_staff_adds_to_department(services):
    nurse = services.staff.create_staff(StaffRole.NURSE, "Tom Reyes", "1993-02-02", "555",
                                        "DEP02", "Night", ward="Ward C")
    assert nurse.id == "N003"
    assert "N003" in services.patients.hospital.find_department("DEP02").staff_ids


# --- FR-04, FR-05: booking and conflicts -------------------------------------------
def test_book_appointment_is_scheduled(services, slot):
    appt = services.appointments.book("P001", "D001", slot(10))
    assert appt.status is AppointmentStatus.SCHEDULED


def test_booking_requires_registered_patient_and_doctor(services, slot):
    with pytest.raises(NotFoundError):
        services.appointments.book("P999", "D001", slot(10))       # BR-01
    with pytest.raises(NotFoundError):
        services.appointments.book("P001", "N001", slot(10))       # a nurse is not a doctor


def test_conflict_rejected_with_free_slots(services, slot):
    services.appointments.book("P001", "D001", slot(10))
    with pytest.raises(ConflictError) as err:
        services.appointments.book("P002", "D001", slot(10))
    assert slot(10) not in err.value.free_slots and slot(11) in err.value.free_slots
    assert len(services.appointments.appointments_for_doctor("D001")) == 1   # never stored twice


def test_patient_cannot_double_book(services, slot):
    services.appointments.book("P001", "D001", slot(10))
    with pytest.raises(ValidationError):
        services.appointments.book("P001", "D002", slot(10))


@pytest.mark.parametrize("bad", [datetime(2026, 12, 1, 8), datetime(2026, 12, 1, 17),
                                 datetime(2026, 11, 30, 10), datetime(2026, 12, 1, 10, 30)])
def test_invalid_slots(services, bad):
    with pytest.raises(ValidationError):
        services.appointments.book("P001", "D001", bad)


# --- FR-06, FR-19, FR-20: cancel, reschedule, complete ------------------------------
def test_cancel_frees_slot(services, slot):
    a = services.appointments.book("P001", "D001", slot(10))
    services.appointments.cancel(a.appointment_id)
    assert services.appointments.get(a.appointment_id).status is AppointmentStatus.CANCELLED
    services.appointments.book("P002", "D001", slot(10))           # slot is free again


def test_failed_reschedule_keeps_original(services, slot):
    a = services.appointments.book("P001", "D001", slot(10))
    services.appointments.book("P002", "D001", slot(11))
    with pytest.raises(ConflictError):
        services.appointments.reschedule(a.appointment_id, slot(11))
    assert services.appointments.get(a.appointment_id).status is AppointmentStatus.SCHEDULED


def test_successful_reschedule(services, slot):
    a = services.appointments.book("P001", "D001", slot(10))
    new = services.appointments.reschedule(a.appointment_id, slot(14))
    assert services.appointments.get(a.appointment_id).status is AppointmentStatus.CANCELLED
    assert new.slot == slot(14) and new.status is AppointmentStatus.SCHEDULED


def test_complete_own_appointment_only(services, slot):
    a = services.appointments.book("P001", "D001", slot(10))
    with pytest.raises(StateError):
        services.appointments.complete(a.appointment_id, "D002")
    services.appointments.complete(a.appointment_id, "D001")
    services.appointments.book("P002", "D001", slot(10))           # Completed never blocks (D4)


# --- FR-07 to FR-10: doctor's appointments and medical records -------------------------
def test_doctor_views_assigned_appointments(services, slot):
    services.appointments.book("P001", "D001", slot(10))
    services.appointments.book("P002", "D002", slot(10))
    mine = services.appointments.appointments_for_doctor("D001", date(2026, 12, 1))
    assert [a.patient_id for a in mine] == ["P001"]


def test_record_diagnosis_and_prescription(services, slot, clock):
    a = services.appointments.book("P001", "D001", slot(10))
    clock.now = slot(10)
    services.records.record_diagnosis("D001", "P001", "Hypertension", a.appointment_id)
    services.records.write_prescription("D001", "P001", "Lisinopril", "10 mg", "Once daily")
    history = services.records.history("P001")
    assert [type(e).__name__ for e in history] == ["Diagnosis", "Prescription"]
    assert history[0].doctor_id == "D001" and history[0].appointment_id == a.appointment_id
    assert history[0].recorded_at == slot(10)


def test_only_doctors_record_and_details_required(services):
    with pytest.raises(NotFoundError):
        services.records.record_diagnosis("N001", "P001", "Flu")   # BR-08
    with pytest.raises(ValidationError):
        services.records.write_prescription("D001", "P001", "Aspirin", "", "Daily")
    assert services.records.history("P001") == []


def test_visit_must_belong_to_doctor_and_patient(services, slot):
    a = services.appointments.book("P001", "D001", slot(10))
    with pytest.raises(ValidationError):
        services.records.record_diagnosis("D002", "P001", "Flu", a.appointment_id)


# --- FR-11, FR-12, FR-26: admissions and rooms ---------------------------------------
def test_admit_and_discharge(services, clock):
    adm = services.admissions.admit("P002", "101")
    room = services.patients.hospital.find_room("101")
    assert room.status is RoomStatus.OCCUPIED
    clock.now = datetime(2026, 12, 2, 10)
    closed = services.admissions.discharge("P002")
    assert closed.admission_id == adm.admission_id and not closed.is_active()
    assert room.status is RoomStatus.AVAILABLE


def test_admission_rules(services):
    services.admissions.admit("P001", "101")
    with pytest.raises(StateError):
        services.admissions.admit("P002", "101")                   # occupied (BR-04)
    with pytest.raises(StateError):
        services.admissions.admit("P001", "102")                   # already admitted (D6)
    with pytest.raises(NotFoundError):
        services.admissions.admit("P999", "102")                   # BR-01
    with pytest.raises(StateError):
        services.admissions.discharge("P002")                      # not admitted


def test_nurse_room_status(services):
    services.admissions.set_room_maintenance("102", True)
    with pytest.raises(StateError):
        services.admissions.admit("P001", "102")
    services.admissions.set_room_maintenance("102", False)
    services.admissions.admit("P001", "102")
    with pytest.raises(StateError):
        services.admissions.set_room_maintenance("102", False)     # occupied: hands off


# --- FR-13 to FR-16: billing ------------------------------------------------------------
def test_outpatient_bill(services, slot):
    a = services.appointments.book("P002", "D001", slot(10))
    bill = services.billing.generate_outpatient_bill("P002", a.appointment_id)
    assert bill.final_amount == Decimal("100.00") and bill.status is BillStatus.UNPAID
    with pytest.raises(StateError):
        services.billing.generate_outpatient_bill("P002", a.appointment_id)   # billed once


def test_senior_discount_only_for_seniors(services):
    bill = services.billing.generate_outpatient_bill("P001", pricing_type="senior")   # born 1955
    assert bill.final_amount == Decimal("90.00")
    with pytest.raises(ValidationError):
        services.billing.generate_outpatient_bill("P002", pricing_type="senior")


def test_inpatient_bill_after_discharge(services, clock):
    adm = services.admissions.admit("P002", "201")                 # 300/day
    with pytest.raises(StateError):
        services.billing.generate_inpatient_bill(adm.admission_id)
    clock.now = datetime(2026, 12, 3, 20)                          # 2.5 days -> 3 billable
    services.admissions.discharge("P002")
    bill = services.billing.generate_inpatient_bill(adm.admission_id, [("MRI", "250.50")])
    assert bill.final_amount == Decimal("1150.50")
    assert services.billing.discharged_unbilled_admissions() == []


def test_bad_charge_saves_nothing(services, clock):
    adm = services.admissions.admit("P002", "101")
    clock.now = datetime(2026, 12, 2, 8)
    services.admissions.discharge("P002")
    with pytest.raises(ValidationError):
        services.billing.generate_inpatient_bill(adm.admission_id, [("Oops", "-1")])
    assert services.patients.hospital.bills() == []


def test_record_payment(services, repo):
    bill = services.billing.generate_outpatient_bill("P002")
    with pytest.raises(ValidationError):
        services.billing.record_payment(bill.bill_id, "-10")
    with pytest.raises(ValidationError):
        services.billing.record_payment(bill.bill_id, "150")
    services.billing.record_payment(bill.bill_id, "30")
    assert repo.load().find_bill(bill.bill_id).get_balance() == Decimal("70.00")   # saved


# --- FR-21 to FR-23: reports -----------------------------------------------------------
def test_reports(services, slot):
    services.billing.generate_outpatient_bill("P002")
    paid = services.billing.generate_outpatient_bill("P003")
    services.billing.record_payment(paid.bill_id, "100")
    assert [b.patient_id for b in services.reports.unpaid_bills()] == ["P002"]
    assert services.reports.total_outstanding() == Decimal("100.00")

    services.admissions.admit("P001", "201")
    occ = {r.room.room_number: r for r in services.reports.room_occupancy()}
    assert occ["201"].patient.id == "P001" and occ["101"].patient is None

    services.appointments.book("P001", "D001", slot(10))
    services.appointments.book("P002", "D001", slot(11))
    c = services.appointments.book("P003", "D001", slot(12))
    services.appointments.cancel(c.appointment_id)
    assert len(services.reports.daily_appointments(date(2026, 12, 1))) == 3
    assert [p.id for p in services.reports.patients_by_doctor("D001")] == ["P001", "P002"]
    assert services.reports.patients_by_doctor("D002") == []
    with pytest.raises(NotFoundError):
        services.reports.patients_by_doctor("N001")


# --- FR-24, FR-25: administration -----------------------------------------------------------
def test_manage_departments_and_rooms(services):
    dep = services.staff.add_department("Radiology")
    assert dep.department_id == "DEP05"
    with pytest.raises(StateError):
        services.staff.remove_department("DEP01")                  # has staff
    services.staff.remove_department(dep.department_id)
    services.staff.add_room("401", "Private", "350")
    with pytest.raises(DuplicateIdError):
        services.staff.add_room("401", "Private", "350")
    services.staff.update_room("401", daily_rate="400")
    assert services.patients.hospital.find_room("401").daily_rate == Decimal("400.00")


def test_update_and_remove_staff(services, slot):
    services.staff.update_staff("N001", shift="Night", department_id="DEP02")
    h = services.patients.hospital
    assert h.find_staff("N001").shift == "Night"
    assert "N001" in h.find_department("DEP02").staff_ids
    assert "N001" not in h.find_department("DEP01").staff_ids
    services.appointments.book("P001", "D003", slot(10))
    with pytest.raises(StateError):
        services.staff.remove_staff("D003")                        # UC7: still has a Scheduled visit
    services.staff.remove_staff("N002")
    assert h.find_staff("N002") is None
