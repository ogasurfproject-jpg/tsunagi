"""A reader for order-forgotten-key-v0 (SPEC.md beside this file). Python 3.9+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import datetime
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-forgotten-key-v0 "
FORM = "%Y-%m-%dT%H:%M:%SZ"
TIME = re.compile(r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", re.ASCII)
LONGEST = 100 * 366 * 86400


def moment(v):
    """The time v names, or None when v is not a time of SPEC.md's form."""
    if not isinstance(v, str) or not TIME.fullmatch(v):
        return None
    try:
        return datetime.datetime.strptime(v, FORM)
    except ValueError:
        return None


def text(a, b):
    """Ids, keys and digests are text: a value that is not text equals nothing."""
    return isinstance(a, str) and isinstance(b, str) and a == b


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def signed(item, store, kind):
    """The payload, when the store's key signed it as a payload of this kind; otherwise None."""
    try:
        p, sig = item["payload"], item["sig_hex"]
        if not text(p["type"], kind) or not text(p["kid"], store["kid"]) or not re.fullmatch(r"[0-9a-f]{128}", sig):
            return None
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(store["ed25519_public_hex"]))
        key.verify(bytes.fromhex(sig), (PREFIX + kind + "\n").encode("utf-8") + canon(p))
        return p
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


def kept(case, first):
    """Whether the store still remembers, now, a key that first left the agent at `first`."""
    n, now = case.get("key_kept_seconds"), moment(case.get("now"))
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n != n or not 0 < n <= LONGEST or n != int(n) or now is None:
        return False
    return (now - first).total_seconds() < n


def read(case):
    ap, store = case["approval"], case["store_key"]
    if not all(isinstance(a.get("order_key"), str) for a in case["attempts"]):
        raise ValueError("an attempt has no order key")
    keys = [a["order_key"] for a in case["attempts"]]
    left = {}   # order key -> (first, last) time an attempt with it left the agent, as text
    for a in case["attempts"]:
        if a.get("transport") in ("sent", "timeout"):
            if moment(a.get("sent_at")) is None:
                raise ValueError("an attempt that left the agent has no time")
            lo, hi = left.get(a["order_key"], (a["sent_at"], a["sent_at"]))
            left[a["order_key"]] = (min(lo, a["sent_at"]), max(hi, a["sent_at"]))
    orders, none = set(), set()
    for r in case["receipts"]:
        p = signed(r, store, "receipt")
        if p and any(text(p.get("order_key"), k) for k in keys) and text(p.get("checkout_id"), ap["checkout_id"]) \
                and text(p.get("items_digest"), ap["items_digest"]) and isinstance(p.get("order_id"), str):
            orders.add(p["order_id"])
    for item in case["lookups"]:
        p = signed(item, store, "lookup")
        if not p or not isinstance(p.get("value"), str) or not isinstance(p.get("order_ids"), list):
            continue
        if p.get("by") == "order_key" and p["value"] in keys:
            about = {p["value"]}
        elif p.get("by") == "checkout_id" and text(p["value"], ap["checkout_id"]):
            about = set(left)
        else:
            continue
        ids = p["order_ids"]
        if p.get("found") is True and ids and all(isinstance(i, str) for i in ids):
            orders.update(ids)
        elif p.get("found") is False and not ids and moment(p.get("as_of")) and moment(p.get("kept_from")):
            for k in about & set(left):
                if p["kept_from"] <= left[k][0] and left[k][1] < p["as_of"]:
                    none.add(k)
    if orders:
        return {"state": "placed" if len(orders) == 1 else "duplicate", "orders": len(orders), "resend": "no"}
    if set(left) <= none:
        return {"state": "not_placed", "orders": 0, "resend": "same_key"}
    safe = len(left) == 1 and all(kept(case, moment(first)) for first, _ in left.values())
    return {"state": "unknown", "orders": None, "resend": "same_key" if safe else "wait"}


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
