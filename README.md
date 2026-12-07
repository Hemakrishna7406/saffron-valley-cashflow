# Saffron Valley Foods — collections, receivables and the Friday run

Meera Iyer's November close, run on her real files.

**Live page:** https://hemakrishna7406.github.io/saffron-valley-cashflow/

One self-contained file, no server, no external assets. It is a report and cannot move
money, post a voucher or write to Tally.

**Walkthrough (10 min, with voice):** https://www.loom.com/share/276346ccec4849ba948e5c7b3e0b1a3d

```
pip install -r requirements.txt     # nothing outside the standard library is needed
python src/build.py
```

Outputs land in `out/`:

| File | What it is |
|---|---|
| `dashboard.html` | the page Meera opens |
| `matches.csv` | every bank line: what it paid, how, with what confidence |
| `ageing.csv` | what is owed, how old, which bucket |
| `friday_payment_run.csv` | every bill: pay / hold / reject / verify, with the reason |

## What this answers

1. **Match every November collection to its invoice.** 23 collections across both banks and the
   four Nagpur branch invoices; 12 bank lines correctly excluded as not customer money. Nothing
   is posted without evidence — anything thin goes to an exception queue rather than a guess.
2. **What customers owe at 30 Nov.** ₹12,52,860 across 13 invoices. The team's ₹15.4 lakh is
   overstated by about ₹2.9 lakh; `DECISIONS.md` §1 breaks the difference down.
3. **Who to stop supplying.** Vidarbha — stop, their cheque bounced. Metro — do not cut off, but
   hold new orders and escalate. Opposite responses to opposite problems.
4. **DSO 36 → 25 by 31 Dec.** Measured at 32 days on November sales. Reaching 25 needs ₹2,73,118
   collected, and hinges on one Metro invoice.
5. **Friday's run.** ₹6,69,500 firm, ₹2,62,000 held for bank-detail verification, two bills
   rejected as duplicates or unapproved, ₹6,000 withheld for short supply.

## How it is built

```
src/load.py        three file shapes -> one model
src/reconcile.py   the matching ladder and its confidence threshold
src/payables.py    the payment rule, the MSME clock and the cash floor
src/risk.py        exposure, the credit call, DSO
src/dashboard.py   the page
src/build.py       runs everything
```

The reconciliation ladder, cheapest evidence first: invoice number in the narration (0.99) →
exact amount for one open invoice (0.92) → exact amount after a known deduction (0.88–0.95) →
one payment covering several invoices (0.90) → part payment (0.80) → exception.

Below 0.80 it does not guess. A wrongly matched receipt silently clears a receivable that is
still owed, which is the exact failure this is meant to fix.

## Reading it

- **`DECISIONS.md`** — every judgement call, including the four places I did not follow
  Meera's instruction and why.
- **`AI_USE.md`** — how AI was used, and the seven things it got wrong before they were caught.

## Limits

- Meera's real bank API does not exist yet. `load.py` reads statement files; the seam for a live
  feed is the `collections()` function and nothing else would change.
- The confidence threshold is a judgement, not a fitted parameter. There is no labelled history
  to fit it against — which is precisely why the exceptions queue exists.
- The four Nagpur invoices were read from PDFs, one of which is a scan. That one was read by eye.
