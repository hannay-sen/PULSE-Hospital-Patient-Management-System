"""Web interface: every role's main pages and actions through the Flask test client."""
import pytest

pytest.importorskip("flask")

from src.hpms.web import create_app  # noqa: E402


@pytest.fixture
def client(services):
    app = create_app(services=services)
    app.config["TESTING"] = True
    return app.test_client()


def as_role(client, role, staff_id=None):
    data = {"role": role}
    if staff_id:
        data["staff_id"] = staff_id
    return client.post("/role", data=data, follow_redirects=True)


def text(resp):
    return resp.get_data(as_text=True)


def test_home_lists_roles(client):
    page = text(client.get("/"))
    for role in ("Receptionist", "Doctor", "Nurse", "Administrator"):
        assert f"Continue as {role}" in page


def test_pages_need_the_right_role(client):
    resp = client.get("/patients", follow_redirects=True)
    assert "Choose a role that can open that page." in text(resp)
    as_role(client, "nurse", "N001")
    assert "Choose a role" in text(client.get("/billing", follow_redirects=True))


def test_doctor_id_must_be_a_doctor(client):
    assert "No doctor with ID N001" in text(as_role(client, "doctor", "N001"))


def test_receptionist_register_book_and_bill(client, services):
    as_role(client, "receptionist")
    page = text(client.post("/patients", data={"name": "Jame Doe", "date_of_birth": "1995-10-10",
                                               "contact": "jame@example.com"}, follow_redirects=True))
    assert "Registered Jame Doe with patient ID P004" in page

    page = text(client.post("/appointments", data={"patient_id": "P004", "doctor_id": "D001",
                                                   "date": "2026-12-01", "hour": "10"},
                            headers={"Referer": "/appointments?date=2026-12-01"}, follow_redirects=True))
    assert "Booked A0001" in page

    page = text(client.post("/appointments", data={"patient_id": "P002", "doctor_id": "D001",
                                                   "date": "2026-12-01", "hour": "10"},
                            headers={"Referer": "/appointments?date=2026-12-01"}, follow_redirects=True))
    assert "already booked" in page and "Book 11:00" in page          # free slots offered

    page = text(client.post("/billing/outpatient", data={"patient_id": "P004", "appointment_id": "A0001",
                                                         "pricing": "standard"}, follow_redirects=True))
    assert "$100.00" in page
    bill = services.patients.hospital.bills()[0]
    page = text(client.post(f"/bills/{bill.bill_id}/pay", data={"amount": "500"},
                            headers={"Referer": f"/bills/{bill.bill_id}"}, follow_redirects=True))
    assert "exceeds the outstanding balance" in page
    client.post(f"/bills/{bill.bill_id}/pay", data={"amount": "40"})
    assert services.billing.get_bill(bill.bill_id).get_balance() == 60


def test_bad_input_shows_error_and_saves_nothing(client, services):
    as_role(client, "receptionist")
    page = text(client.post("/patients", data={"patient_id": "D002", "name": "X",
                                               "date_of_birth": "1995-10-10", "contact": "1"},
                            headers={"Referer": "/patients"}, follow_redirects=True))
    assert "already in use" in page
    assert len(services.patients.list_all()) == 3


def test_doctor_records_diagnosis(client, services, slot):
    services.appointments.book("P001", "D001", slot(10))
    as_role(client, "doctor", "D001")
    assert "John Carter" in text(client.get("/doctor?date=2026-12-01"))
    page = text(client.post("/records/P001/diagnosis", data={"description": "Hypertension",
                                                             "appointment_id": "A0001"},
                            follow_redirects=True))
    assert "Diagnosis added" in page and "Hypertension" in page
    client.post("/doctor/appointments/A0001/complete")
    assert services.appointments.get("A0001").status.value == "COMPLETED"


def test_nurse_cannot_edit_records(client):
    as_role(client, "nurse", "N001")
    page = text(client.get("/records/P001"))
    assert "Only doctors can add to it" in page and "Add diagnosis" not in page
    assert "Choose a role" in text(client.post("/records/P001/diagnosis", data={"description": "x"},
                                               follow_redirects=True))


def test_nurse_admit_and_discharge(client, services, clock):
    as_role(client, "nurse", "N001")
    page = text(client.post("/nurse/admit", data={"patient_id": "P002", "room_number": "101"},
                            follow_redirects=True))
    assert "admitted to room 101" in page
    clock.now = clock.now.replace(day=2)
    page = text(client.post("/nurse/discharge/P002", follow_redirects=True))
    assert "discharged from room 101" in page
    assert services.patients.hospital.find_room("101").is_available()


def test_admin_pages_and_reports(client):
    as_role(client, "admin")
    assert "Dr. Maya Lin" in text(client.get("/admin/staff"))
    page = text(client.post("/admin/staff", data={"role": "NURSE", "name": "Tom Reyes",
                                                  "date_of_birth": "1990-01-01", "contact": "1",
                                                  "department_id": "DEP01", "shift": "Day",
                                                  "ward": "Ward C"}, follow_redirects=True))
    assert "Created Nurse Tom Reyes with ID N003" in page
    assert "General Medicine" in text(client.get("/admin/departments"))
    assert "301" in text(client.get("/admin/rooms"))
    page = text(client.get("/admin/reports?date=2026-12-01&doctor_id=D001"))
    assert "Unpaid bills" in page and "rooms occupied" in page
