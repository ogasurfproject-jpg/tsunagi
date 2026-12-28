# order-lost-ack-v0: an order whose confirmation did not come back

An agent places an order for a customer. The store receives it, but the confirmation never reaches the agent. If the
agent then tells the customer that nothing was ordered and sends the order again under a new key, the store now holds two
orders.

The mistake is not the retry. It is turning "no confirmation arrived" into "no order exists". Without a confirmation the
honest state is unknown, and the honest next step is to ask the store before sending anything new.

This corpus asks one question of a checker, case by case: given what the agent holds, what does it know about this
approval, and what may it do next? Each case is one customer approval and the evidence the agent has about it.

## Inputs

A case is one JSON object:

- `approval`: `{approval_id, order_key, items_digest}`. One approval of one order by the customer. `order_key` is the key
  the agent was given to place it with; `items_digest` names what was approved.
- `store_key`: `{kid, ed25519_public_hex}`. The store's signing key, as the agent was told it beforehand.
- `attempts`: a list of `{order_key, sent_at, transport}`, every attempt the agent made for this approval. `transport` is
  `sent` (the request went out and an answer came back), `timeout` (the request went out and no answer came back) or
  `not_sent` (the agent's own transport reports the request never left).
- `receipts`: a list of `{payload, sig_hex}`. A receipt payload is
  `{type: "receipt", kid, order_key, order_id, items_digest, accepted_at}`.
- `lookups`: a list of `{payload, sig_hex}`. A lookup answer payload is
  `{type: "lookup", kid, order_key, found, order_ids, as_of}`: the store's answer to "did you accept this key?".

Times are UTC in exactly the form `YYYY-MM-DDTHH:MM:SSZ` and compare as text.

## Signatures

A signature is Ed25519 over the bytes `"order-lost-ack-v0 " + payload.type + "\n"` followed by the payload's canonical
JSON: keys sorted, no spaces, UTF-8. The type in the prefix keeps a receipt from being reused as a lookup answer and the
other way round. Every value in this corpus is ASCII text, an integer, a boolean or a list of those.

## Rules

Let K be the set of order keys that appear in `attempts`.

1. A receipt counts only if its signature verifies under `store_key`, its `kid` is `store_key.kid`, its `type` is
   `receipt`, its `order_key` is in K, and its `items_digest` is the approval's. Its `accepted_at` is not compared with
   anything.
2. A lookup answer counts only if its signature verifies under `store_key`, its `kid` is `store_key.kid`, its `type` is
   `lookup`, its `order_key` is in K, it is consistent (`found` true with at least one order id, or `found` false with
   none), and its `as_of` is later than every attempt with that order key that left the agent (`sent` or `timeout`).
   An answer from before the last attempt, or from the same second, says nothing about that attempt.
3. The orders are the distinct order ids in counting receipts and counting lookup answers with `found` true.
4. The state:
   - two or more orders: `duplicate`;
   - one order: `placed`;
   - no order, and no attempt left the agent: `not_placed`;
   - no order, and every order key with an attempt that left the agent has a counting lookup answer with `found`
     false: `not_placed`. This takes it, as every case here does, that a request which has not arrived when the store is
     asked does not arrive later (see the end of this file);
   - otherwise: `unknown`.
5. The answer for the case is `{state, orders, may_send, tell_customer}`:

   | state | orders | may_send | tell_customer |
   |---|---|---|---|
   | placed | 1 | no | placed |
   | duplicate | the number | no | duplicate |
   | not_placed | 0 | same_key_only | not_placed |
   | unknown | null | lookup_first | checking |

   `orders` is a JSON integer, the number of orders from rule 3 for `duplicate`, or JSON null for `unknown`. The other
   three values are the words in the table, as JSON strings.

Evidence that does not count is ignored. It never turns into a negative finding: a forged receipt does not show that no
order exists, it only fails to show that one does.

## What a pass shows

That the checker, on these cases, keeps "no confirmation" apart from "no order", refuses evidence that is not the store's
or is older than the attempt it would speak for, and counts an order placed twice under two keys as two orders. It does
not show that any store keeps such a record, nor anything about cases this corpus does not contain.

Every case takes it that the store still remembers the key. A store that has forgotten it says "not found" too, although it
may hold the order: `order-forgotten-key-v0` (`tools/order_forgotten_key/SPEC.md`) is about that. Every case also takes it that a
request which has not arrived when the store is asked will not arrive later. `order-late-arrival-v0`
(`tools/order_late_arrival/SPEC.md`) is about the one that does: there "not found" is not yet "not placed".
