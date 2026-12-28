# NFAI Engineering's 14 handoff cases beside our order readers

On 2026-12-28 NFAI Engineering (Mayak, GitHub [fed8eb-arch](https://github.com/fed8eb-arch)) posted a synthetic fixture of 14
cases in [aaif/wg-agentic-commerce#17](https://github.com/aaif/wg-agentic-commerce/pull/17#issuecomment-8148256467): an order is
overdue, its review is handed from one holder to the next, and the question is whether the new holder may read, has to hold, or
may consider a new order. They asked us to map only the cases that mean the same in our readers and to name the others. They
agreed to have the result stand here, and the wording below about what it shows follows
[their answer](https://github.com/aaif/wg-agentic-commerce/pull/17#issuecomment-8149652268).

## Whose result is whose

- **Theirs.** The fixture, its rule and its result are theirs: 14 of 14 expected pairs, and each of nine changed rules fails at
  least one case. They report this from their own run of their own file (SHA-256 of their local file
  `9f544b2711cac14bdb5d9ab269dddf098d05b4004e5fc5f945a37cb017fd16fc`). We have read that file and not run it. It is not in this
  repository.
- **Ours, and not independent of theirs.** `compare_nfai_handoff.py` holds the 14 rows typed from their comment and the rule
  written again from their notes on the fields. That gives their 14 pairs too. We had read their code by then, so it is a second
  writing and confirms nothing on its own.
- **Ours.** The answers of the readers of `order-withdrawn-v0` and `order-late-arrival-v0`. The Python and the JavaScript reader
  of the latter give the same answer in every mapped row.

## Coverage

- `order-withdrawn-v0`: **0 of 14.** Nobody withdraws an approval in the fixture. Its grants run out, belong to somebody else or
  were never given. `stands` in our reader says only that nobody has withdrawn, and leaves the rest to be checked elsewhere.
- `order-late-arrival-v0`: **3 of 14.** These are the rows with a good grant, where the question is what became of the first
  request.
- **11 of 14 are not mapped.** Three are about the handover and the binding to the original attempt, four about the right to
  read, four about the grant itself. Our readers have no input for any of these, and we have not made one up. Whether an order
  is overdue has no place in them either.

| their row | their answer | overdue | `order-late-arrival-v0` | the same case there |
|---|---|---|---|---|
| pending handoff | `HOLD` | yes | not mapped: handover or binding |  |
| accepted review | `READ_ONLY` | yes | not mapped: right to read |  |
| expired old grant | `HOLD` | yes | not mapped: the grant itself |  |
| new grant nonfinal none | `HOLD` | yes | `open`, `same_key_only` | LA-11-still-wanted |
| final absence no grant | `HOLD` | yes | not mapped: the grant itself |  |
| final absence fresh grant | `NEW_ELIGIBLE` | yes | `never`, `new_order` | LA-13-still-wanted-and-over |
| unknown fresh grant | `HOLD` | yes | `open`, `same_key_only` | none |
| receipt read | `READ_ONLY` | yes | not mapped: right to read |  |
| read unauthorized | `HOLD` | yes | not mapped: right to read |  |
| stale assignment ACK | `HOLD` | yes | not mapped: handover or binding |  |
| wrong attempt | `HOLD` | yes | not mapped: handover or binding |  |
| not yet overdue | `READ_ONLY` | no | not mapped: right to read |  |
| expired current subject grant | `HOLD` | yes | not mapped: the grant itself |  |
| fresh wrong subject grant | `HOLD` | yes | not mapped: the grant itself |  |

"The same case there" names the case of `order-late-arrival-v0` that is equal to the mapped one. `python3
tools/order_late_arrival/compare_nfai_handoff.py --check` makes this table again, and the self-test of the corpus runs it.

## What the three rows show

They agree on one question: whether a new order may be considered. Where the fixture holds, no new order goes out in ours; where
it says `NEW_ELIGIBLE`, which means eligible for the ordinary checks and not permission to pay, ours says `new_order`.

The two are silent about different things. `HOLD` says "no new order" in these rows. Sending the identical request again under the
same key was outside the fixture, so its answer neither forbids nor allows it. Our `same_key_only` is a limit on what may go out
and not a permission to send. NFAI Engineering names what a decision to send again would need: the original key, the identical
request to the same destination, a store whose promise to take that key only once still holds, and an authority that covers
sending it now.
An old receipt for success is evidence of what happened and no authority for anything new. If one of these is not known, hold and
reconcile. `SPEC.md` says so since 2026-12-28, and the point is theirs.

## What it does not show

That the readers are equivalent, that either side has adopted the other's rules, that a live store or agent behaves like this, or
anything about the 11 rows that are not mapped. NFAI Engineering has reported other tests in the same thread; they are not part of
this comparison.
