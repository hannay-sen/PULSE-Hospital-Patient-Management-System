"""HPMS services layer: business rules, StaffFactory and reports."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..model import Hospital
from ..storage import JsonRepository
from .admission_service import AdmissionService
from .appointment_service import AppointmentService
from .base import BaseService, Clock
from .billing_service import BillingService
from .medical_record_service import MedicalRecordService
from .patient_service import PatientService
from .report_service import OccupancyRow, ReportService
from .sample_data import build_sample_hospital
from .staff_factory import StaffFactory
from .staff_service import StaffService


@dataclass
class Services:
    """All services sharing one Hospital and one repository."""
    patients: PatientService
    appointments: AppointmentService
    records: MedicalRecordService
    admissions: AdmissionService
    billing: BillingService
    staff: StaffService
    reports: ReportService

    @classmethod
    def build(cls, hospital: Hospital, repository: JsonRepository,
              clock: Optional[Clock] = None) -> "Services":
        args = (hospital, repository, clock)
        return cls(PatientService(*args), AppointmentService(*args), MedicalRecordService(*args),
                   AdmissionService(*args), BillingService(*args), StaffService(*args),
                   ReportService(*args))


def open_hospital(repository: JsonRepository) -> Hospital:
    """Load the saved data, or seed fictional sample data for a brand-new store."""
    if repository.exists():
        return repository.load()
    hospital = build_sample_hospital()
    repository.save(hospital)
    return hospital


__all__ = ["AdmissionService", "AppointmentService", "BaseService", "BillingService",
           "MedicalRecordService", "OccupancyRow", "PatientService", "ReportService", "Services",
           "StaffFactory", "StaffService", "build_sample_hospital", "open_hospital"]
