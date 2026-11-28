"""Small validation and conversion helpers used by the domain classes."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from .errors import ValidationError

CENT = Decimal("0.01")


def require_text(value, field: str) -> str:
    """Return the stripped text, or raise if it is empty."""
    if value is None or not str(value).strip():
        raise ValidationError(f"{field} is required.")
    return str(value).strip()


def to_money(value, field: str = "Amount") -> Decimal:
    """Convert to a Decimal rounded to cents. Rejects non-numbers, NaN and infinity."""
    if isinstance(value, float):
        value = str(value)
    try:
        amount = Decimal(str(value).strip()) if not isinstance(value, Decimal) else value
    except (InvalidOperation, ValueError):
        raise ValidationError(f"{field} must be a number.") from None
    if not amount.is_finite():
        raise ValidationError(f"{field} must be a number.")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def to_date(value, field: str = "Date") -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        raise ValidationError(f"{field} must be in YYYY-MM-DD format.") from None


def to_datetime(value, field: str = "Date and time") -> datetime:
    if isinstance(value, datetime):
        return value
    try:
        return datetime.fromisoformat(str(value).strip())
    except ValueError:
        raise ValidationError(f"{field} must be an ISO date and time (YYYY-MM-DDTHH:MM).") from None


def optional_datetime(value) -> datetime | None:
    return None if value in (None, "") else to_datetime(value)
