# The blind round for `R-BLACKBOX-RECONCILE` 0.2.2

The authors of [DVEF-001](https://github.com/deanhan2026-lang/anima-dvef-open-recompute) opened it on 30 December 2026: 30 cases with
the inputs only, and the SHA-256 of their own answers
([commit `2f6ba03`](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/tree/2f6ba031be4dd53adde3a8ce28ad50f650936fe6/real_event_recompute/blind_0.2.2)).
It is for a reader who had no part in the text. We had one, so we are not that reader.

**If you want to be, write yours from the text of the rule alone, and leave the other directories here closed until you have sent your
answers.** Apart from point 1, which is about the cases and not about the rule, this page says nothing about an answer.

We did three things with the cases, before anybody had answered them.

1. **Four claims have the name of a scope where the channel belongs**: `"channel": "u"` in D06, and `"channel": "t"` in D19, D21 and
   D29. The rule takes such a claim out before the first gate, so these four do not reach what their names say. No case of the 30
   comes to the gap for a parameter out of scope, D21 and D26 included: both act in scope `t`, which allows `authorize`. D20 and D27
   have the same input.
2. **Do the cases notice a slip?** We made 29 readers, each with one step of the text changed. 11 of them give the right answer to all
   30 cases, gaps and addresses included.
3. **12 further cases**, inputs only, in `further_cases_inputs.json`. With the 30, every one of the 29 fails at least one.

| | SHA-256 |
| --- | --- |
| the 30 cases, as published by the authors | `a1f46fa883226d4ec2e102faa469f6df551f5530666a012528675427c7189098` |
| our answers to them | `bb5b0be17222102207e3a7593281de346dc0d49651a26509093364c5e7585aaf` |
| `further_cases_inputs.json` | `eca0067ec17a37dddca00abd3442b5463eb22e4b31b33d502122d516e8c69dc4` |
| our answers to them | `15d6375a733feff0165bf83f0527de18a2fe975fef2330a46d52e7196bf9a8dd` |

The two files with our answers, the program that made them and the list of the 29 come here when the round is over. Until then they
would tell a reader where to look.
