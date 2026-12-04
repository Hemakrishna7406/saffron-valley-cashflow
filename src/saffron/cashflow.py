"""Receivables and payables — the two numbers Meera does not trust.

Receivables come out of reconciliation: an invoice is outstanding only to the
extent no payment has been allocated to it. Payables get an explicit, auditable
rule, because "we pay whoever shouts loudest on Friday" is not a policy.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .models import Allocation, Customer, Invoice, Vendor, VendorBill

BUCKETS = ((0, 30, "0-30"), (31, 60, "31-60"), (61, 90, "61-90"), (91, 10**6, "90+"))


@dataclass(frozen=True)
class OpenInvoice:
    invoice: Invoice
    customer_name: str
    outstanding: float
    days_overdue: int

    @property
    def bucket(self) -> str:
        d = max(self.days_overdue, 0)
        for lo, hi, label in BUCKETS:
            if lo <= d <= hi:
                return label
        return "90+"


def open_invoices(
    invoices: list[Invoice],
    allocations: list[Allocation],
    customers: dict[str, Customer],
    as_of: date,
) -> list[OpenInvoice]:
    """Outstanding = invoice amount − everything allocated to it."""
    paid: dict[str, float] = {}
    for a in allocations:
        paid[a.invoice_no] = paid.get(a.invoice_no, 0.0) + a.amount

    out = []
    for inv in invoices:
        outstanding = round(inv.amount - paid.get(inv.invoice_no, 0.0), 2)
        if outstanding <= 0.01:
            continue
        out.append(OpenInvoice(
            invoice=inv,
            customer_name=customers.get(inv.customer_id).name if inv.customer_id in customers else inv.customer_id,
            outstanding=outstanding,
            days_overdue=(as_of - inv.due_date).days,
        ))
    return sorted(out, key=lambda o: -o.days_overdue)


def aging_summary(open_inv: list[OpenInvoice]) -> dict[str, dict[str, float]]:
    """Bucket totals per customer — the board table."""
    summary: dict[str, dict[str, float]] = {}
    for o in open_inv:
        row = summary.setdefault(o.customer_name, {label: 0.0 for _, _, label in BUCKETS})
        row[o.bucket] += o.outstanding
        row["total"] = row.get("total", 0.0) + o.outstanding
    return summary


def dso(invoices: list[Invoice], allocations: list[Allocation], as_of: date) -> float:
    """Days sales outstanding ≈ (receivables / credit sales) × days.

    Stated as a formula because a DSO without its basis is a number people argue about.
    """
    total_invoiced = sum(i.amount for i in invoices)
    days = max((as_of - min(i.invoice_date for i in invoices)).days, 1) if invoices else 1
    open_amount = sum(
        i.amount - sum(a.amount for a in allocations if a.invoice_no == i.invoice_no)
        for i in invoices
    )
    if total_invoiced <= 0:
        return 0.0
    return round(open_amount / total_invoiced * days, 1)


# --------------------------------------------------------------------------- payables

@dataclass(frozen=True)
class PayableDecision:
    bill: VendorBill
    vendor_name: str
    days_overdue: int
    discount_value: float
    priority: float
    pay: bool
    reason: str


def vendor_priority(
    bill: VendorBill, vendor: Vendor, as_of: date
) -> tuple[float, float, int]:
    """Return (priority, discount_value, days_overdue).

    The rule, stated so a CFO can argue with it:

        priority = 1.0 × days_overdue
                 + 40  × (criticality − 1)          # operational risk
                 + 100 × discount_rate              # cash value of paying early

    Read the weights literally, because they are a policy choice:

    * Among suppliers of the same criticality, days overdue decides everything.
    * A level-3 supplier (stops production) carries +80, so it outranks roughly
      80 days of lateness on a level-1 supplier. That is deliberate: a halted
      production line costs more than a slow-paying customer relationship.
    * A 2% discount carries +2, i.e. it is worth about two days of lateness. It
      is a tie-breaker, not a reason to pay early, because 2% of one bill is
      small next to the risk of annoying a critical supplier.
    * Discount is a *rate*, so a small discounted bill cannot outrank a large
      overdue one by sheer size.
    """
    days_overdue = (as_of - bill.due_date).days
    discount_value = 0.0
    if vendor.early_pay_discount_pct and vendor.discount_window_days:
        # A discount for paying EARLY exists only while the bill is still inside its
        # window: not yet overdue, and no earlier than the window start. A bill that is
        # 60 days late has forfeited it — counting it there would overstate the benefit
        # of paying the wrong bill first.
        if -vendor.discount_window_days <= days_overdue <= 0:
            discount_value = round(bill.amount * vendor.early_pay_discount_pct / 100, 2)

    priority = (
        1.0 * days_overdue
        + 40.0 * (vendor.criticality - 1)
        + 100.0 * (vendor.early_pay_discount_pct / 100.0)
    )
    return round(priority, 2), discount_value, days_overdue


def plan_payments(
    bills: list[VendorBill],
    vendors: dict[str, Vendor],
    cash_available: float,
    as_of: date,
) -> list[PayableDecision]:
    """Pay highest priority first until the cash runs out. No partial payments."""
    scored = []
    for b in bills:
        v = vendors.get(b.vendor_id)
        if v is None:
            continue
        priority, discount, overdue = vendor_priority(b, v, as_of)
        scored.append((priority, discount, overdue, b, v))

    scored.sort(key=lambda s: (-s[0], -s[2], s[3].due_date))

    decisions, remaining = [], cash_available
    for priority, discount, overdue, bill, vendor in scored:
        if bill.amount <= remaining:
            remaining -= bill.amount
            reasons = []
            if overdue > 0:
                reasons.append(f"{overdue}d overdue")
            if discount > 0:
                reasons.append(f"₹{discount:,.0f} discount available")
            if vendor.criticality >= 3:
                reasons.append("critical supplier")
            decisions.append(PayableDecision(
                bill, vendor.name, overdue, discount, priority, True,
                "; ".join(reasons) or "next in priority order",
            ))
        else:
            decisions.append(PayableDecision(
                bill, vendor.name, overdue, discount, priority, False,
                f"insufficient cash (₹{remaining:,.0f} left, ₹{bill.amount:,.0f} needed)",
            ))
    return decisions
