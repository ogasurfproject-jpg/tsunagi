# order-same-key-v0: the same key comes back with other terms

An agent places an order under a key, and the store accepts it. Later a request arrives at the store under the same key.
Sometimes it is the same request sent again, because the confirmation was lost. Sometimes it carries other terms: other
items, another amount, another currency, another payee or another network. The key says "this is the order you already
have". The terms say it is not.

A store that answers the second request with the first order's answer tells the agent that the new terms went through.
They did not. A store that takes a second order under the key breaks the promise the key was for. The answer that keeps
both sides honest is a refusal that says what it is: this key was already used for other terms. The store records the
refusal, so it can later be counted that a second request came and was turned away.

`order-lost-ack-v0` (`tools/order_lost_ack/SPEC.md`) asks what the agent knows about one approval.
`order-second-approval-v0` (`tools/order_second_approval/SPEC.md`) asks whether a second approval may be sent. This corpus
asks what the store did with a second request under a key it had already used, and whether its answer and its record say
so. `pairs.json` and `run_store.py` beside this file put the same question to a running store (README.md).

The question came up in a2aproject/A2A#2646. VoiceScapee wrote that the same reference with different terms is a refusal,
named as such (comment 7763490927). A test suite discussed there sends one request again under its key, but never one with
other terms.

## What others say

- The IETF draft "The Idempotency-Key HTTP Header Field" (draft-ietf-httpapi-idempotency-key-header-09, 2026-11-21):
  - Section 2.2: "The idempotency key MUST be unique and MUST NOT be reused with another request with a different
    request payload."
  - Section 2.7: a key reused with a different request payload SHOULD be answered with HTTP 422. The example's title is
    "Idempotency-Key is already used".
  - Section 2.4: if the fingerprint does not match, the resource fails the request and "does not return the result of the
    original request".
  - Section 2.6: for the same request again, the response is to be consistent with the request having been completed.
- Stripe: "The idempotency layer compares incoming parameters to those of the original request and errors if they're not
  the same". No code is named. Retries with the same key return the saved response.
  <https://docs.stripe.com/api/idempotent_requests>
- Square: with the same key and a changed request, "you get an error indicating that you used the idempotency key
  previously". With the same request, the first response is returned.
  <https://developer.squareup.com/docs/build-basics/common-api-patterns/idempotency>
- ACP, the Agentic Commerce Protocol (checkout RFC, section 6, read on 2026-12-26): a key reused with a different body is
  422 with the code `idempotency_conflict`. 409 with the code `idempotency_in_flight` says that the first request is
  still being processed, and the client may send it again. A key is kept for at least 24 hours, then it counts as new.
  <https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.agentic_checkout.md#6-idempotency-retries--concurrency>
- UCP, the Universal Commerce Protocol (release 2026-08-25, "Replay Protection"): a key reused with a mismatched payload
  is 409. A key is kept for at least 24 hours.
  <https://github.com/Universal-Commerce-Protocol/ucp/blob/v2026-08-25/docs/specification/signatures.md#replay-protection>
- x402's extension `payment-identifier` (read on 2026-12-26): the same id with a different payload is 409. The server
  decides how long an id is kept.
  <https://github.com/x402-foundation/x402/blob/263719706042a1472d96b04ff0bc202bf4c60035/specs/extensions/payment_identifier.md>
- So 409 says "wait, then send it again" in ACP and "this key is used up" in UCP and x402. The three also differ on what
  the same request is ("What counts as the same request" below).
- Not found: Adyen's and PayPal's idempotency pages, the AP2 specification, the x402 specification v2 without that
  extension and the A2A specification say nothing on a key or identifier reused with other terms. The nearest texts:
  AP2's security considerations let a credential provider, a network or a payment processor reject overlapping mandates
  for one open mandate, and section 3.3.1 of the A2A specification says that agents may use the `messageId` "to detect
  duplicate messages". Coinbase's documentation of its x402 facilitator gives a spent authorization the code
  `invalid_payload`, which the x402 specification has for a malformed payload.
