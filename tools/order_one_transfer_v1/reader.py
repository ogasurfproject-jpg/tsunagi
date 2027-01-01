"""Reader for order-one-transfer-v1 (SPEC.md beside this file): one transfer pays one order, and an order is a checkout under its terms.

    python3 reader.py CASE.json                 one case, prints its answer
    python3 reader.py --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}

Standard library only.
"""
import hashlib
import json
import re
import sys

PLACE = ("rail", "network", "asset", "payer", "destination")
WHAT = ("asset", "payer", "destination", "amount")
MEMBERS = {*PLACE, "relation", "amount", "finality"}
WORTH = ("contested", "other_terms", "terms_not_said", "nobody_said_which", "another_order", "no_identity", "seen_differently", "no_match", "not_seen")
AMOUNT = re.compile("[1-9][0-9]*")


def text(v):
    """A text with something in it and no unpaired surrogate."""
    return isinstance(v, str) and v != "" and not re.search("[\ud800-\udfff]", v)


def clear(effect):
    return (isinstance(effect, dict) and effect.keys() == MEMBERS and all(text(v) for v in effect.values())
            and effect["relation"] in ("exact", "minimum") and effect["finality"] in ("processed", "confirmed", "finalized")
            and AMOUNT.fullmatch(effect["amount"]) is not None)


def digest(effect):
    """RFC 8785 of an object whose names are ASCII and whose values are text."""
    return hashlib.sha256(json.dumps(effect, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def fits(moved, effect):
    if any(moved.get(k) != effect[k] for k in PLACE) or not isinstance(moved.get("amount"), str) or not AMOUNT.fullmatch(moved["amount"]):
        return False
    paid, wanted = (len(moved["amount"]), moved["amount"]), (len(effect["amount"]), effect["amount"])   # digits of any length, as numbers
    return paid == wanted if effect["relation"] == "exact" else paid >= wanted


def which(t):
    """The four things that make a transfer one transfer, in the order they are sorted by, or None."""
    names, index = [t.get(k) for k in ("rail", "network", "tx")], t.get("index")
    whole = (isinstance(index, int) and not isinstance(index, bool)) or (isinstance(index, float) and index.is_integer())
    if not all(text(n) for n in names) or not whole or not 0 <= index <= 2 ** 53 - 1:
        return None
    return tuple(n.encode("utf-8") for n in names) + (int(index),)


def whose(c):
    """The order that a claim names: its checkout and its terms, each None when the claim does not say it."""
    return tuple(c.get(k) if text(c.get(k)) else None for k in ("checkout_id", "effect_sha256"))


def judge(case):
    me = case["order"]["checkout_id"], case["order"]["effect_sha256"]
    found = [o for o in case["orders"] if (o["checkout_id"], o["effect_sha256"]) == me]
    if len(found) != 1 or not text(me[0]) or not text(me[1]):
        raise ValueError("not a case")
    effect = found[0]["effect"]
    if not clear(effect):
        return "unknown", "effect_unclear", None, 0
    if digest(effect) != me[1]:
        return "unknown", "effect_changed", None, 0
    kept = {(which(k), whose(k)) for k in case["kept"] if which(k)}
    said = {(which(b), whose(b)) for b in case["belongs"] if which(b) and text(b.get("checkout_id")) and text(b.get("said_by"))}
    worth, seen, pays = set(), {}, []
    for s in case["seen"]:
        t = s["transfer"]
        if which(t) is None:
            worth.add("no_identity" if fits(t, effect) else "no_match")
        else:
            seen.setdefault(which(t), []).append(t)
    for one in seen.keys() | {i for i, order in kept | said if order[0] == me[0]}:
        claims, looks = {order for i, order in kept | said if i == one}, seen.get(one, [])
        here = {terms for checkout, terms in claims if checkout == me[0]}   # under which terms this checkout is named
        if me in claims and claims - {me, (me[0], None)}:
            worth.add("contested")
        elif here and me not in claims:
            worth.add("other_terms" if here != {None} else "terms_not_said")
        elif any(t.get(k) != looks[0].get(k) for t in looks for k in WHAT):
            worth.add("seen_differently")
        elif looks and not fits(looks[0], effect):
            worth.add("no_match")
        elif me not in claims:
            worth.add("another_order" if claims else "nobody_said_which")
        elif looks or (one, me) in kept:
            pays.append(one)
        else:
            worth.add("not_seen")
    if not pays:
        return "unknown", next((w for w in WORTH if w in worth), "nothing_seen"), None, 0
    by = min(pays, key=lambda one: ((one, me) not in kept, one))
    return "settled", "kept" if (by, me) in kept else "said_so", by, len(pays) - 1


def read(case):
    state, because, by, extra = judge(case)
    rail, network, tx = [n.decode("utf-8") for n in by[:3]] if by else (None, None, None)
    return {"state": state, "because": because, "rail": rail, "network": network, "tx": tx, "index": by[3] if by else None, "extra": extra}


def batch(src, dst):
    with open(src, encoding="utf-8") as f:
        cases = json.load(f)
    out = {}
    for c in cases:
        try:
            out[c["name"]] = read(c["case"])
        except Exception as e:  # one unreadable case must not stop the others
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:120])}
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--batch":
        batch(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        with open(sys.argv[1], encoding="utf-8") as f:
            print(json.dumps(read(json.load(f))))
    else:
        sys.exit(__doc__.strip())
