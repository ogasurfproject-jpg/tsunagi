# order-same-key-v0: does your store refuse a reused key, say so, and keep a record?

A request comes to your store under an idempotency key it has already used. If it is the same request again, the store
gives the first answer back. If it carries other terms (other items, another amount, asset, payee or network), the store
refuses it, says in its answer that the key was used for other terms, and records the refusal, so that it can be counted
later. [SPEC.md](SPEC.md) gives the rules, what the IETF draft, Stripe, Square, ACP, UCP and x402 say, and where the
question came from (a2aproject/A2A#2646, with VoiceScapee and drosi94).

Two ways to use it:

- **A checker** of what a store answered and recorded: `reader.py` or `reader.mjs` on the 56 cases in
  `tools/tsunagi/expected/order-same-key-v0.json`. `reader.mjs` was written from SPEC.md alone, by an agent that had not
  seen `reader.py`. One rule was changed later in both at once: a refusal may be its code alone.
- **Your own store**, run as a command: `run_store.py` sends it the 13 pairs of requests in `pairs.json` (or the 14 of
  `pairs_text.json`, with amounts as text), reads its answers
  and its record with `reader.py`, and prints one row per pair.

## Your store in five minutes

Python 3.9 or later, nothing to install, no network. Your store is a command that takes two forms:

    YOUR-STORE request STATE_DIR    reads one request {order_key, terms, terms_digest} on stdin, prints one answer
    YOUR-STORE log STATE_DIR        prints its record: a list of entries

`STATE_DIR` is a new, empty folder for each pair; keep your database in it. Answers and entries are written as in
SPEC.md ("Inputs"):

    {"status": "accepted", "order_id": "o-1"}
    {"status": "refused", "code": "settlement_mismatch"}
    {"event": "accepted", "order_key": "...", "order_id": "o-1"}
    {"event": "refused", "order_key": "...", "code": "settlement_mismatch", "offered_digest": "...",
     "previous_digest": "...", "differs": ["amount.value"], "count": 1, "at": "2026-12-25T00:00:00Z"}

A refusal needs no more than its code: the agent knows what it sent. It may carry `offered_digest`, the `terms_digest`
you refused; if it does, that must be the digest of this request.

The same terms sent again are refused from the same entry: `count` goes up, and `at` stays the time of the first
refusal (keep the latest in `last_at` if you want it). A pair sent more than once is read twice: after the first refusal
and at the end, a little over a second apart. The entry must still be one, with the same `at` and `code`.

A small wrapper around your own code is usually enough. Then:

    python3 tools/order_same_key/run_store.py --store "python3 my_store.py" --reuse-codes settlement_mismatch

`--reuse-codes` lists the codes your store uses only for "this key was used for other terms". Leave it empty
(`--reuse-codes ""`) if your code also means other errors: then no refusal of yours reads as named. The exit status is 0
when all 13 pairs come out as SPEC.md asks.

## Stores that compare bytes

If your store takes only the same bytes for the same request, as UCP asks, add `--same bytes`. The pair P-02 sends the
same terms with their members in another order. By default the first answer is right for it, as in ACP and x402. With
`--same bytes` your store has to refuse it and record the refusal. SPEC.md ("What counts as the same request") says what
the three protocols do.

    python3 tools/order_same_key/run_store.py --store "python3 my_store.py" --reuse-codes settlement_mismatch --same bytes

`--raw-bytes` makes the example store compare bytes.

## Amounts as numbers or as text

`pairs.json` sends `amount.value` as a JSON number (`4200`). If your store takes amounts as text, the integer in the
smallest unit written as `"4200"`, add `--amounts text`. Then `run_store.py` sends the 14 pairs of `pairs_text.json`.
The 14th pair, `P-14`, has two amounts of a token with 18 decimals that differ only in the last digit. `run_race.py`
takes `--amounts text` too. Each run prints which form it sent. Which form is right is your store's choice: SPEC.md does
not pick one ("How amounts are sent").

If your store refuses an amount in the form it does not read, name that code with `--unreadable-codes`. A pair that
your store answers with it is counted apart as not read. It is neither passed nor failed, and the last line gives the
number. The exit status is then 3, not 0.

    python3 tools/order_same_key/run_store.py --store "python3 my_store.py" --reuse-codes settlement_mismatch --amounts text

The example store compares amounts in either form. Its wrong store `text-as-double` turns text into a double before it
compares, and only `P-14` catches it. `--text-only` makes it refuse JSON numbers with `amount_not_text`.

Text that is not in the one plain form (`"04200"`, `"+4200"`, `"4200.0"`) is never sent, and is outside these pairs.

To see what a pass and a failure look like, run the example store, a small SQLite store that commits its record before
it answers, and its wrong versions:

    python3 tools/order_same_key/run_store.py --store "python3 tools/order_same_key/example_store.py" --reuse-codes key_reused
    python3 tools/order_same_key/run_store.py --store "python3 tools/order_same_key/example_store.py --wrong first-answer" --reuse-codes key_reused

`--code-only` makes the example store refuse with its code and nothing else, which is right too. `--die-once
before-record` or `after-record` stops the example store once, in the middle of its first refusal. Stopped
before its record, it has answered nothing, the request is sent again, and the record counts one; stopped after, it
counts two; both are right. The wrong store `answer-first` answers before it records: it passes until it is stopped in
between, and then the agent holds a refusal that the store's record does not have. The wrong store `rewrites-at` moves
`at` to the latest refusal: only the pair sent three times catches it.

`python3 tools/order_same_key/selftest.py` checks all of this: both readers on every case, 26 wrong readers each caught
by at least two cases, both readers alike on 4000 damaged answers and records, and `run_store.py` on the example store, its seven wrong stores and the stops.

## Requests at once

`run_store.py` sends one request at a time. `run_race.py` sends them at the same moment, in each of 50 rounds:

- eight under one key with the same terms;
- four and four under one key with two sets of terms;
- eight under eight keys.

It checks that the store holds one order per key and refuses the losing terms with one refusal entry (SPEC.md,
"Requests at once"):

    python3 tools/order_same_key/run_race.py --store "python3 my_store.py" --reuse-codes settlement_mismatch

If your store answers "still in progress" with a code of its own, name it with `--busy-codes`: such answers are sent
again and not judged. `--big-amounts` adds the amounts 9007199254740993 and 9007199254740992 under one key.

**If your store holds in every round, that does not mean it has no race. It means that none was seen in those rounds.**

The example store holds in every round. Its wrong stores `read-then-write`, `refusal-rows`, `lost-count` and
`double-amounts` are right one request at a time and wrong at once. `--in-progress` makes it answer `in_progress` while
it makes an order. `python3 tools/order_same_key/race_selftest.py` shows that the example store holds and that each
wrong store is caught within 50 rounds. It also shows that `run_race.py` judges 4000 damaged answers and records
without stopping.

## What a pass does not say

- That your store reads amounts in the form it was not sent: a run in one form says nothing about the other.
- That your store behaves this way on requests other than these pairs, or under load. `run_race.py` sends requests
  at once, and a store that holds there has only not been seen to fail in those rounds.
- That your store tells two amounts above 9007199254740991 apart (a token with 18 decimals gets there quickly). Many JSON
  parsers read such numbers as the nearest double, `reader.mjs` among them, so no case and no pair uses one.
  `run_race.py --big-amounts` tries one such pair.
- That your answers or your record are signed, or are yours: that is `order-lost-ack-v0`'s question.
- That a refusal gives none of the first terms away inside a longer text (`"amount was 4200"`): the leak check looks at
  values, not inside sentences, except for the first terms' digest.
- That your store stops safely at every point: only the two points of the example store are tried, and only on it.
