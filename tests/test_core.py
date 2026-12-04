"""Tests for the reconciliation ladder and the payment rule.

Each test pins one of the behaviours the CFO actually cares about, not an
implementation detail. If someone "optimises" the matcher and it starts guessing
on thin evidence, ``test_never_guesses_on_thin_evidence`` fails.
"""
from __future__ import annotations

from datetime import date

import pytest

from saffron import cashflow, ingest
from saffron.models import BankTxn, Customer, Invoice, MatchMethod, Vendor, VendorBill
from saffron.reconcile import Reconciler

CUST = {"C1": Customer("C1", "Anand Sweets", 30), "C2": Customer("C2", "Cafe Madras", 30)}
AS_OF = date(2026, 12, 4)


def inv(no: str, cid: str, amount: float, due: date = date(2026, 11, 1)) -> Invoice:
    return Invoice(no, cid, date(2026, 10, 1), due, amount)


def txn(amount: float, narration: str, ref: str = "") -> BankTxn:
    return BankTxn("T1", "HDFC", date(2026, 11, 5), amount, narration, ref)


# ---------------------------------------------------------------- matching ladder
def test_exact_reference_wins_even_with_a_wrong_amount():
    r = Reconciler([inv("SVF-100", "C1", 5000)], CUST)
    res = r.reconcile([txn(4900, "NEFT ANAND SWEETS INV SVF-100")])
    assert res.allocations[0].method is MatchMethod.EXACT_REF
    assert res.allocations[0].confidence >= 0.99


def test_reference_survives_reformatting():
    """Banks strip hyphens and case. The reference must still be found."""
    r = Reconciler([inv("SVF-100", "C1", 5000)], CUST)
    res = r.reconcile([txn(5000, "neft/ anand sweets/ inv svf100")])
    assert res.allocations and res.allocations[0].invoice_no == "SVF-100"


def test_exact_amount_uses_the_customer_name_as_corroboration():
    r = Reconciler([inv("SVF-200", "C1", 7500)], CUST)
    res = r.reconcile([txn(7500, "UPI/12345/ANAND SWEETS")])
    assert res.allocations[0].method is MatchMethod.EXACT_AMOUNT


def test_short_payment_within_tolerance_is_accepted_at_lower_confidence():
    r = Reconciler([inv("SVF-300", "C1", 10000)], CUST)
    res = r.reconcile([txn(9850, "NEFT ANAND SWEETS less bank charges")])
    assert res.allocations
    assert res.allocations[0].method is MatchMethod.FUZZY_AMOUNT
    assert res.allocations[0].confidence < 0.85


def test_one_payment_settling_several_invoices():
    invoices = [inv("SVF-1", "C1", 1000), inv("SVF-2", "C1", 2000), inv("SVF-3", "C1", 3000)]
    res = Reconciler(invoices, CUST).reconcile([txn(6000, "NEFT ANAND SWEETS consolidated")])
    assert {a.invoice_no for a in res.allocations} == {"SVF-1", "SVF-2", "SVF-3"}
    assert res.allocations[0].method is MatchMethod.MULTI_INVOICE


def test_never_guesses_on_thin_evidence():
    """An advance from a customer with no matching invoice must NOT be posted."""
    r = Reconciler([inv("SVF-400", "C1", 50000)], CUST)
    res = r.reconcile([txn(25000, "NEFT ANAND SWEETS advance for Q4")])
    assert res.allocations == []
    assert len(res.exceptions) == 1


def test_unrelated_credit_is_an_exception_not_income():
    r = Reconciler([inv("SVF-500", "C1", 500)], CUST)
    res = r.reconcile([txn(412.75, "INT CREDIT SAVINGS ACCOUNT")])
    assert res.exceptions and res.allocations == []


def test_partial_allocation_leaves_the_remainder_open():
    r = Reconciler([inv("SVF-600", "C1", 10000)], CUST)
    res = r.reconcile([txn(4000, "NEFT ANAND SWEETS INV SVF-600")])
    open_after = cashflow.open_invoices(
        [inv("SVF-600", "C1", 10000)], res.allocations, CUST, AS_OF)
    assert open_after[0].outstanding == pytest.approx(6000)


