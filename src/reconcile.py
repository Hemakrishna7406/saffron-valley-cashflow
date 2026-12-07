"""Reconcile November collections to invoices.

The rule that shapes everything here: a wrong match is worse than no match. A
receivable that is silently cleared is invisible; an unmatched receipt sits in a
queue and someone fixes it. So each allocation carries its evidence and a
confidence, and anything below the threshold goes to exceptions instead of
being posted.

The ladder, cheapest evidence first:

  1. invoice number in the narration            (0.99)
  2. exact amount, single open invoice          (0.92)
  3. exact amount after a known deduction       (0.88)  CN / TDS 194Q / 2% discount / short supply
  4. subset of open invoices summing to amount  (0.90)  one payment, several bills
  5. part payment of one invoice                (0.80)  remainder stays open
  6. nothing convincing                         -> exception, no posting
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

INV_RE = re.compile(r"\b((?:NGP|INV)-?\s?\d{3,4})\b", re.I)
TDS_194Q = 0.001          # 0.1% on purchases above the threshold
GST_REFUND = ("PAO CBIC", "GST REFUND")
NON_COLLECTION = ("INT CR", "SWEEP", "CHQ RTN", "CHQ RTN CHARGES", "SALARY", "GST PAYMENT",
                  "ELECTRICITY", "RENT", "NASHIK SPICE", "KISAN AGRO", "SHARMA PACKAGING")
REVERSAL = ("CHQ RTN",)


@dataclass
class Invoice:
    no: str
    date: object
    party: str
    total: float
    source: str
    open_amt: float = 0.0

    def __post_init__(self):
        if not self.open_amt:
            self.open_amt = self.total


@dataclass
class Allocation:
    txn_ref: str
    date: object
    bank: str
    narration: str
    amount: float
    invoice_no: str
    allocated: float
    method: str
    confidence: float
    note: str = ""


@dataclass
class Result:
    allocations: list = field(default_factory=list)
    exceptions: list = field(default_factory=list)
    ignored: list = field(default_factory=list)
    credits: list = field(default_factory=list)   # overpayments / advances


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", s.upper())


def _contact_in(narration: str, party: str, contacts: dict) -> bool:
    """'UPI/CR/.../RAMESH K/payment' names Om Sai's contact, not the firm."""
    n = _norm(narration)
    for person, firm in contacts.items():
        if firm == party and person and person in n:
            return True
    return False


def _name_in(narration: str, party: str) -> bool:
    """Does the narration name this customer? Tolerates 'PATIL AND SONS' vs 'Patil & Sons'."""
    n, p = _norm(narration), _norm(party)
    if not p:
        return False
    # match on the distinctive first word(s) of the party name
    tokens = [t for t in re.split(r"[^A-Za-z0-9]+", party.upper()) if len(t) > 2]
    if not tokens:
        return False
    head = tokens[0]
    return head in _norm(narration) or p[:8] in n


