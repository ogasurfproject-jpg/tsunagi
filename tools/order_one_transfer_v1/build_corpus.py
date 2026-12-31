"""Builds tools/tsunagi/expected/order-one-transfer-v1.json, the corpus described in SPEC.md beside this file.

The first 54 cases are those of order-one-transfer-v0 in the new form: every claim says the terms of the order it names. The others
are new. Their expected answers are written here by hand from SPEC.md. Nothing in a case is a real address, order or transaction.

    python3 tools/order_one_transfer_v1/build_corpus.py          writes the corpus
    python3 tools/order_one_transfer_v1/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-one-transfer-v1"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")
_spec = importlib.util.spec_from_file_location("one_transfer_v0", os.path.join(HERE, "..", "order_one_transfer", "build_corpus.py"))
v0 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v0)

MINIMUM, sha, saw, without = v0.MINIMUM, v0.sha, v0.saw, v0.without
OLD = MINIMUM                              # at least 10
NEW = dict(MINIMUM, amount="12")           # the same checkout, later: at least 12
MORE = dict(MINIMUM, amount="100")         # or at least 100


def order(name, effect=MINIMUM):
    return {"checkout_id": name, "effect": effect, "effect_sha256": sha(effect)}


def ref(name, effect=MINIMUM):
    return {"checkout_id": name, "effect_sha256": sha(effect)}


def kept(name, effect=MINIMUM, tx="tx-1", index=0, **other):
    """effect None: the entry does not say the terms. name None: it does not say the checkout."""
    whose = {k: v for k, v in (("checkout_id", name), ("effect_sha256", effect and sha(effect))) if v is not None}
    return dict({**whose, "rail": "token-transfer", "network": "chain-a", "tx": tx, "index": index}, **other)


def says(name, effect=MINIMUM, tx="tx-1", index=0, by="memo signed by the payer", **other):
    return dict({**kept(name, effect, tx, index), "said_by": by}, **other)


A, B, A_OLD, A_NEW, A_MORE = order("order-A"), order("order-B"), order("order-A", OLD), order("order-A", NEW), order("order-A", MORE)


def case(*seen, ask, orders, belongs=(), keep=()):
    return {"order": ask, "orders": list(orders), "seen": list(seen), "belongs": list(belongs), "kept": list(keep)}


def settled(because="said_so", rail="token-transfer", network="chain-a", tx="tx-1", index=0, extra=0):
    return {"state": "settled", "because": because, "rail": rail, "network": network, "tx": tx, "index": index, "extra": extra}


def unknown(because):
    return {"state": "unknown", "because": because, "rail": None, "network": None, "tx": None, "index": None, "extra": 0}


def carried(name, about, c, want):
    """A v0 case in the v1 form: a claim names the terms of the order it names, and the answer names the transfer in four fields."""
    terms = {o["checkout_id"]: o["effect_sha256"] for o in c["orders"]}
    named = lambda x: dict(x, effect_sha256=terms.get(x["checkout_id"], sha(MINIMUM)))
    new = dict(c, order={"checkout_id": c["order"], "effect_sha256": terms[c["order"]]},
               belongs=[named(b) for b in c["belongs"]], kept=[named(k) for k in c["kept"]])
    if want["by"] is None:
        return name, about, new, unknown(want["because"])
    rail, network, tx, index = want["by"].split(" ")   # none of the four holds a space in v0
    return name, about, new, settled(want["because"], rail, network, tx, int(index), want["extra"])


def new_cases():
    old, new, more = ref("order-A", OLD), ref("order-A", NEW), ref("order-A", MORE)
    return [
        # the same checkout under other terms (the first point fed8eb-arch made after running v0)
        ("OT-55-kept-and-then-the-amount-changed", "It was settled when the order expected at least 10. Now it expects at least 100. A new process has only the note.",
         case(ask=more, orders=(A_MORE,), keep=[kept("order-A", OLD)]), unknown("other_terms")),
        ("OT-56-kept-asked-about-the-terms-of-then", "The same note, asked about the terms it was settled under.",
         case(ask=old, orders=(A_OLD, A_MORE), keep=[kept("order-A", OLD)]), settled("kept")),
        ("OT-57-it-would-fit-the-new-terms-too", "The order now expects at least 12, and the transfer is of 12. It was spent on the terms of then.",
         case(saw(), ask=new, orders=(A_OLD, A_NEW), keep=[kept("order-A", OLD)]), unknown("other_terms")),
        ("OT-58-it-does-not-fit-the-new-terms", "The order now expects at least 100. That the 12 were spent before is the first thing to know.",
         case(saw(), ask=more, orders=(A_OLD, A_MORE), keep=[kept("order-A", OLD)]), unknown("other_terms")),
        ("OT-59-memo-for-the-terms-of-then", "The memo names the first order under the earlier terms.",
         case(saw(), ask=new, orders=(A_NEW,), belongs=[says("order-A", OLD)]), unknown("other_terms")),
        ("OT-60-memo-says-old-store-says-new-ask-new", "The memo names the earlier terms, the store the new ones.",
         case(saw(), ask=new, orders=(A_OLD, A_NEW), belongs=[says("order-A", OLD), says("order-A", NEW, by="the store")]), unknown("contested")),
        ("OT-61-memo-says-old-store-says-new-ask-old", "The same, asked about the earlier terms.",
         case(saw(), ask=old, orders=(A_OLD, A_NEW), belongs=[says("order-A", OLD), says("order-A", NEW, by="the store")]), unknown("contested")),
        ("OT-62-kept-under-both-terms", "The note settles one transfer twice, under the earlier terms and under the new ones.",
         case(ask=new, orders=(A_NEW,), keep=[kept("order-A", OLD), kept("order-A", NEW)]), unknown("contested")),
        ("OT-63-paid-again-under-the-new-terms", "One transfer was spent on the earlier terms, a second one is for the new terms. The first is not extra.",
         case(saw(), saw("tx-2"), ask=new, orders=(A_OLD, A_NEW), keep=[kept("order-A", OLD)], belongs=[says("order-A", NEW, "tx-2")]), settled(tx="tx-2")),
        ("OT-64-another-checkout-under-the-same-terms", "The second order has the very same terms. The digest alone does not say which order it is.",
         case(saw(), ask=ref("order-B"), orders=(A, B), keep=[kept("order-A")]), unknown("another_order")),
        ("OT-65-the-digest-in-capital-letters", "The note writes the digest in capital letters. It is not the digest of these terms.",
         case(saw(), ask=old, orders=(A_OLD,), keep=[dict(kept("order-A"), effect_sha256=sha(OLD).upper())]), unknown("other_terms")),
        # a claim that does not say the terms
        ("OT-66-memo-without-terms", "The memo names the first order and not its terms.",
         case(saw(), ask=old, orders=(A_OLD, A_NEW), belongs=[says("order-A", None)]), unknown("terms_not_said")),
        ("OT-67-memo-without-terms-and-one-version-known", "The same, and only one version of the order is known here. There may be others.",
         case(saw(), ask=old, orders=(A_OLD,), belongs=[says("order-A", None)]), unknown("terms_not_said")),
        ("OT-68-memo-without-terms-and-the-store-says-them", "The store says for which terms it is. The memo does not disagree.",
         case(saw(), ask=new, orders=(A_OLD, A_NEW), belongs=[says("order-A", None), says("order-A", NEW, by="the store")]), settled()),
        ("OT-69-memo-without-terms-and-a-note-with-them", "It was kept under these terms, and the memo names only the checkout.",
         case(ask=old, orders=(A_OLD,), belongs=[says("order-A", None)], keep=[kept("order-A", OLD)]), settled("kept")),
        ("OT-70-a-note-in-the-form-of-v0", "The note is an old one, without the terms.",
         case(ask=old, orders=(A_OLD,), keep=[kept("order-A", None)]), unknown("terms_not_said")),
        ("OT-71-terms-that-are-an-empty-text", "The terms are there and empty.",
         case(saw(), ask=old, orders=(A_OLD,), keep=[dict(kept("order-A"), effect_sha256="")]), unknown("terms_not_said")),
        ("OT-72-no-terms-and-another-order-ask-A", "The memo names the first order without terms, the store names the second.",
         case(saw(), ask=ref("order-A"), orders=(A, B), belongs=[says("order-A", None), says("order-B", by="the store")]), unknown("terms_not_said")),
        ("OT-73-no-terms-and-another-order-ask-B", "The same, asked about the second order.",
         case(saw(), ask=ref("order-B"), orders=(A, B), belongs=[says("order-A", None), says("order-B", by="the store")]), unknown("contested")),
        # a note that does not say for which checkout the transfer was spent
        ("OT-74-spent-and-nobody-knows-on-what", "The note says that the transfer was spent, and not on which order.",
         case(saw(), ask=ref("order-A"), orders=(A, B), keep=[kept(None)]), unknown("another_order")),
        ("OT-75-spent-on-what-and-a-memo-for-A", "The same note, and a memo names the first order.",
         case(saw(), ask=ref("order-A"), orders=(A, B), keep=[kept(None)], belongs=[says("order-A")]), unknown("contested")),
        ("OT-76-a-memo-without-a-checkout", "Somebody says something about the transfer and names no order. That is no claim.",
         case(saw(), ask=ref("order-A"), orders=(A, B), belongs=[says("order-A"), says(None)]), settled()),
        # four fields, not one text (the second point fed8eb-arch made after running v0)
        ("OT-77-a-space-in-the-rail", "Two transfers whose four parts, written with spaces between them, are the same text. Asked about the first.",
         case(saw(rail="card push", network="north"), saw(rail="card", network="push north"), ask=ref("order-A", dict(MINIMUM, rail="card push", network="north")),
              orders=(order("order-A", dict(MINIMUM, rail="card push", network="north")), order("order-B", dict(MINIMUM, rail="card", network="push north"))),
              belongs=[says("order-A", dict(MINIMUM, rail="card push", network="north"), rail="card push", network="north"),
                       says("order-B", dict(MINIMUM, rail="card", network="push north"), rail="card", network="push north")]),
         settled(rail="card push", network="north")),
        ("OT-78-a-space-in-the-network", "The same, asked about the second.",
         case(saw(rail="card push", network="north"), saw(rail="card", network="push north"), ask=ref("order-B", dict(MINIMUM, rail="card", network="push north")),
              orders=(order("order-A", dict(MINIMUM, rail="card push", network="north")), order("order-B", dict(MINIMUM, rail="card", network="push north"))),
              belongs=[says("order-A", dict(MINIMUM, rail="card push", network="north"), rail="card push", network="north"),
                       says("order-B", dict(MINIMUM, rail="card", network="push north"), rail="card", network="push north")]),
         settled(rail="card", network="push north")),
    ]


def cases():
    return [carried(*c) for c in v0.cases()] + new_cases()


def build():
    out = {"schema": "hs-tsunagi-one-transfer-corpus-v1", "corpus": NAME, "spec": "tools/order_one_transfer_v1/SPEC.md",
           "from": "the question is fed8eb-arch's, in aaif/wg-agentic-commerce#17, and so are the two points that v1 closes",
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
