"""Loaders. Two banks, two formats, one Tally export.

The banks do not agree on anything — different date formats, different columns,
different places to put the invoice reference. Normalising that is the first
half of the problem.
"""
from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path

from .models import BankTxn, Customer, Invoice, Vendor, VendorBill

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y")


def parse_date(raw: str) -> date:
    raw = (raw or "").strip()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unparseable date: {raw!r}")


def _rows(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def load_bank_hdfc(path: Path) -> list[BankTxn]:
    """HDFC: date, narration (invoice ref buried inside free text), withdrawal, deposit."""
    out = []
    for r in _rows(path):
        amt = (r.get("deposit") or "").strip()
        if not amt:
            continue                      # withdrawals are not customer receipts
        out.append(BankTxn(
            txn_id=r["txn_id"].strip(),
            bank="HDFC",
            value_date=parse_date(r["date"]),
            amount=float(amt.replace(",", "")),
            narration=r.get("narration", "").strip(),
        ))
    return out


def load_bank_icici(path: Path) -> list[BankTxn]:
    """ICICI: separate Remarks column, dd/mm/yyyy, credit column named differently."""
    out = []
    for r in _rows(path):
        amt = (r.get("credit_amount") or "").strip()
        if not amt:
            continue
        out.append(BankTxn(
            txn_id=r["sl_no"].strip(),
            bank="ICICI",
            value_date=parse_date(r["value_date"]),
            amount=float(amt.replace(",", "")),
            narration=r.get("remarks", "").strip(),
            reference=r.get("cheque_ref", "").strip(),
        ))
    return out


def load_invoices(path: Path) -> list[Invoice]:
    return [
        Invoice(
            invoice_no=r["invoice_no"].strip(),
            customer_id=r["customer_id"].strip(),
            invoice_date=parse_date(r["invoice_date"]),
            due_date=parse_date(r["due_date"]),
            amount=float(r["amount"].replace(",", "")),
        )
        for r in _rows(path)
    ]


def load_customers(path: Path) -> dict[str, Customer]:
    return {
        r["customer_id"].strip(): Customer(
            customer_id=r["customer_id"].strip(),
            name=r["name"].strip(),
            credit_days=int(r.get("credit_days") or 30),
            segment=(r.get("segment") or "standard").strip(),
        )
        for r in _rows(path)
    }


def load_vendors(path: Path) -> dict[str, Vendor]:
    return {
        r["vendor_id"].strip(): Vendor(
            vendor_id=r["vendor_id"].strip(),
            name=r["name"].strip(),
            criticality=int(r.get("criticality") or 1),
            early_pay_discount_pct=float(r.get("early_pay_discount_pct") or 0),
            discount_window_days=int(r.get("discount_window_days") or 0),
        )
        for r in _rows(path)
    }


def load_vendor_bills(path: Path) -> list[VendorBill]:
    return [
        VendorBill(
            bill_no=r["bill_no"].strip(),
            vendor_id=r["vendor_id"].strip(),
            due_date=parse_date(r["due_date"]),
            amount=float(r["amount"].replace(",", "")),
        )
        for r in _rows(path)
    ]
