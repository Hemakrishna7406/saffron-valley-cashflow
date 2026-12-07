"""Load and normalise Meera's files into one shape."""
from __future__ import annotations
import csv, io, re
from datetime import datetime, date
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

def money(s):
    if s is None: return 0.0
    s = str(s).strip().replace(",", "").replace("₹", "")
    if s in ("", "-"): return 0.0
    return float(s)

def d(s, fmt=None):
    s = str(s).strip()
    for f in ([fmt] if fmt else []) + ["%d-%b-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%y"]:
        try: return datetime.strptime(s, f).date()
        except Exception: continue
    return None

def read(name):
    with open(DATA / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))

def invoices():
    """Tally sales register + the four Nagpur branch invoices that are not in it."""
    out, seen = [], set()
    for r in read("sales_register_tally_export.csv"):
        no = r["Voucher No"].strip()
        if no in seen:            # INV-1027 appears twice in the export
            continue
        seen.add(no)
        out.append(dict(no=no, date=d(r["Date"]), party=r["Party Name"].strip(),
                        gstin=r["Party GSTIN"].strip(), total=money(r["Invoice Total"]),
                        source="tally"))
    nagpur = [
        ("NGP-0087", date(2026,10,30), "Vidarbha Trading Co",  "27AACFV4456B1ZB", 46200.0),
        ("NGP-0089", date(2026,11,3),  "Ganesh Wholesale",     "27AALFG3390E1ZC", 57020.0),
        ("NGP-0090", date(2026,11,10), "Wardha Kirana Stores", "27AABFW1234K1Z",  21000.0),
        ("NGP-0091", date(2026,11,16), "Patil & Sons",         "27AAEFP6619M1ZR", 31360.0),
    ]
    for no, dt, party, gstin, tot in nagpur:
        out.append(dict(no=no, date=dt, party=party, gstin=gstin, total=tot, source="nagpur"))
    return out

def collections():
    """Both banks plus the four 28-30 Nov lines that are only in Vaibhav's email."""
    out = []
    for r in read("northstar_bank_current_ac_01-27nov2026.csv"):
        dep, wd = money(r["Deposit Amt"]), money(r["Withdrawal Amt"])
        out.append(dict(ref=r["Ref No"].strip(), date=d(r["Txn Date"]), bank="Northstar",
                        desc=r["Description"].strip(), amount=dep if dep else -wd,
                        kind="in" if dep else "out"))
    # Coastal, read from the PDF text (no CSV provided)
    coastal = [
        ("CSB-001", date(2026,11,4),  "NEFT VIDARBHA TRADING CO NGP87",            46200.0),
        ("CSB-002", date(2026,11,12), "NEFT RAJHANS DISTRIBUTORS INV 1021",        42000.0),
        ("CSB-003", date(2026,11,17), "NEFT GANESH WHOLESALE NGP-0089",            55020.0),
        ("CSB-004", date(2026,11,24), "NEFT PATIL AND SONS NGP-91",                31360.0),
        ("CSB-005", date(2026,11,28), "NEFT TRF FROM NORTHSTAR A/C SWEEP",        200000.0),
        ("CSB-006", date(2026,11,30), "NEFT DECCAN RETAIL CHAIN LTD INV 1032",    188820.0),
    ]
    for ref, dt, desc, amt in coastal:
        out.append(dict(ref=ref, date=dt, bank="Coastal", desc=desc, amount=amt, kind="in"))
    # 28-30 Nov Northstar lines, supplied in the email because the statement stops on 27 Nov
    tail = [
        ("NSB-019",  date(2026,11,28), "NEFT CR-VIDARBHA TRADING CO-INV0988 REPAY CHQ 004512",  39900.0),
        ("NSB-D028", date(2026,11,28), "NEFT DR-TRF TO COASTAL A/C 004400771122 SWEEP",       -200000.0),
        ("NSB-D029", date(2026,11,28), "RTGS DR-KISAN AGRO OILS-KAO541",                      -190000.0),
        ("NSB-020",  date(2026,11,30), "NEFT CR-OM SAI SUPERMARKETS-BAL INV1023 R KULKARNI",   11500.0),
    ]
    for ref, dt, desc, amt in tail:
        out.append(dict(ref=ref, date=dt, bank="Northstar", desc=desc, amount=amt,
                        kind="in" if amt > 0 else "out"))
    return out

def customers():
    return read("customer_master.csv")

def vendors():
    return read("vendor_master.csv")

def ap_bills():
    return read("ap_open_bills.csv")

def credit_notes():
    return read("credit_notes.csv")
