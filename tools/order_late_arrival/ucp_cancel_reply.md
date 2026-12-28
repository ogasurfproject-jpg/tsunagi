# UCP: when the reply to Cancel Checkout is lost as well

A Buyer no longer wants an order whose answer is missing, and the Platform sends Cancel Checkout. Now the reply to that is
lost too. What can the Platform still find out, and what may it tell the Buyer?

evoleinik raised it in Universal-Commerce-Protocol/ucp#1323 and measured it on their own checkout handler: after a cancel, Get
Checkout answers "not found", and so does another cancel under a fresh key. Only the same cancel under the same key still says
`canceled`, and only for as long as the handler keeps the result, which there is 24 hours. williammacarini added the other half in
the same place: while a payment is open the Business refuses the cancel, and the same key repeats that refusal, even after the
payment has failed.

The corpus next to this page has neither case. It takes a store that never forgets an answer (the limits under "The model" in
[SPEC.md](SPEC.md)).

## What the protocol says

Read on 2026-12-28, at 7358f35d.

- After a cancellation or a completion it is up to the Business what Get Checkout returns, "not found" included
  ([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L1069-L1075)).
- A cancel of a checkout that is already canceled or completed gets an error, the same for both
  ([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/shopping/checkout/index.md?plain=1#L1142-L1149)).
- The result of a request is kept under its key for at least 24 hours, and a repeat gets that result
  ([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/7358f35d075dcd28e4a4898d528c2897965160bf/docs/specification/signatures.md?plain=1#L842-L851)).

So "not found", or "not allowed", says only that the checkout is over. It does not say how.

## Every order of events

`ucp_cancel_reply.py` takes one checkout. Its Complete Checkout is out, the answer is missing, the Buyer has said no, and the
first cancel is on its way. The network may lose, delay, repeat and reorder every message, and a payment that takes time can
go either way. A day can pass between any two steps, and then the Business has forgotten what it kept. The program takes every
step that can come next until nothing new turns up, 104,196 situations in all, for six ways in which the Platform may go on and
four kinds of Business.

"Settled" means: from every one of these situations, as long as the first day has not passed, the Platform gets to know how it
ended once its messages are answered. "Can stay open" means that there is one from which it never does.

| After the first Cancel Checkout the Platform | tells the Buyer something false | pays at once | pays at once, Get Checkout keeps the end | payment takes time | payment takes time, Get Checkout keeps the end |
| --- | --- | --- | --- | --- | --- |
| asks only with Get Checkout | never | can stay open | can stay open | can stay open | can stay open |
| repeats the cancel under a fresh key | never | can stay open | can stay open | can stay open | can stay open |
| repeats it under the same key, and takes "not found" for "not bought" | yes | can stay open | settled | can stay open | can stay open |
| repeats it under the same key | never | can stay open | settled | can stay open | can stay open |
| the same key until it is answered, a new one after a refusal | never | can stay open | settled | can stay open | settled |
| that, and after "not found" the identical Complete Checkout | never | settled | settled | can stay open | settled |

## What follows

1. The cancel is repeated as the identical request under the same key until it is answered. Under a fresh key the answer is gone
   at once, not after a day.
2. After a refusal because a payment is open, that key says no for as long as the result is kept. So the Platform follows the
   payment with Get Checkout, and when the checkout can be bought again it cancels under a new key.
3. "Not found" is never told to the Buyer as "not bought". That is the only way in the table that says something false.
4. With these three, one thing is left, and only the Business can give it: Get Checkout goes on saying `canceled` or `completed`
   for at least as long as the results of requests are kept. Then every case is settled within that time.
5. Without that, the identical Complete Checkout under its own old key helps after a "not found", where the payment is made at
   once: the Business returns the order it had accepted, and it cannot buy anything any more, because the checkout is over. Where
   the payment takes time the kept result says only that it was in progress.

After the time for which results are kept no question settles it any more, so the Platform asks before that.

## When the checkout expires first

evoleinik asked for one more case in the same place. The Business refuses the cancel because it is still checking a card payment,
and it learns the outcome a minute after `expires_at`. The Platform has to stop asking at `expires_at`
([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/803afbb8013d7bd93a8312d2f55ebdb3a98c7e8e/docs/specification/shopping/checkout/index.md?plain=1#L435-L443)),
and in the draft of ucp#1245 the Business may not say `canceled` before the payment is settled
([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/2b88f03585e01089447adf4d31b94e279699856b/docs/specification/shopping/checkout/index.md?plain=1#L1186-L1192)).

The second table takes the best Platform of the first one that sends no Complete Checkout again: the same key until it is answered, a
new one after a refusal. The checkout can expire at any moment, 131,378 situations.

| At `expires_at` the Platform | tells the Buyer something false | pays at once | pays at once, Get Checkout keeps the end | payment takes time | payment takes time, Get Checkout keeps the end |
| --- | --- | --- | --- | --- | --- |
| stops there, and takes the expiry for "not bought" | yes | can stay open | can stay open | can stay open | can stay open |
| stops there | never | can stay open | can stay open | can stay open | can stay open |
| asks once more after it | never | can stay open | can stay open | can stay open | can stay open |
| asks again later, for as long as it does not know | never | can stay open | settled | can stay open | settled |

- The expiry is no answer. Taken for "not bought" it says something false.
- When the Platform stops there, it does not help that the Business keeps the final status. Nobody asks for it.
- One more question is not enough, because it can come before the outcome does.
- If the order was placed, the Business has to send an "Order created" event to a Platform that gave it a webhook address, and has to
  retry a delivery that failed
  ([text](https://github.com/Universal-Commerce-Protocol/ucp/blob/803afbb8013d7bd93a8312d2f55ebdb3a98c7e8e/docs/specification/shopping/order/index.md?plain=1#L851-L859)).
  That is not in the table. If the order was not placed there is no event, and a missing event looks like one that is late.

So the sentence evoleinik proposes is needed, and it says what the Platform does not know. For it to find out, Get Checkout has to be
allowed again after `expires_at`, and the Business has to go on giving the final status for as long as it keeps results.

## What this does not show

It is a model of the text above, not a test of a Business. It takes a Business that looks at the state of the checkout at the
moment at which it acts, not at the moment at which the request came in; the main corpus says what happens otherwise. Nobody
else cancels the checkout in it, and in the first table it does not expire.

    python3 tools/order_late_arrival/ucp_cancel_reply.py --check
