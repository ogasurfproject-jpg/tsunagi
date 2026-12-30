# Completion against the approved session: a seller, and what its test cases let through

[ACP SEP #325](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/issues/325) lets the last request
of a checkout carry what the buyer approved, so that the seller refuses to charge anything else. The proposal
([#343](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/pull/343), open) brings a file of test
cases. This folder asks which wrong sellers that file lets through.

| File | What it is |
| --- | --- |
| `seller.py` | A small seller in memory, written from the RFC text (4.4, 4.4.1, 6, 6.9) before the cases were opened. Not a store: no network, no real payment. |
| `run_cases.py` | Runs a file of cases against it. |
| `wrong_sellers.py` | 47 sellers, each with one rule of the text left out: 34 from the first round, 13 from the second. |
| `more_cases.json` | The 13 cases of the first round. |
| `cases_after_45.json` | The 12 cases of the second round. |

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
python3 wrong_sellers.py conformance.approved_completion.json                      # 13 of the 47 pass every case
python3 wrong_sellers.py conformance.approved_completion.json cases_after_45.json  # 0 pass
```

Two of the 12 (`7u`, `7v`) rest on a reading: a refused `complete` is none of the things that the text says end a hold. The
other ten rest on a sentence with MUST or MUST NOT.

## What was wrong in our own seller

At the first run it had 30 of 32: it kept a 5xx against the key (3b), and it fell over on a request without `payment_data`
while held (7g). The two lines are marked `first run` in `seller.py`. In the second round we found a third one. It reported
the end of a mandate as the token having expired, which only the party that commits the charge can say (6.9).

A seller that passes a file of cases follows those cases. Which rules of the text a file does not touch is a different
question, and leaving the rules out one at a time answers it only for the rules somebody thought of. The first round thought
of 34 and missed these 13.
