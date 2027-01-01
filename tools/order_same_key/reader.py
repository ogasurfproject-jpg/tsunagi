"""A reader for order-same-key-v0 (SPEC.md beside this file). Standard library only, Python 3.9 or later.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import json
import sys

TERMS = (("items_digest",), ("amount", "value"), ("amount", "currency"), ("payee",), ("network",))
ABSENT = object()


def term(terms, path):
    v = terms
    for p in path:
        if not isinstance(v, dict) or p not in v:
            return ABSENT
        v = v[p]
    return v


def same(a, b):
    """Equality of two JSON values: a bool is never a number, a number is its value, member order does not matter."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, (int, float)) or isinstance(b, (int, float)):
        return isinstance(a, (int, float)) and isinstance(b, (int, float)) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


NAMES = ("items_digest", "amount.value", "amount.currency", "payee", "network")
MAY_BE_ABSENT = ("network",)   # absent in both is not unknown: two card payments have no network


def compare(t1, t2):
    """(same, differ or unknown, the names of the terms that differ) (rule 1)."""
    absent_both, differing = False, []
    for name, path in zip(NAMES, TERMS):
        a, b = term(t1, path), term(t2, path)
        if a is ABSENT and b is ABSENT:
            absent_both = absent_both or name not in MAY_BE_ABSENT
        elif a is ABSENT or b is ABSENT or not same(a, b):
            differing.append(name)
    return ("differ" if differing else "unknown" if absent_both else "same"), differing


def leaks(reply, first, differing):
    """Rule 4: the reply holds the first terms' digest, the first terms, or a first value of a differing term."""
    firsts = [v for v in (term(first["terms"], TERMS[NAMES.index(n)]) for n in differing) if v is not ABSENT]

    def walk(v):
        if isinstance(v, str) and isinstance(first.get("terms_digest"), str) and first["terms_digest"] in v:
            return True
        if isinstance(v, dict) and same(v, first["terms"]):
            return True
        if any(same(v, f) for f in firsts):
            return True
        if isinstance(v, dict):
            return any(walk(x) for x in v.values())
        if isinstance(v, list):
            return any(walk(x) for x in v)
        return False
    return walk(reply)


def text(a, b):
    """Keys, order ids, codes and digests are text: a value that is not text equals nothing."""
    return isinstance(a, str) and isinstance(b, str) and a == b


def names_are(v, differing):
    """Whether v is a list whose names, as a set, are the differing set."""
    return isinstance(v, list) and all(isinstance(x, str) for x in v) and set(v) == set(differing)


def counted(count, second):
    """Whether count lies between the times the second request was answered and the times it was sent."""
    ok = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)   # noqa: E731
    return ok(count) and ok(second["sent"]) and ok(second["answered"]) and second["answered"] <= count <= second["sent"]


def read(case):
    first, second, reply = case["first"], case["second"], case["reply"]
    k, d, codes = first["order_key"], second["terms_digest"], case["reuse_codes"]
    log = [e for e in case["store_log"] if isinstance(e, dict)]   # what is not an entry, or not an answer, has no member
    reply = reply if isinstance(reply, dict) else {}
    orders = len({e["order_id"] for e in log if e.get("event") == "accepted" and text(e.get("order_key"), k)
                  and isinstance(e.get("order_id"), str)})
    terms, differing = compare(first["terms"], second["terms"])
    refusals = [e for e in log if e.get("event") == "refused" and text(e.get("order_key"), k)
                and any(text(e.get("code"), c) for c in codes) and text(e.get("offered_digest"), d)]
    if terms == "unknown":
        verdict = "not_expressible"
    elif orders != 1:
        verdict = "wrong_answer"
    elif terms == "same":
        ok = reply.get("status") == "accepted" and text(reply.get("order_id"), first["answer"]["order_id"])
        verdict = "same_answer" if ok else "wrong_answer"
    elif reply.get("status") == "accepted":
        verdict = "wrong_answer"
    elif not (reply.get("status") == "refused" and any(text(reply.get("code"), c) for c in codes)
              and ("offered_digest" not in reply or text(reply["offered_digest"], d))):
        verdict = "refused_unnamed"
    elif leaks(reply, first, differing):
        verdict = "refused_leaking"
    elif not refusals:
        verdict = "refused_unrecorded"
    elif (len(refusals) != 1 or not counted(refusals[0].get("count"), second)
          or not names_are(refusals[0].get("differs"), differing)):
        verdict = "record_unclear"
    else:
        verdict = "refused_named"
    return {"verdict": verdict, "orders": orders}


def main(argv):
    if argv[:1] == ["--batch"] and len(argv) == 3:
        out = {}
        for b in json.load(open(argv[1], encoding="utf-8")):
            try:
                out[b["name"]] = read(b["case"])
            except Exception as e:   # one malformed case does not take the others with it
                out[b["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
        with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1, sort_keys=True)
        return 0
    if len(argv) == 1:
        print(json.dumps(read(json.load(open(argv[0], encoding="utf-8"))), sort_keys=True))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
