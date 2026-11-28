"""Bills, payments and treatment charges (FR-13, FR-14, FR-16, BR-05, BR-06, BR-07)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Optional

from .admission import Admission
from .common import require_text, to_date, to_datetime, to_money
from .errors import StateError, ValidationError
from .pricing import PricingStrategy, pricing_from_name


class BillStatus(Enum):
    DRAFT = "DRAFT"
    UNPAID = "UNPAID"
    PARTIALLY_PAID = "PARTIALLY_PAID"
    PAID = "PAID"


@dataclass(frozen=True)
class Payment:
    payment_id: str
    amount: Decimal
    paid_at: datetime

    def to_dict(self) -> dict:
        return {"payment_id": self.payment_id, "amount": str(self.amount),
                "paid_at": self.paid_at.isoformat()}

    @classmethod
    def from_dict(cls, data: dict) -> "Payment":
        return cls(data["payment_id"], to_money(data["amount"]), to_datetime(data["paid_at"]))


@dataclass(frozen=True)
class TreatmentCharge:
    description: str
    amount: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "description", require_text(self.description, "Charge description"))
        amount = to_money(self.amount, "Charge amount")
        if amount < 0:
            raise ValidationError("Treatment charge cannot be negative.")
        object.__setattr__(self, "amount", amount)

    def to_dict(self) -> dict:
        return {"description": self.description, "amount": str(self.amount)}

    @classmethod
    def from_dict(cls, data: dict) -> "TreatmentCharge":
        return cls(data["description"], data["amount"])


class Bill(ABC):
    """Abstract bill. Pricing is delegated to a PricingStrategy; the balance is non-public (NFR-05)."""

    KIND: str = ""

    def __init__(self, bill_id: str, patient_id: str, pricing: PricingStrategy) -> None:
        self._bill_id = require_text(bill_id, "Bill ID")
        self._patient_id = require_text(patient_id, "Patient ID")
        if not isinstance(pricing, PricingStrategy):
            raise ValidationError("A pricing rule is required.")
        self._pricing = pricing
        self._bill_date: Optional[date] = None
        self._base_amount: Optional[Decimal] = None
        self._discount_rate = Decimal("0")
        self._final_amount: Optional[Decimal] = None
        self._balance = Decimal("0.00")
        self._payments: list[Payment] = []
        self._status = BillStatus.DRAFT

    # --- read-only views -------------------------------------------------
    @property
    def bill_id(self) -> str:
        return self._bill_id

    @property
    def patient_id(self) -> str:
        return self._patient_id

    @property
    def pricing(self) -> PricingStrategy:
        return self._pricing

    @property
    def bill_date(self) -> Optional[date]:
        return self._bill_date

    @property
    def base_amount(self) -> Optional[Decimal]:
        return self._base_amount

    @property
    def discount_rate(self) -> Decimal:
        return self._discount_rate

    @property
    def final_amount(self) -> Optional[Decimal]:
        return self._final_amount

    @property
    def payments(self) -> tuple[Payment, ...]:
        return tuple(self._payments)

    @property
    def status(self) -> BillStatus:
        return self._status

    def get_balance(self) -> Decimal:
        return self._balance

    def is_outstanding(self) -> bool:
        return self._status in (BillStatus.UNPAID, BillStatus.PARTIALLY_PAID)

    # --- behaviour -------------------------------------------------------
    @abstractmethod
    def calculate_base_charge(self) -> Decimal:
        """Charge before the pricing rule is applied (differs per bill type)."""

    def finalize(self, patient, on_date: date) -> None:
        if self._status is not BillStatus.DRAFT:
            raise StateError("This bill has already been finalized.")
        if patient.id != self._patient_id:
            raise ValidationError("Bill and patient do not match.")
        base = self.calculate_base_charge()
        final = self._pricing.apply(base, patient, on_date)
        self._bill_date = on_date
        self._base_amount = base
        self._discount_rate = self._pricing.discount_rate(patient, on_date)
        self._final_amount = final
        self._balance = final
        self._status = BillStatus.PAID if final == 0 else BillStatus.UNPAID

    def add_payment(self, amount, paid_at: Optional[datetime] = None) -> Payment:
        """Accept only 0 < amount <= balance; otherwise raise and leave the balance unchanged."""
        if self._status is BillStatus.DRAFT:
            raise StateError("The bill must be finalized before a payment is recorded.")
        if self._status is BillStatus.PAID:
            raise StateError("This bill is already fully paid.")
        amount = to_money(amount, "Payment amount")
        if amount <= 0:
            raise ValidationError("Payment amount must be greater than zero.")
        if amount > self._balance:
            raise ValidationError(f"Payment of ${amount:,.2f} exceeds the outstanding balance "
                                  f"of ${self._balance:,.2f}.")
        payment = Payment(f"{self._bill_id}-PY{len(self._payments) + 1:02d}", amount, paid_at or datetime.now().replace(microsecond=0))
        self._payments.append(payment)
        self._balance -= amount
        self._status = BillStatus.PAID if self._balance == 0 else BillStatus.PARTIALLY_PAID
        return payment

    # --- persistence -----------------------------------------------------
    def _base_dict(self) -> dict:
        return {
            "bill_type": self.KIND,
            "bill_id": self._bill_id,
            "patient_id": self._patient_id,
            "pricing_rule": self._pricing.name,
            "bill_date": self._bill_date.isoformat() if self._bill_date else None,
            "base_amount": None if self._base_amount is None else str(self._base_amount),
            "discount_rate": str(self._discount_rate),
            "amount": None if self._final_amount is None else str(self._final_amount),
            "balance": str(self._balance),
            "payments": [p.to_dict() for p in self._payments],
            "status": self._status.value,
        }

    @abstractmethod
    def to_dict(self) -> dict:
        """Serialize to plain JSON-ready data."""

    def _restore_state(self, data: dict) -> None:
        """Rebuild saved totals on load without re-running finalize()."""
        self._bill_date = to_date(data["bill_date"]) if data.get("bill_date") else None
        self._base_amount = to_money(data["base_amount"]) if data.get("base_amount") else None
        self._discount_rate = Decimal(data.get("discount_rate", "0"))
        self._final_amount = to_money(data["amount"]) if data.get("amount") else None
        self._payments = [Payment.from_dict(p) for p in data.get("payments", [])]
        self._balance = to_money(data["balance"])
        self._status = BillStatus(data["status"])
        if self._final_amount is not None:
            paid = sum((p.amount for p in self._payments), Decimal("0"))
            if self._final_amount - paid != self._balance:
                raise ValidationError(f"Bill {self._bill_id}: balance does not match payments.")


class OutpatientBill(Bill):
    KIND = "outpatient"

    def __init__(self, bill_id: str, patient_id: str, pricing: PricingStrategy,
                 consultation_fee, appointment_id: Optional[str] = None) -> None:
        super().__init__(bill_id, patient_id, pricing)
        fee = to_money(consultation_fee, "Consultation fee")
        if fee < 0:
            raise ValidationError("Consultation fee cannot be negative.")
        self._consultation_fee = fee
        self._appointment_id = appointment_id or None

    @property
    def appointment_id(self) -> Optional[str]:
        return self._appointment_id

    @property
    def consultation_fee(self) -> Decimal:
        return self._consultation_fee

    def calculate_base_charge(self) -> Decimal:
        return self._consultation_fee

    def to_dict(self) -> dict:
        return {**self._base_dict(), "admission_id": None, "appointment_id": self._appointment_id,
                "consultation_fee": str(self._consultation_fee)}


class InpatientBill(Bill):
    KIND = "inpatient"

    def __init__(self, bill_id: str, patient_id: str, pricing: PricingStrategy,
                 admission: Admission, daily_rate) -> None:
        super().__init__(bill_id, patient_id, pricing)
        if admission.patient_id != patient_id:
            raise ValidationError("Admission does not belong to this patient.")
        rate = to_money(daily_rate, "Daily rate")
        if rate <= 0:
            raise ValidationError("Daily rate must be greater than zero.")
        self._admission = admission
        self._daily_rate = rate
        self._treatment_charges: list[TreatmentCharge] = []

    @property
    def admission(self) -> Admission:
        return self._admission

    @property
    def daily_rate(self) -> Decimal:
        return self._daily_rate

    @property
    def treatment_charges(self) -> tuple[TreatmentCharge, ...]:
        return tuple(self._treatment_charges)

    def add_treatment_charge(self, description: str, amount) -> TreatmentCharge:
        if self._status is not BillStatus.DRAFT:
            raise StateError("Charges can only be added before the bill is finalized.")
        charge = TreatmentCharge(description, amount)
        self._treatment_charges.append(charge)
        return charge

    def room_charge(self) -> Decimal:
        return self._daily_rate * self._admission.billable_days()

    def calculate_base_charge(self) -> Decimal:
        if self._admission.is_active():
            raise StateError("The patient must be discharged before the inpatient bill is generated.")
        return self.room_charge() + sum((c.amount for c in self._treatment_charges), Decimal("0"))

    def to_dict(self) -> dict:
        return {**self._base_dict(), "admission_id": self._admission.admission_id,
                "daily_rate": str(self._daily_rate),
                "treatment_charges": [c.to_dict() for c in self._treatment_charges]}


def bill_from_dict(data: dict, admissions: dict[str, Admission]) -> Bill:
    pricing = pricing_from_name(data["pricing_rule"])
    kind = data.get("bill_type")
    if kind == OutpatientBill.KIND:
        bill: Bill = OutpatientBill(data["bill_id"], data["patient_id"], pricing,
                                    data["consultation_fee"], data.get("appointment_id"))
    elif kind == InpatientBill.KIND:
        admission = admissions.get(data.get("admission_id"))
        if admission is None:
            raise ValidationError(f"Bill {data.get('bill_id')}: admission not found.")
        bill = InpatientBill(data["bill_id"], data["patient_id"], pricing, admission,
                             data["daily_rate"])
        bill._treatment_charges = [TreatmentCharge.from_dict(c)
                                   for c in data.get("treatment_charges", [])]
    else:
        raise ValidationError(f"Unknown bill kind {kind!r}.")
    bill._restore_state(data)
    return bill
