"""Strategy pattern for bill pricing (FR-15, NFR-07, D9)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .common import CENT
from .errors import ValidationError


class PricingStrategy(ABC):
    """Turns a base charge into the final amount for a patient on a date."""

    name: str = ""
    label: str = ""

    @abstractmethod
    def apply(self, amount: Decimal, patient, on_date: date) -> Decimal:
        """Return the final amount."""

    def discount_rate(self, patient, on_date: date) -> Decimal:
        return Decimal("0")

    def __eq__(self, other) -> bool:
        return type(self) is type(other)

    def __hash__(self) -> int:
        return hash(type(self))


class StandardPricing(PricingStrategy):
    name = "standard"
    label = "Standard"

    def apply(self, amount: Decimal, patient, on_date: date) -> Decimal:
        return amount.quantize(CENT, rounding=ROUND_HALF_UP)


class SeniorDiscountPricing(PricingStrategy):
    """10% off the total for patients aged 65 or older on the bill date."""

    name = "senior"
    label = "Senior Discount"
    AGE_THRESHOLD = 65
    DISCOUNT_RATE = Decimal("0.10")

    def is_eligible(self, patient, on_date: date) -> bool:
        return patient.get_age(on_date) >= self.AGE_THRESHOLD

    def discount_rate(self, patient, on_date: date) -> Decimal:
        return self.DISCOUNT_RATE if self.is_eligible(patient, on_date) else Decimal("0")

    def apply(self, amount: Decimal, patient, on_date: date) -> Decimal:
        rate = self.discount_rate(patient, on_date)
        return (amount * (Decimal("1") - rate)).quantize(CENT, rounding=ROUND_HALF_UP)


_STRATEGIES = {cls.name: cls for cls in (StandardPricing, SeniorDiscountPricing)}


def pricing_from_name(name: str) -> PricingStrategy:
    try:
        return _STRATEGIES[str(name).strip().lower()]()
    except KeyError:
        raise ValidationError(f"Unknown pricing rule {name!r}. Use 'standard' or 'senior'.") from None
