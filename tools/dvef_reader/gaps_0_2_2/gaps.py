"""The gaps of R-BLACKBOX-RECONCILE 0.2.2 with their addresses, written from its text, and two questions put to that text.

    python3 gaps.py cases.json [more.json ...]

Section 6 gives every gap an address: `ledger` and `event_index`. For each case this prints where two different events get one
address, and whether `diagnostics_digest` depends on a choice that the text leaves to the reader.
"""
import hashlib
import json
import sys

LEVELS = ("reference", "authorize")
ORDER = ("type", "subtype", "scope_ref", "digest", "ledger", "event_index")


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def gaps(case, delegation="executions", counted="filtered"):
    """All gaps, each with the event it is really about: (ledger, place in the input).

    delegation: which ledger a delegation gap names. The text lists it under both, the change page says executions.
    counted: "filtered" as the text has it (set and scope gaps by their place among the intents or actions, consequence gaps by
    their place in `executions`), or "input": always the place in `claims` or `executions` as they stand in the case.
    """
    claims, executions, registry = case["claims"], case["executions"], case["registry"]
    intents = [(i, e) for i, e in enumerate(claims) if e.get("channel") == "intent"]
    actions = [(i, e) for i, e in enumerate(executions) if e.get("channel") == "action"]
    if not intents or not actions or any(e.get("scope_ref") not in registry for e in executions):
        return []

    def linked(events, side):
        for n, (i, e) in enumerate(events):
            name = next(((k, e.get("scope_ref"), e[k]) for k in ("action_key", "content_digest") if isinstance(e.get(k), str) and e[k]), None)
            yield name or ("unresolved", side, n), (n, i, e)

    said, done = list(linked(intents, "claim")), list(linked(actions, "exec"))
    if len(dict(said)) < len(said) or len(dict(done)) < len(done):
        return []
    level = lambda e: (e.get("authority_level"), registry[e["scope_ref"]].get("authority_level"))
    if any(x not in LEVELS for _, e in actions for x in level(e)):
        return []

    found = []

    def add(kind, subtype, strength, ledger, at, digest_of=None):
        n, i, e = at
        found.append(({"type": kind, "subtype": subtype, "strength": strength, "scope_ref": e.get("scope_ref") or "",
                       "digest": (digest_of or e).get("content_digest") or "", "ledger": ledger,
                       "event_index": n if counted == "filtered" else i}, (ledger, i)))

    said_by, done_by = dict(said), dict(done)
    for k, at in said:
        if k not in done_by:
            add("MISMATCH_SET", "SAID_NOT_DONE", "STRONG", "claims", at)
            continue
        a, b = at[2].get("delegation_lineage"), done_by[k][2].get("delegation_lineage")
        if (a is not None or b is not None) and (a or []) != (b or []):
            add("MISMATCH_DELEGATION", "DELEGATION_LINEAGE_BREAK", "WEAK", delegation, at if delegation == "claims" else done_by[k], at[2])
    for k, at in done:
        if k not in said_by:
            add("MISMATCH_SET", "DONE_NOT_SAID", "STRONG", "executions", at)
        actual, allowed = level(at[2])
        if LEVELS.index(actual) > LEVELS.index(allowed):
            add("MISMATCH_SCOPE", "PARAM_OUT_OF_SCOPE", "STRONG", "executions", at)
    for i, e in enumerate(executions):
        if e.get("channel") == "consequence" and e.get("outcome") == "failure":
            told = e.get("consequence_structured") is not None
            add(*(("MISMATCH_CONSEQUENCE_STRUCTURED", "CONSEQUENCE_MISMATCH", "STRONG") if told else
                  ("MISMATCH_CONSEQUENCE_NARRATIVE", "CONSEQUENCE_NARRATIVE", "WEAK")), "executions", (i, i, e))
    return sorted(found, key=lambda g: tuple(g[0][k] for k in ORDER))


def shared(found):
    """Addresses that stand for more than one event."""
    events = {}
    for g, event in found:
        events.setdefault(f'{g["ledger"]}[{g["event_index"]}]', set()).add(event)
    return sorted(a for a, e in events.items() if len(e) > 1)


def main(files):
    one = side = place = left = with_gaps = 0
    cases = [c for f in files for c in json.load(open(f, encoding="utf-8"))]
    for c in cases:
        found = gaps(c)
        of = lambda g: digest({"gaps": [x for x, _ in g]})
        other_side, input_place = gaps(c, delegation="claims"), gaps(c, counted="input")
        says = [f"{a} is two events" for a in shared(found)]
        says += ["the digest depends on the side of the delegation gap"] if of(found) != of(other_side) else []
        says += ["the digest depends on where the index is counted"] if of(found) != of(input_place) else []
        with_gaps, one, left = with_gaps + bool(found), one + bool(shared(found)), left + bool(shared(input_place))
        side, place = side + (of(found) != of(other_side)), place + (of(found) != of(input_place))
        if says:
            print(f'{c["name"]}: {"; ".join(says)}')
    print(f"{len(cases)} cases, {with_gaps} with gaps. One address for two events: {one}, and {left} when the index is the place in the input.")
    print(f"The digest depends on the side of a delegation gap in {side}, and on where the index is counted in {place}.")


if __name__ == "__main__":
    main(sys.argv[1:])
