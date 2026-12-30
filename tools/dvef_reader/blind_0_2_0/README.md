# The blind round for `R-BLACKBOX-RECONCILE` 0.2.0

The authors of [DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) published the text of the next version of
their rule on 30 December 2026, with 22 cases that hold the inputs only and the SHA-256 of the file with their own answers
(`0b016431...`). `reader.go` is written from that text, and `SUBMISSION.json` holds its answers. They were committed here before the
authors' answers were published.

    go run . cases.json        # Go 1.21 or later, standard library only

**What we had seen before.** The text and judge of 0.1. We ran that judge on 29 December and reported five differences, and 0.2.0
closes them, so we knew what the new version is about. No judge for 0.2.0 is published. The authors' judge files were not opened
while this reader was written. A blind round was our suggestion.

A second reader of ours, written in Python in another shape, gives the same answers on the 22 cases and on 40,000 random ledgers. It
shows that this one has no slips of the pen. It says nothing about the text, since both are our reading.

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

`more_cases_inputs.json` has 16 further cases, inputs only. With the 22, each of the 20 wrong readers fails at least one. The SHA-256
of our answers to them is

    78585db2904b4b97470292489bd82d124767c664eb881b7b893628a2fc8c714c

and the file follows when the authors' judge has answered. The reader above gives the same answers, so whoever wants to be blind
should not run it first.
