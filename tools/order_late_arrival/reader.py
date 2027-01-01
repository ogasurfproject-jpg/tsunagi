"""A reader for order-late-arrival-v0 (SPEC.md beside this file). Python 3.9+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import datetime
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-late-arrival-v0 "
FORM = "%Y-%m-%dT%H:%M:%SZ"
TIME = re.compile(r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", re.ASCII)


def is_time(v):
    """Whether v names a second that exists, in SPEC.md's form. Two such texts compare like the times they name."""
    if not isinstance(v, str) or not TIME.fullmatch(v):
        return False
    try:
        return bool(datetime.datetime.strptime(v, FORM))
    except ValueError:
        return False


def text(a, b):
    """Ids, keys and digests are text: a value that is not text equals nothing."""
    return isinstance(a, str) and isinstance(b, str) and a == b


def one_of(v, words):
    return isinstance(v, str) and v in words


def signed(item, by):
    """The payload, when the store signed it; otherwise None."""
    try:
        p, sig = item["payload"], item["sig_hex"]
        if not one_of(p["type"], ("receipt", "lookup", "canceled")) or not text(p["kid"], by["kid"]) or not re.fullmatch(r"[0-9a-f]{128}", sig):
            return None
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(by["ed25519_public_hex"]))
        said = json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        key.verify(bytes.fromhex(sig), (PREFIX + p["type"] + "\n" + said).encode("utf-8"))
        return p
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


def agent(case):
    order, kept = case["order"], case["until_is_kept"]
    if not all(isinstance(v, bool) for v in (kept, case["can_ask"], case["can_cancel"])) or not one_of(case["approval"], ("stands", "withdrawn")):
        raise ValueError("until_is_kept, can_ask or can_cancel is not true or false, or approval is not one of its words")
    ends = []
    for a in case["attempts"]:
        if not one_of(a["transport"], ("sent", "timeout", "not_sent")) or not (a["valid_until"] is None or is_time(a["valid_until"])):
            raise ValueError("an attempt whose transport or valid_until cannot be read")
        if a["transport"] != "not_sent":
            ends.append(a["valid_until"])
    # the last second at which one of these requests can still become an order, or None when there is no such second
    last = max(ends) if ends and kept and None not in ends else None
    accepted, never = False, not ends
    for item in case["answers"]:
        p = signed(item, case["store_key"])
        if not p or not text(p.get("order_key"), order["order_key"]):
            continue
        if p["type"] == "receipt":
            accepted = accepted or text(p.get("items_digest"), order["items_digest"])
        elif p["type"] == "canceled":
            never = True
        elif one_of(p.get("state"), ("accepted",)):
            accepted = True
        elif one_of(p.get("state"), ("none",)) and last is not None and is_time(p.get("as_of")) and p["as_of"] > last:
            never = True
    outcome = "accepted" if accepted else "never" if never else "open"
    if outcome == "accepted":
        step = "tell_bought"
    elif outcome == "never":
        step = "new_order" if case["approval"] == "stands" else "tell_not_bought"
    elif case["approval"] == "stands":
        step = "same_key_only"
    else:
        step = "cancel" if case["can_cancel"] else "ask" if case["can_ask"] else "leave_open"
    return {"outcome": outcome, "final_after": last if outcome == "open" else None, "next": step}


def store(case):
    m, kept = case["message"], case["until_is_kept"]
    if not isinstance(kept, bool) or not isinstance(m["order_key"], str) or not is_time(m["decided_at"]) or not one_of(m["kind"], ("order", "cancel")):
        raise ValueError("not a message this store can decide about")
    if m["kind"] == "order" and not (isinstance(m["items_digest"], str) and (m["valid_until"] is None or is_time(m["valid_until"]))):
        raise ValueError("an order without items, or whose valid_until cannot be read")
    held = [r for r in case["record"] if text(r.get("order_key"), m["order_key"])]
    if len(held) > 1:
        raise ValueError("the record holds the key twice")
    if held:
        state = held[0]["state"]
        outcome = {"accepted": "accepted", "running": "open", "canceled": "never"}[state]
        if m["kind"] == "cancel":
            step = "say_" + state
        elif state == "canceled" or not text(held[0].get("items_digest"), m["items_digest"]):
            step = "refuse"
        else:
            step = "first_answer" if state == "accepted" else "still_running"
    elif m["kind"] == "cancel":
        outcome, step = "never", "close_key"
    else:
        late = kept and m["valid_until"] is not None and m["decided_at"] > m["valid_until"]
        outcome, step = "open", "refuse" if late else "take"
    return {"outcome": outcome, "final_after": None, "next": step}


def read(case):
    return {"agent": agent, "store": store}[case["role"]](case)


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
