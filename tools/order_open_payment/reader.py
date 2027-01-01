"""Reader for order-open-payment-v0 (SPEC.md beside this file): a payment went out, nobody answered, and what the chain says.

    python3 reader.py CASE.json                 one case, prints its answer
    python3 reader.py --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}

Standard library only.
"""
import hashlib
import json
import re
import sys

PLACE = ("rail", "network", "asset", "payer", "destination")
MEMBERS = {*PLACE, "relation", "amount", "finality"}
LEVELS = ("processed", "confirmed", "finalized")
WORTH = ("not_final", "no_match", "not_absence", "source_not_named", "another_attempt")
AMOUNT = re.compile("[1-9][0-9]*")


def text(v):
    """A text with something in it and no unpaired surrogate."""
    return isinstance(v, str) and v != "" and not re.search("[\ud800-\udfff]", v)


def height(v):
    whole = (isinstance(v, int) and not isinstance(v, bool)) or (isinstance(v, float) and v.is_integer())
    return whole and 0 <= v <= 2 ** 53 - 1


def clear(effect):
    return (isinstance(effect, dict) and effect.keys() == MEMBERS and all(text(v) for v in effect.values())
            and effect["relation"] in ("exact", "minimum") and effect["finality"] in LEVELS
            and AMOUNT.fullmatch(effect["amount"]) is not None)


def digest(effect):
    """RFC 8785 of an object whose names are ASCII and whose values are text."""
    return hashlib.sha256(json.dumps(effect, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def fits(amount, effect):
    if not isinstance(amount, str) or not AMOUNT.fullmatch(amount):
        return False
    paid, wanted = (len(amount), amount), (len(effect["amount"]), effect["amount"])   # digits of any length, compared as numbers
    return paid == wanted if effect["relation"] == "exact" else paid >= wanted


def worth(answer, attempt):
    effect = attempt["effect"]
    if any(answer.get(k) != attempt[k] for k in ("checkout_id", "effect_sha256")):
        return "another_attempt"
    if not text(answer.get("source")) or answer.get("level") not in LEVELS or not height(answer.get("height")):
        return "source_not_named"
    enough = LEVELS.index(answer["level"]) >= LEVELS.index(effect["finality"])
    if answer["said"] == "transfer":
        moved = answer["transfer"]
        if any(moved.get(k) != effect[k] for k in PLACE) or not fits(moved.get("amount"), effect):
            return "no_match"
        return "happened" if enough else "not_final"
    end, start = attempt["last_valid_height"], answer.get("searched_from")
    over = height(end) and answer["height"] > end
    whole = height(start) and height(attempt["made_at_height"]) and start <= attempt["made_at_height"]
    return "cannot_happen" if enough and over and whole else "not_absence"


def judge(case):
    attempt, entry, answers = case["attempt"], case["entry"], case["answers"]
    if not isinstance(answers, list) or any(a["said"] not in ("transfer", "nothing") for a in answers):
        raise ValueError("not a case")
    if not clear(attempt["effect"]):
        return "unknown", "effect_unclear"
    if not digest(attempt["effect"]) == attempt["effect_sha256"] == entry["effect_sha256"]:
        return "unknown", "effect_changed"
    if entry["checkout_id"] != attempt["checkout_id"] or entry["key"] != attempt["key"]:
        return "unknown", "another_attempt"
    found = {worth(a, attempt) for a in answers}
    if {"happened", "cannot_happen"} <= found:
        return "unknown", "sources_disagree"
    if "happened" in found:
        return "settled", "matching_transfer"
    if "cannot_happen" in found:
        return "not_settled", "nothing_can_come"
    return "unknown", next((w for w in WORTH if w in found), "no_answer")


def read(case):
    state, because = judge(case)
    refusal, attempt = case["refusal"], case["attempt"]
    same = refusal is not None and all(refusal[k] == attempt[k] for k in ("checkout_id", "key", "effect_sha256"))
    return {"state": state, "because": because,
            "refusal": "none" if refusal is None else "this_attempt" if same else "another_attempt"}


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
