# The blind round for `R-BLACKBOX-RECONCILE` 0.2.0

The authors of [DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) published the text of the next version of
their rule on 30 December 2026, with 22 cases that hold the inputs only and the SHA-256 of the file with their own answers
(`0b016431...`). `reader.go` is written from that text, and `SUBMISSION.json` holds its answers. They were committed here before the
authors' answers were published, and all 22 are the same.

    go run . cases.json                                                  # Go 1.21 or later, standard library only
    python3 compare.py SUBMISSION.json answers.json more_answers.json our_answers_more_cases.json

**What we had seen before.** The text and judge of 0.1. We ran that judge on 29 December and reported five differences, and 0.2.0
closes them, so we knew what the new version is about. No judge for 0.2.0 is published. The authors' judge files were not opened
while this reader was written. A blind round was our suggestion.

A second reader of ours (`second.py`), written in Python in another shape, gives the same answers on the 22 cases and on 40,000
random ledgers. It shows that this one has no slips of the pen. It says nothing about the text, since both are our reading.

## What the text leaves open

1. **Executed twice.** Section 8 says that an action announced once and executed twice under the same link key is MATCH. Gate 3 says
   `E-DUPLICATE-KEY`. The reader follows gate 3, which decides B13.
2. **What the digest covers.** `output_digest` is over verdict, score and reason, so the 22 answers have 9 different digests. B02 (said,
   not done), B03 (done, not said), B05, B12 and B19 share one. A reader that takes the two sides for each other has the same 22
   digests. `SUBMISSION.json` lists the gaps too, so that they can be compared.
3. **The input.** Section 1 asks for exactly three members, and every case has a fourth, `name`. It gives each registry entry an
   `authority_level`, and B10 has one without. The reader takes both as they come.

## What the 22 cases do not touch

We changed one step of the text at a time and made 20 wrong readers. 16 of them give the right answer to all 22 cases. One leaves
`scope_ref` out of the link key, one looks at the scope of the actions only (gate 2 names all executions), one does not take
`content_digest` as a link key.

`more_cases_inputs.json` has 16 further cases, inputs only. With the 22, each of the 20 wrong readers fails at least one
(`wrong.py`). They went to the authors with the SHA-256 of our answers, `78585db2...`, so both sides had something sealed.

## What came out

The authors opened their answers seven minutes after ours were posted, and answered the 16 further cases before ours were published
(commit `7091d7e`). `more_answers.json` has ours, and `compare.py` holds both rounds together:

| | verdict, score, reason, digest | the five members of every gap |
| --- | --- | --- |
| the 22 cases | 22 of 22 the same | 22 of 22, as the authors report. Their file has no gaps. |
| the 16 further cases | 16 of 16 the same | 16 of 16 |

The digests could not have shown what was wrong. The authors compared the gaps too, and found a bug in their own implementation: on
two cases it named the side (`claim`, `exec`) where the scope belongs. They also confirmed the three points above as defects of the
text, and wrote all of it down in their
[errata](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/blob/main/real_event_recompute/ERRATA_R-BLACKBOX-RECONCILE_v0.2.0.md).

**A second reader from outside.** Brennan Zambo wrote a reader in Python from the same text, without opening the authors' code or
ours, and answered all 38 cases on the same day
([comment](https://github.com/a2aproject/A2A/issues/2586#issuecomment-8207059248)). By the authors' comparison the answers are the
same on all 38, gaps included. So three implementations by three parties agree. The same comment names two more places where the
text says less than it means. One is that gate 4 is about actions only.

One point for the next text comes from the 16. A gap does not say which event it is about. In C07 and C16 two gaps are the same in all
five members. The authors' files add a `link_key`, but it is empty for the scope gap of C15 and for the consequence gaps, so the two
gaps of C16 stay the same. Version 0.2.2 gives every gap an address ([what we found there](../gaps_0_2_2/README.md)).
