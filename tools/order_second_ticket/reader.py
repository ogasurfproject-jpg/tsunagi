"""A reader for order-second-ticket-v0 (SPEC.md beside this file). Python 3.9+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import datetime
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-second-ticket-v0 "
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


def text(a, b):
    """Keys, names and digests are text: a value that is not text equals nothing."""
    return isinstance(a, str) and isinstance(b, str) and a == b


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def signed(item, by, kind):
    """The payload, when `by` signed it as `kind`; otherwise None."""
    try:
        p, sig = item["payload"], item["sig_hex"]
        if p["type"] != kind or not text(p["kid"], by["kid"]) or not re.fullmatch(r"[0-9a-f]{128}", sig):
            return None
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(by["ed25519_public_hex"]))
        key.verify(bytes.fromhex(sig), (PREFIX + kind + "\n").encode("utf-8") + canon(p))
        return p
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


def approvals(case):
    """name -> the approval that counts under it. Two different ones under one name leave none."""
    seen = {}
    for item in case["approvals"]:
        p = signed(item, case["customer_key"], "approval")
        if p and isinstance(p.get("approval_id"), str) and isinstance(p.get("items_digest"), str) \
                and whole(p.get("orders"), 1) and whole(p.get("limit")):
            seen.setdefault(p["approval_id"], {})[canon(p)] = p
    return {n: list(ps.values())[0] for n, ps in seen.items() if len(ps) == 1}


def fits(approval, ticket, before):
    """Why this approval has no room for the ticket, or None when it has."""
    under = [t["amount"] for t in before if text(t["approval_id"], approval["approval_id"])]
    if not text(approval["items_digest"], ticket["items_digest"]):
        return "other_items"
    if len(under) >= approval["orders"]:
        return "approval_used"
    return "over_limit" if sum(under) + ticket["amount"] > approval["limit"] else None


def seen_all(case, known, ticket):
    p = signed(case["approval_list"], case["customer_key"], "approval_list")
    if not p:
        return False
    as_of, at = moment(p.get("as_of")), moment(ticket["accepted_at"])
    return as_of is not None and at is not None and as_of >= at and whole(p.get("count")) and p["count"] == len(known)


def decide(case):
    *before, ticket = case["tickets"]
    known = approvals(case)
    same = [t for t in before if text(t["request_key"], ticket["request_key"])]
    if same:
        one = text(same[0]["items_digest"], ticket["items_digest"]) and same[0]["amount"] == ticket["amount"] and (
            ticket["approval_id"] is None or text(same[0]["approval_id"], ticket["approval_id"]))
        return ("stop", "same_request") if one else ("hold", "key_reused")
    named = known.get(ticket["approval_id"]) if isinstance(ticket["approval_id"], str) else None
    if named:
        why = fits(named, ticket, before)
        return ("make", "approved") if why is None else ("hold" if why == "other_items" else "stop", why)
    if seen_all(case, known, ticket):
        left = any(fits(p, ticket, before) is None for p in known.values())
        return ("hold", "which_approval") if left else ("stop", "no_approval")
    return "hold", "not_known"


def read(case):
    if not case["tickets"] or not all(whole(x["amount"]) for x in case["tickets"] + case["payments"]["charges"]):
        raise ValueError("not a case")
    batch, because = decide(case)
    if batch == "hold":
        return {"batch": batch, "because": because, "orders": None, "give_back": None}
    made = case["tickets"] if batch == "make" else case["tickets"][:-1]
    pay, back = case["payments"], None
    if pay["whole"] is True and all(c["state"] in ("captured", "reversed") for c in pay["charges"]):
        back = max(0, int(sum(c["amount"] for c in pay["charges"] if c["state"] == "captured") - sum(t["amount"] for t in made)))
    return {"batch": batch, "because": because, "orders": len(made), "give_back": back}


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
