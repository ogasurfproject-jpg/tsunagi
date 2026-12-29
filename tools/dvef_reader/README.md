# A reader for DVEF-001, written from its text

[DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) is a format for the verdict of an agent test: inputs, parameters, output, three digests, a rule and a signature. Its authors ask outsiders to write their own verifier and to report where it differs. This is one, in Go, standard library only.

    go build -o dvefread . && ./dvefread vectors vectors_v0.2.json vectors_v0.1.json && ./dvefread unit INC-*.dvef.json

**How it was written.** From the specification (v0.3), the guide for independent implementations and the two vector files, at commit `dc7a01d`. The authors' verifiers were not opened before it was finished and had run. After that, `real_event_recompute/verify_bundle_stdlib.py` was read once, to see whether it holds the rule of the three units, which was not published then. It does not. Nothing was changed here afterwards, until the authors published the rule on 2026-12-29 (commit `2c4549a`), after our report. `reconcile.go` is written from that text. By then we knew the three units and what they say, so for them this is no blind test. We have no tie to the authors. We maintain another record format and this board, so we are neighbours, not strangers to the subject.

**Result** (`RESULT.txt`, made again by `.github/workflows/dvef-reader.yml`):

| | |
|---|---|
| vectors v0.2 | 100 of 100 |
| vectors v0.1 | 59 of 59 |
| spoiled expected values that it notices | 219 of 219, and 122 of 122 |
| the three units of real incidents | digests and signatures hold. **All three outputs come out of the two ledgers, the registry and the rule text, down to `output_digest`**, after two names are translated (1 below) |
| units spoiled in one member at a time | all noticed, except that a missing `signature` or `message_sha256` is allowed (`unit_test.go`) |

The number writer was also held against JavaScript on 200,000 numbers, without a difference.

## Where the text can be read in two ways

1. **The rule and the units use different names.** The rule text gives MISMATCH, and the units write FAIL. It gives `E-MISSING-LEDGER`, and the unit writes `IN-DATA-MISSING`. No published text has this step. It is needed: section 7.1 knows PASS, FAIL and INCONCLUSIVE, and 7.1.1 closes the list of reasons at four, none of which is one of the four that the rule text gives.
2. **`output_digest` over what?** Section 6 says over `output`. Section 7.1 says that `diagnostics` is left out. The units carry `diagnostics` inside `output`, and their digest is right only after it is taken out. The signature covers it. So a reader who follows section 6 rejects all three units, and one who follows 7.1 without checking the signature does not see a changed `diagnostics`, which holds `expected_verdict` and the facts.
3. **INCONCLUSIVE with a score.** Section 7.1: the score has to be 0. Section 7.2: `R-REQUIRED-FIELD` gives the number of missing fields. Vector C13 expects INCONCLUSIVE with score 1, in both versions.
4. **Two inputs, one digest.** Section 5 folds numbers, and nothing says what a reader does with a number that does not fit. `{"count":9007199254740993}` and `{"count":9007199254740992}` have the same `inputs_digest`. A member name that comes twice is not mentioned either. This reader refuses the second kind.
5. **Which reason?** E01, E09, E18 and E20 are wrong in two ways at once, digest and verdict. The vectors expect one reason and the text gives no order.
6. **E17 and A19 do not test what they say.** E17 replaces `/payload/主体`, but its target D06 has no such member (D07 has). A19 is described as a surrogate that stands alone, and its input is `{"v":"ok","k":1}`.
7. **Names and counts.** Section 7.2 does not name the members a rule reads (`score`, `threshold`, `tools` and so on); they are only in the vectors. For the denylist it is open whether the same listed tool, used twice, is one hit or two.
8. **Whose key?** Nothing in a unit or in the bundle says whose key `pubkey` is.

## The rule text of `R-BLACKBOX-RECONCILE` 0.1

* **The registry is not in the bundle.** Steps 2 and 3 need it, and the units name only its digest. We found it by trying short texts: `{"watchdog:ai":{"authority_level":"authorize"}}`. A longer one could not have been found this way.
* **One gap can never occur.** "Input" keeps only executions with `channel` "action". `CONSEQUENCE_MISMATCH` then asks for `channel` "consequence". This reader looks for it in the list as it was given.
* **The text says four gap types and lists five.**
* **Open:** a link key that comes twice (once or twice in the score? which two events are the pair for the lineage?), an `authority_level` that is missing or has another name, an event with neither `action_key` nor `content_digest`. "Set differences" is read as: once. For the others this reader gives no verdict.
* **`params.spec_version` is 0.1** in all three units, and `spec_version` is 0.4. The text does not say which version the one in `params` is.

## What this does not show

* The three units end at two of the six steps: the empty ledger, and the count of keys that stand on one side only. The other steps are tested here on cases of our own, and the authors have not said whether they agree with them.
* That the text describes the pinned `reconciler.py`. That file is not published, and no unit names the digest of the text.
* That the ledgers say what happened. The rule compares names, and the names were chosen by whoever wrote the ledgers. One action that went another way than announced counts twice: once as not done, once as not said.
