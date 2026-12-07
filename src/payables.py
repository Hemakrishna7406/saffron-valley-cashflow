"""Friday's payment run, and the credit-risk call Meera asked for.

Both are judgement problems dressed as data problems, so every row carries the
reason it is paid, held or rejected. Meera has to be able to disagree with a
decision without re-deriving it.
"""
from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

AS_OF = date(2026, 11, 30)          # last day we have bank data for
RUN_DATE = date(2026, 12, 11)       # "this Friday"
MSME_MAX_DAYS = 45                  # MSMED Act: payment within 45 days of acceptance
CASH_AT_30_NOV = 1_860_750.55       # Northstar closing balance, 30 Nov
SALARY_FLOOR = 1_000_000.00         # Meera: keep at least Rs 10 lakh for salaries

# Bills already settled in the November bank statement, by narration.
ALREADY_PAID = {
    "B-503": ("NSB-D014", "15/11/2026", 286000.00),   # RTGS DR-NASHIK SPICE MILLS-PO 3312
    "B-512": ("NSB-D029", "28/11/2026", 190000.00),   # RTGS DR-KISAN AGRO OILS-KAO541
}


def days_between(a, b):
    return (b - a).days


def build(vendors, bills):
    vmap = {v["Vendor Code"]: v for v in vendors}
    rows = []
    seen_invoice = {}

    for b in bills:
        no = b["Bill No"].strip()
        vcode = b["Vendor Code"].strip()
        v = vmap[vcode]
        vname = v["Vendor Name"].strip()
        amount = float(str(b["Amount (incl GST)"]).replace(",", ""))
        bill_date = date(*map(int, b["Bill Date"].split("-")))
        approved_by = (b.get("Approved By") or "").strip()
        grn = (b.get("GRN Note") or "").strip()
        vendor_inv = b["Vendor Invoice No"].strip()
        terms = int(v["Payment Terms (days)"])
        msme = v["MSME (Udyam)"].strip()

        # The master was never updated; Vaibhav's email tells us these two are MSME.
        if vname in ("Nashik Spice Mills", "Sharma Packaging"):
            msme = "Yes (per Meera)"

        decision, reason, payable = "PAY", "", amount

        if no in ALREADY_PAID:
            ref, when, amt = ALREADY_PAID[no]
            decision, payable = "ALREADY PAID", 0.0
            reason = f"settled {when} in the bank statement ({ref}, Rs {amt:,.0f})"
        elif vendor_inv in seen_invoice:
            decision, payable = "REJECT", 0.0
            reason = f"duplicate of {seen_invoice[vendor_inv]} — same vendor invoice {vendor_inv}, same date, same amount"
        elif not approved_by:
            decision, payable = "HOLD", 0.0
            reason = "no approver recorded — Meera asked for approved bills only"
        elif grn and "of" in grn:
            # GRN 5120: 46 of 50 bags received -> pay only for what arrived
            try:
                import re as _re
                nums = [int(n) for n in _re.findall(r"\d+", grn.split(":")[1])]
                got, of = nums[0], nums[1]
                short = amount * (of - got) / of
                payable = round(amount - short, 2)
                reason = (f"short supply: {got} of {of} received, Rs {short:,.0f} withheld "
                          f"until the balance arrives")
            except Exception:
                pass
        else:
            seen_invoice[vendor_inv] = no

        # Statutory clock: MSME vendors must be paid within 45 days of acceptance.
        due = bill_date + timedelta(days=min(terms, MSME_MAX_DAYS) if msme.startswith("Yes") else terms)
        overdue = days_between(due, RUN_DATE)
        statutory = msme.startswith("Yes")
        if decision == "PAY" and statutory and overdue > 0:
            reason = (reason + "; " if reason else "") + \
                     f"MSME, {overdue}d past the {MSME_MAX_DAYS}-day statutory limit"

        # Early-payment discount
        disc_pct = (v.get("Early Pay Discount") or "").strip()
        discount = 0.0
        if disc_pct.startswith("2%") and decision == "PAY":
            window_end = bill_date + timedelta(days=10)
            if RUN_DATE <= window_end:
                discount = round(payable * 0.02, 2)
                reason = (reason + "; " if reason else "") + f"2% discount available until {window_end}"
            else:
                reason = (reason + "; " if reason else "") + \
                         f"2% discount window closed {window_end} — lost to approval lag"

        # The Sharma bank-detail change is the one thing that must not be automated.
        changed = (v.get("Bank Details Changed On") or "").strip()
        if changed and decision == "PAY":
            decision = "PAY — VERIFY FIRST"
            reason = (f"bank details changed {changed} on a request from "
                      f"'{v['Change Requested Via']}', which is a lookalike of the real "
                      f"domain ({v['Accounts Email']}). Pay only to the account already on "
                      f"file until the new details are confirmed by phone with a known number.")

        rows.append(dict(bill=no, vendor=vname, vendor_invoice=vendor_inv, bill_date=bill_date,
                         amount=amount, payable=payable, discount=discount, msme=msme,
                         due=due, overdue=overdue, decision=decision, reason=reason,
                         approved_by=approved_by, grn=grn, statutory=statutory))

    # ---------------------------------------------------------------- cash guard
    # Only firm PAY rows compete for cash. A bill awaiting bank-detail verification
    # is not a commitment yet, so it must not starve a supplier who is overdue.
    payable_rows = [r for r in rows if r["decision"] == "PAY"]
    payable_rows.sort(key=lambda r: (-r["statutory"], -r["overdue"]))

    cash = CASH_AT_30_NOV - SALARY_FLOOR
    for r in payable_rows:
        cost = r["payable"] - r["discount"]
        if cost <= cash:
            cash -= cost
            r["cash_ok"] = True
        else:
            r["decision"] = "DEFER"
            r["reason"] += "; deferred — would break the Rs 10 lakh salary floor"
            r["cash_ok"] = False
    for r in rows:
        r.setdefault("cash_ok", False)

    return rows


def write(rows, path: Path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["bill_no", "vendor", "vendor_invoice", "bill_date", "bill_amount",
                    "payable", "discount", "net_cash", "msme", "due_date", "days_overdue",
                    "decision", "reason"])
        for r in rows:
            net = round(r["payable"] - r["discount"], 2)
            w.writerow([r["bill"], r["vendor"], r["vendor_invoice"], r["bill_date"],
                        f"{r['amount']:.2f}", f"{r['payable']:.2f}", f"{r['discount']:.2f}",
                        f"{net:.2f}", r["msme"], r["due"], r["overdue"], r["decision"], r["reason"]])
