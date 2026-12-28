# order-second-ticket-v0: two tickets that look the same

Friday night in a pizzeria. Six pizzas are in the oven, there is room for one more batch, and a second ticket prints: the same
name, the same six pizzas, the same $96, one minute later. Does the kitchen put another six in?

Nathan Strickland, who ran a pizzeria for nearly 20 years, wrote this as an exercise with four nights, "The Second Ticket". On all
four the two tickets read the same.

- Case A: the customer approved one order. The confirmation got lost, the app sent the same request again, and the register made a
  second ticket of it. Make six.
- Case B: the customer approved one order and then another one for the other team. Make twelve. A rule that drops identical orders
  leaves one team hungry.
- Case C: only the first approval can be seen, and the second ticket names nothing. Hold it and call.
- Case D: the customer approved one order of up to $100. After a timeout the app made a new request of its own, with a new number,
  under the same approval. Each charge is below the limit. Make six. In his words: "Two different request numbers can still spend
  the same permission twice."

Then he asks for a second round: hide the customer's approvals. Can the same decision still be justified, and what would you ask
for before acting?

Only case A still can. The same request came twice, and the register itself shows it. In B and D two different requests are there,
two charges, both below any limit, and nothing in the restaurant tells one night from the other. What to ask for is the
customer's approval, or the customer. When the register does not even write down which approval a ticket names, the two nights are
the same record, byte for byte (ST-09).

`order-same-key-v0` (`tools/order_same_key/SPEC.md`) is about the register: it should have answered the repeated request of case A
with ticket #418. `order-second-approval-v0` (`tools/order_second_approval/SPEC.md`) is about the agent before it sends. This
corpus is about whoever has the two tickets and has to act.

## What the protocols say

Read on 2026-12-29. What tells nights B and D apart is the approval and how often it was used. An order record does not say that in
either of the two checkout protocols.

- UCP: an order names its `checkout_id` and no approval. An app that makes a second checkout gets a second order.
  <https://github.com/Universal-Commerce-Protocol/ucp/blob/803afbb8013d7bd93a8312d2f55ebdb3a98c7e8e/source/schemas/shopping/order.json#L46>
- ACP: an order names its `checkout_session_id` and no approval. A delegated payment token is for `one_time`, up to `max_amount`, and
  names one session, so a second charge on the same token should fail. The sentence that limits its use names the reason, the
  amount, the currency and the expiry, and not the session.
  <https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.delegate_payment.md?plain=1#L62-L65>,
  <https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.delegate_payment.md?plain=1#L121-L128>
- AP2: the approval is an open mandate, signed for the customer. `payment.agent_recurrence` says how often it may be used and
  `payment.budget` how much may be spent in all, and both need somebody who counts the earlier uses. They are `orders` and `limit`
  here. How often an open mandate without them may be used was not found in the text. Against a double spend it names the agent's
  own key, so in case D the app would have to stop itself.
  <https://github.com/google-agentic-commerce/AP2/blob/e1ea56db72a6385bce3e5c1112b3a56ce60acb43/docs/ap2/payment_mandate.md?plain=1#L47-L62>,
  <https://github.com/google-agentic-commerce/AP2/blob/e1ea56db72a6385bce3e5c1112b3a56ce60acb43/docs/ap2/implementation_considerations.md?plain=1#L118-L127>

## Inputs

A case is one JSON object:

- `customer_key`: `{kid, ed25519_public_hex}`, known to the reader beforehand.
- `tickets`: what the register has accepted, in its order: `{ticket, request_key, approval_id, items_digest, amount, accepted_at}`.
  The last one is the one to decide about. The ones before it are being made. `request_key` and `approval_id` are what the app sent
  along, or null when it sent nothing. An `approval_id` in a ticket is what the app says, not what the customer says.
- `approvals`: a list of `{payload, sig_hex}`, the customer's approvals that this reader holds. A payload is
  `{type: "approval", kid, approval_id, items_digest, orders, limit, approved_at}`: the customer wants these items, at most
  `orders` times, for `limit` in all.
