# order-one-night-v0: every decision was right, and something is wrong

A customer is unhappy, and the manager gives the pizza away. The owner would have done the same. Then it happens again with another
customer, and with a third one, all on one night. Each of the three decisions was right. The owner still wants the phone to ring,
because three different customers on one night say something about the night.

Nathan Strickland, who ran a pizzeria for nearly 20 years, asked for this night. He never gave his managers an amount. One customer
with $100 worth of food was fine with him. Three pizzas at $15 for three different customers was a night he wanted to hear about,
even when he agreed with every one of them.

An agent that is allowed to give something away has the same two questions to answer, and they are not the same question:

- Was each decision within what the owner allows?
- Does the owner have to be told about the night?

The first looks at one decision. The second counts people, not money. So a limit does not answer it, neither for one gift nor for all
of them together. In `order-second-ticket-v0` (`tools/order_second_ticket/SPEC.md`) a limit and a number of uses decide whether an
approval has room left. Nothing there would ring the phone.

## Inputs

A case is one JSON object:

- `owner_key`: `{kid, ed25519_public_hex}`, known to the reader beforehand.
- `rule`: null, or `{payload, sig_hex}`, the owner's rule for the house. The payload is
  `{type: "house_rule", kid, since, customers, limit}`: from `since` on, tell me when `customers` different customers or more had a
  complaint on one night, and give away at most `limit` at a time. `limit` is null when the owner has set none.
- `night`: `{opens_at, closes_at}`. A night can end on the next day of the calendar.
- `tickets`: every ticket of the night, `{ticket, customer, taken_by, baked_by}`. A value is null when nobody wrote it down.
- `book`: `{whole, entries}`. `entries` is what was given away, a list of `{entry, ticket, at, why, amount}`. `why` is `complaint`,
  `treat` (a birthday, a good customer), or null when nobody wrote it down. `whole` says whether everything that was given away is in
  the book.

The tickets and the book are the restaurant's own records and carry no signature. The rule comes from the owner and binds the
manager, so only the owner's signature makes it one.

Amounts are whole numbers of cents from 0 to 9007199254740991. A time is text of exactly the form `YYYY-MM-DDTHH:MM:SSZ`, in UTC, and
names a second that exists. A signature is Ed25519, written as 128 lower-case hexadecimal digits, over the bytes
`"order-one-night-v0 house_rule\n"` followed by the payload's canonical JSON: keys sorted, no spaces, UTF-8.

A case has no answer, and a reader says that it is an error, when `night`, `tickets` or `book` has another shape than the one above
(a member is missing, a list is no list, a ticket or an entry is no object), when an entry's amount is no amount, or when the night
does not have two times with the first before the second. A `rule` or an `owner_key` of another shape is a rule that does not count.

## Rules

1. The rule counts when its signature verifies under `owner_key`, its `kid` is that key's `kid`, its `type` is `house_rule`,
   `customers` is a whole number from 1 on, `limit` is an amount or null, and `since` is a time that is not after `opens_at`. A rule
   that was written during the night or after it did not bind anybody when the doors opened.
2. Entries that are the same in every member are one entry. Entries that differ and carry the same `entry`, or whose `entry` is not
   text, are doubtful, and so is an entry whose `at` is no time. An entry whose `at` is a time before `opens_at`, or not before
   `closes_at`, belongs to another night and is left out, doubtful or not.
3. A complaint is an entry with `why` `complaint` that is not doubtful. An entry with `why` `treat` is none. Every other entry may be
   one.
4. An entry's customer is the `customer` of its ticket. It is not known when that is not text, or when not exactly one of `tickets`
   has that number, compared as text. Entries whose customer is not known and that name the same single ticket have the same customer.
5. `customers` is the number of different customers who had a complaint for sure: the known ones, or 1 when there is a complaint and
   none is known. At most it can be the known customers of all complaints and of all entries that may be one, and one more for each
   ticket among them whose customer is not known, and for each entry among them that names no single ticket. When `whole` is not
   true, there is no most.
6. `each` is about every decision by itself. It is `not_known` when the rule does not count. Otherwise it is `not_allowed` when an
   entry that is not doubtful has an amount above `limit`, `not_known` when only a doubtful one has, and `allowed` when none has.
   Without a limit it is `allowed`. A treat is a decision as well.
7. `tell` and `because` are the first line that applies:
   - the rule does not count: `not_known`, `no_rule`;
   - `each` is `not_allowed`: `yes`, `over_limit`;
   - `customers` is the rule's number or more: `yes`, `many_customers`;
   - `each` is `not_known`, or the most of 5 is the rule's number or more: `not_known`, `not_written_down`;
   - otherwise `no`, `few_customers`.
8. `shared` is what the tickets of all complaints have in common, when the rule counts and `customers` is its number or more:
   `taken_by`, `baked_by`, `both`, or null for nothing. A name counts as shared when every complaint names a single ticket, each of
   these tickets has the same text there, and another ticket of the night has another text there. When one person took every order
   of the night, that they took these too says nothing.

The answer for the case is `{tell, because, each, customers, shared}`.

`shared` is where to look first. It is not a cause and nobody's fault. The book says that three customers were given something, not
that three customers were right.

What does not decide `tell`:

- the money. One customer with $100 is one customer (ON-01), and three with $15 are three (ON-02);
- the number of gifts. Three gifts to one customer are one unhappy customer (ON-08);
- that each decision was right. It was, in ON-02;
- the date. A night that ends after midnight is one night (ON-20).

## What a pass shows

That the checker, on these cases, tells the owner about a night although every decision in it was allowed, counts customers and not
gifts or money, says `not_known` when the book leaves open whether there was one more, takes the number and the limit from the
owner's signed rule and from nowhere else, and does not name somebody as shared who served everybody. It does not show that the book
is honest or complete, that the owner's number is a good one, nor anything about cases this corpus does not contain.

The question and the first two cases are Nathan Strickland's. The records in them, the rules above and the other cases are this
project's.