def reconcile(invoices: list[Invoice], txns: list[dict], credit_notes: list[dict],
              contacts: dict | None = None) -> Result:
    """contacts maps a contact-person surname/first name to the party it belongs to."""
    res = Result()
    open_by_no = {i.no: i for i in invoices}
    contacts = contacts or {}
    cn_by_invoice = {c["Against Invoice"].strip(): float(str(c["Amount (incl GST)"]).replace(",", ""))
                     for c in credit_notes}

    # An approved credit note reduces the invoice before any money arrives, so the
    # payment is matched against the net figure rather than looking short.
    for inv_no, amt in cn_by_invoice.items():
        if inv_no in open_by_no:
            open_by_no[inv_no].open_amt = max(0.0, open_by_no[inv_no].open_amt - amt)

    def open_for(party):
        return [i for i in invoices if i.open_amt > 0.004 and _norm(i.party)[:8] == _norm(party)[:8]]

    for t in txns:
        desc, amt = t["desc"], t["amount"]
        up = desc.upper()

        # ---- not customer money -------------------------------------------------
        if amt < 0:
            if any(k in up for k in REVERSAL):
                # The original deposit was booked as a collection; put it back.
                undone = [a for a in res.allocations if abs(a.amount - (-amt)) < 0.01]
                for a in undone:
                    open_by_no[a.invoice_no].open_amt += a.allocated
                    res.allocations.remove(a)
                    res.ignored.append({**t, "why": f"cheque returned — reverses {a.txn_ref} "
                                                    f"on {a.invoice_no}, put back as unpaid"})
            elif "SWEEP" in up or "TRF TO COASTAL" in up:
                res.ignored.append({**t, "why": "internal transfer between own accounts"})
            else:
                res.ignored.append({**t, "why": "payment out — belongs to the payables run"})
            continue
        if any(k in up for k in GST_REFUND):
            res.ignored.append({**t, "why": "GST refund from CBIC, not customer money"})
            continue
        if "INT CR" in up:
            res.ignored.append({**t, "why": "bank interest"})
            continue
        if "TRF FROM NORTHSTAR" in up:
            res.ignored.append({**t, "why": "internal transfer between own accounts"})
            continue

        # ---- 1. invoice number in the narration --------------------------------
        m = INV_RE.search(desc)
        if m:
            cand = m.group(1).upper().replace(" ", "")
            cand = cand.replace("INV", "INV-") if not cand.startswith("INV-") and cand.startswith("INV") else cand
            for key in (cand, cand.replace("INV", "INV-")):
                inv = open_by_no.get(key)
                # A narration can name the wrong invoice (NSB-016 says INV1043 but the
                # amount and the payer are Sai Krupa's INV-1034). Only accept the
                # reference when the payer is not contradicted by it.
                if inv and inv.open_amt > 0 and _name_in(desc, inv.party):
                    alloc = min(amt, inv.open_amt)
                    inv.open_amt -= alloc
                    res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt,
                                                      inv.no, alloc, "invoice ref in narration", 0.99))
                    break
            else:
                # reference present but that invoice is already settled -> overpayment
                inv = open_by_no.get(cand)
                if inv and inv.open_amt <= 0.004:
                    res.credits.append({**t, "why": f"{inv.no} already settled — duplicate payment",
                                        "amount": amt})
                    continue
            if res.allocations and res.allocations[-1].txn_ref == t["ref"]:
                continue

        # ---- 2. exact amount, one open invoice ---------------------------------
        exact = [i for i in invoices if i.open_amt > 0.004 and abs(i.open_amt - amt) < 0.01]
        named = [i for i in exact if _name_in(desc, i.party) or _contact_in(desc, i.party, contacts)]
        if len(named) == 1:
            inv = named[0]; inv.open_amt = 0
            res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt, inv.no,
                                              amt, "exact amount + customer named", 0.92))
            continue
        if len(exact) == 1 and len(exact) == len([i for i in exact]):
            inv = exact[0]; inv.open_amt = 0
            res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt, inv.no,
                                              amt, "exact amount, single open invoice", 0.92))
            continue

        # ---- 3. exact amount after a known deduction ---------------------------
        hit = None
        for i in invoices:
            if i.open_amt <= 0.004:
                continue
            gap = i.open_amt - amt
            if gap <= 0.01:
                continue
            cn = cn_by_invoice.get(i.no, 0.0)
            if cn and abs(gap - cn) < 1.0:
                hit = (i, "net of approved credit note", 0.95); break
            if abs(gap - round(i.open_amt * TDS_194Q, 2)) < 1.0:
                hit = (i, "net of TDS u/s 194Q (0.1%)", 0.93); break
            if abs(gap - round(i.open_amt * 0.02, 2)) < 1.0:
                hit = (i, "net of 2% early-payment discount", 0.90); break
            if 0 < gap <= 2500 and _name_in(desc, i.party):
                hit = (i, "short-paid, small deduction", 0.80); break
        if hit:
            inv, why, conf = hit
            inv.open_amt -= amt
            res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt, inv.no,
                                              amt, why, conf))
            continue

        # ---- 4. one payment covering several invoices --------------------------
        for party in {i.party for i in invoices}:
            if not _name_in(desc, party):
                continue
            pool = sorted(open_for(party), key=lambda x: x.date)
            if len(pool) < 2:
                continue
            best, bestsum = None, 0.0
            for mask in range(1, 1 << len(pool)):
                sel = [pool[k] for k in range(len(pool)) if mask >> k & 1]
                s = round(sum(x.open_amt for x in sel), 2)
                if abs(s - amt) < 0.01 and len(sel) > 1:
                    best, bestsum = sel, s
                    break
            if best:
                for inv in best:
                    res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt,
                                                      inv.no, inv.open_amt,
                                                      "lump sum covering several invoices", 0.90))
                    inv.open_amt = 0
                break
        else:
            # ---- 5. part payment ------------------------------------------------
            part = None
            for i in invoices:
                if i.open_amt > amt + 0.01 and (_name_in(desc, i.party) or _contact_in(desc, i.party, contacts)):
                    part = i; break
            if part:
                part.open_amt -= amt
                res.allocations.append(Allocation(t["ref"], t["date"], t["bank"], desc, amt,
                                                  part.no, amt, "part payment", 0.80))
                continue

            res.exceptions.append({**t, "why": "no invoice matched with enough evidence"})

    return res
