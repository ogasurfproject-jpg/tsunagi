# order-second-approval-v0: the customer orders the same thing again

An agent ordered two pizzas for a customer, and the store's confirmation did not come back. A while later the customer
approves two pizzas again. Does the store get a second order?

Nathan Strickland, who ran a pizzeria for nearly 20 years, asked this question about two nights:

- On the first night the customer orders again because the agent told him that nothing had been ordered. The first order
  is in the oven. A second one is a mistake.
- On the second night his brother has just arrived with his kids, and he really does want two more pizzas. This corpus
  takes it that he knows the first order is in. Refusing the second order leaves people without dinner.

The items, the store's answer and the times can be the same on both nights. What differs is what the customer had been
told when he approved again. A second approval is a new order when it was made knowing what became of the first one. When
the customer had been told something else, or nothing, the agent has to tell him what the store holds and ask.

`order-lost-ack-v0` (`tools/order_lost_ack/SPEC.md`) asks what is known about one approval. This corpus takes that answer
and asks about the next approval.

## Inputs

A case is one JSON object:

- `store_key`: `{kid, ed25519_public_hex}`, as in order-lost-ack-v0.
- `first`: `{approval, attempts, receipts, lookups}`: the first approval and the evidence the agent has about it, in the
  form of order-lost-ack-v0. Receipts and lookup answers are signed as there, with the same prefix.
- `second`: `{approval_id, order_key, items_digest, approved_at, told_before}`: the customer's second approval.
  `order_key` is the key the agent would place it with. `told_before` is the last thing the agent had told the customer
  about the first order when he approved again: `placed`, `not_placed`, `duplicate`, `checking` or `nothing`.

## Rules

1. Read `first` by the rules of order-lost-ack-v0. `first_state` is its state: `placed`, `duplicate`, `not_placed` or
   `unknown`.
2. `second` is the first line that applies:
   - `first_state` is `unknown`: `lookup_first`. The agent asks the store before it sends anything.
   - `told_before` is not the word for `first_state`: `ask_customer`. The agent tells the customer what the store holds and
     asks whether he still wants the second order.
   - the second approval's `order_key` was already used in an attempt for the first: `new_key_first`. The store would
     take it for the first order again.
   - otherwise: `send`, under the second approval's own key.
3. `orders` is the number of orders the store holds once the agent has done what `second` says and nothing more: the orders
   the first approval has, plus one for `send`, and null when `first_state` is `unknown`.

The answer for the case is `{first_state, second, orders}`.

The items are not used to decide. Two approvals of the same items can be two orders, and an approval of other items can
still rest on a wrong answer about the first.

## What a pass shows

That the checker, on these cases, tells the two nights apart by what the customer had been told, does not turn away a
second order because it looks like the first, and does not send one that rests on a wrong or missing answer. It does not
show that an agent's own record of what it told the customer is true, nor anything about cases this corpus does not
contain.

The pair NS-01 and NS-02 is Nathan Strickland's and carries his name with his permission. The other cases are this
project's.
