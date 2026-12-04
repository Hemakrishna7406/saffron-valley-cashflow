# Saffron Valley Foods — cash-flow system

A working answer to Meera Iyer's brief, for the Deztrox AI Forward Deployed Engineer take-home.

Meera asked for two things and described them as one problem. They are not the same problem,
and separating them is most of the value here:

1. **"Nobody can tell which invoice each payment is for."** — a *reconciliation* problem.
   Customer money lands in two banks with free-text narrations, and someone has to decide
   which invoice each credit settles.
2. **"Every Friday we pay vendors by hand and there's no rule for who gets paid first."** —
   a *policy* problem. Not a data problem at all. It needs a rule a CFO can defend in a board
   meeting, not a dashboard.

```bash
pip install -e ".[dev]"
python scripts/gen_data.py                 # synthetic statements with a ground-truth file
saffron --data data --out out --cash 400000
pytest -q                                  # 15 tests
```

Output: `out/report.md` (the one page Meera reads), plus `reconciliation.csv`,
`exceptions.csv`, `aging.csv`, `payables.csv`.

---

## What I understood, and what I'd still ask her

The brief says to ask for what's missing before building. These are the questions I would
put to Meera, each one because it **changes the build**, not because it is polite:

| # | Question | Why it changes the design |
|---|---|---|
| 1 | **Do customers ever quote an invoice number in the narration, or is it always free text?** | If refs are reliable, matching is a lookup. If not, it is inference — and inference needs a confidence threshold and a human review queue. This is the single biggest fork. |
| 2 | **When a customer short-pays by ₹2,000 "for damages", do we treat the invoice as settled or keep chasing?** | Determines whether tolerance is a matching rule or a write-off policy. I default to matching within 2% and flagging the shortfall, but this is her call, not mine. |
| 3 | **Is one payment ever for several invoices?** | Lump sums need a subset-sum search, which is a materially different matcher. |
| 4 | **How many bank accounts, and will they grow?** | Two today. The parsers are pluggable, but if it is about to be five, the ingestion layer should be a config, not code. |
| 5 | **When we can't pay every vendor, what actually happens — does a late payment cost us money, or cost us supply?** | This decides the priority rule. If it is contractual penalties, the rule is financial. If it is supply risk, criticality dominates. I assumed both matter and let criticality outrank discounts. |
| 6 | **What does "trust the receivables number" mean to her — board accuracy, or week-to-week movement?** | If it is board accuracy, every unmatched rupee must be resolved before the pack is signed. If it is weekly movement, a 3-day-old exception queue is fine. |

I built against a defensible default for each. Every one of them is a config value, not a
hard-coded assumption.

## What the system does

```
bank statements (HDFC + ICICI) ─┐
Tally invoice export ───────────┼─▶ ingest ─▶ reconcile ─┬─▶ allocations ─▶ AR aging ─▶ DSO
customer master ────────────────┘                       └─▶ exceptions ──▶ human queue

vendor bills + cash available ──▶ payables rule ─▶ Friday payment run, in priority order
```

### Reconciliation is a ladder, and it refuses to guess

Cheap certain rules first, weaker evidence later, and **nothing is posted below 0.85
confidence** — it goes to an exception queue instead:

| Step | Evidence | Confidence |
|---|---|---|
| 1 | Invoice number appears in the narration (hyphens/case ignored) | 0.99 |
| 2 | Exact amount + customer named in the narration | 0.92 |
| 3 | Amount within 2% / ₹100 (bank charges, small deductions) | 0.78–0.88 |
| 4 | One payment covering several invoices from one customer | 0.90 |
| 5 | Nothing convincing → **exception queue** | — |

The threshold is the important design decision. A system that auto-posts a wrong match is
worse than one that posts nothing: an unmatched payment is visible and someone fixes it, but
a **wrongly matched payment silently corrupts the receivables figure** — the exact number
Meera is about to show her board.

### Payables get a rule she can argue with

```
priority = 1.0 × days_overdue
         + 40  × (criticality − 1)        # 3 = stops operations
         + 100 × discount_rate
```

Pay highest priority first until the cash runs out; no partial payments. Days overdue
dominates, criticality is a step rather than a slope (a supplier who stops production
outranks any 2% discount), and discount is a *rate* so a small discounted bill cannot
outrank a large overdue one by sheer size.

Every bill is reported, paid or not, with the reason. A payment run that silently drops a
bill is how payables get lost.

## Results

Against the synthetic dataset (41 invoices, 28 bank transactions, 13 vendor bills):

```
accuracy vs ground truth: 100.0% (28/28, wrong=0, missed=0)
receivables ₹388,502 · DSO 39.1d · paying 9 of 13 bills
```

- **0 wrong matches.** The two items it refused were a genuine customer advance and a bank
  interest credit — both correctly sent to the exception queue rather than posted as income.
- AR aging is bucketed 0-30 / 31-60 / 61-90 / 90+, per customer.
- The Friday run pays 9 of 13 bills within ₹4,00,000, each with a stated reason.

**Read that 100% with suspicion — I wrote the data generator and the matcher.** A perfect
score on synthetic data proves the matcher handles the cases I thought to generate; it says
nothing about Meera's real statements, which will contain formats I have not imagined. The
number that matters will come from running it against her actual Tally export and her actual
HDFC/ICICI files, and the first week's exception queue will be the real measurement.

## Honest limitations

- **Synthetic data only.** I do not have Meera's statements, so the two bank parsers are
  built to realistic layouts but not to *her* layouts. They will need a session against her
  real exports — expect the column names to differ.
- **No UI.** The exception queue is a CSV. For a team of two or three that is genuinely
  enough; a review screen is the obvious next step if more people touch it.
- **No Tally write-back.** This reads an export; it does not post back. That is deliberate —
  a wrong auto-post into the books is far more expensive than a manual step.
- **Single currency, no GST/TDS handling.** Real Indian receivables involve TDS deductions
  that look like short payments. Question 2 above is really about that.
- **Reconciliation is order-dependent** for lump sums: a payment is matched against balances
  *at the time it is processed*. Processing in date order is correct for bank credits, but
  if back-dated entries arrive later, a re-run is needed.

## If this were my project

**Week 1** — sit with her team and reconcile one month by hand, side by side with the tool,
and count where it disagrees. That is the only honest way to set the confidence threshold.
**Week 2** — ship the exception queue as a simple review screen, because a human must resolve
~5–10% of payments and the tool should make that a two-minute job.
**Week 3** — schedule it: nightly ingest, Friday morning payment run, exceptions emailed to
whoever owns AR.

## On using AI

I used AI assistance throughout, as invited. It was most useful for scaffolding the bank
parsers and generating the awkward test fixtures; it was least useful for the priority rule,
where the first version I got had the discount-window condition inverted — it counted an
early-payment discount on a bill that was 60 days overdue, which would have told Meera to pay
the wrong supplier first. The test caught it. That is the argument for writing the rule down
as a formula and testing it against cases you can check by hand, rather than accepting a
plausible-looking implementation.

## Layout

```
src/saffron/
  models.py      domain objects (invoice, bank txn, vendor bill, allocation)
  ingest.py      two bank formats + Tally export -> one normalised shape
  reconcile.py   the matching ladder and the confidence threshold
  cashflow.py    AR aging, DSO, vendor priority rule, payment plan
  cli.py         runs the pipeline, writes the board pack
scripts/gen_data.py   synthetic statements + ground truth
tests/test_core.py    15 tests, one per behaviour that matters
```
