"""The order corpus on the TSUNAGI board (parse "batch_lostack_referee"): order-lost-ack-v0.

The board scores it itself. It reads the corpus pinned beside this file (expected/order-lost-ack-v0.json, sha256 pinned
below, built by tools/order_lost_ack/build_corpus.py from tools/order_lost_ack/SPEC.md): one customer approval per case and
what the agent holds about it (its attempts, the store's signed receipts and lookup answers), with the answer SPEC.md gives.

The batch (@in) is a JSON array [{"name", "case"}] and carries no answer. The answer file (@out) is one JSON object keyed
by case name; each value is {"state", "orders", "may_send", "tell_customer"} or {"error": "<why>"}. The board compares all
four fields with the corpus exactly: a missing case, an error, an answer of another shape and an extra case count against
the implementation.

What a pass shows: that this checker, at this commit, keeps "no confirmation came back" apart from "no order exists" on
these cases, refuses evidence that is not the store's or is older than the attempt it would speak for, and counts one
approval ordered under two keys as two orders. Not that any store keeps such records, nor anything outside the cases.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"order-lost-ack-v0": 10}
FILES = {"order-lost-ack-v0": ("order-lost-ack-v0.json",
                               "613ea6c350eb62599369b12c92025fc09029a4e268be1c3872d7ee7243c19835")}
FIELDS = ("state", "orders", "may_send", "tell_customer")
STATES = {"placed", "duplicate", "not_placed", "unknown"}


def read_pinned(name):
    fn, pin = FILES[name]
    raw = open(os.path.join(HERE, "expected", fn), "rb").read()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def load(name):
    """(cases {name: answer}, batch [{name, case}]). The batch carries no answer."""
    C = read_pinned(name)
    if C.get("corpus") != name or C.get("schema") != "hs-tsunagi-lost-ack-corpus-v0":
        raise ValueError("the pinned file is not the corpus %s" % name)
    cases, batch = {}, []
    for c in C["cases"]:
        if c["name"] in cases:
            raise ValueError("%s names a case twice" % name)
        if set(c["want"]) != set(FIELDS) or c["want"]["state"] not in STATES:
            raise ValueError("%s: case %s is malformed" % (name, c["name"]))
        cases[c["name"]] = c["want"]
        batch.append({"name": c["name"], "case": c["case"]})
    if len(cases) != CORPORA[name]:
        raise ValueError("%s holds %d cases, not %d" % (name, len(cases), CORPORA[name]))
    return cases, batch


def _answer(a):
    """(answer, None) for a well-formed answer, otherwise (None, what is wrong with it)."""
    if not isinstance(a, dict):
        return None, ("missing" if a is None else "not an answer object")
    if "error" in a:
        return None, "error: " + str(a["error"])[:160]
    if set(a) != set(FIELDS):
        return None, "not {state, orders, may_send, tell_customer}"
    if not isinstance(a["state"], str) or a["state"] not in STATES:   # a list or an object here is not a state either
        return None, "state is not one of placed, duplicate, not_placed, unknown"
    if a["orders"] is not None and (isinstance(a["orders"], bool) or not isinstance(a["orders"], int)):
        return None, "orders is not a whole number or null"
    if not all(a[k] is None or isinstance(a[k], str) for k in ("may_send", "tell_customer")):
        return None, "may_send or tell_customer is not a string or null"
    return {k: a[k] for k in FIELDS}, None


def _word(a):
    return "%s/%s/%s/%s" % tuple("null" if a[k] is None else a[k] for k in FIELDS)


def score(name, cases, result, total):
    per, n = {}, 0
    ok_out = isinstance(result, dict)
    for k, want in cases.items():
        got, problem = _answer(result.get(k) if ok_out else None)
        good = got is not None and got == want
        n += good
        e = {"ok": good, "result": None if got is None else _word(got), "reason": None, "want": _word(want)}
        if got is None:
            e["problem"] = problem
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by case name"
    return out
