# New cases for readers of the NOMOS trust chain

[AgentNOMOS](https://github.com/AgentNOMOS/nomos-trust-chain-verifier) publishes one real purchase and one real refusal with a verifier
that runs 21 checks on them. Those two bundles are public, answers included. Here new ones are made from a random seed, and a reader says
which of the 21 checks do not pass. It was proposed by Murat of FeedOracle Technologies in
[#61](https://github.com/ogasurfproject-jpg/tsunagi/issues/61#issuecomment-8307895092). There is no row on the board yet.

**A case** is a name and three texts: an ALLOW bundle, a DENY bundle and a key set, as the verifier's command line takes them. They are
texts and not objects, because in this format a number keeps the characters it was written with.

**An answer** is the list of the checks that must not pass, by the names in
[docs/verification.md](https://github.com/AgentNOMOS/nomos-trust-chain-verifier/blob/31322bfab0ad62cef06282a1f830a87294178590/docs/verification.md).
A check that a program did not run did not pass, and is shown as not run. An output that does not name all 21 is an error and no answer.

**90 cases** come from one seed, and none of them holds an identifier, digest, address or key of a real bundle:

- 45 kinds of fault in what the 21 checks read, each alone,
- the 24 places where the readable envelope of the ALLOW repeats a value of the receipt, each of them wrong or gone once. The document
  did not name them. The authors add the table in [their pull request 3](https://github.com/AgentNOMOS/nomos-trust-chain-verifier/pull/3),
  and the cases follow it at `5041d60`,
- a signed digest repeated in a place that no table names, which the same pull request says is refused. Two of three other bundles hold
  a digest there that the receipt does not have, and that is fine,
- 12 pairs of these, and 8 bundles with nothing wrong.

The answer is written down when the fault is put in, from those tables. No reader is asked for it.

    python3 tools/nomos_chain/make_cases.py --seed <64 hex digits> --batch in.json --answers answers.json --notes notes.json
    python3 tools/nomos_chain/reader.py in.json out.json                       # ours, written after reading both the document and their program
    python3 tools/nomos_chain/adapter.py <their repository> in.json out.json   # theirs, unchanged, called once per case
    python3 tools/nomos_chain/compare.py answers.json out.json notes.json "The cases"

`selftest.py` checks that our reader gives every answer on many seeds, and that readers which are wrong in one place do not, on five of
them: one that never, or always, reports a check, for each of the 21; one that does not look at a place of the envelope, for each of the
24; and one that reads 7.40 as 7.4, keeps the order of the names, writes a space or escapes what is not ASCII.

What a right answer on all 90 does not show: that the real purchase happened, that the policy was right, or anything else outside the
tables. See their [claim boundary](https://github.com/AgentNOMOS/nomos-trust-chain-verifier/blob/31322bfab0ad62cef06282a1f830a87294178590/docs/claim-boundary.md).
