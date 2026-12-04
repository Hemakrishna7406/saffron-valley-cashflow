"""Domain models for the Saffron Valley Foods cash-flow system."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class MatchMethod(str, Enum):
    EXACT_REF = "exact_ref"          # invoice number present in the narration
    EXACT_AMOUNT = "exact_amount"    # amount matches one open invoice for that customer
    FUZZY_AMOUNT = "fuzzy_amount"    # amount within tolerance, name/amount corroborated
    MULTI_INVOICE = "multi_invoice"  # one payment settling several invoices
    MANUAL = "manual"
    UNMATCHED = "unmatched"


@dataclass(frozen=True)
class Customer:
    customer_id: str
    name: str
    credit_days: int = 30
    segment: str = "standard"


@dataclass(frozen=True)
class Invoice:
    invoice_no: str
    customer_id: str
    invoice_date: date
    due_date: date
    amount: float
    currency: str = "INR"


@dataclass(frozen=True)
class BankTxn:
    txn_id: str
    bank: str
    value_date: date
    amount: float
    narration: str
    reference: str = ""

    @property
    def haystack(self) -> str:
        return f"{self.narration} {self.reference}".upper()


@dataclass
class Allocation:
    """One payment applied to one invoice."""
    txn_id: str
    invoice_no: str
    amount: float
    method: MatchMethod
    confidence: float
    note: str = ""


@dataclass
class ReconciliationResult:
    allocations: list[Allocation] = field(default_factory=list)
    exceptions: list[BankTxn] = field(default_factory=list)
    per_txn: dict[str, list[Allocation]] = field(default_factory=dict)

    @property
    def matched_amount(self) -> float:
        return sum(a.amount for a in self.allocations)

    @property
    def exception_amount(self) -> float:
        return sum(t.amount for t in self.exceptions)


@dataclass(frozen=True)
class Vendor:
    vendor_id: str
    name: str
    criticality: int          # 1 (nice to have) .. 3 (stops operations)
    early_pay_discount_pct: float = 0.0   # e.g. 2.0 means 2% off if paid early
    discount_window_days: int = 0


@dataclass(frozen=True)
class VendorBill:
    bill_no: str
    vendor_id: str
    due_date: date
    amount: float
