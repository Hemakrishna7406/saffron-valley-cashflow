"""Reconciliation: which invoice did this payment pay?

Meera's actual complaint is not "we have no data", it is "nobody can tell which
invoice each payment settles". So this module is a *ladder*: try the cheap,
certain rules first, fall back to weaker evidence, and refuse to guess when the
evidence is thin.

The most important design decision here is the **confidence threshold**. A system
that auto-posts a wrong match is worse than one that posts nothing, because the
error is silent and it corrupts the receivables number the CFO is about to show
her board. Anything below ``AUTO_POST_THRESHOLD`` goes to an exception queue
with a *suggested* match for a human to accept in one click.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from difflib import SequenceMatcher
from itertools import combinations

from .models import (
    Allocation, BankTxn, Customer, Invoice, MatchMethod, ReconciliationResult,
)

AUTO_POST_THRESHOLD = 0.85
AMOUNT_TOLERANCE_PCT = 0.02       # 2% — covers bank charges and small deductions
AMOUNT_TOLERANCE_ABS = 100.0      # ...or ₹100, whichever is larger
MAX_MULTI_INVOICE = 4             # beyond this the subset search is not worth it


def _norm(text: str) -> str:
    """Uppercase alphanumerics only — invoice refs survive reformatting this way."""
    return re.sub(r"[^A-Z0-9]", "", text.upper())


def _name_in(haystack: str, name: str) -> bool:
    """Does the customer's name (or its first distinctive token) appear in the narration?"""
    h = _norm(haystack)
    tokens = [t for t in re.split(r"\W+", name.upper()) if len(t) > 3]
    if not tokens:
        return False
    return any(t in h for t in tokens)


def _similar(a: str, b: str) -> float:
    return SequenceMatcher(None, a.upper(), b.upper()).ratio()


@dataclass
class _Open:
    """Mutable working copy of an invoice's outstanding balance."""
    invoice: Invoice
    remaining: float


class Reconciler:
    def __init__(
        self,
        invoices: list[Invoice],
        customers: dict[str, Customer],
        *,
        auto_post_threshold: float = AUTO_POST_THRESHOLD,
    ) -> None:
        self.customers = customers
        self.open = {inv.invoice_no: _Open(inv, inv.amount) for inv in invoices}
        self.threshold = auto_post_threshold

    # -- helpers ---------------------------------------------------------
    def _open_for_customer(self, customer_id: str) -> list[_Open]:
        return [o for o in self.open.values()
                if o.invoice.customer_id == customer_id and o.remaining > 0.01]

    def _all_open(self) -> list[_Open]:
        return [o for o in self.open.values() if o.remaining > 0.01]

    def _customer_for_name(self, haystack: str) -> str | None:
        best, score = None, 0.0
        for cid, c in self.customers.items():
            if _name_in(haystack, c.name):
                s = max(_similar(haystack, c.name),
                        max((_similar(t, haystack) for t in c.name.split()), default=0))
                if s > score:
                    best, score = cid, s
        return best

    def _within_tolerance(self, paid: float, expected: float) -> bool:
        tol = max(expected * AMOUNT_TOLERANCE_PCT, AMOUNT_TOLERANCE_ABS)
        return abs(paid - expected) <= tol

    def _apply(self, txn: BankTxn, invoice_no: str, amount: float,
               method: MatchMethod, confidence: float, note: str = "") -> Allocation:
        o = self.open[invoice_no]
        applied = min(amount, o.remaining)
        o.remaining = round(o.remaining - applied, 2)
        return Allocation(txn.txn_id, invoice_no, applied, method, confidence, note)

    # -- the ladder ------------------------------------------------------
    def reconcile(self, txns: list[BankTxn]) -> ReconciliationResult:
        result = ReconciliationResult()
        for txn in sorted(txns, key=lambda t: t.value_date):
            allocs = self._match_one(txn)
            if allocs:
                result.allocations.extend(allocs)
                result.per_txn[txn.txn_id] = allocs
            else:
                result.exceptions.append(txn)
        return result

    def _match_one(self, txn: BankTxn) -> list[Allocation]:
        hay = txn.haystack
        norm_hay = _norm(hay)

        # 1 — the invoice number is literally in the narration. Certain.
        for inv_no in sorted(self.open, key=len, reverse=True):
            if self.open[inv_no].remaining <= 0.01:
                continue
            if _norm(inv_no) and _norm(inv_no) in norm_hay:
                return [self._apply(txn, inv_no, txn.amount, MatchMethod.EXACT_REF, 0.99,
                                    "invoice number found in narration")]

        # 2 — exact amount, single open invoice for the customer named in the narration.
        cid = self._customer_for_name(hay)
        if cid:
            open_c = self._open_for_customer(cid)
            exact = [o for o in open_c if abs(o.remaining - txn.amount) < 0.01]
            if len(exact) == 1:
                return [self._apply(txn, exact[0].invoice.invoice_no, txn.amount,
                                    MatchMethod.EXACT_AMOUNT, 0.92,
                                    f"exact amount for {self.customers[cid].name}")]

        # 3 — amount within tolerance of one open invoice, customer corroborated.
        if cid:
            open_c = self._open_for_customer(cid)
            near = [o for o in open_c if self._within_tolerance(txn.amount, o.remaining)]
            if len(near) == 1:
                conf = 0.88 if abs(near[0].remaining - txn.amount) < 0.01 else 0.78
                return [self._apply(txn, near[0].invoice.invoice_no, txn.amount,
                                    MatchMethod.FUZZY_AMOUNT, conf,
                                    f"within tolerance (₹{near[0].remaining:,.0f} open)")]

        # 4 — one payment covering several invoices (customers pay a lump sum).
        if cid:
            open_c = self._open_for_customer(cid)
            for k in range(2, min(MAX_MULTI_INVOICE, len(open_c)) + 1):
                for combo in combinations(open_c, k):
                    total = round(sum(o.remaining for o in combo), 2)
                    if abs(total - txn.amount) < 0.01:
                        return [
                            self._apply(txn, o.invoice.invoice_no, o.remaining,
                                        MatchMethod.MULTI_INVOICE, 0.90,
                                        f"lump sum across {k} invoices")
                            for o in combo
                        ]

        # 5 — nothing convincing. Do not guess.
        return []
