"""A reader for order-withdrawn-v0 (SPEC.md beside this file). Python 3.9+, and cryptography for Ed25519.

    python3 reader.py CASE.json                one case, prints its answer
    python3 reader.py --batch IN.json OUT.json  a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}
"""
import datetime
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

PREFIX = "order-withdrawn-v0 "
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


def signed(item, by, kinds):
    """The payload, when `by` signed it as one of `kinds`; otherwise None."""
    try:
        p, sig = item["payload"], item["sig_hex"]
        if p["type"] not in kinds or not text(p["kid"], by["kid"]) or not re.fullmatch(r"[0-9a-f]{128}", sig):
            return None
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(by["ed25519_public_hex"]))
        key.verify(bytes.fromhex(sig), (PREFIX + p["type"] + "\n").encode("utf-8") + canon(p))
        return p
    except (InvalidSignature, KeyError, TypeError, ValueError, AttributeError):
        return None


def seconds(case, name):
    """A declared number of seconds, or None when nothing was declared."""
    n = case[name]
    if n is None:
        return None
    if isinstance(n, bool) or not isinstance(n, (int, float)) or n != n or not 0 <= n <= LONGEST or n != int(n):
        raise ValueError("%s is not a whole number of seconds" % name)
    return int(n)


def approval_at(case, at):
    bound, age, unread, known = seconds(case, "bound_seconds") or 0, seconds(case, "max_age_seconds"), False, False
    for item in case["withdrawals"]:
        p = signed(item, case["customer_key"], ("withdrawal",))
        if not p or not text(p.get("approval_id"), case["approval"]["approval_id"]):
            continue
        said = moment(p.get("withdrawn_at"))
        if said is None:
            unread = True
        elif (at - said).total_seconds() >= bound:
            return "withdrawn"
        else:
            known = True
    if unread or known:
        return "unclear" if unread else "withdrawing"
    return "stands" if nothing_unheard(case, at, bound, age) else "unchecked"


def nothing_unheard(case, at, bound, age):
    """True when no withdrawal that this reader has not heard of can be in effect at `at`: it is the source itself, or the
    source that was declared has signed that there is none, for this approval and for a time that is not too long ago."""
    source, seen = case["withdrawal_source"], case["withdrawals_seen"]
    if text(source, "self"):
        return True
    if not isinstance(source, dict) or not isinstance(seen, dict):
        return False
    p = signed(seen.get("answer"), source, ("withdrawal_list",))
    if not p or not text(p.get("approval_id"), case["approval"]["approval_id"]):
        return False
    if isinstance(p.get("count"), bool) or p.get("count") != 0:   # the source holds one that has not reached this reader
        return False
    as_of, asked = moment(p.get("as_of")), moment(seen.get("asked_at"))
    if as_of is None or asked is None or as_of > asked:   # nobody can answer for a time after the question
        return False
    return (at - as_of).total_seconds() <= (bound if age is None else min(bound, age))


def agent(case):
    ap, now = case["approval"], moment(case["now"])
    if now is None or not isinstance(case["can_ask"], bool) or not any(text(case["told"], w) for w in ("nothing", "open", "settled")):
        raise ValueError("now is not a time, can_ask is not true or false, or told is not one of its words")
    left = []
    for a in case["attempts"]:
        if a.get("transport") in ("sent", "timeout"):
            if moment(a.get("sent_at")) is None:
                raise ValueError("an attempt that left the agent has no time")
            left.append(a["sent_at"])
    last = max(left, default="")
    accepted, none, refused = False, not left, False
    for item in case["answers"]:
        p = signed(item, case["store_key"], ("receipt", "refusal", "lookup"))
        if not p or not text(p.get("order_key"), ap["order_key"]):
            continue
        if p["type"] == "lookup":
            if p.get("found") is True:
                accepted = True
            elif p.get("found") is False and moment(p.get("as_of")) and p["as_of"] > last:
                none = True
        elif not text(p.get("items_digest"), ap["items_digest"]):
            continue
        elif p["type"] == "receipt":
            accepted = True
        elif moment(p.get("refused_at")) and p["refused_at"] >= last:
            refused = True
    outcome = "accepted" if accepted else "not_accepted" if none else "refused" if refused else "unknown"
    state = approval_at(case, now)
    if state == "stands":
        if outcome in ("accepted", "refused"):
            step = "nothing"
        elif outcome == "not_accepted":
            step = "send_same_key"
        else:
            step = "ask_first" if case["can_ask"] else "send_same_key"
    elif state == "unchecked":
        step = "nothing" if outcome in ("accepted", "refused") else "check_approval"
    elif outcome != "unknown":
        step = "nothing" if case["told"] == "settled" else "tell_result"
    elif case["told"] == "open":
        step = "ask" if case["can_ask"] else "nothing"
    else:
        step = "tell_and_ask" if case["can_ask"] else "tell_customer"
    return {"approval": state, "outcome": outcome, "next": step}


def store(case):
    req, at = case["request"], moment(case["request"]["received_at"])
    if at is None or not isinstance(req["order_key"], str) or not isinstance(req["items_digest"], str):
        raise ValueError("the request has no time, no key or no items")
    state = approval_at(case, at)
    known = [r for r in case["record"] if text(r.get("order_key"), req["order_key"])]
    if len(known) > 1:
        raise ValueError("the record holds the key twice")
    if not known:
        step = "take" if state == "stands" else "check_approval" if state == "unchecked" else "refuse"
        return {"approval": state, "outcome": "not_accepted", "next": step}
    outcome = {"accepted": "accepted", "refused": "refused", "running": "unknown"}[known[0]["result"]]
    if not text(known[0].get("items_digest"), req["items_digest"]):
        step = "refuse"
    else:
        step = "still_running" if outcome == "unknown" else "first_answer"
    return {"approval": state, "outcome": outcome, "next": step}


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
