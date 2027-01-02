# A reader for DVEF-001, written from its text

[DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) is a format for the verdict of an agent test: inputs, parameters, output, three digests, a rule and a signature. Its authors ask outsiders to write their own verifier and to report where it differs. This is one, in Go, standard library only.

    go build -o dvefread . && ./dvefread vectors vectors_v0.2.json vectors_v0.1.json && ./dvefread unit INC-*.dvef.json

**How it was written.** From the specification (v0.3), the guide for independent implementations and the two vector files, at commit `dc7a01d`. The authors' verifiers were not opened before it was finished and had run. After that, `real_event_recompute/verify_bundle_stdlib.py` was read once, to see whether it holds the rule of the three units, which was not published then. It does not. Nothing was changed here afterwards, until the authors published the rule on 2026-12-29 (commit `2c4549a`), after our report. `reconcile.go` is written from that text. By then we knew the three units and what they say, so for them this is no blind test. The authors' judge itself was published at 04:06 UTC that day, three minutes after this reader was merged (#96), and `Reconcile` has not been changed since. We have no tie to the authors. We maintain another record format and this board, so we are neighbours, not strangers to the subject.

**The next version of the rule, 0.2.0, is read blind** in [`blind_0_2_0/`](blind_0_2_0/), from its text alone. All 38 answers are the same as the authors'. The round for 0.2.2 had another blind reader, Kuang Mi (kuangmi-bit). Our sealed answers to it, which are not blind, are opened in [`blind_0_2_2/`](blind_0_2_2/).

**Result** (`RESULT.txt`, made again by `.github/workflows/dvef-reader.yml`):

| | |
|---|---|
| vectors v0.2 | 100 of 100 |
| vectors v0.1 | 59 of 59 |
| spoiled expected values that it notices | 219 of 219, and 122 of 122 |
| the three units of real incidents | digests and signatures hold. **All three outputs come out of the two ledgers, the registry and the rule text, down to `output_digest`**, after two names are translated (1 below) |
| the authors' judge, run beside this reader | the same answer on 20,000 random ledgers for which the text leaves nothing open. Where they part is below |
| units spoiled in one member at a time | all noticed, except that a missing `signature` or `message_sha256` is allowed (`unit_test.go`) |

The number writer was also held against JavaScript on 200,000 numbers, without a difference.

## Where the text can be read in two ways

1. **The rule and the units use different names.** The rule text gives MISMATCH, and the units write FAIL. It gives `E-MISSING-LEDGER`, and the unit writes `IN-DATA-MISSING`. No text has this step. It is a table in the code published later (`dvef_unit.py`), and our two guesses agree with it. It is needed: section 7.1 knows PASS, FAIL and INCONCLUSIVE, and 7.1.1 closes the list of reasons at four, none of which is one of the four that the rule text gives.
2. **`output_digest` over what?** Section 6 says over `output`. Section 7.1 says that `diagnostics` is left out. The units carry `diagnostics` inside `output`, and their digest is right only after it is taken out. The signature covers it. So a reader who follows section 6 rejects all three units, and one who follows 7.1 without checking the signature does not see a changed `diagnostics`, which holds `expected_verdict` and the facts.
3. **INCONCLUSIVE with a score.** Section 7.1: the score has to be 0. Section 7.2: `R-REQUIRED-FIELD` gives the number of missing fields. Vector C13 expects INCONCLUSIVE with score 1, in both versions.
4. **Two inputs, one digest.** Section 5 folds numbers, and nothing says what a reader does with a number that does not fit. `{"count":9007199254740993}` and `{"count":9007199254740992}` have the same `inputs_digest`. A member name that comes twice is not mentioned either. This reader refuses the second kind.
5. **Which reason?** E01, E09, E18 and E20 are wrong in two ways at once, digest and verdict. The vectors expect one reason and the text gives no order.
6. **E17 and A19 do not test what they say.** E17 replaces `/payload/主体`, but its target D06 has no such member (D07 has). A19 is described as a surrogate that stands alone, and its input is `{"v":"ok","k":1}`.
7. **Names and counts.** Section 7.2 does not name the members a rule reads (`score`, `threshold`, `tools` and so on); they are only in the vectors. For the denylist it is open whether the same listed tool, used twice, is one hit or two.
8. **Whose key?** Nothing in a unit or in the bundle says whose key `pubkey` is.

The authors have answered 2 to 6 in a text for v0.4 (2026-12-29): `diagnostics` is out of the digest, INCONCLUSIVE always has score 0, a member name that comes twice is refused, the reason of a negative vector is no longer a criterion, and E17 and A19 are errata. Two sentences of the first version of that text did not fit the units, and the authors corrected both the same day (commit `d99ae2f`):

* "`diagnostics` takes no part in any digest or signature" (section 1). The signature of all three units covers `diagnostics`, and does not verify without it.
* The three units carry `judge_manifest` and `pass^k` as optional fields (section 0). None of them has either. So nothing that is signed names the judge, and the text now says so.

## The rule text of `R-BLACKBOX-RECONCILE` 0.1, and the judge

`judge_check.py` runs the published `reconciler.py` beside this reader, in CI and without a network. `judge_cases.json` has 16 small ledgers with both answers, written down before the first run. `JUDGE.txt` is the output.

**The text says one thing and the judge does another:**

| Ledgers | Text | Judge |
|---|---|---|
| no intent and no action, only a `self_report` and a consequence that went well | INCONCLUSIVE | **MATCH** |
| an action, and no intent but a `self_report` | INCONCLUSIVE | MISMATCH 1 |
| an intent, and no action but a consequence that went well | INCONCLUSIVE | MISMATCH 1 |
| the action is in a registered scope, a consequence is not | MATCH | INCONCLUSIVE |
| `action_key` stands only inside `content` | MISMATCH 2 | MATCH |

The first three have one cause: the text counts a ledger after the filter by `channel`, the judge before it.

**The text is silent and the judge says MATCH:**

* The execution has an `authority_level` that is in no list, such as "root". The judge ranks it below "reference".
* The execution, or the registry entry, has no `authority_level`.
* Two events that name nothing, neither `action_key` nor `content_digest`, count as the same event.
* A key comes twice in a ledger. The last event stands for all of them, so the answer depends on the order of the lines.

**Text and judge agree, and we would ask the authors to look again:** announced once and done twice is MATCH. The rule compares sets, so it cannot see the second payment.

**In the text itself:** `CONSEQUENCE_MISMATCH` asks for `channel` "consequence" after "Input" has taken such events out. Four gap types are announced and five are listed. The registry was not in the bundle: we found it by trying short texts until the digest fitted, `{"watchdog:ai":{"authority_level":"authorize"}}`. A longer one could not have been found this way. The authors have published the same text since (`d99ae2f`).

None of this changes the verdict of any of the three units.

**What the authors did with it.** They published an errata on 2026-12-29 (commit `a7e0bb3`, `real_event_recompute/ERRATA_R-BLACKBOX-RECONCILE_v0.1.md`). It confirms the first and the last row of the table, the unknown `authority_level`, the two events that name nothing and the key that comes twice, and it says that announced once and done twice lies outside what 0.1 answers. The other three rows and the missing `authority_level` are not mentioned in it. The text of 0.1 stays as it is, so this comparison can still be made; the changes are meant for rule version 0.2.0.

## What this does not show

* The three units end at two of the six steps: the empty ledger, and the count of keys that stand on one side only.
* That the judge which is published made the three units. The units do not name it.
* That the ledgers say what happened. The rule compares names, and the names were chosen by whoever wrote the ledgers. One action that went another way than announced counts twice: once as not done, once as not said.
