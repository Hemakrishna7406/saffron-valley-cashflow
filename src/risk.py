"""Who to stop supplying, and can the DSO promise be met."""
from __future__ import annotations
from datetime import date

AS_OF = date(2026, 11, 30)

def exposure(open_rows):
    by = {}
    for r in open_rows:
        c = by.setdefault(r["party"], dict(customer=r["party"], total=0.0, overdue=0.0,
                                           worst_days=0, invoices=[]))
        c["total"] += r["amount"]
        c["invoices"].append(r["invoice"])
        if r["overdue"] > 0:
            c["overdue"] += r["amount"]
            c["worst_days"] = max(c["worst_days"], r["overdue"])
    return by


def credit_call(by_party, events):
    """events: dict of customer -> list of behavioural notes."""
    out = []
    for party, c in by_party.items():
        notes = events.get(party, [])
        if any("bounced" in n.lower() or "insufficient" in n.lower() for n in notes):
            verdict, why = "STOP", ("cheque returned for insufficient funds, and "
                                    f"Rs {c['overdue']:,.0f} is already {c['worst_days']} days overdue")
        elif c["total"] >= 500000 and c["overdue"] > 0:
            verdict, why = "HOLD NEW ORDERS", (
                f"largest exposure at Rs {c['total']:,.0f}; Rs {c['overdue']:,.0f} overdue "
                f"{c['worst_days']}d. Do not cut them off — escalate instead")
        elif c["overdue"] > 0 and c["worst_days"] > 30:
            verdict, why = "WATCH", f"Rs {c['overdue']:,.0f} overdue up to {c['worst_days']}d"
        elif c["overdue"] > 0:
            verdict, why = "OK", f"within terms; Rs {c['overdue']:,.0f} just past due"
        else:
            verdict, why = "OK", "nothing overdue"
        out.append(dict(customer=party, exposure=round(c["total"], 2),
                        overdue=round(c["overdue"], 2), worst_days=c["worst_days"],
                        verdict=verdict, why=why, notes=notes))
    return sorted(out, key=lambda x: (x["verdict"] != "STOP", -x["overdue"]))


def dso(open_rows, nov_sales, days=30):
    ar = sum(r["amount"] for r in open_rows)
    return round(ar / (nov_sales / days), 1) if nov_sales else 0.0


def dso_path(open_rows, nov_sales, target=25.0):
    """How much must be collected by 31 Dec to hit the promised DSO."""
    current = dso(open_rows, nov_sales)
    required_ar = target * nov_sales / 30
    return dict(current=current, target=target, ar_now=round(sum(r["amount"] for r in open_rows), 2),
                ar_needed=round(required_ar, 2),
                collect=round(sum(r["amount"] for r in open_rows) - required_ar, 2))
