"""One self-contained page for Meera. Read-only: it never moves money or posts."""
from __future__ import annotations

import html
from datetime import date


def m(x: float) -> str:
    """Indian grouping: 12,52,860 not 1,252,860. Meera reads in lakh, and a rupee
    figure grouped the Western way is a small but constant distraction for her."""
    neg = x < 0
    whole = f"{abs(x):.0f}"
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:]); head = head[:-2]
        if head: parts.insert(0, head)
        whole = ",".join(parts) + "," + tail
    return ("-" if neg else "") + "₹" + whole


CSS = """
:root{--ink:#12181f;--mute:#66707c;--line:#e3e7ec;--bg:#fbfcfd;--card:#fff;
--good:#0f7b4f;--warn:#a35b00;--bad:#b3261e;--accent:#1a4d8f}
*{box-sizing:border-box}
body{margin:0;font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif;
color:var(--ink);background:var(--bg)}
.wrap{max-width:1260px;margin:0 auto;padding:28px 20px 64px}
h1{font-size:26px;margin:0 0 4px}
h2{font-size:17px;margin:34px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
.sub{color:var(--mute);font-size:13.5px;margin-bottom:22px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card .k{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mute)}
.card .v{font-size:23px;font-weight:650;margin-top:4px}
.card .n{font-size:12.5px;color:var(--mute);margin-top:3px}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--line);
border-radius:10px;overflow:hidden;font-size:13.5px}
th{text-align:left;background:#f4f6f9;font-weight:600;padding:9px 11px;border-bottom:1px solid var(--line);
white-space:nowrap}
td{padding:9px 11px;border-bottom:1px solid #eef1f5;vertical-align:top}
tr:last-child td{border-bottom:none}
.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.nowrap{white-space:nowrap}
.tbl{overflow-x:auto}
.tbl table{table-layout:fixed;width:100%;min-width:1040px}
.tbl td,.tbl th{overflow-wrap:anywhere;height:1px;padding-top:9px;padding-bottom:9px}

.tag{display:inline-block;padding:2px 8px;border-radius:999px;font-size:11.5px;font-weight:600}
.t-stop{background:#fdeceb;color:var(--bad)}
.t-hold{background:#fff4e5;color:var(--warn)}
.t-ok{background:#e9f6ef;color:var(--good)}
.t-pay{background:#e9f6ef;color:var(--good)}
.t-ver{background:#fff4e5;color:var(--warn)}
.t-no{background:#f1f3f6;color:var(--mute)}
.note{background:#fff8e6;border:1px solid #f0d9a8;border-left:4px solid var(--warn);
border-radius:8px;padding:12px 14px;margin:12px 0;font-size:13.5px}
.bad{background:#fdeceb;border-color:#f3c4c0;border-left-color:var(--bad)}
.muted{color:var(--mute)}
footer{margin-top:44px;padding-top:14px;border-top:1px solid var(--line);
color:var(--mute);font-size:12.5px}
"""


def _row(cells, cls=None):
    tds = "".join(f"<td class='{c[1]}'>{c[0]}</td>" if isinstance(c, tuple) else f"<td>{c}</td>"
                  for c in cells)
    return f"<tr>{tds}</tr>"


def render(*, as_of, total_ar, n_open, dso_now, dso_target, collect_needed, nov_sales,
           ageing, matches, exceptions, credits, ignored, payments, risk, cash_after):
    e = html.escape
    age_rows = "".join(_row([
        (r["invoice"], "nowrap"), (r["date"].strftime("%d %b %Y"), "nowrap"), e(r["party"]),
        (m(r["amount"]), "num"), (str(r["credit_days"]), "nowrap"),
        (r["due"].strftime("%d %b %Y"), "nowrap"),
        (f"{r['overdue']}d" if r["overdue"] > 0 else "not due", "num"),
        (r["bucket"], "nowrap"),
    ]) for r in ageing)

    pay_rows = "".join(_row([
        (r["bill"], "nowrap"), e(r["vendor"]), (e(r["vendor_invoice"]), "nowrap"),
        (r["bill_date"].strftime("%d %b"), "nowrap"),
        (m(r["amount"]), "num"), (m(r["payable"]), "num"),
        (f"<span class='tag {_paycls(r['decision'])}'>{e(r['decision'])}</span>", "nowrap"),
        (e(r["reason"]), "wrap"),
    ]) for r in payments)

    risk_rows = "".join(_row([
        e(r["customer"]), (m(r["exposure"]), "num"), (m(r["overdue"]), "num"),
        (f"{r['worst_days']}d", "nowrap"),
        f"<span class='tag {_riskcls(r['verdict'])}'>{e(r['verdict'])}</span>",
        e(r["why"]),
    ]) for r in risk)

    exc_rows = "".join(_row([r["ref"], str(r["date"]), e(r["bank"]),
                             (m(r["amount"]), "num"), e(r["desc"][:70])]) for r in exceptions)
    cred_rows = "".join(_row([r["ref"], str(r["date"]), (m(r["amount"]), "num"), e(r["why"])])
                        for r in credits)

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Saffron Valley — cash position at {as_of}</title><style>{CSS}</style></head><body>
<div class="wrap">
<h1>Saffron Valley Foods — cash position</h1>
<div class="sub">As of {as_of} · built from Meera's Tally export, both bank statements and the
four Nagpur branch invoices · <b>read-only</b></div>

