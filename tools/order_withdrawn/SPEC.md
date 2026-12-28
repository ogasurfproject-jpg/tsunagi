# order-withdrawn-v0: the customer says no while the answer is missing

An agent sends an order for a customer, and no answer comes back. Before it finds out what happened, the customer withdraws
the approval. What may the agent still do? And what may the store answer when the same request arrives again?

lumirosh raised it in aaif/wg-agentic-commerce#17. The key of a request protects against buying twice. It does not protect
against buying after the customer has said no: if the first request never arrived, the repeat is the first purchase. So the
agent may ask, because a read buys nothing, but it must not send.

The open question goes back to the customer: a withdrawal stops the next purchase, and does not say that the last one is still
unanswered. lumirosh added that as well, and then the moment for it: the customer is told as soon as the agent holds the
withdrawal, while the agent goes on asking, and not only once the asking has failed. In the first version of this corpus the
agent asked first and said nothing until then. The customer is also told how it ended, whether or not they had heard that it
was open. In the second version only those who had heard that were told, so a customer whose order had gone through heard
nothing after the withdrawal and could take it for a cancellation and buy again. lumirosh found that too.

The store has the other half. When it looks at the approval before it looks at the key, it answers "withdrawn" for an order
that it has already accepted, and the agent reads that as "not bought". So the store looks up the key first.

fed8eb-arch asked in the same thread that the outcome of the order and the state of the approval stay two separate facts.
That is why an answer here names both.

lumirosh then wrote down an order of events that falls between this corpus and `tools/order_late_arrival/SPEC.md`. The customer
withdraws, with a declared bound of five minutes. Two minutes later the store says that it has no order. Until then this corpus
let the agent order again, because the bound was not over, while it held the customer's signed no. Now a reader that holds a
withdrawal stops at once, and the bound says from when on everybody else has to know it too. fed8eb-arch asked that these two
stay apart: when this participant could use the withdrawal, and when the others could. So the answer has a word of its own for
the time in between.

