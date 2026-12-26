# order-forgotten-key-v0: the store no longer remembers the key

An agent places an order for a customer, and the confirmation never arrives. The agent comes back a day later and asks the
store about its key. The store says "not found". Is there no order?

That depends on how long the store remembers. A store that has forgotten the key gives the same answer as a store that
never got the order. An agent that takes it for "no order" sends the order again, and the store, which no longer knows the
key, makes a second one.

`order-lost-ack-v0` (`tools/order_lost_ack/SPEC.md`) takes a "not found" as an answer about every attempt made before it.
That holds only while the store remembers the key. This corpus adds the store's memory: how far back it reaches, how long
a key is kept, and a second name for the order, the checkout it came from. fed8eb-arch asked for it in
aaif/wg-agentic-commerce#16: an expired cache is no proof that no order exists.

## What the protocols say

Read on 2026-12-26.

- ACP keeps a key for at least 24 hours. After that, a request under the same key is a new request.
  <https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.agentic_checkout.md#66-key-retention>
- UCP (release 2026-08-25) keeps a key for at least 24 hours. A checkout lives for six hours from its creation unless the
  store sends another time, and after completion the store decides how long it can still be read. When the answer to
  Complete Checkout is lost, the agent asks Get Checkout first. Only if that does not settle it may the agent send the
  identical request again, with the same key and never with a new one.
  <https://github.com/Universal-Commerce-Protocol/ucp/blob/v2026-08-25/docs/specification/shopping/checkout/index.md#complete-checkout>
- x402's `payment-identifier` leaves it to the server how long an id is kept.
  <https://github.com/x402-foundation/x402/blob/263719706042a1472d96b04ff0bc202bf4c60035/specs/extensions/payment_identifier.md>
- An order in ACP and UCP names the checkout it came from (`checkout_session_id`, `checkout_id`), and the agent knows that
  id before it places the order. UCP's Get Order asks for the order id, which only the lost answer or the store's own
  message about the order can give.
- Not found in any of them: a "not found" that says how far back the store remembers. `kept_from` below is this corpus's
  own.

## Inputs

A case is one JSON object:

- `approval`: `{approval_id, order_key, checkout_id, items_digest}`. One approval of one order by the customer.
  `checkout_id` is the store's id for the checkout, which the agent held before it sent the order.
- `store_key`: `{kid, ed25519_public_hex}`. The store's signing key, as the agent was told it beforehand.
- `key_kept_seconds`: how long the store has said that it remembers a key after it first took it, a whole number from 1 to
  3162240000, or null when the store has not said.
- `now`: the time at which the agent decides.
- `attempts`: a list of `{order_key, sent_at, transport}`, every attempt the agent made for this approval. `transport` is
  `sent` (the request went out and an answer came back), `timeout` (the request went out and no answer came back) or
  `not_sent` (the agent's own transport reports that the request never left).
- `receipts`: a list of `{payload, sig_hex}`: the store's confirmations, as an answer or as a message it sent later. A
  payload is `{type: "receipt", kid, order_key, checkout_id, order_id, items_digest, accepted_at}`.
- `lookups`: a list of `{payload, sig_hex}`: the store's answers to "did you accept this?". A payload is
  `{type: "lookup", kid, by, value, found, order_ids, as_of, kept_from}`. `by` is `order_key` or `checkout_id`, and `value`
  is the key or the checkout asked for. `kept_from` is the time since which the store still holds every order it accepted
  under such an id, or null when it does not say.

A time is text of exactly the form `YYYY-MM-DDTHH:MM:SSZ`, in UTC, and names a second that exists. Keys, ids and digests are
text. A signature is Ed25519, written as 128 lower-case hexadecimal digits, over the bytes
`"order-forgotten-key-v0 " + payload.type + "\n"` followed by the payload's canonical JSON: keys sorted, no spaces, UTF-8.
Every value in a payload is text, true, false, null or a list of text.

## Rules

An attempt left the agent when its `transport` is `sent` or `timeout`.

1. A payload is the store's when its signature verifies under `store_key`, its `kid` is `store_key.kid`, and its `type` is
   the one its list asks for. Everything else is ignored.
2. A receipt shows its `order_id` when its `order_key` is a key of an attempt and its `checkout_id` and `items_digest` are
   the approval's.
3. A lookup is about this approval when it asks by `order_key` for a key of an attempt, or by `checkout_id` for the
   approval's checkout. When `found` is true and `order_ids` holds at least one id, it shows those orders. It does not
   matter when it was made: an order that was there once was made.
4. A lookup with `found` false and no order ids clears a key when `as_of` is later than every attempt with that key that
   left the agent, and `kept_from` is a time not later than the first of them. A lookup by `order_key` can clear that key
   only, a lookup by `checkout_id` every key.
5. `state`, with the distinct orders shown by receipts and lookups:
   - two or more: `duplicate`;
   - one: `placed`;
   - none, and every key with an attempt that left the agent is cleared, or no attempt left it: `not_placed`;
   - otherwise: `unknown`.
6. `resend` says what the agent may send for this approval now:
   - `placed` or `duplicate`: `no`;
   - `not_placed`: `same_key`, one request under a key it has used;
   - `unknown`: `same_key` when all attempts that left the agent used one key and the store still remembers it, which is
     when `key_kept_seconds` is given and fewer seconds than that have passed from the first of them to `now`. The store
     then either has the order and gives its first answer again, or takes the order for the first time;
   - `unknown` otherwise: `wait`. No request is safe. Only a receipt, or a lookup whose memory reaches back, ends this.

A case in which an attempt has no text as its `order_key`, or an attempt that left the agent has no time, is malformed, and
a reader may refuse it. No case of the corpus is.

The answer for the case is `{state, orders, resend}`. `orders` is the number of orders shown, 0 for `not_placed`, and null
for `unknown`.

The time a key is kept is counted from the first attempt, because the store may have taken the key then. If it took a
later one, it remembers the key for longer, and waiting costs nothing but time.

`resend` does not say that sending again is the best next step. UCP asks the agent to look the checkout up first. It says
only whether a second order could come of it.

## What a pass shows

That the checker, on these cases, keeps "the store does not know" apart from "there is no order", counts a store's memory
from the right attempt, reads an order found by its checkout, and sends nothing when a second order could come of it. It
does not show that a store tells the truth about its memory, nor anything about cases this corpus does not contain.
