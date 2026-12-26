# Completion against the approved session: a seller, and what its test cases let through

[ACP SEP #325](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/issues/325) lets the last request
of a checkout carry what the buyer approved, so that the seller refuses to charge anything else. The proposal
([#343](https://github.com/agentic-commerce-protocol/agentic-commerce-protocol/pull/343)) brings 32 test cases. This
folder reads the text and the cases at commit `f987612`.

| File | What it is |
| --- | --- |
| `seller.py` | A small seller in memory, written from the RFC text (4.4, 4.4.1, 6, 6.9) before the cases were opened. Not a store: no network, no real payment. |
| `run_cases.py` | Runs a file of cases against it. |
| `wrong_sellers.py` | 34 sellers, each with one rule of the text left out. |
| `more_cases.json` | 13 further cases, in the shape of the proposal's file. |

```
curl -O https://raw.githubusercontent.com/cleitonaugusto/agentic-commerce-protocol/f9876128f2262f6bac0330dba48468a46514935a/examples/unreleased/conformance.approved_completion.json
python3 run_cases.py conformance.approved_completion.json                    # 32 of 32
python3 wrong_sellers.py conformance.approved_completion.json                # 14 of the 34 pass every case
python3 wrong_sellers.py conformance.approved_completion.json more_cases.json # 0 pass
```

At the first run the seller had 30 of 32. Both misses were ours: it kept a 5xx against the key (3b), and it fell over on
a request without `payment_data` while held (7g). The two lines are marked `first run` in `seller.py`.

A seller that passes a file of cases follows those cases. Which rules of the text a file does not touch is a different
question, and leaving the rules out one at a time answers it. 11 of the 14 leave out something the text requires, 3
something it recommends (the kept snapshot, the two revisions in a refusal record, the session in a 409).