<div class="cards">
  <div class="card"><div class="k">Receivables outstanding</div>
    <div class="v">{m(total_ar)}</div><div class="n">{n_open} open invoices</div></div>
  <div class="card"><div class="k">DSO (November)</div>
    <div class="v">{dso_now} days</div><div class="n">target {dso_target} by 31 Dec</div></div>
  <div class="card"><div class="k">To collect to hit target</div>
    <div class="v">{m(collect_needed)}</div><div class="n">on Nov sales of {m(nov_sales)}</div></div>
  <div class="card"><div class="k">Cash after Friday's run</div>
    <div class="v">{m(cash_after)}</div><div class="n">salary floor ₹10,00,000 held</div></div>
</div>

<div class="note bad"><b>Her team's ₹15.4 lakh is overstated by about ₹2.9 lakh.</b>
The real figure is {m(total_ar)}. The difference is November receipts that were never
matched — a ₹1,40,000 lump sum covering three Konkan invoices, Metro paying net of an
approved credit note, Om Sai paying one invoice in two parts — plus a duplicate
INV-1027 row in the Tally export that inflated the register by ₹63,000.
Separately, ₹21,000 owed by Wardha Kirana Stores was never in the books at all.</div>

<h2>Who owes what</h2>
<table><thead><tr><th>Invoice</th><th>Date</th><th>Customer</th><th class="num">Outstanding</th>
<th>Credit days</th><th>Due</th><th class="num">Overdue</th><th>Bucket</th></tr></thead>
<tbody>{age_rows}</tbody></table>

<h2>Which distributors to stop supplying</h2>
<div class="note">Sales says everyone is fine. One customer has already bounced a cheque,
and one carries a third of the receivables. Those need opposite responses.</div>
<table><thead><tr><th>Customer</th><th class="num">Exposure</th><th class="num">Overdue</th>
<th>Worst</th><th>Call</th><th>Why</th></tr></thead><tbody>{risk_rows}</tbody></table>

<h2>Friday's payment run</h2>
<div class="tbl"><table>
<colgroup><col style="width:7%"><col style="width:14%"><col style="width:10%">
<col style="width:7%"><col style="width:10%"><col style="width:10%">
<col style="width:12%"><col style="width:30%"></colgroup>
<thead><tr><th>Bill</th><th>Vendor</th><th>Vendor inv.</th><th>Date</th>
<th class="num">Bill</th><th class="num">Payable</th><th>Decision</th><th>Reason</th></tr></thead>
<tbody>{pay_rows}</tbody></table></div>

<h2>Exceptions — nothing posted without evidence</h2>
<table><thead><tr><th>Ref</th><th>Date</th><th>Bank</th><th class="num">Amount</th>
<th>Narration</th></tr></thead><tbody>{exc_rows or "<tr><td colspan=5 class=muted>none</td></tr>"}</tbody></table>

<h2>Credits and overpayments</h2>
<table><thead><tr><th>Ref</th><th>Date</th><th class="num">Amount</th><th>Why</th></tr></thead>
<tbody>{cred_rows or "<tr><td colspan=4 class=muted>none</td></tr>"}</tbody></table>

<footer>
{matches} collections matched · {len(exceptions)} exceptions · {len(credits)} credits ·
{ignored} bank lines correctly excluded (interest, GST refund, internal sweeps, cheque return,
supplier payments).<br>
This page is a report. It cannot move money, post a voucher or change Tally.
</footer>
</div></body></html>"""


def _paycls(d):
    return {"PAY": "t-pay", "VERIFY FIRST": "t-ver", "HOLD": "t-no",
            "REJECT": "t-no", "ALREADY PAID": "t-no", "DEFER": "t-hold"}.get(d, "t-no")


def _riskcls(v):
    return {"STOP": "t-stop", "HOLD NEW ORDERS": "t-hold"}.get(v, "t-ok")
