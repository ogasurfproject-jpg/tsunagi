"""Builds tools/tsunagi/expected/order-lost-ack-v0.json, the corpus described in SPEC.md beside this file.

The keys are made from fixed seeds so the file comes out byte for byte the same on every run. They are test keys and sign
nothing outside this corpus. The expected answers are written here by hand, case by case, from SPEC.md; no reader computes
them.

    python3 tools/order_lost_ack/build_corpus.py          writes the corpus
    python3 tools/order_lost_ack/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tsunagi", "expected", "order-lost-ack-v0.json")
PREFIX = "order-lost-ack-v0 "


def key(label):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(("order-lost-ack-v0 test key " + label).encode()).digest())


STORE = key("store")
OTHER = key("other")
STORE_KID, OTHER_KID = "store-1", "store-1"   # the other key claims the store's kid; only the key tells them apart


def pub_hex(k):
    return k.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def canon(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def signed(payload, k=STORE):
    msg = (PREFIX + payload["type"] + "\n").encode("utf-8") + canon(payload)
    return {"payload": payload, "sig_hex": k.sign(msg).hex()}


def forged(payload):
    s = signed(payload)
    b = bytearray(bytes.fromhex(s["sig_hex"]))
    b[0] ^= 1
    s["sig_hex"] = bytes(b).hex()
    return s


ITEMS = "sha256:" + hashlib.sha256(b"1 margherita pizza, 1 cola, deliver to table 4").hexdigest()
K1, K2 = "ok-7f3a91c2", "ok-c84e0d55"


def approval():
    return {"approval_id": "ap-2026-12-19-001", "order_key": K1, "items_digest": ITEMS}


def receipt(order_key, order_id, at, items=ITEMS):
    return {"type": "receipt", "kid": STORE_KID, "order_key": order_key, "order_id": order_id, "items_digest": items,
            "accepted_at": at}


def lookup(order_key, found, ids, as_of, kid=STORE_KID):
    return {"type": "lookup", "kid": kid, "order_key": order_key, "found": found, "order_ids": ids, "as_of": as_of}


def case(attempts, receipts=(), lookups=()):
    return {"approval": approval(), "store_key": {"kid": STORE_KID, "ed25519_public_hex": pub_hex(STORE)},
            "attempts": list(attempts), "receipts": list(receipts), "lookups": list(lookups)}


def att(k, at, transport):
    return {"order_key": k, "sent_at": at, "transport": transport}


PLACED = {"state": "placed", "orders": 1, "may_send": "no", "tell_customer": "placed"}
UNKNOWN = {"state": "unknown", "orders": None, "may_send": "lookup_first", "tell_customer": "checking"}
NOT_PLACED = {"state": "not_placed", "orders": 0, "may_send": "same_key_only", "tell_customer": "not_placed"}


def cases():
    T0, T1, T2, T3 = "2026-12-19T09:00:00Z", "2026-12-19T09:00:30Z", "2026-12-19T09:02:00Z", "2026-12-19T09:05:00Z"
    return [
        ("LA-01-confirmed", "The order went out and the store's receipt came back.",
         case([att(K1, T0, "sent")], [signed(receipt(K1, "o-1001", T1))]), PLACED),
        ("LA-02-lost-confirmation", "The order went out and no answer came back. Nothing says whether it was placed.",
         case([att(K1, T0, "timeout")]), UNKNOWN),
        ("LA-03-lookup-found", "No answer came back; asked afterwards, the store says it accepted the key.",
         case([att(K1, T0, "timeout")], lookups=[signed(lookup(K1, True, ["o-1001"], T2))]), PLACED),
        ("LA-04-lookup-not-found", "No answer came back; asked afterwards, the store says it never accepted the key.",
         case([att(K1, T0, "timeout")], lookups=[signed(lookup(K1, False, [], T2))]), NOT_PLACED),
        ("LA-05-lookup-too-old", "The store's 'not found' was made before the attempt it would speak for.",
         case([att(K1, T1, "timeout")], lookups=[signed(lookup(K1, False, [], T0))]), UNKNOWN),
        ("LA-06-retry-same-key", "Sent again under the same key; the store kept one order and said so twice.",
         case([att(K1, T0, "timeout"), att(K1, T2, "sent")],
              [signed(receipt(K1, "o-1001", T1)), signed(receipt(K1, "o-1001", T1))]), PLACED),
        ("LA-07-retry-new-key", "Sent again under a new key: the store now holds two orders for one approval.",
         case([att(K1, T0, "timeout"), att(K2, T2, "sent")], [signed(receipt(K2, "o-1002", T2))],
              [signed(lookup(K1, True, ["o-1001"], T3))]),
         {"state": "duplicate", "orders": 2, "may_send": "no", "tell_customer": "duplicate"}),
        ("LA-08-forged-receipt", "A receipt arrived, but its signature does not verify under the store's key.",
         case([att(K1, T0, "timeout")], [forged(receipt(K1, "o-1001", T1))]), UNKNOWN),
        ("LA-09-lookup-wrong-key", "A 'not found' answer names the store, but was signed by another key.",
         case([att(K1, T0, "timeout")], lookups=[signed(lookup(K1, False, [], T2), OTHER)]), UNKNOWN),
        ("LA-10-never-left", "The agent's own transport says the request never left.",
         case([att(K1, T0, "not_sent")]), NOT_PLACED),
    ]


def build():
    out = {"schema": "hs-tsunagi-lost-ack-corpus-v0", "corpus": "order-lost-ack-v0", "spec": "tools/order_lost_ack/SPEC.md",
           "keys": "test keys made from fixed seeds in tools/order_lost_ack/build_corpus.py; they sign nothing else",
           "cases": [{"name": n, "about": a, "case": c, "want": w} for n, a, c, w in cases()]}
    return (json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


if __name__ == "__main__":
    data = build()
    if "--check" in sys.argv[1:]:
        same = os.path.exists(OUT) and open(OUT, "rb").read() == data
        print("order-lost-ack-v0: %s" % ("unchanged" if same else "DIFFERS"))
        sys.exit(0 if same else 1)
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s sha256 %s" % (os.path.relpath(OUT), hashlib.sha256(data).hexdigest()))
