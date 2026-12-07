# How I used AI

Vaibhav's brief invites AI use and asks to be told how. This is the honest account,
including where it was wrong.

## The shape of the work

I used an AI assistant as a fast pair — to write code I had already decided the shape of,
and to check my reading of the data. Every number in the outputs was then re-derived and
reconciled against the source files before it went into a document.

**What I did not delegate: the judgement.** The calls in `DECISIONS.md` — refusing the
Sharma bank change, refusing to stretch MSME vendors past 45 days, refusing to promise 100%
automation, stopping Vidarbha but not Metro — are the substance of this task. They are
arguments about risk, law and client interest, and an AI cannot be accountable for them.

## Where AI helped most

- **Scaffolding.** CSV loaders for three different date formats and two bank layouts. Boilerplate.
- **The matcher's ladder.** Drafting the confidence tiers once I had decided that a wrong match
  is worse than no match. The idea is mine; the code is largely generated.
- **A second pair of eyes on the data.** Asking it to list every way two records could refer to
  the same entity surfaced the C01/C13 duplicate on one GSTIN, which I had read past.

## Where it was wrong, and what caught it

These are the useful part of this document.

1. **It trusted the invoice reference.** The first version matched NSB-016 to `INV1043` because
   the narration says so — but INV-1043 is Nandi's ₹84,000 and the payer is Sai Krupa paying
   ₹36,750, which is their INV-1034. Trusting the reference would have corrupted two customers'
   balances and cleared an invoice that was never paid. **Caught by** printing every allocation
   with its invoice and reading the customer names.

2. **It paid a bill twice.** The first payment run included B-509 as well as B-508. They are the
   same vendor invoice `DL/1187`, same date, same ₹42,500. **Caught by** sorting the bills by
   vendor invoice number and noticing a pair.

3. **It missed a bounced cheque.** The first version booked NSB-005 (₹39,900 from Vidarbha) as a
   collection and then treated the 28/11 repayment as a *duplicate*. In fact the cheque was
   returned on 09/11 and the money left the account. **Caught by** reading every withdrawal line
   instead of only the deposits.

4. **It counted a credit note the client had not approved.** It applied CN-0041 to Ganesh's
   invoice because the file contains it. Meera said to ignore that file. **Caught by** re-reading
   the brief.

5. **It dropped the approved credit note instead.** After fixing (4), the first version ignored
   CN-0042 too, leaving Metro looking ₹1,05,000 overdue on an invoice they had paid in full.
   **Caught by** noticing that ₹4,20,000 + ₹1,05,000 = ₹5,25,000 exactly.

6. **It silently swallowed a short delivery.** The GRN text `46 of 50 bags received` did not
   parse, and the code fell through to paying the full ₹75,000. **Caught by** printing the
   payable amount next to the bill amount and seeing no difference on the one bill that had a GRN.

7. **It would have paid ₹2,62,000 to a lookalike domain.** Nothing in the code flagged
   `sharmapackagng.in` against `sharmapackaging.in`. **Caught by** reading the vendor master by
   eye — the one check I would not automate away, and the reason the run says `VERIFY FIRST`
   rather than `PAY`.

## What I would tell someone using this approach

The failure mode is not that the AI writes bad code. It is that it writes *plausible* code that
produces a confident, wrong number — and a wrong number in a receivables ledger is invisible,
because it silently clears something that is still owed.

Every error above was found by printing the intermediate result and reading it, not by testing.
On a task like this, reading the output is the test.
