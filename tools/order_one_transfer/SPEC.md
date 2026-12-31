# order-one-transfer-v0: one transfer, two orders

Two orders are open. Both expect the same payment: the same wallet pays the same store at least 10. The chain shows one transfer
of 12. Whoever looks it up for the first order finds a payment that fits, and whoever looks it up for the second order finds one
too. It is the same one. A payment that fits does not say which order it was for.

fed8eb-arch named this on [aaif/wg-agentic-commerce#17](https://github.com/aaif/wg-agentic-commerce/pull/17), as the next question
after [order-open-payment-v0](../order_open_payment/SPEC.md), and posted a fixture of their own there. The cases here are written
from their description. Their code is not used.

Two points that this version leaves open are closed in [order-one-transfer-v1](../order_one_transfer_v1/SPEC.md): a checkout whose terms
change after a transfer was kept for it, and an answer that names the transfer in four fields. New readers should start there.

## Inputs

A case is one JSON object:

- `order`: the checkout id of the order the question is about.
- `orders`: the open orders that are known here, each `{checkout_id, effect, effect_sha256}`. `effect` is the expected payment as
  order-open-payment-v0 describes it, with its eight members, and `effect_sha256` is its digest.
- `seen`: transfers that are on the chain, final. Each is `{checkout_id, effect_sha256, transfer}`, and `transfer` is
  `{rail, network, asset, payer, destination, amount, tx, index}`. `checkout_id` and `effect_sha256` say for which order somebody
  looked. They say nothing about which order the transfer was for.
- `belongs`: what somebody said about whose transfer it is: `{checkout_id, rail, network, tx, index, said_by}`. A memo that the
  payer signed, or a statement by the store. Whether that somebody is to be believed is decided before, not here.
- `kept`: what was settled earlier and written down: `{checkout_id, rail, network, tx, index}`.

**A transfer is one transfer by four things**: `rail`, `network`, `tx` and `index`. The first three are text with something in it,
and `index` is a whole number from 0 to 2^53 - 1. One transaction can hold two transfers, with two indexes. The same `tx` on
another network is another transfer. An entry of `kept` or `belongs` without all four, without a `checkout_id`, or in `belongs`
without a `said_by`, is left out.

## The answer

`{state, because, by, extra}`, for the order that is asked about.

1. Its `effect` is not as described: `unknown`, `effect_unclear`. Its digest is not `effect_sha256`: `unknown`, `effect_changed`.
2. The **claims** on a transfer are the checkouts that `kept` and `belongs` name for it.
3. Each transfer that is in `seen` or claimed for this order is worth one thing for it:
   - In `seen` without its four things: `no_identity` when it fits the effect, otherwise `no_match`. It fits when `rail`,
     `network`, `asset`, `payer` and `destination` are the same and the amount is equal (`exact`), or equal or more (`minimum`).
   - Claimed for this order and for another one: `contested`.
   - Claimed for this order only: `seen_differently` when `seen` holds it twice and the two do not agree on asset, payer,
     destination or amount; `no_match` when it was seen and does not fit; `not_seen` when it was not seen and is not in `kept`.
     In every other case **it pays this order**.
   - Not claimed for this order: `seen_differently` and `no_match` as above. When it fits, `another_order` if it is claimed for
     another order, and `nobody_said_which` if nobody claimed it. That is so for one open order too: nobody here knows all orders.
4. A transfer pays this order: `settled`. `by` is that transfer, written as `rail network tx index` with one space between them.
   When there are several, it is one from `kept` if there is one, and among equals the first by rail, network, tx (as UTF-8 bytes)
   and index. `because` is `kept` when `by` is in `kept` for this order, otherwise `said_so`. `extra` is how many more transfers
   pay this order. That is money to be given back, not a second order.
5. Otherwise `unknown`, with `by` null and `extra` 0, and the first of these that some transfer was worth: `contested`,
   `nobody_said_which`, `another_order`, `no_identity`, `seen_differently`, `no_match`, `not_seen`. Without any: `nothing_seen`.

A claim that somebody makes later on a transfer that is already kept for another order does not move it. Both orders are
`contested` until somebody has looked at it. The reader changes nothing in `kept`.

## What a pass shows, and what it does not

That the reader, on these cases, lets one transfer pay one order, counts a transfer that was seen twice once, and does not guess
the order from the amount. Not that a claim is true. Not that two processes cannot claim the same transfer at the same moment:
that takes a store that writes the claim in one step, under a rule that allows each transfer once, and a corpus cannot show it. One
transfer that pays for several orders by agreement (a batch) is outside this corpus.

Both readers of this corpus are this project's. A reader by anyone else is welcome as a row on the board.