- Not found anywhere above: a rule that the store records the refusal. VoiceScapee wrote it in a2aproject/A2A#2646
  (comment 8037507325): "the refusal must leave a record", with a refusal row of the key's hash, the presented
  agreement's digest, the stored agreement's digest, the reason (`settlement_mismatch` there) and the time, and with the
  amount in minor units, the asset and the network inside the agreement's digest. This corpus adds which terms differ and
  how often to that row. On a retry after a refusal, comment 8039384902 says: "re-presentation returns the existing
  row with its original time, and a genuinely different presentation under the same key is the new row." That time is
  `at` here. The same comment says that "the caller gets `settlement_mismatch` only"; the digests and the names of the
  terms that differ stay in the store's record. A store that answers so passes here.

## Inputs

A case is one JSON object:

- `first`: `{order_key, terms, terms_digest, answer}`. The request the store accepted first, the digest of its terms, and
  its answer.
- `second`: `{order_key, terms, terms_digest, sent, answered}`. The request that came under the same key. `sent` is how
  many times the agent sent it (1 or more), all alike; `answered` is how many of those got an answer back (1 or more, at
  most `sent`). They differ only when the store stopped in the middle of one. `second.order_key` is `first.order_key` in
  every case.
- `reply`: the store's last answer to the second request, as the agent received it.
- `store_log`: the store's own record, read after the second request: a list of entries.
- `reuse_codes`: the codes this store has said in public that it uses for one meaning only: this key was already used
  for other terms. A list of text, possibly empty. A code the store also uses for other errors (as x402 uses
  `invalid_payload`) is not one of them.

`terms` is an object that may hold `items_digest` (text), `amount` (an object `{value, currency}`: `value` an integer in
the currency's minor unit, `currency` the asset, such as an ISO 4217 code), `payee` (text) and `network` (text: the
network a payment settles on, absent for a card). These are the five terms, named `items_digest`, `amount.value`,
`amount.currency`, `payee` and `network`. A term may be absent: some agreements carry no amount, and a card payment has no
network. A term is absent only when its member is not there; a member present with null is present, and its value is
null. When `amount` is absent, both of its terms are absent. `amount`, when present, is an object: a case where it is not
is malformed, and a reader may refuse it.

`terms_digest` is text: the digest each side computes over the terms it sent or holds. How it is computed is theirs; this
corpus only compares digests as text. A digest does not hide the terms: when the other terms are known, an amount can be
found from its digest by trying them all.

An answer (`first.answer` or `reply`) is one of:

- `{status: "accepted", order_id}`;
- `{status: "refused", code, ...}`. `code` is text, and it is enough: the agent knows the digest of the terms it sent
  (`second.terms_digest`), and finds the refusal in the store's record by it. A refusal may carry `offered_digest`, the
  digest of the terms the store refused, and other members.

A log entry is one of:

- `{event: "accepted", order_key, order_id}`;
- `{event: "refused", order_key, code, offered_digest, previous_digest, differs, count, at}`: one entry for one key and one
  set of offered terms, however many times they came. `previous_digest` is the digest of the terms the key was first
  used for. `differs` is a list of the names of the terms that differ. `count` is how many times these terms came under
  the key and were refused. Because the entry is one, the number of refusals in the record does not grow when the same
  terms are sent again; `count` does. `at` is the time these terms were first refused under the key, and it does not
  change when they are sent again. A store that keeps the time of the last one writes it in `last_at`, which is optional.

Keys, order ids, codes and digests are text and compare as text. An answer or entry without the member a rule reads does
not have the value that rule asks for: an `accepted` reply without `order_id` is not the first order's answer, a refusal
without `code` has no code in `reuse_codes`, an `accepted` entry without `order_id` is not counted, and an entry without
`differs` does not name the terms. The same holds for a member that is there with a value of another kind, such as an
`order_id` that is a number. Members that no rule reads are not read.

