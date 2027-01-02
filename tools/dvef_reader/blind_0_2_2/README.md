# The blind round for `R-BLACKBOX-RECONCILE` 0.2.2

The round is over. The authors of [DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) opened it on 30 December 2026
with the inputs of their cases and the SHA-256 of their answers. Kuang Mi (kuangmi-bit)
[answered all 42 as the authors do](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/issues/1#issuecomment-8274424129)
on 1 January, and writes there that the reader was made from the text of the rule alone. That is the blind reading of this version.
The authors showed their answers after it
([`42da1e6`](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/tree/42da1e60072711ab2d5ea75238734eefd8de3559/real_event_recompute/blind_0.2.2)).

**Ours is not a blind one.** We had a part in the text. What we had was a set of answers, sealed on 30 December
([to the 30 and the 12](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/issues/1#issuecomment-8215690348),
[to the 42](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/issues/1#issuecomment-8220454652)) while nobody's were
public. We said that it would be opened here when the round is over, and this is it.

| | SHA-256, published on 30 December |
| --- | --- |
| `answers_42.json`: our answers to the 42 cases of the round | `16d1d7fa7b5654359a8286da02c246fdb176b5524758162e86fff1020b433b5d` |
| `answers_30.json`: to the 30 cases as they first came out | `bb5b0be17222102207e3a7593281de346dc0d49651a26509093364c5e7585aaf` |
| `answers_12.json`: to the 12 further cases, `further_cases_inputs.json` | `15d6375a733feff0165bf83f0527de18a2fe975fef2330a46d52e7196bf9a8dd` |

The 42 are the same as the authors' in the verdict, the score, the reason, both digests and every member of all 39 gaps.

The first two files have no random value in them, so somebody who guessed the answers could have tested the guess against the hash. The
file with the 42 has 32 random bytes, and it took their place.

## Do the cases notice a slip?

`reader.py` makes the answers, and 29 readers from itself, each with one step of the text changed.

| | right on every case |
| --- | --- |
| the 30 as they first came out | 11 of 29 |
| the 42 of the round | 0 of 29 |

A reader with one of these slips would have passed the first 30, gaps and addresses included, and called itself right. The authors
took the 12 further cases in and mended six of their own: in D06, D19, D21 and D29 the name of a scope stood where the channel
belongs, in D21 and D26 the scope allowed the parameter that the case wants out of scope, and D27 had the same input as D20 and was
made anew.
`SLIPS.txt` says for each of the 29 which cases notice it. They are the slips we thought of. Another one can still pass.

    python3 reader.py compare answers_42.json cases.json
    python3 reader.py slips cases.json

The authors' files are fetched at two commits and compared with `inputs.sha256` (`.github/workflows/dvef-reader.yml`).
