"""Builds tools/tsunagi/expected/order-forgotten-key-v0.json, the corpus described in SPEC.md beside this file.

The keys are made from fixed seeds, so the file comes out byte for byte the same on every run. They are test keys and sign
nothing outside this corpus. The expected answers are written here by hand, case by case, from SPEC.md; no reader computes
them.

    python3 tools/order_forgotten_key/build_corpus.py          writes the corpus
    python3 tools/order_forgotten_key/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-forgotten-key-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")
STORE = Ed25519PrivateKey.from_private_bytes(hashlib.sha256((NAME + " test key store").encode()).digest())
OTHER = Ed25519PrivateKey.from_private_bytes(hashlib.sha256((NAME + " test key other").encode()).digest())
KID = "store-1"   # the other key claims the store's kid; only the key tells them apart
ITEMS = "sha256:" + hashlib.sha256(b"1 margherita pizza, 1 cola, deliver to table 4").hexdigest()
K1, K2, CHECKOUT = "ok-7f3a91c2", "ok-c84e0d55", "co-52b1"
DAY = 86400   # how long this store says it remembers a key


def signed(payload, key=STORE):
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"payload": payload, "sig_hex": key.sign(("%s %s\n%s" % (NAME, payload["type"], text)).encode("utf-8")).hex()}


def receipt(key, order_id, at, checkout=CHECKOUT):
    return signed({"type": "receipt", "kid": KID, "order_key": key, "checkout_id": checkout, "order_id": order_id,
                   "items_digest": ITEMS, "accepted_at": at})


def lookup(by, value, ids, as_of, kept_from, key=STORE):
    return signed({"type": "lookup", "kid": KID, "by": by, "value": value, "found": bool(ids), "order_ids": ids,
                   "as_of": as_of, "kept_from": kept_from}, key)


def case(now, attempts, receipts=(), lookups=(), kept=DAY):
    public = STORE.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return {"approval": {"approval_id": "ap-2026-12-26-001", "order_key": K1, "checkout_id": CHECKOUT, "items_digest": ITEMS},
            "store_key": {"kid": KID, "ed25519_public_hex": public}, "key_kept_seconds": kept, "now": now,
            "attempts": [{"order_key": k, "sent_at": at, "transport": how} for k, at, how in attempts],
            "receipts": list(receipts), "lookups": list(lookups)}


PLACED = {"state": "placed", "orders": 1, "resend": "no"}
TWO = {"state": "duplicate", "orders": 2, "resend": "no"}
NONE = {"state": "not_placed", "orders": 0, "resend": "same_key"}
ASK = {"state": "unknown", "orders": None, "resend": "same_key"}
WAIT = {"state": "unknown", "orders": None, "resend": "wait"}


def cases():
    T0, T2, T3 = "2026-12-26T09:00:00Z", "2026-12-26T09:02:00Z", "2026-12-26T09:03:00Z"
    T5, T10, T11 = "2026-12-26T09:05:00Z", "2026-12-26T09:10:00Z", "2026-12-26T09:11:00Z"
    BEFORE = "2026-12-01T00:00:00Z"                                    # a memory that reaches back before the order
    LATE, LATE1 = "2026-12-27T11:00:00Z", "2026-12-27T11:01:00Z"       # 26 hours after T0
    DAY_AGO, SIX_AGO = "2026-12-26T11:00:00Z", "2026-12-27T05:00:00Z"  # one day and six hours before LATE
    lost = [(K1, T0, "timeout")]
    key, co = "order_key", "checkout_id"
    gone = lookup(key, K1, [], LATE, DAY_AGO)
    return [
        ("FK-01-remembers", "The store says not found, and its memory reaches back before the order.",
         case(T3, lost, lookups=[lookup(key, K1, [], T2, BEFORE)]), NONE),
        ("FK-02-forgot", "A day later the store says not found, but it only remembers the last 24 hours.",
         case(LATE1, lost, lookups=[gone]), WAIT),
        ("FK-03-does-not-say", "The store says not found and does not say how far back it remembers.",
         case(T3, lost, lookups=[lookup(key, K1, [], T2, None)]), ASK),
        ("FK-04-lost-key-kept", "No answer came back. The store still remembers the key, so the same request is safe.",
         case(T3, lost), ASK),
        ("FK-05-lost-key-forgotten", "No answer came back, and the store no longer remembers the key.",
         case(LATE1, lost), WAIT),
        ("FK-06-found-by-checkout", "The key is forgotten. Asked for the checkout, the store finds the order.",
         case(LATE1, lost, lookups=[gone, lookup(co, CHECKOUT, ["o-1001"], LATE, BEFORE)]), PLACED),
        ("FK-07-none-by-checkout", "The key is forgotten. Asked for the checkout, the store remembers it and has no order.",
         case(LATE1, lost, lookups=[gone, lookup(co, CHECKOUT, [], LATE, BEFORE)]), NONE),
        ("FK-08-both-forgotten", "The key is forgotten, and so is the checkout, which the store kept for six hours.",
         case(LATE1, lost, lookups=[gone, lookup(co, CHECKOUT, [], LATE, SIX_AGO)]), WAIT),
        ("FK-09-late-receipt", "Both are forgotten, but the store's own message about the order arrived in the meantime.",
         case(LATE1, lost, [receipt(K1, "o-1001", T0)], [gone, lookup(co, CHECKOUT, [], LATE, SIX_AGO)]), PLACED),
        ("FK-10-never-said-how-long", "No answer came back, and the store has never said how long it remembers a key.",
         case(T3, lost, kept=None), WAIT),
        ("FK-11-two-keys-lost", "Sent under two keys, and neither got an answer. Either may be an order already.",
         case(T3, lost + [(K2, T2, "timeout")]), WAIT),
        ("FK-12-one-of-two-keys", "Sent under two keys. The store's not found speaks for the second one only.",
         case(T10, lost + [(K2, T2, "timeout")], lookups=[lookup(key, K2, [], T5, BEFORE)]), WAIT),
        ("FK-13-two-keys-one-checkout", "Sent under two keys. The store has no order for the checkout they share.",
         case(T10, lost + [(K2, T2, "timeout")], lookups=[lookup(co, CHECKOUT, [], T5, BEFORE)]), NONE),
        ("FK-14-two-keys-two-orders", "Sent under two keys. The store has two orders for one checkout.",
         case(T10, lost + [(K2, T2, "timeout")], lookups=[lookup(co, CHECKOUT, ["o-1001", "o-1002"], T5, BEFORE)]), TWO),
        ("FK-15-asked-too-early", "The store's not found was made before the last attempt.",
         case(T11, lost + [(K1, T10, "timeout")], lookups=[lookup(key, K1, [], T5, BEFORE)]), ASK),
        ("FK-16-memory-starts-there", "The store's memory starts at the very second of the attempt.",
         case(T3, lost, lookups=[lookup(key, K1, [], T2, T0)]), NONE),
        ("FK-17-last-second", "The store remembers a key for 24 hours, and exactly 24 hours have passed.",
         case("2026-12-27T09:00:00Z", lost), WAIT),
        ("FK-18-same-key-two-orders", "Sent again under the same key 26 hours later: the store had forgotten it and made a second one.",
         case("2026-12-27T11:05:00Z", lost + [(K1, LATE, "sent")], [receipt(K1, "o-1002", LATE)],
              [lookup(co, CHECKOUT, ["o-1001", "o-1002"], LATE1, BEFORE)]), TWO),
        ("FK-19-other-checkout", "The store's not found is about another checkout.",
         case(T3, lost, lookups=[lookup(co, "co-52b2", [], T2, BEFORE)]), ASK),
        ("FK-20-not-the-store", "A not found names the store, but another key signed it.",
         case(LATE1, lost, lookups=[lookup(co, CHECKOUT, [], LATE, BEFORE, OTHER)]), WAIT),
        ("FK-21-forgot-the-first", "Sent twice under one key. The store's memory reaches back to the second attempt only.",
         case(LATE1, lost + [(K1, "2026-12-27T05:00:00Z", "timeout")], lookups=[gone]), WAIT),
        ("FK-22-never-left", "The agent's own transport says the request never left.",
         case(LATE1, [(K1, T0, "not_sent")]), NONE),
        ("FK-23-found-earlier", "The store found the order once. Then the agent sent again and got no answer.",
         case(T11, lost + [(K1, T10, "timeout")], lookups=[lookup(key, K1, ["o-1001"], T5, BEFORE)]), PLACED),
        ("FK-24-not-a-time", "The store says that it remembers 'always', which is not a time.",
         case(LATE1, lost, lookups=[lookup(key, K1, [], LATE, "always")]), WAIT),
        ("FK-25-receipt-for-another", "A receipt under the same key names another checkout.",
         case(T3, lost, [receipt(K1, "o-1001", T0, "co-52b2")]), ASK),
        ("FK-26-counts-from-the-first", "Sent twice under one key. The first attempt is more than 24 hours old, the second is not.",
         case("2026-12-27T10:00:00Z", lost + [(K1, DAY_AGO, "timeout")]), WAIT),
    ]


def build():
    out = {"schema": "hs-tsunagi-forgotten-key-corpus-v0", "corpus": NAME, "spec": "tools/order_forgotten_key/SPEC.md",
           "keys": "test keys made from fixed seeds in tools/order_forgotten_key/build_corpus.py; they sign nothing else",
           "cases": [{"name": n, "about": a, "case": c, "want": w} for n, a, c, w in cases()]}
    return (json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


if __name__ == "__main__":
    data = build()
    if "--check" in sys.argv[1:]:
        same = os.path.exists(OUT) and open(OUT, "rb").read() == data
        print("%s: %s" % (NAME, "unchanged" if same else "DIFFERS"))
        sys.exit(0 if same else 1)
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s sha256 %s" % (os.path.relpath(OUT), hashlib.sha256(data).hexdigest()))
