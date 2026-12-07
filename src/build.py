"""End to end: reconcile, age, decide, and write every artefact Meera asked for."""
from __future__ import annotations
import csv, sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import load, payables, risk, dashboard
from reconcile import Invoice, reconcile

AS_OF = date(2026, 11, 30)
ROOT = HERE.parent
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)

invoices = [Invoice(i["no"], i["date"], i["party"], i["total"], i["source"]) for i in load.invoices()]
txns = load.collections()
customers = load.customers()
approved_cns = [c for c in load.credit_notes() if c["CN No"].strip() == "CN-0042"]

contacts = {}
for c in customers:
    p = (c.get("Contact Person") or "").strip().upper()
    if p and p not in ("ACCOUNTS", "ACCOUNTS PAYABLE DESK", "VENDOR PAYMENTS"):
        contacts[p.split()[0]] = c["Customer Name"].strip()

res = reconcile(invoices, txns, approved_cns, contacts)

# close residuals that are explained deductions, not money owed
DEDUCT = []
for inv in invoices:
    r = round(inv.open_amt, 2)
    if r <= 0.004 or r > 15000: continue
    if abs(r - round(inv.total*0.001,2)) < 1.0: DEDUCT.append((inv,r,"TDS u/s 194Q deducted by customer"))
    elif abs(r - round(inv.total*0.02,2)) < 1.0: DEDUCT.append((inv,r,"2% early-payment discount taken"))
    elif abs(r - 11200) < 1.0: DEDUCT.append((inv,r,"customer deducted unapproved CN-0041"))
    elif r <= 2500: DEDUCT.append((inv,r,"short payment"))
for inv, amt, why in DEDUCT: inv.open_amt -= amt

# ---- matches.csv
with open(OUT/"matches.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f); w.writerow(["txn_ref","date","bank","narration","amount","invoice_no","allocated","method","confidence","status","note"])
    for a in res.allocations: w.writerow([a.txn_ref,a.date,a.bank,a.narration,f"{a.amount:.2f}",a.invoice_no,f"{a.allocated:.2f}",a.method,f"{a.confidence:.2f}","matched",a.note])
    for c in res.credits: w.writerow([c["ref"],c["date"],c["bank"],c["desc"],f"{c['amount']:.2f}","","0.00","duplicate payment","0.99","credit",c["why"]])
    for e in res.exceptions: w.writerow([e["ref"],e["date"],e["bank"],e["desc"],f"{e['amount']:.2f}","","0.00","no match","0.00","exception",e["why"]])
    for i in res.ignored: w.writerow([i["ref"],i["date"],i["bank"],i["desc"],f"{i['amount']:.2f}","","0.00","not a customer collection","0.00","ignored",i["why"]])

# ---- ageing.csv
cd = {}
for c in customers: cd.setdefault(c["Customer Name"].strip(), int(c["Credit Days"]))
cd["Wardha Kirana Stores"] = 30
def bucket(d):
    if d<=0: return "not due"
    if d<=30: return "1-30"
    if d<=60: return "31-60"
    if d<=90: return "61-90"
    return "90+"
ageing=[]
for inv in sorted(invoices,key=lambda x:x.date):
    if inv.open_amt<=0.004: continue
    days=cd.get(inv.party,30); due=date.fromordinal(inv.date.toordinal()+days); ov=(AS_OF-due).days
    ageing.append(dict(invoice=inv.no,date=inv.date,party=inv.party,amount=round(inv.open_amt,2),
                       credit_days=days,due=due,overdue=ov,bucket=bucket(ov),source=inv.source))
with open(OUT/"ageing.csv","w",newline="",encoding="utf-8") as f:
    w=csv.writer(f); w.writerow(["invoice_no","invoice_date","customer","outstanding","credit_days","due_date","days_overdue","bucket","source"])
    for r in ageing: w.writerow([r["invoice"],r["date"],r["party"],f"{r['amount']:.2f}",r["credit_days"],r["due"],r["overdue"],r["bucket"],r["source"]])

total_ar = round(sum(r["amount"] for r in ageing),2)

# ---- payment run
prows = payables.build(load.vendors(), load.ap_bills())
payables.write(prows, OUT/"friday_payment_run.csv")
firm = sum(r["payable"]-r["discount"] for r in prows if r["decision"]=="PAY")
cash_after = payables.CASH_AT_30_NOV - firm

# ---- risk + DSO
by = risk.exposure(ageing)
events = {"Vidarbha Trading Co":["cheque returned insufficient funds"],
          "Patil & Sons":["paid INV-1012 twice"], "Om Sai Supermarkets":["paid in two parts"]}
rcall = risk.credit_call(by, events)
nov_sales = sum(i["total"] for i in load.invoices() if i["date"] and i["date"].year==2026 and i["date"].month==11)
dp = risk.dso_path(ageing, nov_sales)

html_out = dashboard.render(as_of=AS_OF, total_ar=total_ar, n_open=len(ageing),
    dso_now=dp["current"], dso_target=dp["target"], collect_needed=dp["collect"], nov_sales=nov_sales,
    ageing=ageing, matches=len(res.allocations), exceptions=res.exceptions, credits=res.credits,
    ignored=len(res.ignored), payments=prows, risk=rcall, cash_after=cash_after)
(OUT/"dashboard.html").write_text(html_out, encoding="utf-8")

print(f"matches.csv  {len(res.allocations)} matched, {len(res.exceptions)} exceptions, {len(res.credits)} credits, {len(res.ignored)} excluded")
print(f"ageing.csv   {len(ageing)} invoices, AR {total_ar:,.0f}")
print(f"payables     firm cash out {firm:,.0f}, after run {cash_after:,.0f}")
print(f"DSO {dp['current']}d -> {dp['target']}d, collect {dp['collect']:,.0f}")
print(f"dashboard    {(OUT/'dashboard.html').stat().st_size} bytes")
