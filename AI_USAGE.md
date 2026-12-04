# How I used AI

Vaibhav's note said: *"Use AI as much as you like. Just tell us how."* This is that answer,
written out rather than summarised.

## What I used it for

| Area | How |
|---|---|
| **Bank parsers** | Scaffolding the two ingestion functions once I had decided what a normalised transaction should look like. The *decision* — one shape with a `haystack` for matching — was mine; the CSV plumbing was generated. |
| **Test fixtures** | Generating the awkward cases: a lump-sum payment covering three invoices, a short payment with a deduction, an advance with no invoice, a bank interest credit that must not be posted as customer money. This is the highest-value use: I would not have thought of all of them alone. |
| **Boilerplate** | `pyproject.toml`, the CSV writers, the dataclass definitions. |
| **Drafting** | First drafts of this README and the memo, from my own notes, then rewritten for tone. |
| **Review** | Asking for edge cases I had missed in the reconciler. It found the order-dependence of lump-sum matching, which is now documented as a limitation. |

## What I did not use it for

- **The confidence threshold (0.85).** That is a judgement about what a CFO can defend in
  front of a board. It needed deciding, not generating.
- **The vendor priority weights.** Same reason — it encodes a business policy, and Meera has to
  be able to argue with it.
- **The decision to separate her three problems.** That framing is the actual work.

## Where it failed, and why that matters

The first version of the early-payment discount rule was **inverted**. It granted the discount
to a bill that was 60 days overdue — the window check was `days_overdue >= -window`, which is
true for almost any bill. It read perfectly plausibly and would have told Meera to pay the
wrong supplier first, on the day she was preparing a board pack.

A test caught it:

```python
def test_discount_value_only_counts_inside_the_window():
    inside  = VendorBill("B1", "V9", AS_OF, 10000)                # due today
    outside = VendorBill("B2", "V9", date(2026, 10, 1), 10000)    # 64 days late
    assert cashflow.vendor_priority(inside,  v, AS_OF)[1] == approx(200.0)
    assert cashflow.vendor_priority(outside, v, AS_OF)[1] == approx(0.0)   # <- failed
```

The lesson I'd carry into the role: for a **business rule**, write it down as a formula and
test it against cases you can reason about by hand. An implementation that reads well is not
the same as one that is right, and AI is very good at producing the first while sounding
confident about it.

A second, smaller instance: I claimed in an early draft that "days overdue dominates" the
priority rule, while the weights actually let a level-3 supplier outrank about 80 days of
lateness. The dashboard screenshot made it obvious — a supplier due in 20 days was being paid
before one 12 days late. The code was right and the sentence was wrong. I corrected the
documentation to describe what the rule does rather than what I wished it did.

## What I verified myself

Every number in the README, the memo and the dashboard, re-derived from the CSVs. The
reconciliation accuracy figure is computed against a ground-truth file rather than asserted,
and `test_never_guesses_on_thin_evidence` pins the behaviour that matters most: when the
evidence is thin, the system returns nothing and sends the payment to a human.
