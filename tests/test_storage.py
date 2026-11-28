"""JSON persistence (FR-17): round trip, corrupt files, failed saves and rollback."""
import json
from datetime import datetime
from decimal import Decimal

import pytest

from src.hpms.model import PersistenceError
from src.hpms.services import Services, open_hospital
from src.hpms.storage import JsonRepository


def test_new_store_is_seeded(tmp_path):
    repo = JsonRepository(tmp_path / "data" / "new.json")
    hospital = open_hospital(repo)
    assert repo.exists() and len(hospital.patients()) == 3 and len(hospital.rooms()) == 4


def test_round_trip_keeps_everything(services, repo, clock, slot):
    p = services.patients.register_patient("Round Trip", "1950-03-03", "555")
    a = services.appointments.book(p.id, "D001", slot(10))
    services.records.record_diagnosis("D001", p.id, "Checkup", a.appointment_id)
    adm = services.admissions.admit(p.id, "101")
    clock.now = datetime(2026, 12, 2, 9)
    services.admissions.discharge(p.id)
    bill = services.billing.generate_inpatient_bill(adm.admission_id, [("Lab", "40")], "senior")
    services.billing.record_payment(bill.bill_id, "50")

    loaded = repo.load()
    assert JsonRepository.to_snapshot(loaded) == JsonRepository.to_snapshot(services.patients.hospital)
    lb = loaded.find_bill(bill.bill_id)
    assert lb.final_amount == Decimal("306.00")                     # (150 x 2 + 40) x 0.9
    assert lb.get_balance() == Decimal("256.00") and lb.admission is loaded.find_admission(adm.admission_id)
    dg = loaded.find_patient(p.id).get_medical_record().diagnoses[0]
    assert dg.description == "Checkup" and dg.diagnosis_id == f"MR-{p.id}-DG01"
    assert lb.payments[0].payment_id == f"{bill.bill_id}-PY01"


def test_snapshot_uses_er_column_names(services, repo):
    bill = services.billing.generate_outpatient_bill("P002")
    services.billing.record_payment(bill.bill_id, "10")
    data = json.loads(repo.path.read_text())
    saved = data["bills"][0]
    for column in ("bill_id", "patient_id", "admission_id", "bill_type", "pricing_rule", "amount",
                   "balance"):
        assert column in saved
    assert set(saved["payments"][0]) == {"payment_id", "amount", "paid_at"}
    assert data["patients"][0]["medical_record"]["patient_id"] == data["patients"][0]["id"]


def test_storage_does_not_depend_on_services():
    import ast
    import pathlib
    src = pathlib.Path("src/hpms/storage/json_repository.py").read_text()
    imports = [n.module or "" for n in ast.walk(ast.parse(src)) if isinstance(n, ast.ImportFrom)]
    assert not any("services" in m or "interface" in m for m in imports)       # PKG-01


def test_corrupt_file_is_reported_not_overwritten(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{ not json")
    with pytest.raises(PersistenceError):
        open_hospital(JsonRepository(path))
    assert path.read_text() == "{ not json"


def test_broken_reference_is_rejected(repo, hospital):
    data = json.loads(repo.path.read_text())
    data["appointments"] = [{"appointment_id": "A0001", "patient_id": "P999", "doctor_id": "D001",
                             "slot": "2026-12-01T10:00:00", "status": "SCHEDULED"}]
    repo.path.write_text(json.dumps(data))
    with pytest.raises(PersistenceError):
        repo.load()


def test_failed_save_rolls_back_memory_and_keeps_file(services, repo, monkeypatch, slot):
    before = repo.path.read_text()

    def broken_save(_hospital):
        raise PersistenceError("disk full")
    monkeypatch.setattr(repo, "save", broken_save)
    with pytest.raises(PersistenceError):
        services.appointments.book("P001", "D001", slot(10))
    assert services.patients.hospital.appointments() == []           # nothing half-done in memory
    assert repo.path.read_text() == before                           # last good snapshot kept


def test_failed_discharge_save_leaves_room_occupied(services, repo, monkeypatch):
    services.admissions.admit("P001", "101")
    monkeypatch.setattr(repo, "save", lambda h: (_ for _ in ()).throw(PersistenceError("x")))
    with pytest.raises(PersistenceError):
        services.admissions.discharge("P001")
    h = services.patients.hospital
    assert h.active_admission_for("P001") is not None
    assert h.find_room("101").status.value == "OCCUPIED"
