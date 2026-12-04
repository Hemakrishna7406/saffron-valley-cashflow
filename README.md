# Saffron Valley Foods — cash-flow system

Answer to Meera Iyer's brief (Deztrox AI, FDE take-home).

**→ The note I'd actually send her: [`MEMO.md`](MEMO.md)** — she asked for "what you need from
me and what you plan to build first", and that document answers both.

```bash
pip install -e ".[dev]"
python scripts/gen_data.py
saffron --data data --out out --cash 400000
pytest -q
open sample_output/dashboard.html
```

---

## The brief, and how this answers it

Vaibhav's note said three things, and they are the actual evaluation criteria:

| What was asked | Where it's answered |
|---|---|
| *"Work out what she needs"* | Meera describes three problems; the memo separates them, because **(2) is a consequence of (1)** and **(3) isn't a data problem at all**. Reading them as one problem is the easy mistake. |
| *"Ask her for whatever you are missing"* | [`MEMO.md`](MEMO.md) — six questions, each with the design decision it unlocks. |
| *"Then build it"* | The pipeline below, running end to end. |
| *"Stop living in spreadsheets"* | [`sample_output/dashboard.html`](sample_output/dashboard.html) — one self-contained page, no Excel. |
| *"Use AI as much as you like. Just tell us how."* | [Below](#how-i-used-ai). |
| *"Plan on 3 to 4 hours"* | Scope note at the bottom — what I deliberately did **not** build. |

### What she needs, in her language

She named three things. They are not the same problem:

1. **"Nobody can tell me which invoice each payment pays."** → reconciliation. Two banks, free-text
   narrations, no reliable key.
2. **"I don't trust the number for what customers owe."** → a *consequence* of (1). If payments
   are unmatched, receivables is a guess. This is why the matching threshold matters more than
   the dashboard: a wrong match silently corrupts the board number.
3. **"We pay vendors by hand, no rule for who first."** → not a data problem. A missing policy.
   It needs a written rule a CFO can defend, not a better spreadsheet.

## What it does

```
bank statements (HDFC + ICICI) ─┐
Tally invoice export ───────────┼─▶ ingest ─▶ reconcile ─┬─▶ allocations ─▶ AR aging ─▶ DSO
customer master ────────────────┘                       └─▶ exceptions ──▶ human queue

vendor bills + cash available ──▶ payables rule ─▶ Friday payment run, in priority order
```

### Reconciliation is a ladder that refuses to guess

| Step | Evidence | Confidence |
|---|---|---|
| 1 | Invoice number appears in the narration (hyphens/case ignored) | 0.99 |
| 2 | Exact amount + customer named in the narration | 0.92 |
| 3 | Amount within 2% / ₹100 (bank charges, small deductions) | 0.78–0.88 |
| 4 | One payment covering several invoices from one customer | 0.90 |
| 5 | Nothing convincing → **exception queue** | — |

Nothing is posted below **0.85**. An unmatched payment is visible and someone fixes it; a
wrongly matched payment is silent and corrupts the receivables figure. Given Meera is showing
that number to a board, silent corruption is the worse failure.

### Payables get a rule she can argue with

```
priority = 1.0 × days_overdue
         + 40  × (criticality − 1)        # 3 = stops operations
         + 100 × discount_rate
```

Pay highest priority first until the cash runs out; no partial payments. The weights are a
policy choice, so read them literally:

- Among suppliers of the **same criticality**, days overdue decides everything.
- A **level-3** supplier (stops production) carries **+80**, so it outranks roughly 80 days of
  lateness on a level-1 supplier. Deliberate — a halted line costs more than a slow payer.
- A **2% discount** carries **+2**, about two days of lateness. A tie-breaker, not a reason to
  pay early.
- Discount is a *rate*, so a small discounted bill cannot outrank a large overdue one by size.

Every bill is reported, paid or not, with its reason — a run that silently drops a bill is how
payables get lost.

## What it looks like

![The dashboard](docs/dashboard.png)

`sample_output/dashboard.html` is a real output — open it in a browser, it has no external
assets and works offline.

## Results

Against the synthetic fixture (41 invoices, 28 bank transactions, 13 vendor bills):

```
accuracy vs ground truth: 100.0% (28/28, wrong=0, missed=0)
receivables ₹388,502 · DSO 39.1d · paying 9 of 13 bills
```

- **0 wrong matches.** The two it refused were a genuine customer advance and a bank interest
  credit — both correctly queued rather than posted as income.
- Aging bucketed 0-30 / 31-60 / 61-90 / 90+, per customer.
- Friday run commits ₹3,91,555 of ₹4,00,000, each line with a stated reason.

**Read the 100% with suspicion — I wrote both the generator and the matcher.** A perfect score
on synthetic data proves it handles the cases I thought to generate. It says nothing about
Meera's real statements, which will contain formats I haven't imagined. The real number comes
from her Tally export and her actual HDFC/ICICI files, and the first week's exception queue is
the honest measurement.

## How I used AI
_(also in [`AI_USAGE.md`](AI_USAGE.md), because it was asked for explicitly)_

Asked directly, so directly:

- **Used it for:** scaffolding the two bank parsers and the pandas/SQL boilerplate; generating
  adversarial fixtures (lump-sum payments, short payments, an advance with no invoice, an
  interest credit); drafting this README and the memo from my notes; reviewing the code for
  edge cases I'd missed.
- **Did not use it for:** the priority rule and the confidence threshold. Those are judgement
  calls about what a CFO can defend in a board meeting, and they needed deciding, not
  generating.
- **Where it failed, and why that's the interesting part:** the first version of the
  early-payment discount rule was inverted — it granted a discount on a bill that was 60 days
  overdue, which would have told Meera to pay the wrong supplier first. It looked plausible.
  A test I could check by hand caught it. That's the argument for writing a business rule down
  as a formula and testing it against cases you can reason about, rather than accepting an
  implementation because it reads well.
- **What I checked myself:** every number in this README and the memo, by re-deriving it from
  the CSVs.

## Scope — what I deliberately did not build

The brief said 3–4 hours. It is very easy to over-build this and miss the point, so:

**In:** ingestion for two real bank formats, the matching ladder, the confidence threshold and
exception queue, AR aging and DSO, the vendor priority rule with a cash constraint, a
one-page dashboard, 15 tests, a measured accuracy figure.

**Out, on purpose:**

- **No web app / login.** A single HTML file covers "stop living in spreadsheets" for a team of
  two or three. A server is a maintenance liability I'd add only if more people touch it.
- **No Tally write-back.** This reads an export and never posts into the books. A wrong
  auto-post is far more expensive than a manual step.
- **No TDS/GST handling.** Real Indian receivables include TDS deductions that look exactly
  like short payments. Question 2 in the memo is really about this — I default to matching
  within 2% and flagging the shortfall rather than guessing her policy.
- **No UI for the exception queue.** It's a CSV. That's the first thing I'd build in week 2.

## Honest limitations

- **Synthetic data only.** The parsers target realistic layouts, not *her* layouts. Expect
  column names to differ; the first session against real exports is where that gets fixed.
- **Reconciliation is order-dependent for lump sums** — matched against balances at the time of
  processing. Date order is right for bank credits, but back-dated entries need a re-run.
- **A single DSO definition**, stated as a formula, because a DSO without its basis is a number
  people argue about.

## Layout

```
MEMO.md                the client-facing note: what I need, what I'd build first
src/saffron/
  models.py            domain objects
  ingest.py            two bank formats + Tally export -> one normalised shape
  reconcile.py         the matching ladder and the confidence threshold
  cashflow.py          AR aging, DSO, vendor priority rule, payment plan
  dashboard.py         one self-contained HTML page
  cli.py               runs the pipeline, writes the board pack
scripts/gen_data.py    synthetic statements + ground truth
tests/test_core.py     15 tests, one per behaviour that matters
```
