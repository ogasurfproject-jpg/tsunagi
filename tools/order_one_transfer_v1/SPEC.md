# order-one-transfer-v1: one transfer, two orders, and an order that changed

[order-one-transfer-v0](../order_one_transfer/SPEC.md) asks which of two open orders a transfer paid. fed8eb-arch
[ran it](https://github.com/aaif/wg-agentic-commerce/pull/17#issuecomment-8241997099), both readers and the self-test, and named two
points that it leaves open. This version closes them. v0 stays as it was, so that what was run can be run again.

1. A note says that a transfer was spent on an order. Later the same checkout expects another amount. v0 reads the note as if it were
   about the new amount. Here **an order is a checkout under its terms**, and a claim names both.
2. v0 answers with one text, the four parts of a transfer with spaces between them. Two different transfers can end in the same text
   when a part holds a space. Here the answer has **four fields**.

## Inputs

A case is one JSON object:

- `order`: the order the question is about, `{checkout_id, effect_sha256}`.
- `orders`: the open orders that are known here, each `{checkout_id, effect, effect_sha256}`. `effect` is the expected payment as
  [order-open-payment-v0](../order_open_payment/SPEC.md) describes it, with its eight members, and `effect_sha256` is its digest: the
  terms. One checkout can be there more than once, under different terms.
- `seen`: transfers that are on the chain, final. Each is `{checkout_id, effect_sha256, transfer}`, and `transfer` is
  `{rail, network, asset, payer, destination, amount, tx, index}`. `checkout_id` and `effect_sha256` say for which order somebody
  looked. They say nothing about which order the transfer was for.
- `belongs`: what somebody said about whose transfer it is: `{checkout_id, effect_sha256, rail, network, tx, index, said_by}`. Whether
  that somebody is to be believed is decided before, not here.
- `kept`: what was settled earlier and written down: `{checkout_id, effect_sha256, rail, network, tx, index}`.

**A transfer is one transfer by four things**: `rail`, `network`, `tx` and `index`, as in v0. An entry of `kept` or `belongs` without
all four is left out: it cannot be joined to a transfer.

**A claim** is an entry of `kept`, or an entry of `belongs` with a `checkout_id` and a `said_by`. What it does not say is not guessed:

- A claim without `effect_sha256` names a checkout and not its terms. It does not settle anything, and it does not disagree with a claim
  that names the same checkout and says the terms. If the terms of your checkouts never change, write the digest in all the same: it is
  the same one every time.
- A note in `kept` without `checkout_id` says that the transfer was spent, and not on what. For every order that is asked about it is a
  claim for another one.

The digest is compared as it is written.

## The answer

`{state, because, rail, network, tx, index, extra}`, for the order that is asked about.

1. Its `effect` is not as described: `unknown`, `effect_unclear`. Its digest is not `effect_sha256`: `unknown`, `effect_changed`.
2. Each transfer that is in `seen`, or that a claim joins to this checkout under any terms, is worth one thing. The first that holds:
   - Claimed for this order, and also for another checkout or for other terms of this one: `contested`.
   - Claimed for this checkout and not for these terms: `other_terms` when a claim says which terms it means, otherwise
     `terms_not_said`. That is so when the amount would fit too: it was spent, or promised, on something else.
   - In `seen` twice, and the two do not agree on asset, payer, destination or amount: `seen_differently`.
   - In `seen`, and it does not fit: `no_match`. It fits when `rail`, `network`, `asset`, `payer` and `destination` are the same and the
     amount is equal (`exact`), or equal or more (`minimum`).
   - Not claimed for this order: `another_order` when it is claimed for another one, `nobody_said_which` when nobody claimed it. That is
     so for one open order too: nobody here knows all orders.
   - Claimed for this order, not seen, and not in `kept`: `not_seen`.
   - In every other case **it pays this order**.
   A transfer in `seen` without its four things is `no_identity` when it fits, otherwise `no_match`.
3. A transfer pays this order: `settled`, and `rail`, `network`, `tx` and `index` are that transfer's. When there are several, it is one
   from `kept` if there is one, and among equals the first by rail, network, tx (as UTF-8 bytes) and index. `because` is `kept` when it
   is in `kept` for this order, otherwise `said_so`. `extra` is how many more transfers pay this order.
4. Otherwise `unknown`, with the four fields null and `extra` 0, and the first of these that some transfer was worth: `contested`,
   `other_terms`, `terms_not_said`, `nobody_said_which`, `another_order`, `no_identity`, `seen_differently`, `no_match`, `not_seen`.
   Without any: `nothing_seen`.

The reader changes nothing in `kept`.

## The cases

78. The first 54 are v0's, with the terms written into every claim, and each has v0's state and reason. Cases 55 to 65 are about a
checkout whose terms changed, 66 to 73 about claims that do not say the terms, 74 to 76 about claims that do not say the checkout, and 77
and 78 about parts that hold a space.

## What a pass shows, and what it does not

That the reader, on these cases, lets one transfer pay one order under one set of terms, and does not guess the order or the terms. Not
that a claim is true. Not that two processes cannot claim the same transfer at the same moment: that takes a store that writes the claim
in one step, under a rule that allows each transfer once, and a corpus cannot show it. One transfer that pays for several orders by
agreement (a batch) is outside this corpus.

Both readers of this corpus are this project's. A reader by anyone else is welcome as a row on the board.
