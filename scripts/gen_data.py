"""Synthetic data generator with ground truth.

The point of generating the data rather than hand-writing it is the truth file:
every bank transaction records which invoice it is *supposed* to settle, so the
reconciler can be scored instead of eyeballed. A matching engine without a
measured accuracy is an opinion.

The generator deliberately produces the awkward cases a real Indian bank
statement contains: invoice refs buried in free-text narration, one payment
covering three invoices, short payments with a deduction, payments with no
reference at all, and an advance from a customer with no invoice yet.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

random.seed(7)

OUT = Path(__file__).resolve().parent.parent / "data"
TODAY = date(2026, 12, 4)

CUSTOMERS = [
    ("C001", "Anand Sweets", 30, "key"),
    ("C002", "Big Bazaar Retail", 45, "key"),
    ("C003", "Cafe Madras", 30, "standard"),
    ("C004", "Dilli Haat Stores", 30, "standard"),
    ("C005", "Everest Caterers", 60, "key"),
    ("C006", "FreshMart Chain", 30, "standard"),
    ("C007", "Ganesh Provisions", 30, "standard"),
    ("C008", "Himalaya Grocers", 45, "standard"),
]

VENDORS = [
    ("V001", "Krishna Packaging", 3, 2.0, 10),
    ("V002", "Metro Logistics", 3, 0.0, 0),
    ("V003", "Nandini Dairy Supply", 3, 1.0, 7),
    ("V004", "Om Printers", 1, 2.0, 15),
    ("V005", "Prime Cold Storage", 2, 0.0, 0),
    ("V006", "Sunrise Cleaning", 1, 0.0, 0),
]


def main() -> None:
    OUT.mkdir(exist_ok=True)

    # ---- customers ----------------------------------------------------
    with (OUT / "customers.csv").open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["customer_id", "name", "credit_days", "segment"])
        w.writerows(CUSTOMERS)

    # ---- invoices -----------------------------------------------------
    invoices = []
    n = 1000
    for cid, name, credit, _seg in CUSTOMERS:
        for _ in range(random.randint(4, 7)):
            n += 1
            inv_date = TODAY - timedelta(days=random.randint(20, 150))
            amount = round(random.choice([12500, 18750, 24000, 31500, 45200, 58800, 74000])
                           * random.uniform(0.85, 1.15), 2)
            invoices.append({
                "invoice_no": f"SVF-{n}",
                "customer_id": cid,
                "invoice_date": inv_date.isoformat(),
                "due_date": (inv_date + timedelta(days=credit)).isoformat(),
                "amount": f"{amount:.2f}",
            })

    with (OUT / "tally_invoices.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(invoices[0])); w.writeheader(); w.writerows(invoices)

    # ---- bank transactions + ground truth ------------------------------
    hdfc, icici, truth = [], [], []
    h_id, i_id = 5000, 9000

    def add(bank: str, inv_no: str | None, amount: float, when: date,
            narration: str, ref: str = "", method: str = "") -> None:
        nonlocal h_id, i_id
        if bank == "HDFC":
            h_id += 1
            hdfc.append({"txn_id": f"H{h_id}", "date": when.strftime("%d/%m/%Y"),
                         "narration": narration, "withdrawal": "",
                         "deposit": f"{amount:.2f}"})
            tid = f"H{h_id}"
        else:
            i_id += 1
            icici.append({"sl_no": f"I{i_id}", "value_date": when.isoformat(),
                          "remarks": narration, "cheque_ref": ref,
                          "credit_amount": f"{amount:.2f}"})
            tid = f"I{i_id}"
        truth.append({"txn_id": tid, "invoice_no": inv_no or "",
                      "amount": f"{amount:.2f}", "method": method or ("unmatched" if not inv_no else "exact")})

    by_cust: dict[str, list[dict]] = {}
    for inv in invoices:
        by_cust.setdefault(inv["customer_id"], []).append(inv)

    # 1. clean payments that quote the invoice number
    for inv in invoices[:14]:
        amt = float(inv["amount"])
        when = date.fromisoformat(inv["due_date"]) - timedelta(days=random.randint(-6, 10))
        name = next(c[1] for c in CUSTOMERS if c[0] == inv["customer_id"])
        if random.random() < 0.5:
            add("HDFC", inv["invoice_no"], amt, when,
                f"NEFT CR {name.upper()} INV {inv['invoice_no']} PMT", method="exact_ref")
        else:
            add("ICICI", inv["invoice_no"], amt, when,
                f"RTGS {name} against {inv['invoice_no']}", ref=inv["invoice_no"], method="exact_ref")

    # 2. payments that never mention the invoice — amount is the only clue
    for inv in invoices[14:24]:
        amt = float(inv["amount"])
        when = date.fromisoformat(inv["due_date"]) + timedelta(days=random.randint(-3, 12))
        name = next(c[1] for c in CUSTOMERS if c[0] == inv["customer_id"])
        add("HDFC", inv["invoice_no"], amt, when,
            f"UPI/{random.randint(10**9, 10**10)}/{name.upper()}", method="exact_amount")

    # 3. short payment with a deduction — within tolerance
    inv = invoices[24]
    amt = float(inv["amount"])
    name = next(c[1] for c in CUSTOMERS if c[0] == inv["customer_id"])
    add("ICICI", inv["invoice_no"], round(amt * 0.985, 2),
        date.fromisoformat(inv["due_date"]), f"{name} part payment less charges", method="fuzzy")

    # 4. one lump sum covering three invoices from the same customer.
    #    Must use invoices NOT already settled above, or the remaining balances no
    #    longer sum to the payment and the case is impossible rather than hard.
    used = {t["invoice_no"] for t in truth if t["invoice_no"]}
    lump_cid = next(
        cid for cid in ("C006", "C007", "C008", "C002")
        if len([i for i in by_cust[cid] if i["invoice_no"] not in used]) >= 3
    )
    # take the three LATEST unused invoices and pay them near the end of the window, so no
    # earlier transaction has already drawn down their balances when this payment lands
    candidates = sorted((i for i in by_cust[lump_cid] if i["invoice_no"] not in used),
                        key=lambda i: i["due_date"], reverse=True)
    group = candidates[:3]
    total = round(sum(float(i["amount"]) for i in group), 2)
    lump_name = next(c[1] for c in CUSTOMERS if c[0] == lump_cid)
    add("HDFC", group[0]["invoice_no"], total, TODAY - timedelta(days=3),
        f"NEFT CR {lump_name.upper()} consolidated", method="multi")

    # 5. a genuine advance — money in, no invoice, must go to the exception queue
    add("ICICI", None, 25000.0, TODAY - timedelta(days=6),
        "NEFT credit Everest Caterers advance for Q4", method="unmatched")

    # 6. noise: an unrelated credit that is not a customer receipt at all
    add("HDFC", None, 412.75, TODAY - timedelta(days=9),
        "INT CREDIT SAVINGS ACCOUNT", method="unmatched")

    with (OUT / "bank_hdfc.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["txn_id", "date", "narration", "withdrawal", "deposit"])
        w.writeheader(); w.writerows(hdfc)
    with (OUT / "bank_icici.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["sl_no", "value_date", "remarks", "cheque_ref", "credit_amount"])
        w.writeheader(); w.writerows(icici)
    with (OUT / "truth.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["txn_id", "invoice_no", "amount", "method"])
        w.writeheader(); w.writerows(truth)

    # ---- vendors and bills ---------------------------------------------
    with (OUT / "vendors.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["vendor_id", "name", "criticality", "early_pay_discount_pct", "discount_window_days"])
        w.writerows(VENDORS)

    bills = []
    b = 700
    for vid, _name, _crit, _disc, _win in VENDORS:
        for _ in range(random.randint(1, 3)):
            b += 1
            due = TODAY + timedelta(days=random.randint(-12, 20))
            bills.append({"bill_no": f"BILL-{b}", "vendor_id": vid, "due_date": due.isoformat(),
                          "amount": f"{round(random.choice([18000, 27500, 43000, 66000, 91000]) * random.uniform(0.9, 1.1), 2):.2f}"})
    with (OUT / "vendor_bills.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["bill_no", "vendor_id", "due_date", "amount"])
        w.writeheader(); w.writerows(bills)

    print(f"customers={len(CUSTOMERS)} invoices={len(invoices)} "
          f"hdfc={len(hdfc)} icici={len(icici)} truth={len(truth)} bills={len(bills)}")


if __name__ == "__main__":
    main()
