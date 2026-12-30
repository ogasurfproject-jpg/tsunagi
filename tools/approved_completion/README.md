# Completion against the approved session: a seller, and what its test cases let through

[ACP SEP #325](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/issues/325) lets the last request
of a checkout carry what the buyer approved, so that the seller refuses to charge anything else. The proposal
([#343](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/pull/343), open) brings a file of test
cases. This folder asks which wrong sellers that file lets through.

| File | What it is |
| --- | --- |
| `seller.py` | A small seller in memory, written from the RFC text (4.4, 4.4.1, 6, 6.9) before the cases were opened. Not a store: no network, no real payment. |
| `run_cases.py` | Runs a file of cases against it. |
| `wrong_sellers.py` | 51 sellers, each with one rule of the text left out: 34 from the first round, 13 from the second, 4 from the third. |
| `more_cases.json` | The 13 cases of the first round. |
| `cases_after_45.json` | The 12 cases of the second round. |
| `cases_after_58.json` | The 3 cases of the third round. |

## First round, at commit `f987612`

The file had 32 cases, and 14 of the 34 wrong sellers passed them all. 11 of the 14 leave out something the text requires,
3 something it recommends (the kept snapshot, the two revisions in a refusal record, the session in a 409). With the 13
cases of `more_cases.json` none passes. The author of the proposal, @cleitonaugusto, ran them again himself and took all 13
into the file on 29 December 2026 (commit `48ad608`). They are marked `proposed` there until a store has run them.

## Second round, at commit `48ad608`

The file has 45 cases now, and none of the 34 passes. So we left out 13 more rules, and all 13 of these sellers pass the 45.
They are failed by the 12 cases of `cases_after_45.json`.

```
curl -O https://raw.githubusercontent.com/cleitonaugusto/agentic-commerce-protocol/48ad6084c1478f4830dea726493a9c4b59b3cdd8/examples/unreleased/conformance.approved_completion.json
python3 run_cases.py conformance.approved_completion.json                          # 45 of 45
python3 wrong_sellers.py conformance.approved_completion.json                      # the 13 pass (and the 4 of the third round)
python3 wrong_sellers.py conformance.approved_completion.json cases_after_45.json  # none of the 13 passes
```

Two of the 12 (`7u`, `7v`) rest on a reading: a refused `complete` is none of the things that the text says end a hold. The
other ten rest on a sentence with MUST or MUST NOT.

The author ran them again and took all 12 into the file on 30 December 2026 (commit `bcb7d4e`).

## Third round, at commit `bcb7d4e`

The file has 58 cases now. To answer a question of ours the author added a sentence to 4.4.1 (commit `317c9fc`): a
`complete` that is refused leaves the session as it was, and a session on hold stays on hold. Two things follow.

- Our seller had kept the update that a refused `complete` carried. It does not any more, and has 58 of 58. `7p` of
  `cases_after_45.json` asked for what the text said before that sentence. It asks for what the text says now, as in the
  proposal's file. `wrong_sellers.py` stops at a file that `seller.py` itself does not follow: a case that the right seller
  fails would count as catching every wrong one.
- Read as it stands the sentence also covers a decline. A buyer whose card is declined after the authentication would then
  be held: another credential is refused while the session is on hold (`7e`), and so is a `complete` without a result (`7g`),
  until the first token expires. `7i` says the opposite for a second challenge. `7x` in `cases_after_58.json` asks for the
  hold to end when the issuer has answered. A seller that keeps it passes the 58.

`2f` and `2g` hold the new sentence for refusals other than `session_changed`. Without them two more sellers pass the 58.

```
curl -O https://raw.githubusercontent.com/cleitonaugusto/agentic-commerce-protocol/bcb7d4e/examples/unreleased/conformance.approved_completion.json
python3 run_cases.py conformance.approved_completion.json                          # 58 of 58
python3 wrong_sellers.py conformance.approved_completion.json                      # 3 of the 51 pass every case
python3 wrong_sellers.py conformance.approved_completion.json cases_after_58.json  # 0 pass
```

The author changed the sentence the same day (commit `cc30ead`): a decline of the `complete` that carries the
`authentication_result` ends the hold. All three cases are in the file since commit `c83d5c9`. It has 61 now. Our seller has
61 of 61, and none of the 51 passes. The author ran both again and reports the same.

## What was wrong in our own seller

At the first run it had 30 of 32: it kept a 5xx against the key (3b), and it fell over on a request without `payment_data`
while held (7g). The two lines are marked `first run` in `seller.py`. In the second round we found a third one. It reported
the end of a mandate as the token having expired, which only the party that commits the charge can say (6.9). Our reader of
the cases had a hole too. It passed `7w` without playing its member `refused`. It plays it now, and it stops at a member it
does not know.

A seller that passes a file of cases follows those cases. Which rules of the text a file does not touch is a different
question, and leaving the rules out one at a time answers it only for the rules somebody thought of. The first round thought
of 34 and missed the 13 of the second.