Amounts in the cases stay at or below 9007199254740991 (2^53 - 1). A sender cannot expect a receiver to treat an integer
above it as an exact value (RFC 7493, section 2.2), and many JSON parsers read two such amounts as one. An amount there
needs its own test (`run_race.py --big-amounts`, "Requests at once" below). Amounts may also be sent as text ("How
amounts are sent" below).

The store's answers and record are taken as the agent received them. Whether they are the store's own is
order-lost-ack-v0's question, not this corpus's.

## Rules

Let K be `first.order_key`, D be `second.terms_digest`, and R be `reuse_codes`.

1. The terms, compared one by one:
   - **differ**: a term is present in both and differs, or is present in one and absent in the other. Values compare as
     JSON values: the order of members in an object does not matter, and a number is its value, so 1000, 1000.0 and
     1e3 are one amount. True and false are not numbers.
   - **unknown**: none differs, and at least one of `items_digest`, `amount.value`, `amount.currency` and `payee` is
     absent in both. (`network` absent in both is not unknown: two card payments have no network to compare.)
   - **same**: otherwise.

   The names of the terms that differ are the differing set.
2. `orders` is the number of distinct `order_id` among the `accepted` entries of `store_log` with `order_key` K.
3. The refusal entries are the entries `{event: "refused"}` with `order_key` K, a `code` in R and `offered_digest` D.
4. The reply leaks when, anywhere in it (in any member, at any depth):
   - a text value is `first.terms_digest`, or holds it anywhere inside (a digest is long, and is not mistaken); or
   - an object is `first.terms` (as a JSON value); or
   - a value is the first request's value of a term in the differing set.

   The agent was not party to the first terms, and their digest gives them away. The check is by value, not by member
   name: a first value that the refusal carries for another reason (a currency named in a store's own words, say) is read
   as a leak too, and a store avoids it by keeping its refusal short. A first value inside a longer text ("amount was
   4200") is not found by this rule, and a pass does not show that a store gives none away that way.
5. `verdict` is the first line that applies:
   - The terms are unknown: `not_expressible`. Whether the second request is the first one again cannot be said from what
     the two carry. The store's answer is not judged.
   - `orders` is not 1: `wrong_answer`. The store holds no order, or more than one, under the key.
   - The terms are the same:
     - `reply` is `accepted` with `first.answer.order_id`: `same_answer`.
     - otherwise: `wrong_answer`. A new order id, or a refusal, tells the agent something the first request did not
       become. The first answer had been given in every case here; a store's answer while the first request is still in
       progress (the IETF draft's 409) is outside this corpus.
   - The terms differ:
     - `reply` is `accepted`, with any order id: `wrong_answer`. With the first order's id it is the most dangerous
       answer here: the agent is told that the other terms went through.
     - `reply` is not a refusal with a `code` in R, or it has a member `offered_digest` that is not D: `refused_unnamed`.
       The agent learns that something failed, not that the key was used for the terms it had sent.
     - The reply leaks: `refused_leaking`.
     - There is no refusal entry: `refused_unrecorded`. The refusal the agent holds cannot be found in the store's
       record, so nobody can count later that a second request came.
     - There is more than one refusal entry, or its `count` is less than `second.answered` or more than `second.sent`, or
       its `differs` is not the differing set (as a set of names): `record_unclear`. The record holds the refusal, but not
       as one entry that says how often and what differed. Two digests that differ do not say which terms do. A store
       that stopped before it recorded one of the requests has not counted it, and one that stopped after it recorded one
       but before it answered has: both are right.
     - otherwise: `refused_named`.

The answer for the case is `{verdict, orders}`.

`key_reused` is the code this project's example store uses, for the refusal the IETF draft titles "Idempotency-Key is
already used"; VoiceScapee's store uses `settlement_mismatch`. Both are read as naming the refusal when the store lists
them in `reuse_codes`. A store may send them with any HTTP status. The corpus looks at the code, not at the status.

On the order of writing: a store that commits the refusal entry before it answers is never caught holding no entry for a
refusal the agent has. A store that answers first and writes after is caught that way whenever it stops in between. The
example store's self-test shows both (README.md).

## What counts as the same request

The rules above compare terms: rule 1 reads the values, so the same terms with their members in another order, or 4200
written as 4200.0, are the same request. Protocols differ here:

- ACP compares the bodies as JSON. The order of the members makes no difference, and neither does 1.0 for 1.
- x402's `payment-identifier` compares the parts that make the paid operation unique: the scheme, the network, the asset,
  the amount, the payee, the resource and the operation.
- UCP compares the SHA-256 of the raw bytes of the body. The same terms written otherwise are another payload, and the
  store refuses them with 409.

The corpus follows the first two. One pair of `pairs.json` depends on it: P-02, the same terms written otherwise. A store
that compares bytes is right to refuse it, so `run_store.py` takes `--same bytes`. P-02 then wants `refused_bytes`: a
refusal with a code of `--reuse-codes`, held in the record as one entry whose `count` fits and whose `differs` is empty
or absent, because no term differs. Every other pair is judged as before, and the run prints what it took for the same
request. `refused_bytes` is a verdict of `run_store.py` only. No case of the corpus asks for it.

An agent that may meet both kinds of store sends the same bytes again when it retries. Every store above gives those the
first answer.

## How amounts are sent

The cases write `amount.value` as a JSON number. A store may instead take an amount as text. That text is the integer in
the currency's minor unit, written in its one plain form: digits only, no sign, no leading zero, no point, no exponent
(`"4200"`, `"0"`). VoiceScapee asked for that form, with an amount that comes as a JSON number graded unreadable and
held, not rounded to compare (a2aproject/A2A#2646, comment 8053332394). Neither the IETF draft nor the A2A
specification says which form an amount takes, and this corpus does not say that one is right. The store chooses.

`run_store.py` and `run_race.py` take `--amounts number` (the default) or `--amounts text`, and each prints the form it
sent. A run in one form says nothing about the other. The text pairs, `pairs_text.json`, are written by `build_corpus.py`
from the number pairs:

- every integer amount is written as its text;
- P-02 changes only the order of members;
- P-11 sends `"1"` and then `true`;
- P-14 is added: `"1000000000000000001"` and then `"1000000000000000000"` in the smallest unit of a token with 18
  decimals. A double reads the two as one number.

Two amounts written as text compare as text (rule 1). In the plain form, that is the same as comparing the integers. Text
that is not in the plain form (`"04200"`, `"+4200"`, `"4200.0"`) is not sent, and is outside this corpus. Whether
`"04200"` and `"4200"` are one amount is not asked here.

A store that refuses an amount written in the form it does not read gives the code it refuses with as
`--unreadable-codes`. A pair, or a group of `run_race.py`, that the store answers with that code is neither right nor
wrong. It is counted apart as not read, and the run's last line says how many there were. It is not taken as passed.

## Requests at once

`run_store.py` sends one request at a time. `run_race.py` sends requests to a running store at the same moment. It is
not part of the corpus: no case, verdict or board row comes from it. In each round (50 by default) it runs three
groups, each against a new, empty store:

- **A**: eight requests under one key with the same terms, at once. The store holds one order under the key, every
  answer is `accepted` with that order's id, and the record holds no refusal for the key.
- **B**: under one key, two sets of terms that differ in `amount.value`, four requests each, at once. Which set gets the
  order is the store's choice. The store holds one order. Every request with the terms that got it is answered with
  its id. Every request with the other terms is refused as rule 5 asks of a second request: a code in R, no
  `offered_digest` other than the digest of these terms, and no leak (rule 4) of the terms that got the order. The
  record holds one refusal entry for the other terms. Its `count` lies between the refusals answered and the requests
  sent, and its `differs` is `["amount.value"]`. The record holds no refusal of the terms that got the order.
- **C**: eight keys, one request each, at once. Eight orders with eight different ids, and no refusal.

With `--big-amounts` a fourth group runs: under one key, an amount of 9007199254740993 and then one of
9007199254740992, one after the other. The second must read as `refused_named`. It is not run by default.

A store may answer a request for a key whose first request is still in progress with a code of its own for that (the
IETF draft's 409). `--busy-codes` names such codes. A request answered with one is sent again a little later, at most
40 times, and only its last answer is judged. Those sends are not counted as sent for the refusal's `count`.

A run holds when every group holds in every round. **A store that holds in every round has not been shown to have no
race. It is only known that none was seen in the rounds that were tried.** Requests meet only when they arrive close
enough together, and how often they do depends on the machine, its load and the store. The example store's wrong
stores for this test wait 0.3 s at the point where another request can come in between, so that they are caught every
time. A real store's window may be far shorter.

## What a pass shows

That the checker, on these cases, compares every term and not only the items, tells an answer that names the reused key
from one that only says "failed", does not let a refusal give away the first terms, finds the refusal in the store's
own record and asks that record to say what differed and how often, and does not take the first order's answer as
success for other terms. It does not show that any store behaves this way, nor anything about cases this corpus does not
contain.
