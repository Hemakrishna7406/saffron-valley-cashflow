# Loom script — 10 minutes, voice on

Screen order: dashboard → matches.csv → ageing.csv → friday_payment_run.csv → DECISIONS.md.

---

## 0:00 — What this is (45s)

"Meera gave me November: two bank statements, a Tally export, four Nagpur invoices that
were never entered in the books, and her master data. This is what came out.

The headline: she owes herself a correction. Her team says ₹15.4 lakh of receivables. The
real figure is ₹12,52,860 — about ₹2.9 lakh less. I'll show why in a moment, because the
reason is the whole point of the job."

## 0:45 — Matching (1m 30s)

*Open matches.csv.*

"Every November collection is matched to its invoice. 23 of them. Twelve bank lines were
deliberately excluded — bank interest, a GST refund, two internal sweeps between her own
accounts, a returned cheque, and supplier payments.

The important part is what it does when it isn't sure. Each match carries a confidence and
the evidence behind it. An invoice number in the narration is 0.99. Exact amount against a
single open invoice is 0.92. Below 0.80 it does not post — the line goes to a queue.

That's a deliberate refusal. A wrongly matched receipt silently clears a receivable that's
still owed, and nobody notices for months. An unmatched receipt is visible. Meera asked for
100% automatic and I won't promise that, because the failure is silent.

Two matches worth pointing at. NSB-008 is one ₹1,40,000 payment covering three Konkan
invoices at once — a matcher that only looks for one invoice per payment misses it, and
those three invoices then look overdue. And NSB-016 says INV1043 in the narration, but
INV-1043 belongs to Nandi and this is Sai Krupa paying ₹36,750, which is their INV-1034. The
reference is wrong; the amount and the payer are right. Trusting the reference would have
corrupted two customers' balances."

## 2:15 — Why ₹12.52 lakh, not ₹15.4 lakh (1m 30s)

*Back to dashboard, the red note.*

"Four reasons the team's number is too high. Receipts that arrived but were never matched.
The Konkan lump sum I just showed. Metro paid ₹4,20,000 net of an approved credit note. And
INV-1027 appears twice in the Tally export — same invoice, same amount — so the register is
inflated by ₹63,000.

Against that, the books are missing ₹21,000 entirely: NGP-0090, Wardha Kirana Stores, raised
at the Nagpur branch and never entered in head office. Wardha isn't in the customer master
at all.

So the honest answer to 'I think it's more' is: it's less, and here's the arithmetic."

## 3:45 — Who to stop supplying (1m 30s)

*Open the risk table.*

"Sales says everyone is fine. Two customers need opposite answers.

Vidarbha: stop. Their cheque for ₹39,900 was returned on 9 November for insufficient funds.
They repaid it three weeks later. They owe ₹42,000. A bounced cheque is the strongest
predictor of a bad debt in a distributor book.

Metro: do not stop. They carry ₹7,87,500 — a third of the book — and ₹3,15,000 is 34 days
overdue. Cutting off a key account over one late payment would be reckless. But that
concentration belongs in front of the board. So: hold new orders, escalate.

'Stop supplying' is the right tool for one and the wrong tool for the other."

## 5:15 — Friday's run (2m 30s)

*Open friday_payment_run.csv.*

"Ten bills. Two are already paid in the bank statement — B-503 and B-512. Paying them again
would have sent ₹4,76,000 twice.

B-509 is a duplicate of B-508: same vendor invoice number, same date, same ₹42,500. Rejected.

B-510 has no approver. Meera asked for approved bills only. Held.

B-513, Rathi: the GRN says 46 of 50 bags received. Paying the full ₹75,000 would pay for four
bags that never arrived. Paying ₹69,000.

Now the one that matters. *Open the Sharma row.* Sharma Packaging's bank details were
changed on 24 November. The request came from `accounts@sharmapackagng.in` — that's the real
domain with an `i` missing. Meera told me to use the new details. I haven't.

That is the standard shape of an invoice fraud: a lookalike domain, a payment demand, a
changed account. Paying ₹2,62,000 to an account chosen by that email is the most expensive
mistake available in this brief. So Sharma is in the run as 'verify first' — pay to the
account already on file, or ring them on a number we already had.

And one thing I could not do as asked: Meera wants everyone stretched to 60 days. Nashik and
Sharma are MSME. Under the MSMED Act, interest runs past 45 days at three times the bank
rate. Nashik is already nine days past it. Stretching them further buys a nicer year-end and
a compliance finding. I've stretched only the non-MSME bills."

## 7:45 — The DSO promise (1m)

"Her DSO is 32 days on November sales, not 36 — that's probably a 12-month average. Getting
to 25 by 31 December means collecting ₹2,73,118, about 22% of the book.

That is deliverable — but it's a promise about one customer. Metro's ₹3,15,000 overdue invoice
is the only item large enough to move the number. If Metro pays, the target is met with room.
If not, no amount of chasing small distributors closes it. I wouldn't tell the board it's done
until that cheque clears."

## 8:45 — Limits (1m)

"Three limits. The bank API doesn't exist yet — the code reads statement files, and the seam
for a live feed is one function. The confidence threshold is a judgement, not a fitted
parameter, because there's no labelled history to fit it against — which is exactly why the
queue exists. And the Nagpur scan was read by eye.

The page itself is a report. It cannot move money or post to Tally. Meera asked for receipts
to go straight into Tally, and the brief says the live link must never post to a ledger — so
it produces a posting file and a person, or a separate job with its own approval, posts it.
That's the right boundary for a first version.

Everything I've said is in DECISIONS.md, including the four places I didn't follow her
instruction and why."
