# Verdict records, -04 and -05: our answers, published before the reveal

**The reveal came on 2026-12-26, and all 72 blind cases match.** Our answers had been in this repository since the day before
([`96e9faa`](https://github.com/ogasurfproject-jpg/tsunagi/commit/96e9faa2a2dd901e0ce543a83dc86ce7e10d83cc)). The salts and the plain answers are in the vectors'
[`reveals/reveal-blind.json`](https://github.com/diggertydog/verdict-record-test-vectors/blob/901bb14508fe1b61c09d5170b366b6d4647a2b2f/reveals/reveal-blind.json).
Every salt opens the commitment that its case carried at `61c4828`, and so does each of our 72 answers. 48 of the cases are
refused, 18 held and 6 released. The board runs the cases every night
([`verdict-record-05-blind-61c4828`](../tsunagi/README.md)). The rest of this page was written before the reveal and is unchanged,
except for the row of `vr_batch.py`.

[draft-wright-verdict-record](https://datatracker.ietf.org/doc/draft-wright-verdict-record/) says how a checker checks a
record of a result: released, held, refused, or no verdict, and which step decided. Its author, Sencor AI, S.L.,
publishes [test vectors](https://github.com/diggertydog/verdict-record-test-vectors) in which each case carries its
expected answer only as a salted SHA-256. For 72 of the cases, `blind/z001` to `z072`, the answer was never published in
plain. The salts come out after a checker has published its answers.

This folder is one such checker and its answers.

| file | what it is |
|---|---|
| `vr_read_05.py` | the reader, written from the text of the draft. Standard library only; it has its own JSON parser |
| `answers_61c4828.json` | its answers to 223 cases at commit `61c4828` of the vectors, in the form the vectors' own `tools/answer_seal.py verify` reads |
| `vr_answers.py` | makes that file again from the vectors, or checks that it is the same bytes |
| `vr_batch.py` | the reader on the board's batch of the blind cases (2026-12-27) |
| `selftest.py` | 156 checks on records made here, one of them over 20,000 random JSON texts, offline |

The 223 cases are the 111 at the top of the repository, the 8 proposals, the 32 contributed numeric cases and the 72
blind ones. Sections 2 and 4 are the same text in -04 and -05, so one reader answers for both.

## Check it yourself

```
python3 -I tools/vr05/selftest.py
python3 -I tools/vr05/vr_answers.py check
```

The second command fetches the vectors at the pinned commit, answers every case again and compares the bytes. Once the
reveal of the blind cases is public, run this in a checkout of the vectors at `61c4828`:

```
python3 tools/answer_seal.py verify <this folder>/answers_61c4828.json reveals/reveal-open.json <the reveal of the blind cases>
```

Each commitment is computed again from our answer and the revealed salt, so nothing here has to be taken from us. The
command also lists 26 cases of two worked examples as not checked, because we did not answer those. The 32 contributed
cases carry no commitment. Their expected answers are in `contributions/ws-numeric-boundary-05/expected.json`.

## How it was written, and what was seen

The reader was written on 2026-12-25 with the help of an AI model, from three sources: Sections 1 to 7 of the posted
text, our own reader of -03 (`tools/vr03`), and the parts of the vectors' README that describe the case files, the held
modules, and the test-only formats and rules. The method of the commitments was read in `tools/answer_seal.py`, and the
README of `blind/` as well, which says what kinds of cases it holds.

The reference checker `vrcheck.py` was not opened, nor the generators, the reveal of the open cases, the contributed
`expected.json`, or the modules under `held/`, with one exception: `held/impl/at_least-1.0.0.py`, 442 bytes, because a
rule name binds that implementation and a checker that holds it has to run it. The file names of the cases were in view,
and some of them hint at an answer. The descriptions were not passed to the reader.

Where the text leaves a choice, the reader takes one and names it in `READINGS`, 14 of them.

## What this shows, and what it does not

- The commit that added `answers_61c4828.json` shows that these answers existed before any later reveal. Nobody has to
  believe us about the order of events for the blind cases.
- For the other cases the order proves nothing. Their answers were public before we started.
- An answer that matches a commitment shows agreement with the author's answer. It does not show that the draft is right,
  or that the reader was written without the reference checker. For the second, this page is only our own account.
- The blind cases test the three steps of Section 4.3 and how their results combine. They do not test the parsing rules,
  citations or policies.
- `p08` hands its evidence over by URL. The reader fetches nothing, so it answers for a checker that does not hold it.

If an answer turns out to be wrong, the file stays as it is. A correction goes beside it, with the reason.
