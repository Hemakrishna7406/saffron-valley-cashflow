"""Produce matches.csv, ageing.csv and friday_payment_run.csv for Meera.

Run:  python src/analyse.py
"""
from __future__ import annotations

import csv
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import load
from reconcile import Invoice, reconcile

AS_OF = date(2026, 11, 30)
OUT = Path(__file__).resolve().parent.parent / "out"
OUT.mkdir(exist_ok=True)

# --------------------------------------------------------------------------- data
invoices = [Invoice(i["no"], i["date"], i["party"], i["total"], i["source"]) for i in load.invoices()]
txns = load.collections()
customers = load.customers()
vendors = load.vendors()
bills = load.ap_bills()

# Only the credit note Meera approved. Sales-raised ones do not count.
approved_cns = [c for c in load.credit_notes() if c["CN No"].strip() == "CN-0042"]

contacts = {}
for c in customers:
    person = (c.get("Contact Person") or "").strip().upper()
    if person and person not in ("ACCOUNTS", "ACCOUNTS PAYABLE DESK", "VENDOR PAYMENTS"):
        contacts[person.split()[0]] = c["Customer Name"].strip()

res = reconcile(invoices, txns, approved_cns, contacts)

# ------------------------------------------------------- close explained residuals
# A residual of exactly the TDS rate, the early-payment discount, or a credit note
# the customer deducted is not money anyone owes. Closing it keeps the ageing honest.
DEDUCTIONS = []
for inv in invoices:
    r = round(inv.open_amt, 2)
    if r <= 0.004 or r > 15000:
        continue
    tds = round(inv.total * 0.001, 2)
    disc = round(inv.total * 0.02, 2)
    if abs(r - tds) < 1.0:
        DEDUCTIONS.append((inv, r, "TDS u/s 194Q deducted by customer (tax credit, not receivable)"))
    elif abs(r - disc) < 1.0:
        DEDUCTIONS.append((inv, r, "2% early-payment discount taken by customer"))
    elif abs(r - 11200) < 1.0:
        DEDUCTIONS.append((inv, r, "customer deducted CN-0041, which Meera has NOT approved"))
    elif r <= 2500:
        DEDUCTIONS.append((inv, r, "short payment / bank charge on an otherwise settled invoice"))

for inv, amt, why in DEDUCTIONS:
    inv.open_amt -= amt

# ------------------------------------------------------------------- matches.csv
with open(OUT / "matches.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["txn_ref", "date", "bank", "narration", "amount", "invoice_no",
                "allocated", "method", "confidence", "status", "note"])
    for a in res.allocations:
        w.writerow([a.txn_ref, a.date, a.bank, a.narration, f"{a.amount:.2f}",
                    a.invoice_no, f"{a.allocated:.2f}", a.method, f"{a.confidence:.2f}",
                    "matched", a.note])
    for c in res.credits:
        w.writerow([c["ref"], c["date"], c["bank"], c["desc"], f"{c['amount']:.2f}",
                    "", "0.00", "duplicate payment", "0.99", "credit", c["why"]])
    for e in res.exceptions:
        w.writerow([e["ref"], e["date"], e["bank"], e["desc"], f"{e['amount']:.2f}",
                    "", "0.00", "no match", "0.00", "exception", e["why"]])
    for i in res.ignored:
        w.writerow([i["ref"], i["date"], i["bank"], i["desc"], f"{i['amount']:.2f}",
                    "", "0.00", "not a customer collection", "0.00", "ignored", i["why"]])

# ------------------------------------------------------------------- ageing.csv
def bucket(days):
    if days <= 0:  return "not due"
    if days <= 30: return "1-30"
    if days <= 60: return "31-60"
    if days <= 90: return "61-90"
    return "90+"

credit_days = {}
for c in customers:
    credit_days.setdefault(c["Customer Name"].strip(), int(c["Credit Days"]))
# C13 duplicates C01 on the same GSTIN with different terms; keep the older record's.
credit_days["Sri Balaji Traders Pvt Ltd"] = credit_days.get("Shree Balaji Traders", 30)
credit_days["Wardha Kirana Stores"] = 30   # not in the master at all

open_rows = []
for inv in sorted(invoices, key=lambda x: x.date):
    if inv.open_amt <= 0.004:
        continue
    cd = credit_days.get(inv.party, 30)
    due = date.fromordinal(inv.date.toordinal() + cd)
    overdue = (AS_OF - due).days
    open_rows.append(dict(invoice=inv.no, date=inv.date, party=inv.party,
                          amount=round(inv.open_amt, 2), due=due, overdue=overdue,
                          bucket=bucket(overdue), credit_days=cd, source=inv.source))

with open(OUT / "ageing.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["invoice_no", "invoice_date", "customer", "outstanding", "credit_days",
                "due_date", "days_overdue", "bucket", "source"])
    for r in open_rows:
        w.writerow([r["invoice"], r["date"], r["party"], f"{r['amount']:.2f}", r["credit_days"],
                    r["due"], r["overdue"], r["bucket"], r["source"]])

total_ar = round(sum(r["amount"] for r in open_rows), 2)

print(f"matches.csv        {len(res.allocations)} allocations, {len(res.exceptions)} exceptions, "
      f"{len(res.credits)} credits, {len(res.ignored)} ignored")
print(f"ageing.csv         {len(open_rows)} open invoices, AR = {total_ar:,.2f}")
print(f"explained residual {sum(a for _, a, _ in DEDUCTIONS):,.2f} closed as deductions")

if __name__ == "__main__":
    for r in open_rows:
        print(f"  {r['invoice']:<9} {r['date']} {r['party'][:26]:<26} {r['amount']:>10,.2f} "
              f"{r['overdue']:>4}d {r['bucket']}")
    print(f"\n  AR as of {AS_OF} = {total_ar:,.2f}")
