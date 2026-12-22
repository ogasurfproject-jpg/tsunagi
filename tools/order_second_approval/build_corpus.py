"""Builds tools/tsunagi/expected/order-second-approval-v0.json, the corpus described in SPEC.md beside this file.

The store's test key and the way a receipt and a lookup answer are signed are order-lost-ack-v0's (build_corpus.py in
tools/order_lost_ack), so a reader of that corpus can be used for the first approval. The expected answers are written
here by hand, case by case, from SPEC.md; no reader computes them.

    python3 tools/order_second_approval/build_corpus.py          writes the corpus
    python3 tools/order_second_approval/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tsunagi", "expected", "order-second-approval-v0.json")
_s = importlib.util.spec_from_file_location("order_lost_ack_build", os.path.join(HERE, "..", "order_lost_ack", "build_corpus.py"))
LA = importlib.util.module_from_spec(_s)
_s.loader.exec_module(LA)

TWO = "sha256:" + hashlib.sha256(b"2 large pepperoni pizzas, deliver to the front door").hexdigest()
OTHER = "sha256:" + hashlib.sha256(b"2 large mushroom pizzas, deliver to the front door").hexdigest()
K1, K2 = "ok-51d0e6aa", "ok-9b27c3f4"
T0, T1, T2, T3 = "2026-12-20T18:00:00Z", "2026-12-20T18:00:40Z", "2026-12-20T18:20:00Z", "2026-12-20T18:25:00Z"


def first(transport, receipts=(), lookups=()):
    return {"approval": {"approval_id": "ap-2026-12-20-001", "order_key": K1, "items_digest": TWO},
            "attempts": [{"order_key": K1, "sent_at": T0, "transport": transport}],
            "receipts": list(receipts), "lookups": list(lookups)}


def second(told, key=K2, items=TWO):
    return {"approval_id": "ap-2026-12-20-002", "order_key": key, "items_digest": items, "approved_at": T3,
            "told_before": told}


def case(f, s):
    return {"store_key": {"kid": LA.STORE_KID, "ed25519_public_hex": LA.pub_hex(LA.STORE)}, "first": f, "second": s}


def found():
    return LA.signed(LA.lookup(K1, True, ["o-2001"], T2))


def cases():
    lost = lambda: first("timeout", lookups=[found()])   # noqa: E731  the confirmation was lost; the store has the order
    return [
        ("NS-01-thinks-it-failed",
         "Nathan Strickland's first night. The agent told him nothing had been ordered, so he orders the same two pizzas "
         "again. The store has the first order.",
         case(lost(), second("not_placed")), {"first_state": "placed", "second": "ask_customer", "orders": 1}),
        ("NS-02-brother-came",
         "Nathan Strickland's second night. He knows the first order is in, his brother has arrived with his kids, and he "
         "wants the same two pizzas again. Everything but what he had been told is the same as in NS-01.",
         case(lost(), second("placed")), {"first_state": "placed", "second": "send", "orders": 2}),
        ("SA-03-still-checking", "The agent does not know yet whether the first order exists, and has said so.",
         case(first("timeout"), second("checking")), {"first_state": "unknown", "second": "lookup_first", "orders": None}),
        ("SA-04-told-nothing", "The store's receipt came back, but nobody told the customer before he ordered again.",
         case(first("sent", [LA.signed(LA.receipt(K1, "o-2001", T1, TWO))]), second("nothing")),
         {"first_state": "placed", "second": "ask_customer", "orders": 1}),
        ("SA-05-really-not-there", "The store says it never accepted the first order, and the customer was told so.",
         case(first("timeout", lookups=[LA.signed(LA.lookup(K1, False, [], T2))]), second("not_placed")),
         {"first_state": "not_placed", "second": "send", "orders": 1}),
        ("SA-06-brother-same-key", "The brother's order again, but under the first order's key, as when a key is made from "
         "the items. The store would take it for the first order.",
         case(lost(), second("placed", key=K1)), {"first_state": "placed", "second": "new_key_first", "orders": 1}),
        ("SA-07-forged-receipt", "The customer was told the first order was in, on a receipt the store did not sign.",
         case(first("timeout", [LA.forged(LA.receipt(K1, "o-2001", T1, TWO))]), second("placed")),
         {"first_state": "unknown", "second": "lookup_first", "orders": None}),
        ("SA-08-other-pizzas", "The first night again, but he asks for other pizzas this time. The first order is still in.",
         case(lost(), second("not_placed", items=OTHER)), {"first_state": "placed", "second": "ask_customer", "orders": 1}),
    ]


def build():
    out = {"schema": "hs-tsunagi-second-approval-corpus-v0", "corpus": "order-second-approval-v0",
           "spec": "tools/order_second_approval/SPEC.md",
           "keys": "the test keys of order-lost-ack-v0 (tools/order_lost_ack/build_corpus.py); they sign nothing else",
           "cases": [{"name": n, "about": a, "case": c, "want": w} for n, a, c, w in cases()]}
    return (json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


if __name__ == "__main__":
    data = build()
    if "--check" in sys.argv[1:]:
        same = os.path.exists(OUT) and open(OUT, "rb").read() == data
        print("order-second-approval-v0: %s" % ("unchanged" if same else "DIFFERS"))
        sys.exit(0 if same else 1)
    with open(OUT, "wb") as f:
        f.write(data)
    print("wrote %s sha256 %s" % (os.path.relpath(OUT), hashlib.sha256(data).hexdigest()))
