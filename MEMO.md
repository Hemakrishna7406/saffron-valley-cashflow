# Note to Meera — what I need, and what I'd build first

Hema Krishna · sent via the form, as asked

---

Meera,

Three things in your note, and I want to separate them because they need different fixes:

1. Payments land in two banks and nobody can say which invoice each one pays.
2. You don't trust the receivables number.
3. Vendors get paid by hand on Friday with no rule.

(1) causes (2) — if payments are unmatched, the "what customers owe" figure is a guess. So the
board number is not a reporting problem, it's a matching problem. (3) is unrelated to either:
it isn't a data problem at all, it's a missing policy. I'd fix them in that order.

## What I need from you

Each of these changes what I build, so I'd rather ask than assume:

1. **Do customers ever put the invoice number in the payment narration, or is it always free
   text?** This is the biggest fork. If refs are reliable, matching is a lookup. If not, it's
   inference — and inference needs a confidence threshold and a human review queue, which is a
   different (larger) build.
2. **When a customer short-pays ₹2,000 "for damages", is that invoice settled or still
   chased?** Tells me whether a shortfall is a matching rule or a write-off policy. It's your
   call, not mine.
3. **Does one payment ever settle several invoices at once?** Lump sums need a different
   matcher. Worth knowing before I assume.
4. **Two banks today — is that about to be more?** If yes, ingestion should be configuration,
   not code.
5. **When we can't pay everyone on Friday, what actually happens: does a late payment cost us
   money, or cost us supply?** This decides the priority rule. Contractual penalties means the
   rule is financial; supply risk means a critical supplier outranks any discount.
6. **For the board, does "trust the number" mean it must be exact, or must it be defensible?**
   Exact means every unmatched rupee is resolved before you sign. Defensible means a visible
   exception list is acceptable.

Also useful, whenever you have them: last 3 months of both bank statements, the Tally
invoice export, the customer master with credit terms, the vendor list with payment terms, and
the current open bills. CSV or Excel is fine.

## What I'd build first

**Week 1 — make the receivables number trustworthy.** A matching engine that reads both bank
formats, finds the invoice in the narration where it exists, and falls back to amount plus
customer name. Anything it can't prove goes to a short review list for one person, with a
suggested match. My rule: it never auto-matches when it isn't confident, because a wrong match
is silent — it corrupts the exact number you're taking to the board. An unmatched payment gets
noticed; a wrongly matched one doesn't.

Deliverable: a daily receivables figure you can defend line by line.

**Week 2 — the Friday vendor run.** A written rule, ranked, with the reason shown per vendor.
My default: days overdue first, then whether a supplier stops operations if unpaid, then
whether an early-payment discount is genuinely available. You can overrule any weighting; the
point is that it's written down and repeatable instead of "whoever shouted loudest".

Deliverable: a Friday morning list — who gets paid, how much, and why — that you approve
rather than assemble.

**Week 3 — take it out of spreadsheets.** Scheduled ingest, the exception list in a form your
team can clear in ten minutes, and the board numbers generated rather than typed.

Deliverable: nobody opens a spreadsheet to produce the Monday number.

## What I've built already

Rather than describe this in the abstract, I built a working version against synthetic data
that behaves like yours — two banks with different formats, invoice refs buried in free text,
a customer paying three invoices in one transfer, a short payment, an advance with no invoice,
and a bank interest credit that isn't customer money at all.

It reconciles 28 of 28 test payments correctly with **zero wrong matches**, and correctly
refuses to guess on the advance and the interest credit. There's a one-page dashboard, an
aging table and a Friday payment run with reasons.

Two honest caveats: the data is synthetic, so the 100% measures whether it handles the cases I
thought of, not your actual statements — your formats will differ and the first week is where
we'd tune it. And the exception queue is currently a list, not a screen; for a team of two or
three that's genuinely enough to start.

Happy to walk through any of it.

Hema
