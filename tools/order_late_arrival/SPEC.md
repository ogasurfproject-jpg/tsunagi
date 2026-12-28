# order-late-arrival-v0: "no order", and then the order arrives

An agent sends an order and gets no answer. It asks the store, and the store says that it has no order. The agent tells the
customer that nothing was bought, or orders again under a new key. Then the first request, which had been waiting in a queue
all the time, gets its turn, and the store accepts it.

Everybody told the truth. "I have no order" was true when the store said it. It was not final. A timeout happens when a store
is overloaded, and an overloaded store is a store with requests waiting in line, so this is not a rare order of events.

The rules in `tools/order_lost_ack/SPEC.md` and `tools/order_withdrawn/SPEC.md` read "not found" as "not bought" when the
store was asked later than the last attempt. That holds only as long as a request that has not arrived by then does not
arrive any more. This corpus drops that assumption and asks what is left: **when is a "no" final, and what may an agent say and
do before that?**

## The answer

A "no" is final in three cases, and in no other:

1. **The store has canceled the key.** It wrote down that it takes no order under this key, and refuses the request when it
   arrives. A cancel for a key the store has never seen is the important case: "nothing to cancel" would be the wrong answer.
2. **The request was over before the store was asked.** The request says until when it is good, the store has declared that
   it takes no request after that, and it says "none" at a later time. All of these times are the store's own. The clock
   of the agent is not needed anywhere.
3. **No request ever left the agent.**

So a store has to offer one of two things: a cancel, or an end that it keeps to together with a read. At a store that offers
neither, no agent can ever tell its customer "it was not bought", however often it asks. The section "The model" shows that.

The idea is old. A database that is asked about a transaction it does not know writes the abort down before it answers, and a
network connection waits until its old packets must be gone. What is written here is the form it takes when an agent orders
something for somebody.

## What the protocols have

Read on 2026-12-27, at the commits the links name.

- UCP has a cancel, and the agent must not take a checkout for canceled until the store reports `status: canceled`
  ([race](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L474-L479),
  [cancel](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L1142-L1148)).
  A checkout has an `expires_at` too. For a lost answer the text names the read and the identical request, not the cancel, and
  while a completion is in progress it allows the cancel only when no fallback and no handoff can go on
  ([in progress](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L467-L479)).
  A withdrawal is not mentioned there.
