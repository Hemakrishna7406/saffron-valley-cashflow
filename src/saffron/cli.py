"""CLI: run the whole pipeline and write the board pack.

    python -m saffron.cli --data data --out out --cash 400000

Produces, in --out:
    reconciliation.csv   every allocation, with method and confidence
    exceptions.csv       payments the system refused to guess on
    aging.csv            open invoices with age buckets
    payables.csv         Friday's payment run, in priority order
    report.md            the one-page summary Meera would actually read
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
from pathlib import Path

from . import cashflow, dashboard, ingest
from .models import Allocation
from .reconcile import Reconciler


def _write(path: Path, rows: list[dict], fields: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def score_against_truth(allocs: list[Allocation], exceptions, truth: dict[str, str]) -> dict:
    """Measure the reconciler instead of trusting it.

    A transaction is 'correct' when every invoice it was allocated to is the one the
    truth file says it should settle. Multi-invoice lump sums are correct when the
    primary invoice matches.
    """
    by_txn: dict[str, list[str]] = {}
    for a in allocs:
        by_txn.setdefault(a.txn_id, []).append(a.invoice_no)

    correct = wrong = missed = 0
    for txn_id, expected in truth.items():
        got = by_txn.get(txn_id, [])
        if not expected:
            # truth says this should NOT match (advance / bank interest)
            if got:
                wrong += 1
            else:
                correct += 1
            continue
        if not got:
            missed += 1
        elif expected in got:
            correct += 1
        else:
            wrong += 1

    total = len(truth)
    return {
        "total": total,
        "correct": correct,
        "wrong": wrong,
        "missed": missed,
        "accuracy": round(correct / total * 100, 1) if total else 0.0,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="saffron", description=__doc__)
    ap.add_argument("--data", default="data")
    ap.add_argument("--out", default="out")
    ap.add_argument("--as-of", default="2026-12-04")
    ap.add_argument("--cash", type=float, default=400000.0, help="cash available for Friday's vendor run")
    args = ap.parse_args(argv)

    data, out = Path(args.data), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    as_of = date.fromisoformat(args.as_of)

    customers = ingest.load_customers(data / "customers.csv")
    invoices = ingest.load_invoices(data / "tally_invoices.csv")
    vendors = ingest.load_vendors(data / "vendors.csv")
    bills = ingest.load_vendor_bills(data / "vendor_bills.csv")

    txns = ingest.load_bank_hdfc(data / "bank_hdfc.csv") + ingest.load_bank_icici(data / "bank_icici.csv")

    rec = Reconciler(invoices, customers).reconcile(txns)
    open_inv = cashflow.open_invoices(invoices, rec.allocations, customers, as_of)
    aging = cashflow.aging_summary(open_inv)
    days = cashflow.dso(invoices, rec.allocations, as_of)
    decisions = cashflow.plan_payments(bills, vendors, args.cash, as_of)

    truth: dict[str, str] = {}
    if (data / "truth.csv").exists():
        with (data / "truth.csv").open(encoding="utf-8-sig") as f:
            truth = {r["txn_id"]: r["invoice_no"] for r in csv.DictReader(f)}
    acc = score_against_truth(rec.allocations, rec.exceptions, truth) if truth else None

    _write(out / "reconciliation.csv",
           [{"txn_id": a.txn_id, "invoice_no": a.invoice_no, "amount": f"{a.amount:.2f}",
             "method": a.method.value, "confidence": a.confidence, "note": a.note}
            for a in rec.allocations],
           ["txn_id", "invoice_no", "amount", "method", "confidence", "note"])

    _write(out / "exceptions.csv",
           [{"txn_id": t.txn_id, "bank": t.bank, "value_date": t.value_date.isoformat(),
             "amount": f"{t.amount:.2f}", "narration": t.narration}
            for t in rec.exceptions],
           ["txn_id", "bank", "value_date", "amount", "narration"])

    _write(out / "aging.csv",
           [{"invoice_no": o.invoice.invoice_no, "customer": o.customer_name,
             "due_date": o.invoice.due_date.isoformat(), "outstanding": f"{o.outstanding:.2f}",
             "days_overdue": o.days_overdue, "bucket": o.bucket}
            for o in open_inv],
           ["invoice_no", "customer", "due_date", "outstanding", "days_overdue", "bucket"])

    _write(out / "payables.csv",
           [{"bill_no": d.bill.bill_no, "vendor": d.vendor_name, "amount": f"{d.bill.amount:.2f}",
             "due_date": d.bill.due_date.isoformat(), "days_overdue": d.days_overdue,
             "discount_value": f"{d.discount_value:.2f}", "priority": d.priority,
             "pay": "yes" if d.pay else "no", "reason": d.reason}
            for d in decisions],
           ["bill_no", "vendor", "amount", "due_date", "days_overdue",
            "discount_value", "priority", "pay", "reason"])

    total_ar = sum(o.outstanding for o in open_inv)
    to_pay = [d for d in decisions if d.pay]
    lines = [
        "# Saffron Valley Foods — cash position",
        f"_As of {as_of.isoformat()} · generated by the Saffron pipeline_",
        "",
        "## Headline",
        f"- **Receivables outstanding: ₹{total_ar:,.0f}** across {len(open_inv)} open invoices",
        f"- **Cash allocated to this Friday's vendor run: ₹{sum(d.bill.amount for d in to_pay):,.0f}** "
        f"of ₹{args.cash:,.0f} available",
        f"- **{len(rec.exceptions)} payments could not be matched automatically** "
        f"(₹{rec.exception_amount:,.0f}) and need one person, once",
        f"- DSO ≈ **{days} days**",
        "",
        "## Receivables by age",
        "",
        "| Customer | 0-30 | 31-60 | 61-90 | 90+ | Total |",
        "|---|---|---|---|---|---|",
    ]
    for cust, row in sorted(aging.items(), key=lambda kv: -kv[1].get("total", 0)):
        lines.append(
            f"| {cust} | ₹{row['0-30']:,.0f} | ₹{row['31-60']:,.0f} | "
            f"₹{row['61-90']:,.0f} | ₹{row['90+']:,.0f} | ₹{row.get('total', 0):,.0f} |"
        )

    lines += ["", "## Friday's payment run", "", "| Vendor | Amount | Overdue | Discount | Pay | Why |",
              "|---|---|---|---|---|---|"]
    for d in decisions:
        lines.append(
            f"| {d.vendor_name} | ₹{d.bill.amount:,.0f} | {d.days_overdue}d | "
            f"₹{d.discount_value:,.0f} | {'✅' if d.pay else '—'} | {d.reason} |"
        )

    if acc:
        lines += ["", "## Reconciliation quality (measured against ground truth)", "",
                  f"- {acc['correct']}/{acc['total']} transactions handled correctly "
                  f"(**{acc['accuracy']}%**)",
                  f"- {acc['wrong']} matched to the wrong invoice · {acc['missed']} left unmatched",
                  "",
                  "_Wrong matches are the number that matters. An unmatched payment is visible; "
                  "a wrongly matched one silently corrupts the receivables figure._"]

    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # one self-contained page: Meera asked to stop living in spreadsheets, so a CSV
    # dump is not an acceptable answer on its own.
    (out / "dashboard.html").write_text(
        dashboard.render(
            as_of=as_of,
            total_ar=total_ar,
            open_count=len(open_inv),
            dso_days=days,
            exceptions=[{"txn_id": t.txn_id, "bank": t.bank,
                         "value_date": t.value_date.isoformat(), "amount": t.amount,
                         "narration": t.narration} for t in rec.exceptions],
            aging_rows=[{"customer": c, **r} for c, r in
                        sorted(aging.items(), key=lambda kv: -kv[1].get("total", 0))],
            payables=[{"vendor": d.vendor_name, "amount": d.bill.amount,
                       "days_overdue": d.days_overdue, "discount_value": d.discount_value,
                       "pay": d.pay, "reason": d.reason} for d in decisions],
            accuracy=acc,
            cash_available=args.cash,
        ),
        encoding="utf-8",
    )

    print(f"matched {len(rec.allocations)} allocations across {len(rec.per_txn)} payments; "
          f"{len(rec.exceptions)} exceptions")
    if acc:
        print(f"accuracy vs ground truth: {acc['accuracy']}% "
              f"({acc['correct']}/{acc['total']}, wrong={acc['wrong']}, missed={acc['missed']})")
    print(f"receivables ₹{total_ar:,.0f} · DSO {days}d · paying {len(to_pay)} of {len(decisions)} bills")
    print(f"report -> {out/'report.md'}")
    print(f"dashboard -> {out/'dashboard.html'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
