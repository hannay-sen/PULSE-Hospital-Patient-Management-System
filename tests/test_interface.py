"""Menu flows driven by scripted input."""
from src.hpms import main as entry
from src.hpms.interface import Console, MainMenu
from src.hpms.storage import JsonRepository


class Script:
    def __init__(self, *answers):
        self.answers = list(answers)
        self.out = []

    def console(self):
        return Console(self._input, self.out.append)

    def _input(self, prompt):
        self.out.append(prompt)
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    @property
    def text(self):
        return "\n".join(self.out)


def run(services, *answers):
    script = Script(*answers)
    MainMenu(services, script.console()).run()
    return script.text


def test_main_shows_roles_and_exits(tmp_path):
    script = Script("0")
    assert entry.main(str(tmp_path / "d.json"), script.console()) == 0
    assert "Hospital Patient Management System" in script.text
    assert "Goodbye." in script.text


def test_main_reports_corrupt_data(tmp_path):
    path = tmp_path / "d.json"
    path.write_text("garbage")
    script = Script("0")
    assert entry.main(str(path), script.console()) == 1
    assert "invalid" in script.text.lower() or "could not read" in script.text.lower()


def test_register_patient_flow(services):
    text = run(services, "1", "1", "", "Nora Bell", "not-a-date", "1988-08-08", "555-7777", "0", "0")
    assert "YYYY-MM-DD" in text                                   # bad date re-asked
    assert "Registered Nora Bell with patient ID P004" in text


def test_booking_conflict_offers_free_slot(services, clock):
    clock.now = clock.now.replace(year=2026)
    services.appointments.book("P002", "D001", "2026-12-01T10:00")
    text = run(services, "1", "6", "P001", "D001", "2026-12-01", "10", "y", "11", "0", "0")
    assert "already booked" in text and "11:00" in text
    assert "Booked A0002" in text


def test_doctor_identity_is_checked(services):
    text = run(services, "2", "N001", "0")
    assert "No doctor with ID N001" in text
    text = run(services, "2", "D001", "5", "P001", "Seasonal flu", "", "0", "0")
    assert "Diagnosis added" in text
    assert services.records.history("P001")[0].description == "Seasonal flu"


def test_payment_rejection_reasks(services):
    bill = services.billing.generate_outpatient_bill("P002")
    text = run(services, "1", "12", bill.bill_id, "500", "25", "0", "0")
    assert "exceeds the outstanding balance" in text
    assert "New balance $75.00" in text


def test_admin_reports_run(services):
    text = run(services, "4", "4", "1", "2", "3", "2026-12-01", "4", "D001", "0", "0", "0")
    assert "No unpaid bills." in text and "rooms occupied" in text


def test_deactivate_patient_flow(services):
    text = run(services, "1", "5", "P003", "y", "4", "0", "0")
    assert "P003 is now Inactive" in text and "Inactive" in text.split("P003 is now Inactive")[1]