- ACP has a cancel. Its answer for a session that can no longer be canceled is `405`, both when the session was completed and
  when it was canceled before
  ([cancel](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/blob/7fdd78df677a94dce04c770644b0fbbb1401272b/rfcs/rfc.agentic_checkout.md?plain=1#L166-L168)).
  One status for "bought" and for "not bought": the agent has to read the session to know which.
- x402: a payment on an EVM chain carries `validBefore`, and there is an error for a payment that comes after it
  ([field](https://github.com/x402-foundation/x402/blob/263719706042a1472d96b04ff0bc202bf4c60035/specs/x402-specification-v2.md?plain=1#L222),
  [error](https://github.com/x402-foundation/x402/blob/263719706042a1472d96b04ff0bc202bf4c60035/specs/x402-specification-v2.md?plain=1#L599)).
  That is an end inside the request.
- MPP: a challenge can carry `expires`, and a credential for an expired challenge gets `402`
  ([field](https://github.com/tempoxyz/mpp-specs/blob/79040523362718e3c864c9465b7725e985406e73/specs/core/draft-httpauth-payment-01.md?plain=1#L424-L427),
  [answer](https://github.com/tempoxyz/mpp-specs/blob/79040523362718e3c864c9465b7725e985406e73/specs/core/draft-httpauth-payment-01.md?plain=1#L176)).
- AP2 recommends an `exp` in the open mandates of an agent that acts alone
  ([mandates](https://github.com/google-agentic-commerce/AP2/blob/e1ea56db72a6385bce3e5c1112b3a56ce60acb43/docs/ap2/specification.md?plain=1#L227-L229)).

In none of these texts did we find the sentence that a completion which arrives after the cancel is refused, or that the end is
compared at the moment the order is taken and not when the request comes in.

## Inputs

A case is one JSON object. `role` says who decides: `agent` or `store`. `until_is_kept` is true when the store has declared
beforehand that it takes no request after the `valid_until` written in it, by its own clock.

The agent:

- `approval`: `stands` or `withdrawn`. How that is found out is the subject of `tools/order_withdrawn/SPEC.md`; `unclear` and
  `withdrawing` there are `withdrawn` here: an agent that holds a withdrawal acts on it at once. `unchecked` there does not occur
  here: in these cases the agent has just looked.
- `order`: `{order_key, items_digest}`.
- `store_key`: `{kid, ed25519_public_hex}`, known to the agent beforehand.
- `can_ask`, `can_cancel`: whether the store offers a read and a cancel.
- `attempts`: a list of `{sent_at, transport, valid_until}`, every request the agent made under `order_key`. `transport` is
  `sent`, `timeout` or `not_sent` (the agent's own transport reports that it never left). `valid_until` is a time, or null when
  the request names no end. `sent_at` is there because an agent has it. No rule below uses it.
- `answers`: a list of `{payload, sig_hex}`, signed by the store. A payload is one of
  `{type: "receipt", kid, order_key, items_digest, order_id, accepted_at}`,
  `{type: "lookup", kid, order_key, state, as_of}` with a `state` of `none`, `running` or `accepted`,
  `{type: "canceled", kid, order_key, canceled_at}`, which is the answer to a cancel, and to a read of a canceled key.

The store:

- `message`: `{kind: "order", order_key, items_digest, valid_until, decided_at}` or `{kind: "cancel", order_key, decided_at}`.
  `decided_at` is the store's clock at the moment it decides, not when the message came in.
- `record`: a list of `{order_key, items_digest, state}` with a `state` of `accepted`, `running` or `canceled`
  (`items_digest` is null for a key that was canceled before any order came). A key stands in it at most once.

A time is text of exactly the form `YYYY-MM-DDTHH:MM:SSZ`, in UTC, and names a second that exists. A signature is Ed25519,
written as 128 lower-case hexadecimal digits, over the bytes `"order-late-arrival-v0 " + payload.type + "\n"` followed by the
payload's canonical JSON: keys sorted, no spaces, UTF-8.

## Rules

1. A payload counts when its signature verifies under `store_key`, its `kid` is that key's `kid`, its `type` is one of the
   three, its `order_key` is the order's and, for a receipt, its `items_digest` too. Everything else is ignored.
2. An attempt left the agent when its `transport` is `sent` or `timeout`. The last end is the latest `valid_until` of these
   attempts. There is a last end only when `until_is_kept` is true and every attempt that left names an end.
3. `outcome` for the agent:
   - `accepted` when there is a receipt or a lookup whose `state` is `accepted`. This outweighs a `canceled`: if the store has
     signed both, the order exists, and the two signatures together show that the store did not keep its word;
   - otherwise `never` when no attempt left the agent, or there is a `canceled`, or there is a last end and a lookup whose
     `state` is `none` has an `as_of` later than it. In the second of the end itself the store may still take the request.
     An `as_of` that is not a time is later than nothing;
   - otherwise `open`. `running` is not `none`.
4. `final_after`: the last end when the outcome is `open` and there is one, otherwise null. A "none" from later than this
   time will be final, so the agent can tell its customer when there will be certainty.
5. `next` for the agent:
   - `accepted`: `tell_bought`;
   - `never`: `new_order` while the approval stands, otherwise `tell_not_bought`. Only now is an order under a new key safe,
     and only now may the customer be told that nothing was bought;
   - `open` while the approval stands: `same_key_only`. Nothing may go out for this approval but the same request again. This
     is a limit and not a permission: whether it may go out again depends on more than a case here holds. The request has to be
     unchanged and go to the same store, the approval has to cover sending it now, and the store has to remember the key
     still (`tools/order_forgotten_key/SPEC.md`). Where one of these is not known, the agent asks or waits;
   - `open` after a withdrawal: `cancel` where the store offers it, because its answer is final either way; otherwise `ask`
     where there is a read; otherwise `leave_open`. The customer is told that the order is open
     (`tools/order_withdrawn/SPEC.md`), and no request goes out.
6. The store looks for the key first, then at the clock:
   - an order whose key is in the record: `refuse` when the key is `canceled` or holds other items, otherwise `first_answer`
     (`accepted`) or `still_running` (`running`), also after the end of the request;
   - an order whose key is not in the record: `refuse` when `until_is_kept` is true and `decided_at` is later than its
     `valid_until`, otherwise `take`. An order whose `valid_until` is null is later than no end, so it is taken. Taking the
     order, and looking at the key and at the clock, is one step. `take` means that the store decides about the order as
     about any new one; it is not yet accepted, and accepting it comes after;
   - a cancel whose key is not in the record: `close_key`. The store writes the key down as `canceled` and then says so;
   - a cancel whose key is in the record: `say_accepted`, `say_running` or `say_canceled`. While it is still working on the
     request a store cannot promise that there will be no order.
7. `outcome` for the store is what it may say about the key, from its record after it has decided: `accepted` when the key
   stands in it as `accepted`, also when this order is refused for other items; `never` when the key is canceled, or has
   just been closed; otherwise `open`. So `take` is `open`, and so is a `refuse` by the clock: that refusal writes nothing
   down, and the key is not canceled. Case 2 of "The answer" is how an agent reads a later "none"; the store itself says
   `never` only about a key it has written down as canceled. Its `final_after` is null, and the answer still names it.

The answer for a case is `{outcome, final_after, next}`.

A store remembers a canceled key as long as the request can still arrive. A store that forgets its keys says "none" about orders
it has accepted: `tools/order_forgotten_key/SPEC.md`.

## The model

Forty-one cases are forty-one stories. `model.py` goes through every story there is for one customer, one agent, one store and one
request without an answer: the customer withdraws or does not, the network loses, delays, repeats and reorders every message
without limit, the request waits in the store's queue as long as it likes, its end passes at any moment. At every step the agent
and the store do what `reader.py` says about a signed case. There is no second copy of the rules in the model.

    python3 tools/order_late_arrival/model.py
    python3 tools/order_late_arrival/model.py --wrong

It checks, for each of the eight kinds of store:

- **No damage.** In no situation has the customer been told "not bought" while there is an order, or "bought" while there is
  none; there are never two orders for one wish; nothing goes out after a withdrawal.
- **Not too much, not too little.** The agent cannot see the network, the store's queue or its clock. The model puts together all
  situations in which the agent has been told, has said and has sent the same, and looks at what is true in every one of them. The
  reader says `never` in exactly those where no order can come any more, and `accepted` in exactly those where there is one. So no
  other reader could say more without being wrong somewhere.
- **Whether there is a way out.** At a store with a cancel, or with a kept end and a read, every open question can still be
  settled. At the other three kinds the reader never says `never`, and by the line above no reader could.

`--wrong` prints the shortest story in which a wrong reader or a wrong store does damage. The shortest for "no order now means no
order" has seven steps, and none of them is a fault: ask, read, "none", order again, the first request comes in, is taken, is
accepted.

One of the wrong stores is not in the corpus, because no single message shows it: it compares the end of a request with its
clock when the request comes in, and not when it takes the order. A request that waits in its queue across the end is then
accepted after the store has said "none".

The model has limits. It knows one order key, one request that is repeated unchanged, a store that never forgets and that tells the
truth about its record, and an agent that learns of a withdrawal at once. A store whose two halves do not see each other's
writes is outside it.

## Beside other work

`compare_nfai_handoff.md` puts the 14 cases of a review handoff fixture by NFAI Engineering beside this reader and the one of
order-withdrawn-v0: three of them have a place here, eleven do not.

`ucp_cancel_reply.md` takes the case that evoleinik and williammacarini raised in Universal-Commerce-Protocol/ucp#1323: the reply to
the cancel is lost as well, the store forgets its answers after a day, a payment can still be open, and the checkout can expire before
anybody knows how it went.

## What a pass shows

That the checker, on these cases, does not take "no order now" for "no order", knows the three cases in which a "no" is final,
says from when on it will be, keeps to the same key until then, prefers a cancel where one is offered and, as a store, closes a
key it has never seen. It does not show that a store or an agent behaves like this, that a declared end is really kept, nor
anything about cases this corpus does not contain.
