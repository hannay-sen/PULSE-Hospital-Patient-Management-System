"""Shared fixtures: a fresh sample hospital saved to a temporary JSON file, with a controllable clock."""
from datetime import datetime

import pytest

from src.hpms.services import Services, build_sample_hospital
from src.hpms.storage import JsonRepository


class FakeClock:
    def __init__(self, now: datetime) -> None:
        self.now = now

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def clock():
    return FakeClock(datetime(2026, 12, 1, 8, 0))      # a Tuesday, before opening


@pytest.fixture
def repo(tmp_path):
    return JsonRepository(tmp_path / "hpms_data.json")


@pytest.fixture
def hospital(repo):
    h = build_sample_hospital()
    repo.save(h)
    return h


@pytest.fixture
def services(hospital, repo, clock):
    return Services.build(hospital, repo, clock)


@pytest.fixture
def slot():
    """Make an on-the-hour datetime on the test day."""
    return lambda hour, day=1: datetime(2026, 12, day, hour)
