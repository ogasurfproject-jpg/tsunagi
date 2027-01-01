"""A reader for order-lost-ack-v0 (SPEC.md beside this file). Python 3.11+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-lost-ack-v0 "
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
ANSWERS = {
    "placed": ("no", "placed"),
    "duplicate": ("no", "duplicate"),
    "not_placed": ("same_key_only", "not_placed"),
    "unknown": ("lookup_first", "checking"),
}


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def verifies(item, store, want_type):
    """True only for a payload of want_type that the store's key signed, with the store's kid."""
    try:
        p = item["payload"]
        if p.get("type") != want_type or p.get("kid") != store["kid"]:
            return False
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(store["ed25519_public_hex"]))
        key.verify(bytes.fromhex(item["sig_hex"]), (PREFIX + want_type + "\n").encode("utf-8") + canon(p))
        return True
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return False


def read(case):
    ap, store = case["approval"], case["store_key"]
    attempts = case.get("attempts", [])
    keys = {a["order_key"] for a in attempts}
    left = {}   # order key -> latest time an attempt with it left the agent
    for a in attempts:
        if a["transport"] in ("sent", "timeout") and TIME.match(a["sent_at"]):
            left[a["order_key"]] = max(left.get(a["order_key"], ""), a["sent_at"])
    orders, not_found = set(), set()
    for r in case.get("receipts", []):
        p = r.get("payload", {})
        if verifies(r, store, "receipt") and p.get("order_key") in keys and p.get("items_digest") == ap["items_digest"] \
                and isinstance(p.get("order_id"), str):
            orders.add(p["order_id"])
    for lk in case.get("lookups", []):
        p = lk.get("payload", {})
        if not verifies(lk, store, "lookup") or p.get("order_key") not in keys:
            continue
        as_of, ids = p.get("as_of"), p.get("order_ids")
        if not isinstance(as_of, str) or not TIME.match(as_of) or not isinstance(ids, list):
            continue
        if as_of <= left.get(p["order_key"], ""):
            continue   # older than an attempt it would have to speak for
        if p.get("found") is True and ids and all(isinstance(i, str) for i in ids):
            orders.update(ids)
        elif p.get("found") is False and ids == []:
            not_found.add(p["order_key"])
    if len(orders) >= 2:
        state = "duplicate"
    elif len(orders) == 1:
        state = "placed"
    elif not left or set(left) <= not_found:
        state = "not_placed"
    else:
        state = "unknown"
    may_send, tell = ANSWERS[state]
    count = {"placed": 1, "duplicate": len(orders), "not_placed": 0, "unknown": None}[state]
    return {"state": state, "orders": count, "may_send": may_send, "tell_customer": tell}


def main(argv):
    if argv[:1] == ["--batch"] and len(argv) == 3:
        batch = json.load(open(argv[1], encoding="utf-8"))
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
        print(json.dumps(read(json.load(open(argv[0], encoding="utf-8"))), sort_keys=True))
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