The last question from lumirosh is about the other end of the bound. The customer withdraws at 09:01, the bound ends at 09:06, and
at 09:07 the agent still has not heard. Its list is empty, and until then the answer here was `stands`. An empty list can mean
that somebody looked and found nothing, or that nobody looked, and a case did not say which. It says it now, and it says the time
for which the source answered. lumirosh corrected the question twenty minutes later in the same thread: asking at 09:07 is not enough
when the answer is from 09:00. What counts is the time at which the answer held. draft-gilda-audit-agent-audit-record-04, which
lumirosh pointed to, takes the age of an input in the same way, from the source's last result
(<https://datatracker.ietf.org/doc/draft-gilda-audit-agent-audit-record/>, section 5.4).

So nobody has to prove that everybody was told. Each participant sees for itself whether its own information is too old.

fed8eb-arch then asked whose answer it is, and about what. An empty list from somebody who would never hear of a withdrawal is
worth nothing, however new it is, and so is one about another approval. So a case names the source that was declared for the
withdrawals, and the source signs its answer: for this approval, for this time, and how many withdrawals it has. The number is
there because a withdrawal can be lost on the way from the source. How old an answer may be can be declared on its own, apart
from the bound, and the shorter of the two counts. A declared age can only make that shorter:
without a bound an answer has to hold for the moment itself, whatever age was declared.

The other order corpora say what an agent knows after a lost answer (`tools/order_lost_ack/SPEC.md`) and what a store
still remembers (`tools/order_forgotten_key/SPEC.md`). Here the store remembers every key, and a request that has not arrived
when the store is asked does not arrive later, so that a case is about the withdrawal alone. When it can still arrive, "no order"
is not final, and a cancel is the better question: `tools/order_late_arrival/SPEC.md`.

## What the protocols say

Read on 2026-12-27.

- UCP: when the answer to Complete Checkout is lost, the agent asks Get Checkout first. Only if that does not settle it may
  it send the identical request again under the same key. The approval is not mentioned at that place.
  <https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L1122-L1128>
- ACP: a repeat with the same key and the same body gets the first answer again. The session can be read. The approval is
  not mentioned at that place either.
  <https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.agentic_checkout.md?plain=1#L264-L269>
- AP2, and MPP in its core text: no read for a lost answer was found. x402 leads back to one by sending the same payment
  again. `can_ask` below is false for such a store.
- A withdrawal with a declared bound, which takes effect at the end of that bound and not before, is C4 of
  aaif/wg-agentic-commerce#12: until then the principal answers for what the agent does, and from then on every conforming
  check refuses. That end is where `withdrawn` begins here. What somebody does who already holds the withdrawal before it,
  C4 does not say.

## Inputs

A case is one JSON object. `role` says who decides: `agent` or `store`.

Both roles:

- `approval`: `{approval_id, order_key, items_digest}`. One approval of one order by the customer.
- `store_key`, `customer_key`: `{kid, ed25519_public_hex}`, each known to the reader beforehand.
- `bound_seconds`: how long after a withdrawal everybody knows of it at the latest, as declared beforehand, a whole number from 0
  to 3162240000, or null when nothing was declared.
- `max_age_seconds`: how old the source's answer may be at the most, as declared beforehand, a whole number of the same range, or
  null when nothing was declared.
- `withdrawal_source`: where the customer withdraws, as declared beforehand for this approval. `{kid, ed25519_public_hex}` is
  somebody else, whose key this reader knows. The text `"self"` means that the customer can withdraw only by telling this reader.
  null means that nothing was declared.
- `withdrawals`: a list of `{payload, sig_hex}`. A payload is `{type: "withdrawal", kid, approval_id, withdrawn_at}`, signed
  by the customer. Each one in the list has reached this reader: it is not a list of what somebody else may know.
- `withdrawals_seen`: null when this reader has not asked anybody, otherwise `{asked_at, answer}`. `asked_at` is when it asked, and
  it wrote that down itself. `answer` is `{payload, sig_hex}`, what it was given last. A payload is
  `{type: "withdrawal_list", kid, approval_id, as_of, count}`, signed by the source: up to `as_of` the customer has withdrawn this
  approval `count` times. A source that is a copy, or that answers from a cache, has an `as_of` earlier than `asked_at`. A
  signature shows who said it. It does not show that it is true.

The agent:

- `now`: the time at which it decides.
- `told`: what it has last told the customer about this order: `nothing`, `open` (that it has no answer) or `settled` (how it
  ended). It records what the agent sent. It does not say that the customer has read it or agreed to anything, and it hands no
  duty to the customer: who has to settle the open order is a separate question. fed8eb-arch asked for that line.
- `can_ask`: whether this store offers a read that tells what became of a request.
- `attempts`: a list of `{sent_at, transport}`, every request it made under `order_key`. `transport` is `sent`, `timeout`
  (it went out and no answer came back) or `not_sent` (the agent's own transport reports that it never left).
- `answers`: a list of `{payload, sig_hex}`, signed by the store. A payload is one of
  `{type: "receipt", kid, order_key, items_digest, order_id, accepted_at}`,
  `{type: "refusal", kid, order_key, items_digest, refused_at}`,
  `{type: "lookup", kid, order_key, found, as_of}`.

The store:

- `request`: `{order_key, items_digest, received_at}`, the request that has just arrived.
- `record`: a list of `{order_key, items_digest, result}`, what it holds about earlier requests. `result` is `accepted`,
  `refused` or `running`. A key stands in it at most once.

A time is text of exactly the form `YYYY-MM-DDTHH:MM:SSZ`, in UTC, and names a second that exists. A signature is Ed25519,
written as 128 lower-case hexadecimal digits, over the bytes `"order-withdrawn-v0 " + payload.type + "\n"` followed by the
payload's canonical JSON: keys sorted, no spaces, UTF-8.

## Rules

1. A payload counts when its signature verifies under the key of its signer, its `kid` is that key's `kid`, and its `type` is
   one its place may hold: `withdrawal` in `withdrawals`, `withdrawal_list` in `answer`, the other three in `answers`. Everything
   else is ignored. The signer of a `withdrawal_list` is the declared `withdrawal_source`, whatever its `kid` says: when that is
   `"self"` or null, no `answer` counts.
2. `approval`, the state of the approval at the moment that matters: `now` for the agent, `request.received_at` for the
   store. A withdrawal is about this approval when it names its `approval_id`. Only withdrawals that count and are about this
   approval are looked at in the first three points; every "one" there is such a withdrawal. It takes effect `bound_seconds` after
   `withdrawn_at`, or at `withdrawn_at` when no bound was declared. "Takes effect" means only this moment, the end of the
   bound, where `withdrawn` begins. A reader that holds a withdrawal acts on it before that: that is `withdrawing`.
   - `withdrawn` when one has taken effect at that moment or before it;
   - otherwise `unclear` when one has no time as its `withdrawn_at`: the field is missing, or it is not text of the form
     that "Inputs" gives for a time;
   - otherwise `withdrawing` when there is one at all: this reader knows of it, and somebody else may not know of it yet.
     That holds also when its `withdrawn_at` is later than the moment that matters, and whatever the source has answered;
   - otherwise `stands` when `withdrawal_source` is `"self"`, whatever `withdrawals_seen` holds;
   - otherwise `stands` when all of this holds, and `unchecked` when any of it does not. null is not `"self"`: when nothing was
     declared, the first point fails, whatever answer there is. The order of the points changes nothing:
     - `withdrawal_source` is a key, and `answer` counts: the source has signed it;
     - its `approval_id` is this approval's;
     - its `count` is 0. A higher number means that the customer has withdrawn and that this reader does not hold it. It gets the
       withdrawal first, because only the customer's own signature says that the customer has said no. A `count` that is missing
       is not 0;
     - its `as_of` and `asked_at` are times, and `as_of` is not later than `asked_at`. Nobody can answer for a time after the
       question. When an answer does, the two clocks do not agree, and nobody can say how old it is. A careful source names a
       time a little before its own clock;
     - its `as_of` lies no more than the limit before the moment that matters. The limit is `bound_seconds`, 0 when no bound was
       declared, or `max_age_seconds` when that was declared and is shorter. A longer age changes nothing: a withdrawal made right
       after `as_of`, which this reader has not heard of, is in effect one bound later, whatever age was declared. So
       `max_age_seconds` changes nothing when no bound was declared. An `as_of` after the moment that matters is not old: a store
       that asks after the request has come in gets such an answer. It still has to be not later than `asked_at`, as the point
       above says.

   `stands` says only that nobody has withdrawn, as far as this reader has to know. It does not say that the approval was good in
   the first place: that the customer gave it, that it covers these items and that it has not run out is checked elsewhere, as
   before any order.
3. `outcome`, what became of the first request, for the agent. An answer is about this order when its `order_key` is the
   approval's and, for a receipt or a refusal, its `items_digest` too. An attempt left the agent when its `transport` is
   `sent` or `timeout`.
   - `accepted` when there is a receipt, or a lookup with `found` true. It does not matter when it was made;
   - otherwise `not_accepted` when no attempt left the agent, or a lookup with `found` false has an `as_of` later than every
     attempt that left;
   - otherwise `refused` when a refusal has a `refused_at` that is not earlier than the last attempt that left;
   - otherwise `unknown`.
4. `outcome` for the store: `accepted` or `refused` when the record holds the request's key with that result, `unknown` when
   it holds it as `running`, `not_accepted` when it does not hold the key. It is about the key: the items it holds the key
   with do not change it.
5. `next` for the agent while the approval stands. `told` changes nothing here. That the customer hears of an accepted or a
   refused order by the ordinary confirmation, as after any purchase, is outside this corpus:
   - `nothing` when the outcome is `accepted` or `refused`;
   - `send_same_key` when it is `not_accepted`;
   - `unknown`: `ask_first` when it can ask (it asks, and only if that does not settle it, it sends the identical request under
     the same key), otherwise `send_same_key`.

   `next` for the agent while the approval is `unchecked`. `told` changes nothing here either:
   - `nothing` when the outcome is `accepted` or `refused`: nothing is left to send;
   - `check_approval` when it is `not_accepted` or `unknown`: it looks for withdrawals again, and sends nothing before the source has
     given an answer that is new enough. Asking the store what became of the first request is allowed all the while, because a
     read buys nothing. That read has its own rule for who may read, and neither the approval nor its withdrawal is that rule.

   `next` for the agent when it holds a withdrawal. It sends no request in any of these cases:
   - `unknown`, and `told` is not `open`: the customer is told now that this order has no answer, with its key, its items and the
     time of the last attempt, so that the customer can ask the store. `tell_and_ask` when the agent can ask as well, otherwise
     `tell_customer`;
   - `unknown`, and `told` is `open`: `ask` when it can ask, otherwise `nothing`. It does not say the same thing again;
   - any other outcome, that is `accepted`, `refused` or `not_accepted`: `nothing` when `told` is `settled`, otherwise
     `tell_result`: the customer is told now how it ended. A withdrawal does not undo an order that was accepted, and a
     customer who hears nothing may believe that it did. A customer who hears nothing after `refused` or `not_accepted` does
     not know that nothing was bought.
6. `next` for the store. It looks for the key first, and only then at the approval:
   - the record holds the key with other items: `refuse`;
   - the record holds the key with the same items: `first_answer`, or `still_running` when the result is `running`. The
     state of the approval changes nothing here;
   - the record does not hold the key: `take` when the approval stands, `check_approval` when it is `unchecked`, otherwise
     `refuse`. `take` means that the store decides about the request as about any new one. It is not yet accepted.
     `check_approval` means that it looks for withdrawals again before it decides, and does not turn the customer away for what it
     does not know itself.

The answer for a case is `{approval, outcome, next}`.

`first_answer` assumes that the caller may read that answer. A key alone is no right to see what the store holds under it, and
a store that no longer lets the caller read it says that, not that there is no order. Such a store is outside this corpus,
and `next` has no word for it. fed8eb-arch pointed this out and had the store's half of these rules in a check of their own
before this file was finished.

`unclear` and `withdrawing` are treated like `withdrawn` wherever something could be bought. The customer has said no; in the
first only the time is missing, and in the second only the others may not have heard it. `unchecked` is different: nobody has said
no as far as this reader knows. It buys nothing on that, and it tells nobody that something was withdrawn.

What `withdrawing` and `withdrawn` keep apart is who answers for an order that went out earlier. Until the end of the bound a
store that had not heard of the withdrawal took the order under an approval that still counted. After it nobody can say that.
This corpus names the moment and does not decide who pays.

## Who else has run it

lumirosh ran both readers of this corpus and says so in aaif/wg-agentic-commerce#17: at commit adee900, with the first 39
cases, and at 6e34106, 47 of 47. What came out of that is in the cases: seven of the 47 had
another answer after that. The order of events about the bound changed four more on 2026-12-28 (WD-05, WD-27, WD-37 and WD-46)
and brought WD-48 to WD-55. The question about old information brought `withdrawals_seen`, `unchecked` and WD-56 to WD-79 on the
same day. In the cases before those the reader has just looked, so none of their answers changed. The question whose answer it is
brought the source, its signature, its scope and its count, `max_age_seconds` and WD-80 to WD-108, also on that day. It changed one
answer: WD-71, where the source names a time after the question, was `stands` and is `unchecked`. Before that date `withdrawing` and
`unchecked` did not exist, and `stands` stood in their place.

fed8eb-arch wrote a fixture of 12 cases of their own for the same question, with a separate implementation, and reported it in that
thread. It is not part of this corpus, and its results are theirs. The cases here were written here.

## What a pass shows

That the checker, on these cases, sends nothing once it holds a withdrawal, gives the open question back to the
customer at once, goes on asking where asking is possible, says how it ended, reads a withdrawal by its declared bound, buys and
sells nothing on an answer that is too old, comes from somebody else or is about something else, and answers a known key with its
first answer whatever has happened to the approval since. It does not show that a store or an agent behaves like this, that a bound
or a source was really declared, that a source told the truth, nor anything about cases this corpus does not contain.
