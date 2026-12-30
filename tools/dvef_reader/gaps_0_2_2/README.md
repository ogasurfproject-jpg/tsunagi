# The gap addresses of `R-BLACKBOX-RECONCILE` 0.2.2

Version 0.2.2 of the rule
([text](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/blob/865fa05/real_event_recompute/RULE_R-BLACKBOX-RECONCILE_v0.2.2.md),
sha256 `aafa3e93...`, 30 December 2026) gives every gap an address, `ledger` and `event_index`, and a digest over the gaps. That closes
the last point of [the round before](../blind_0_2_0/README.md): two gaps could be the same in every member. We asked for such an
address, so this reader is not a blind one.

**Both points below are closed.** The authors changed the text the same day, less than two hours after it came out
([`ee100bee...`](https://github.com/deanhan2026-lang/anima-dvef-open-recompute/blob/7a23eeb/real_event_recompute/RULE_R-BLACKBOX-RECONCILE_v0.2.2.md)):
the index is the place in the full list, and a delegation gap is the event in `executions`. `gaps.py` still reads the first wording.

    python3 gaps.py cases.json ../blind_0_2_0/more_cases_inputs.json
    python3 gaps.py two_events.json

`gaps.py` is written from section 6. In the five older members it gives the authors' published gaps on all 16 further cases. Two places
in the first wording were open:

1. **One address can stand for two events.** For set and scope gaps `event_index` is the place among the actions. For consequence gaps it
   is the place in `executions` itself. Both are written `executions[n]`. In D01 a failed consequence stands first and an action nobody
   announced second, and both gaps are `executions[0]`. In D02 the gap is about the second event, and `executions[0]` is a report that has
   nothing to do with it. None of the 38 cases shows it: in all of them both ways of counting give the same number. If the index is
   always the place in `claims` or `executions` as they stand in the case, every address is one event, and nothing changes on the 38.
2. **The side of a delegation gap.** Section 6 names it under the claims and under the executions. The change page says executions, and
   `gaps.py` follows that. A reader who has the rule alone can take either, and the digest over the gaps differs on 4 of the 38 cases.
