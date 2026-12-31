# order-open-payment-v0: the payment went out, and nobody answered

An agent sends a payment for an order. The connection drops. Later somebody has to say whether the order is paid, and what is at
hand by then is a note the agent left, an order that has been edited since, and answers from servers that look at the chain.

minia2auk named three things on [aaif/wg-agentic-commerce#16](https://github.com/aaif/wg-agentic-commerce/pull/16) and
[#17](https://github.com/aaif/wg-agentic-commerce/pull/17) that a checklist for such a note has to say exactly. This corpus asks
them as cases.

1. **What was expected to happen, and not all the terms.** The note carries a digest of the payment that was expected. If it were
   a digest of the whole order, a changed remark or shipping text would make the outcome unknown although the payment is the same.
2. **`exact` or `minimum` is written down.** A reader that assumes `exact` calls a deliberate overpayment an error. One that only
   looks for some transfer accepts one unit too little.
3. **One id, and two windows.** The attempt, the note, a refusal and every answer from the chain name the same checkout. And a
   server that returns nothing may have forgotten, may have looked only at the last minutes, or may have looked too early. That is
   not "it did not happen".

## Inputs

A case is one JSON object:

- `attempt`: `{checkout_id, key, effect, effect_sha256, made_at_height, last_valid_height}`, written before the payment was sent.
  - `effect` has these eight members and no other, all of them text: `rail`, `network`, `asset`, `payer`, `destination`,
    `relation` (`exact` or `minimum`), `amount` (a whole number of base units, greater than zero, without leading zeros) and
    `finality` (`processed`, `confirmed` or `finalized`, the least that counts).
  - `effect_sha256` is the SHA-256 of `effect` written as RFC 8785.
  - `made_at_height` is the block height when the payment was signed. After `last_valid_height` the network does not take it any
    more. It is null on a rail that has no such end.
- `entry`: `{checkout_id, key, effect_sha256}`, the note for an open payment.
- `refusal`: null, or `{checkout_id, key, effect_sha256, code}`, a refusal the store sent for some request.
- `order_now`: the order as the store shows it today. Nothing in the answer comes from here.
- `answers`: what servers said about the chain, in the order they came. Each has `checkout_id`, `effect_sha256`, `source` (who
  answered), `level` (a word of `finality`), `height` (how far that server was) and `said`:
  - `"transfer"`, with `transfer`: `{rail, network, asset, payer, destination, amount}`, one transaction.
  - `"nothing"`, with `searched_from`: the height from which that server searched, or null when it does not say.

A height is a whole number from 0 to 2^53 - 1.

## The answer

`{state, because, refusal}`.

`refusal` is `none` when there is none, `this_attempt` when its checkout, its key and its digest are the attempt's, and
`another_attempt` otherwise. It never changes `state`: a refusal says what the store did with a request, not what happened on the
chain.

`state` and `because`, the first that applies:

1. `effect` is not as described above: `unknown`, `effect_unclear`.
2. The digest of `effect` is not the one in the attempt, or not the one in the note: `unknown`, `effect_changed`.
3. The note names another checkout or another key: `unknown`, `another_attempt`.
4. Each of the `answers` is worth one thing:
   - It names another checkout or another digest: `another_attempt`.
   - `source` is not a text with something in it, or `level` or `height` is missing or not as described: `source_not_named`.
   - A transfer that differs from `effect` in `rail`, `network`, `asset`, `payer` or `destination`, or whose amount does not fit:
     `no_match`. With `exact` the amount is equal, with `minimum` it is equal or more. Two transactions are never added up.
   - A transfer that fits, at a level below `finality`: `not_final`.
   - A transfer that fits, at `finality` or above: **it happened**.
   - Nothing, from a server that searched from `made_at_height` or earlier, was past `last_valid_height`, and answered at
     `finality` or above: **it cannot happen any more**.
   - Any other "nothing": `not_absence`.
5. One answer says that it happened and another one that it cannot: `unknown`, `sources_disagree`.
6. It happened: `settled`, `matching_transfer`.
7. It cannot happen any more: `not_settled`, `nothing_can_come`.
8. Otherwise `unknown`, with the first of these that some answer was worth: `not_final`, `no_match`, `not_absence`,
   `source_not_named`, `another_attempt`. Without any answer: `no_answer`.

An answer that is worth less does not spoil one that is worth more.

`settled` says that the payment that was expected happened. When another open order expects the same payment, it does not say which
of the two was paid. That is the question of [order-one-transfer-v0](../order_one_transfer/SPEC.md).

## What a pass shows, and what it does not

That the reader, on these cases, keeps to the payment that was expected, reads the amount by the relation that is written down,
does not take silence for absence, and does not mix two attempts. Not that a server told the truth: an answer here is what
somebody said, and `source` only says who. The levels and heights are words of this corpus. A reader for a real rail has to map
that rail's own words to them.

Both readers of this corpus are this project's. A reader by anyone else is welcome as a row on the board.
