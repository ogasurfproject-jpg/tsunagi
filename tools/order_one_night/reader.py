"""A reader for order-one-night-v0 (SPEC.md beside this file). Python 3.9+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import datetime
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-one-night-v0 "
FORM = "%Y-%m-%dT%H:%M:%SZ"
TIME = re.compile(r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", re.ASCII)
MOST = 2 ** 53 - 1


def moment(v):
    """The time v names, or None when v is not a time of SPEC.md's form."""
    if not isinstance(v, str) or not TIME.fullmatch(v):
        return None
    try:
        return datetime.datetime.strptime(v, FORM)
    except ValueError:
        return None


def whole(v, least=0):
    return not isinstance(v, bool) and isinstance(v, (int, float)) and v == v and least <= v <= MOST and v == int(v)


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def house_rule(case, opens):
    """The owner's rule, or None when there is none that bound anybody as the doors opened."""
    try:
        p, sig, by = case["rule"]["payload"], case["rule"]["sig_hex"], case["owner_key"]
        if p["type"] != "house_rule" or not isinstance(p["kid"], str) or p["kid"] != by["kid"] or not re.fullmatch(r"[0-9a-f]{128}", sig):
            return None
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(by["ed25519_public_hex"]))
        key.verify(bytes.fromhex(sig), (PREFIX + "house_rule\n").encode("utf-8") + canon(p))
        since = moment(p["since"])
        good = whole(p["customers"], 1) and (p["limit"] is None or whole(p["limit"])) and since is not None and since <= opens
        return p if good else None
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


def tonight(case, opens, closes):
    """(entries that are certain, entries that are doubtful), both of this night."""
    lines = list({canon(e): e for e in case["book"]["entries"]}.values())
    numbers = [e["entry"] for e in lines]
    sure, doubtful = [], []
    for e in lines:
        at = moment(e["at"])
        if at is not None and not opens <= at < closes:
            continue
        good = at is not None and isinstance(e["entry"], str) and numbers.count(e["entry"]) == 1
        (sure if good else doubtful).append(e)
    return sure, doubtful


def ticket_of(case, entry):
    """The one ticket with the entry's number, or None."""
    own = [t for t in case["tickets"] if isinstance(entry["ticket"], str) and t["ticket"] == entry["ticket"]]
    return own[0] if len(own) == 1 else None


def people(case, entries):
    """(known customers, one mark for each customer nobody wrote down) of these entries."""
    known, unknown = set(), set()
    for e in entries:
        t = ticket_of(case, e)
        if t is not None and isinstance(t["customer"], str):
            known.add(t["customer"])
        else:
            unknown.add(("entry", canon(e)) if t is None else ("ticket", t["ticket"]))
    return known, unknown


def in_common(case, complaints):
    own = [ticket_of(case, e) for e in complaints]
    if None in own:
        return None
    others = [t for t in case["tickets"] if not any(t is o for o in own)]
    found = []
    for who in ("taken_by", "baked_by"):
        name = own[0][who]
        if isinstance(name, str) and all(t[who] == name for t in own) \
                and any(isinstance(t[who], str) and t[who] != name for t in others):
            found.append(who)
    return "both" if len(found) == 2 else found[0] if found else None


def shaped(case):
    """night, tickets and book are as SPEC.md writes them, whatever the values are."""
    def has(o, *names):
        return isinstance(o, dict) and all(n in o for n in names)
    return has(case, "night", "tickets", "book") and has(case["night"], "opens_at", "closes_at") \
        and has(case["book"], "whole", "entries") and isinstance(case["tickets"], list) and isinstance(case["book"]["entries"], list) \
        and all(has(t, "ticket", "customer", "taken_by", "baked_by") for t in case["tickets"]) \
        and all(has(e, "entry", "ticket", "at", "why", "amount") and whole(e["amount"]) for e in case["book"]["entries"])


def read(case):
    if not shaped(case):
        raise ValueError("not a case")
    opens, closes = moment(case["night"]["opens_at"]), moment(case["night"]["closes_at"])
    if opens is None or closes is None or opens >= closes:
        raise ValueError("not a night")
    sure, doubtful = tonight(case, opens, closes)
    complaints = [e for e in sure if e["why"] == "complaint"]
    maybe = [e for e in sure if e["why"] not in ("complaint", "treat")] + [e for e in doubtful if e["why"] != "treat"]
    known, unknown = people(case, complaints)
    customers = len(known) or (1 if unknown else 0)
    rule = house_rule(case, opens)
    if rule is None:
        return {"tell": "not_known", "because": "no_rule", "each": "not_known", "customers": customers, "shared": None}
    above = [rule["limit"] is not None and any(e["amount"] > rule["limit"] for e in es) for es in (sure, doubtful)]
    each = "not_allowed" if above[0] else "not_known" if above[1] else "allowed"
    most_known, most_unknown = people(case, complaints + maybe)
    could = case["book"]["whole"] is not True or len(most_known) + len(most_unknown) >= rule["customers"]
    many = customers >= rule["customers"]
    if each == "not_allowed":
        tell, because = "yes", "over_limit"
    elif many:
        tell, because = "yes", "many_customers"
    elif each == "not_known" or could:
        tell, because = "not_known", "not_written_down"
    else:
        tell, because = "no", "few_customers"
    return {"tell": tell, "because": because, "each": each, "customers": customers,
            "shared": in_common(case, complaints) if many else None}


def main(argv):
    if argv[:1] == ["--batch"] and len(argv) == 3:
        with open(argv[1], encoding="utf-8") as f:
            batch = json.load(f)
        out = {}
        for b in batch:
            try:
                out[b["name"]] = read(b["case"])
            except Exception as e:   # one malformed case does not take the others with it
                out[b["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
        with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
            json.dump(out, f, indent=1, sort_keys=True)
        return 0
    if len(argv) == 1:
        with open(argv[0], encoding="utf-8") as f:
            print(json.dumps(read(json.load(f)), sort_keys=True))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
