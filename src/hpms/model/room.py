"""Room with a three-state lifecycle (see state-room diagram, D10)."""
from __future__ import annotations

from decimal import Decimal
from enum import Enum

from .common import require_text, to_money
from .errors import StateError, ValidationError


class RoomStatus(Enum):
    AVAILABLE = "AVAILABLE"
    OCCUPIED = "OCCUPIED"
    MAINTENANCE = "MAINTENANCE"


class Room:
    def __init__(self, room_number: str, room_type: str, daily_rate,
                 status: RoomStatus = RoomStatus.AVAILABLE) -> None:
        self._room_number = require_text(room_number, "Room number")
        self._room_type = require_text(room_type, "Room type")
        self._daily_rate = self._check_rate(daily_rate)
        self._status = RoomStatus(status)

    @staticmethod
    def _check_rate(value) -> Decimal:
        rate = to_money(value, "Daily rate")
        if rate <= 0:
            raise ValidationError("Daily rate must be greater than zero.")
        return rate

    @property
    def room_number(self) -> str:
        return self._room_number

    @property
    def room_type(self) -> str:
        return self._room_type

    @property
    def daily_rate(self) -> Decimal:
        return self._daily_rate

    @property
    def status(self) -> RoomStatus:
        return self._status

    def is_available(self) -> bool:
        return self._status is RoomStatus.AVAILABLE

    def occupy(self) -> None:
        if self._status is RoomStatus.OCCUPIED:
            raise StateError(f"Room {self._room_number} is already occupied.")
        if self._status is RoomStatus.MAINTENANCE:
            raise StateError(f"Room {self._room_number} is under maintenance.")
        self._status = RoomStatus.OCCUPIED

    def release(self) -> None:
        if self._status is not RoomStatus.OCCUPIED:
            raise StateError(f"Room {self._room_number} is not occupied.")
        self._status = RoomStatus.AVAILABLE

    def set_maintenance(self, on: bool) -> None:
        """Available <-> Maintenance only. An occupied room cannot be changed by hand."""
        if self._status is RoomStatus.OCCUPIED:
            raise StateError(f"Room {self._room_number} is occupied; discharge the patient first.")
        self._status = RoomStatus.MAINTENANCE if on else RoomStatus.AVAILABLE

    def update(self, room_type: str | None = None, daily_rate=None) -> None:
        new_type = self._room_type if room_type is None else require_text(room_type, "Room type")
        new_rate = self._daily_rate if daily_rate is None else self._check_rate(daily_rate)
        self._room_type, self._daily_rate = new_type, new_rate

    def to_dict(self) -> dict:
        return {"room_number": self._room_number, "room_type": self._room_type,
                "daily_rate": str(self._daily_rate), "status": self._status.value}

    @classmethod
    def from_dict(cls, data: dict) -> "Room":
        return cls(data["room_number"], data["room_type"], data["daily_rate"],
                   RoomStatus(data["status"]))