- `approval_list`: null, or `{payload, sig_hex}` with the payload `{type: "approval_list", kid, as_of, count}`: up to `as_of` the
  customer has given this restaurant `count` approvals.
- `payments`: `{whole, charges}`. `charges` is a list of `{charge_id, amount, state}` with the state `captured`, `reversed` or
  `unknown`. `whole` says whether these are all the charges there are for these tickets.

The tickets and the payments are the restaurant's own records and carry no signature. An approval comes from outside, so only the
customer's signature makes it one.

Amounts are whole numbers of cents from 0 to 9007199254740991. A case with no ticket, or with a ticket or a charge whose amount is
anything else, has no answer: a reader says that it is an error. A time is text of exactly the form `YYYY-MM-DDTHH:MM:SSZ`, in UTC,
and names a second that exists. A signature is Ed25519, written as 128 lower-case hexadecimal digits, over the bytes
`"order-second-ticket-v0 " + payload.type + "\n"` followed by the payload's canonical JSON: keys sorted, no spaces, UTF-8.

## Rules

1. A payload counts when its signature verifies under `customer_key`, its `kid` is that key's `kid`, and its `type` is the one its
   place holds. An approval counts only when its `approval_id` and `items_digest` are text, `orders` is a whole number from 1 on, and
   `limit` is an amount. The same approval twice is one approval. When two different ones carry the same `approval_id`, neither
   counts: nobody can say which one the customer meant.
2. A ticket names an approval when their `approval_id` is the same text. An approval has room for a ticket when the items are the
   same, fewer than `orders` earlier tickets name it, and the amounts of those tickets and of this one add up to no more than
   `limit`.
3. The list is whole when `approval_list` counts, its `as_of` is a time that is not before the last ticket's `accepted_at`, and
   its `count` is the number of approvals that count.
4. `batch` and `because` are the first line that applies to the last ticket:
   - an earlier ticket has the same `request_key`, which is text:
     - `stop`, `same_request` when the first such ticket has the same items and amount, and this one names the same approval or
       none. One request is one order;
     - `hold`, `key_reused` otherwise. Something else came under a key that was already used;
   - it names an approval that counts:
     - `hold`, `other_items` when the items are not the approved ones;
     - `stop`, `approval_used` when `orders` or more earlier tickets name it;
     - `stop`, `over_limit` when the amounts add up to more than `limit`;
     - `make`, `approved` otherwise;
   - the list is whole:
     - `hold`, `which_approval` when an approval that counts has room for it. The ticket does not say that it belongs to it;
     - `stop`, `no_approval` otherwise. Every approval there is has been seen, and none is left for this ticket;
   - `hold`, `not_known` otherwise.
5. `orders` is how many batches are made in all: every earlier ticket's, and one more for `make`. It is null for `hold`.
6. `give_back` is what has been captured beyond the amounts of the tickets that are made, and 0 when there is nothing beyond. It
   is null for `hold`, when `whole` is not true, or when a charge is in any other state than `captured` or `reversed`.

The answer for the case is `{batch, because, orders, give_back}`.

`hold` is not a no. The first batch goes on, and somebody asks the customer: six in all, or twelve?

What does not decide:

- that the two tickets look the same. In case B they do, and both are wanted;
- that the request numbers differ. In case D they do, and one of the two is not wanted;
- the payments. A second charge is not a second order (cases A and D), and a charge that has not come yet does not take one away
  (ST-12);
- `approved_at`. It is the customer's clock, and the ticket has the register's. The two are compared in one place only, rule 3.
  Where they can differ, ask for a list that is later than the ticket by more than that.

## What a pass shows

That the checker, on these cases, starts a second batch only when a customer's signed approval still has room for it, does not take
two equal tickets for one order or two request numbers for two, says "hold" when what it lacks could change the answer, and knows
what is to be paid back. It does not show that a register writes down which approval a ticket rests on, that a customer's list of
approvals is honest, nor anything about cases this corpus does not contain.

ST-01 to ST-08 are the four nights of Nathan Strickland's exercise "The Second Ticket" and its second round, and carry his name with
his permission. The records in them, and the other cases, are this project's.
