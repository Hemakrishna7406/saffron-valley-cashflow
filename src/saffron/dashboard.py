"""One self-contained HTML page — the answer to "stop living in spreadsheets".

Meera's brief is explicit: she wants her team *out* of spreadsheets. A CSV dump is
still a spreadsheet. This writes a single file with no external assets, so it can be
emailed, opened on a phone, or printed for the board pack.
"""
from __future__ import annotations

import html
from datetime import date


def _money(x: float) -> str:
    return f"₹{x:,.0f}"


def _due_label(days_overdue: int) -> str:
    """A negative number is not how a person reads 'not yet due'."""
    if days_overdue > 0:
        return f"{days_overdue}d late"
    if days_overdue == 0:
        return "due today"
    return f"in {abs(days_overdue)}d"


def render(
    *,
    as_of: date,
    total_ar: float,
    open_count: int,
    dso_days: float,
    exceptions: list[dict],
    aging_rows: list[dict],
    payables: list[dict],
    accuracy: dict | None,
    cash_available: float,
) -> str:
    exc_rows = "".join(
        f"<tr><td>{html.escape(e['txn_id'])}</td><td>{html.escape(e['bank'])}</td>"
        f"<td>{e['value_date']}</td><td class='num'>{_money(e['amount'])}</td>"
        f"<td>{html.escape(e['narration'])}</td></tr>"
        for e in exceptions
    ) or "<tr><td colspan='5' class='empty'>Nothing to review — every payment matched.</td></tr>"

    age_rows = "".join(
        f"<tr><td>{html.escape(a['customer'])}</td>"
        f"<td class='num'>{_money(a['0-30'])}</td><td class='num'>{_money(a['31-60'])}</td>"
        f"<td class='num'>{_money(a['61-90'])}</td><td class='num'>{_money(a['90+'])}</td>"
        f"<td class='num strong'>{_money(a['total'])}</td></tr>"
        for a in aging_rows
    ) or "<tr><td colspan='6' class='empty'>No open invoices.</td></tr>"

    pay_rows = "".join(
        f"<tr class='{'pay' if p['pay'] else 'hold'}'>"
        f"<td><span class='dot {'dot-pay' if p['pay'] else 'dot-hold'}'></span></td>"
        f"<td>{html.escape(p['vendor'])}</td><td class='num'>{_money(p['amount'])}</td>"
        f"<td class='num'>{_due_label(p['days_overdue'])}</td><td class='num'>{_money(p['discount_value'])}</td>"
        f"<td>{html.escape(p['reason'])}</td></tr>"
        for p in payables
    )

    paid_total = sum(p["amount"] for p in payables if p["pay"])
    acc_html = ""
    if accuracy:
        acc_html = (
            f"<div class='card'><div class='k'>Reconciliation accuracy</div>"
            f"<div class='v'>{accuracy['accuracy']}%</div>"
            f"<div class='sub'>{accuracy['correct']} of {accuracy['total']} correct · "
            f"<b>{accuracy['wrong']} wrong</b></div></div>"
        )

    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Saffron Valley Foods — cash position {as_of}</title>
<style>
  :root{{--ink:#16181d;--muted:#5b6472;--line:#e3e6ec;--bg:#f7f8fa;--ok:#0f7b4f;--warn:#b45309}}
  *{{box-sizing:border-box}}
  body{{margin:0;background:var(--bg);color:var(--ink);
       font:15px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,sans-serif}}
  .wrap{{max-width:1080px;margin:0 auto;padding:32px 20px 64px}}
  header{{margin-bottom:24px}}
  h1{{font-size:26px;margin:0 0 4px;letter-spacing:-.02em}}
  .meta{{color:var(--muted);font-size:13px}}
  .cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin:24px 0 32px}}
  .card{{background:#fff;border:1px solid var(--line);border-radius:12px;padding:16px 18px}}
  .k{{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.06em}}
  .v{{font-size:26px;font-weight:650;letter-spacing:-.02em;margin:6px 0 2px}}
  .sub{{color:var(--muted);font-size:12.5px}}
  h2{{font-size:16px;margin:36px 0 10px;letter-spacing:-.01em}}
  h2 .hint{{font-weight:400;color:var(--muted);font-size:13px}}
  table{{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);
         border-radius:12px;overflow:hidden;font-size:13.5px}}
  th{{text-align:left;font-weight:600;font-size:11.5px;text-transform:uppercase;letter-spacing:.05em;
      color:var(--muted);background:#fafbfc;padding:10px 12px;border-bottom:1px solid var(--line)}}
  td{{padding:9px 12px;border-bottom:1px solid #f0f2f5;vertical-align:top}}
  tr:last-child td{{border-bottom:none}}
  .num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
  .strong{{font-weight:650}}
  .dot{{display:inline-block;width:9px;height:9px;border-radius:50%}}
  .dot-pay{{background:var(--ok)}}
  .dot-hold{{background:#c9ced6}}
  .hold{{opacity:.55}}
  .empty{{color:var(--muted);font-style:italic;text-align:center;padding:18px}}
  footer{{margin-top:40px;color:var(--muted);font-size:12px;border-top:1px solid var(--line);padding-top:14px}}
</style></head><body><div class="wrap">
<header>
  <h1>Saffron Valley Foods — cash position</h1>
  <div class="meta">As of {as_of.strftime('%d %B %Y')} · generated automatically from bank statements,
  Tally export and vendor bills · no spreadsheet involved</div>
</header>

<div class="cards">
  <div class="card"><div class="k">Receivables outstanding</div>
    <div class="v">{_money(total_ar)}</div>
    <div class="sub">across {open_count} open invoices</div></div>
  <div class="card"><div class="k">Days sales outstanding</div>
    <div class="v">{dso_days}</div><div class="sub">days · weighted by open balance</div></div>
  <div class="card"><div class="k">Needs a human</div>
    <div class="v">{len(exceptions)}</div>
    <div class="sub">payments the system refused to guess on</div></div>
  {acc_html}
</div>

<h2>Receivables by age <span class="hint">— who owes what, and how late</span></h2>
<table><thead><tr><th>Customer</th><th class="num">0-30</th><th class="num">31-60</th>
<th class="num">61-90</th><th class="num">90+</th><th class="num">Total</th></tr></thead>
<tbody>{age_rows}</tbody></table>

<h2>Friday's payment run <span class="hint">— {_money(paid_total)} of {_money(cash_available)} committed</span></h2>
<table><thead><tr><th></th><th>Vendor</th><th class="num">Amount</th><th class="num">Overdue</th>
<th class="num">Discount</th><th>Why</th></tr></thead><tbody>{pay_rows}</tbody></table>

<h2>Payments needing review <span class="hint">— {len(exceptions)} items, each needs one decision</span></h2>
<table><thead><tr><th>Txn</th><th>Bank</th><th>Date</th><th class="num">Amount</th>
<th>Narration</th></tr></thead><tbody>{exc_rows}</tbody></table>

<footer>
  Rule for the payment run: <code>priority = days_overdue + 40×(criticality−1) + 100×discount_rate</code>.
  A payment is never auto-matched below 0.85 confidence — a wrong match would silently corrupt
  the receivables figure, which is worse than leaving it for a person.
</footer>
</div></body></html>"""
