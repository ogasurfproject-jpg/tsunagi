# A reader for InsumerAPI's signed results, written from their specification

[InsumerAPI](https://insumermodel.com/) reads a wallet's state on a chain, evaluates conditions and signs the answers, with ES256 and with ML-DSA-65. It publishes [thirty test vectors](https://github.com/insumerapi/insumer-examples/tree/ae32557db8f4a3c14e4af8785cc8fc8819d73911/vectors) and says that its own run of them is "a reproduction by the author, not an independent record", and that anyone may write a verifier against them. This is one, in Python, standard library only. ES256 and ML-DSA-65 are written here too, from the curve's equations and from FIPS 204.

    python3 run_vectors.py FOLDER      # FOLDER is vectors/ of insumerapi/insumer-examples
    python3 more_cases.py FOLDER
    python3 published_cases.py FOLDER
    python3 break_it.py FOLDER

**How it was written.** From the [State Attestation Specification](https://insumermodel.com/state-attestation-spec/), version 1.0 as last updated on 2026-12-28, sections 3 to 5, 8, 9, 11, 12 and 14. The issuer's verifier, `insumer-verify`, was neither opened nor run. The README of the vectors was read first, with its table of what each vector must produce, so this is not a blind test. The reader gave the expected results on its first run.

**Result** (`RESULT.txt`, made again by `.github/workflows/state-attestation-reader.yml`):

| | |
|---|---|
| the thirty vectors, commit `ae32557d` | **30 of 30**: 152 verdicts, the status of every post-quantum signature, 121 condition hashes with their canonical forms, `pass` and `met`, the counts and marks of the trust profile |
| ML-DSA-65 on NIST's cases for signature verification (ACVP) | 45 of 45 |
| twenty more cases made here from the thirty | read as the text says |
| the same twenty as InsumerAPI publishes them, `vectors/cases` | **20 of 20**: 141 verdicts, each at the time the case states; all twenty are the artifacts of `more_cases.py`, member for member |

What this shows is that the text is enough to write a verifier that agrees with the issuer's on these files. It does not show that the wallet states are true: no chain was read here. Merkle proofs (Check 5) are not done, and no vector has one.

## The twenty cases are now part of the published set

On 2026-12-30 InsumerAPI rebuilt the twenty cases with its own code, ran them on `insumer-verify` 2.0.0 in JavaScript and in Python, and [published them](https://github.com/insumerapi/insumer-examples/tree/ae32557db8f4a3c14e4af8785cc8fc8819d73911/vectors/cases) as m01 to m20, each with the verifier's time stated. `published_cases.py` reads those files. Two of them, m12 and m17, first differed from ours in the milliseconds of `expiresAt`, which our edit had dropped and theirs had kept. Ours keeps them now.

## Which rules the thirty vectors test

The reader was broken in 42 places, one at a time (`break_it.py`). The thirty vectors notice 19 of the wrong readers. 15 more pass all thirty and fail on `more_cases.py`. Its cases are the published vectors with one edit each, so none of them needed a key:

| A wrong reader that passes all thirty | The case that catches it |
|---|---|
| never verifies the ML-DSA-65 signature of `pqJwt`, only compares its claims | m01, m11 |
| does not count a refuted `pqJwt` beside an attestation | m11 |
| misses a claim that only one of `jwt` and `pqJwt` has | m02, m03 |
| takes `true` and `1` for the same claim (`True == 1` holds in Python) | m04 |
| accepts a `pqJwt` under the kid for trust profiles | m05 |
| reports a `pqSig` without its `pqKid` as absent | m06 |
| does not recount `passCount` and `failCount` (Check 2a) | m07, m08 |
| does not bind the tokens to the attestation by `exp`, `pass`, `jti` or `kid` | m12 to m15 |
| does not see an `expiresAt` that was moved after signing (Check 4, step 2) | m17 |
| ignores the maximum age for a live decision | m19 |
| accepts a second encoding of the same ML-DSA hints | m20 |

m16 to m19 need a clock. Every one of the thirty is expired when it is read, so `expiry: true` appears in none of them, and a moved end cannot be told from a past one. The published cases state the verifier's time.

Four of the other eight cannot be tested without the issuer's key: the 5 minutes of an `erc7710_delegation`, a token under the kid for trust profiles, a wrong condition hash inside a token, and wrong counts inside a signed trust profile. For two of them the edit is caught by the signature anyway (`alg` in the header, the length of z). The last two were open in the text of 2026-12-28. The specification as updated on 2026-12-30 answers both, and the reader needed no change:

1. **A member name that comes twice.** `"pass": false, "pass": true` is read as true by JavaScript and Python and as false by a parser that keeps the first one. Section 12 now says that a verifier which parses the text itself should reject it. This one does.
2. **Two spellings of one signature.** The last characters of a base64 text have bits that count for nothing, and with `r || s` also `r || n - s` verifies. Section 3.2 now says that the signed `id` identifies an attestation and the text of `sig` does not, that a verifier may accept one base64 text only, and that it must not refuse a signature for the half its `s` is in. This reader accepts one spelling of base64 only, and both values of `s`.

Vector 30 fails Check 2a as well: `results[1].met` is inverted and the counts are not. Its `expected` block has no `counts`.

The vectors are MIT, by InsumerAPI. They are fetched by the job and not copied here.