# ------------------------------------------------------------------------ aging
def test_aging_buckets_are_boundary_correct():
    invoices = [inv("A", "C1", 100, date(2026, 11, 4)),   # 30 days  -> 0-30
                inv("B", "C1", 200, date(2026, 10, 4)),   # 61 days  -> 61-90
                inv("C", "C1", 300, date(2026, 8, 1))]    # 125 days -> 90+
    rows = cashflow.open_invoices(invoices, [], CUST, AS_OF)
    buckets = {r.invoice.invoice_no: r.bucket for r in rows}
    assert buckets == {"A": "0-30", "B": "61-90", "C": "90+"}


def test_fully_paid_invoice_disappears_from_receivables():
    from saffron.models import Allocation
    invoices = [inv("A", "C1", 1000)]
    allocs = [Allocation("T1", "A", 1000.0, MatchMethod.EXACT_REF, 0.99)]
    assert cashflow.open_invoices(invoices, allocs, CUST, AS_OF) == []


# --------------------------------------------------------------------- payables
VENDORS = {
    "V1": Vendor("V1", "Critical Supplier", criticality=3, early_pay_discount_pct=0.0, discount_window_days=0),
    "V2": Vendor("V2", "Discounted Supplier", criticality=1, early_pay_discount_pct=2.0, discount_window_days=10),
}


def test_criticality_outranks_discount():
    crit = VendorBill("B1", "V1", AS_OF, 10000)          # due today, critical
    disc = VendorBill("B2", "V2", AS_OF, 10000)          # due today, 2% discount
    d = cashflow.plan_payments([disc, crit], VENDORS, 10000, AS_OF)
    assert d[0].bill.bill_no == "B1", "a critical supplier must be paid before a 2% discount"


def test_overdue_days_dominate():
    overdue = VendorBill("B1", "V1", date(2026, 11, 4), 5000)   # 30 days late
    current = VendorBill("B2", "V2", AS_OF, 5000)               # due today
    d = cashflow.plan_payments([current, overdue], VENDORS, 10000, AS_OF)
    assert d[0].bill.bill_no == "B1"


def test_cash_constraint_blocks_but_still_reports_the_bill():
    bills = [VendorBill("B1", "V1", AS_OF, 60000), VendorBill("B2", "V2", AS_OF, 50000)]
    d = cashflow.plan_payments(bills, VENDORS, 100000, AS_OF)
    paid = [x for x in d if x.pay]
    assert sum(x.bill.amount for x in paid) <= 100000
    assert len(d) == 2, "every bill is reported, paid or not — silent omission is how payables get lost"


def test_discount_value_only_counts_inside_the_window():
    v = Vendor("V9", "X", criticality=1, early_pay_discount_pct=2.0, discount_window_days=5)
    inside = VendorBill("B1", "V9", AS_OF, 10000)                 # due today, inside window
    outside = VendorBill("B2", "V9", date(2026, 10, 1), 10000)    # long overdue, window gone
    assert cashflow.vendor_priority(inside, v, AS_OF)[1] == pytest.approx(200.0)
    assert cashflow.vendor_priority(outside, v, AS_OF)[1] == pytest.approx(0.0)


# ------------------------------------------------------------------- ingestion
def test_both_bank_formats_parse(tmp_path):
    (tmp_path / "h.csv").write_text(
        "txn_id,date,narration,withdrawal,deposit\n"
        "H1,25/11/2026,NEFT ANAND SWEETS,,5000.00\n"
        "H2,25/11/2026,RTGS PAYMENT OUT,1200.00,\n", encoding="utf-8")
    (tmp_path / "i.csv").write_text(
        "sl_no,value_date,remarks,cheque_ref,credit_amount\n"
        "I1,2026-11-25,RTGS Cafe Madras,SVF-9,\"12,500.00\"\n", encoding="utf-8")

    h = ingest.load_bank_hdfc(tmp_path / "h.csv")
    i = ingest.load_bank_icici(tmp_path / "i.csv")
    assert len(h) == 1 and h[0].amount == 5000.0      # withdrawals excluded
    assert len(i) == 1 and i[0].amount == 12500.0    # thousands separator handled
    assert i[0].reference == "SVF-9"
