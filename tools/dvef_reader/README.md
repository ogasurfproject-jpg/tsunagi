# A reader for DVEF-001, written from its text

[DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) is a format for the verdict of an agent test: inputs, parameters, output, three digests, a rule and a signature. Its authors ask outsiders to write their own verifier and to report where it differs. This is one, in Go, standard library only.

    go build -o dvefread . && ./dvefread vectors vectors_v0.2.json vectors_v0.1.json && ./dvefread unit INC-*.dvef.json

**How it was written.** From the specification (v0.3), the guide for independent implementations and the two vector files, at commit `dc7a01d`. The authors' verifiers were not opened before it was finished and had run. After that, `real_event_recompute/verify_bundle_stdlib.py` was read once, to see whether it holds the rule that is missing below. It does not. Nothing was changed here afterwards. We have no tie to the authors. We maintain another record format and this board, so we are neighbours, not strangers to the subject.

**Result** (`RESULT.txt`, made again by `.github/workflows/dvef-reader.yml`):

| | |
|---|---|
| vectors v0.2 | 100 of 100 |
| vectors v0.1 | 59 of 59 |
| spoiled expected values that it notices | 219 of 219, and 122 of 122 |
| the three units of real incidents | digests and signatures hold. **The verdicts could not be recomputed** |

The number writer was also held against JavaScript on 200,000 numbers, without a difference.

## Where the text can be read in two ways

1. **The rule of the three real units is not published.** They use `R-BLACKBOX-RECONCILE` 0.1 under `spec_version` 0.4. Section 7.2 has no such rule, and the newest text in the repository is v0.3. The bundled self-check compares the verdict in a unit with `expected.json`; it does not derive it. From the data one can guess: the score is the number of `action_key`s that stand in only one of the two ledgers (2 + 2 = 4, 4 + 4 = 8), and an empty ledger gives INCONCLUSIVE. That is a guess that fits three cases, no recomputation. The inputs of the two FAIL units also carry the score already, as `evidence_strength.strong_gaps`.
2. **`output_digest` over what?** Section 6 says over `output`. Section 7.1 says that `diagnostics` is left out. The units carry `diagnostics` inside `output`, and their digest is right only after it is taken out. The signature covers it. So a reader who follows section 6 rejects all three units, and one who follows 7.1 without checking the signature does not see a changed `diagnostics`, which holds `expected_verdict` and the facts.
3. **INCONCLUSIVE with a score.** Section 7.1: the score has to be 0. Section 7.2: `R-REQUIRED-FIELD` gives the number of missing fields. Vector C13 expects INCONCLUSIVE with score 1, in both versions.
4. **Two inputs, one digest.** Section 5 folds numbers, and nothing says what a reader does with a number that does not fit. `{"count":9007199254740993}` and `{"count":9007199254740992}` have the same `inputs_digest`. A member name that comes twice is not mentioned either. This reader refuses the second kind.
5. **Which reason?** E01, E09, E18 and E20 are wrong in two ways at once, digest and verdict. The vectors expect one reason and the text gives no order.
6. **E17 and A19 do not test what they say.** E17 replaces `/payload/主体`, but its target D06 has no such member (D07 has). A19 is described as a surrogate that stands alone, and its input is `{"v":"ok","k":1}`.
7. **Names and counts.** Section 7.2 does not name the members a rule reads (`score`, `threshold`, `tools` and so on); they are only in the vectors. For the denylist it is open whether the same listed tool, used twice, is one hit or two.
8. **Whose key?** Nothing in a unit or in the bundle says whose key `pubkey` is.
