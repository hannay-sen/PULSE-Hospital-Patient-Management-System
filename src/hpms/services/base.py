"""BaseService: shared hospital/repository access and all-or-nothing commits."""
from __future__ import annotations

from abc import ABC
from contextlib import contextmanager
from datetime import date, datetime
from typing import Callable, Iterator, Optional

from ..model import Hospital, NotFoundError, Patient
from ..storage import JsonRepository

Clock = Callable[[], datetime]


class BaseService(ABC):
    def __init__(self, hospital: Hospital, repository: JsonRepository,
                 clock: Optional[Clock] = None) -> None:
        self._hospital = hospital
        self._repository = repository
        self._clock = clock or datetime.now

    @property
    def hospital(self) -> Hospital:
        return self._hospital

    def now(self) -> datetime:
        return self._clock().replace(microsecond=0)

    def today(self) -> date:
        return self.now().date()

    @contextmanager
    def _transaction(self) -> Iterator[None]:
        """Run a change, then save. If anything fails, memory is rolled back to the last good state."""
        before = JsonRepository.to_snapshot(self._hospital)
        try:
            yield
            self._commit()
        except BaseException:
            self._hospital.restore_from(JsonRepository.from_snapshot(before))
            raise

    def _commit(self) -> None:
        self._repository.save(self._hospital)

    def _require_patient(self, patient_id: str) -> Patient:
        patient = self._hospital.find_patient(patient_id)
        if patient is None:
            raise NotFoundError(f"Patient {patient_id} is not registered.")
        return patient
