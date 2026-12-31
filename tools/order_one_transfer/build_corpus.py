"""Builds tools/tsunagi/expected/order-one-transfer-v0.json, the corpus described in SPEC.md beside this file.

The expected answers are written here by hand from SPEC.md. Nothing in a case is a real address, order or transaction.

    python3 tools/order_one_transfer/build_corpus.py          writes the corpus
    python3 tools/order_one_transfer/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-one-transfer-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")

MINIMUM = {"rail": "token-transfer", "network": "chain-a", "asset": "dollar-token", "payer": "wallet-buyer", "destination": "wallet-store",
           "relation": "minimum", "amount": "10", "finality": "finalized"}
EXACT = dict(MINIMUM, relation="exact", amount="12")
BIG = "340282366920938463463374607431768211455"


def sha(effect):
    return hashlib.sha256(json.dumps(effect, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def order(name, effect=MINIMUM, digest=None):
    return {"checkout_id": name, "effect": effect, "effect_sha256": digest or sha(effect)}


def saw(tx="tx-1", index=0, asked_for="order-A", effect=MINIMUM, **moved):
    t = {"rail": "token-transfer", "network": "chain-a", "asset": "dollar-token", "payer": "wallet-buyer", "destination": "wallet-store",
         "amount": "12", "tx": tx, "index": index}
    return {"checkout_id": asked_for, "effect_sha256": sha(effect), "transfer": dict(t, **moved)}


def kept(name, tx="tx-1", index=0, **other):
    return dict({"checkout_id": name, "rail": "token-transfer", "network": "chain-a", "tx": tx, "index": index}, **other)


def says(name, tx="tx-1", index=0, by="memo signed by the payer", **other):
    return dict(kept(name, tx, index), said_by=by, **other)


A, B = order("order-A"), order("order-B")


def case(*seen, ask="order-A", orders=(A, B), belongs=(), keep=()):
    return {"order": ask, "orders": list(orders), "seen": list(seen), "belongs": list(belongs), "kept": list(keep)}


def without(d, k):
    return {n: v for n, v in d.items() if n != k}


def settled(because="said_so", by="tx-1 0", extra=0, on="token-transfer chain-a "):
    return {"state": "settled", "because": because, "by": on + by, "extra": extra}


def unknown(because):
    return {"state": "unknown", "because": because, "by": None, "extra": 0}


def bare(s, k):
    return dict(s, transfer=without(s["transfer"], k))


def cases():
    both = (saw(), saw(asked_for="order-B"))
    exact = (order("order-A", EXACT), order("order-B", EXACT))
    return [
        # two orders, one transfer
        ("OT-01-fits-both-ask-A", "Two orders expect at least 10 from the same wallet. One transfer of 12 is there. Asked about the first.",
         case(*both), unknown("nobody_said_which")),
        ("OT-02-fits-both-ask-B", "The same, asked about the second.", case(*both, ask="order-B"), unknown("nobody_said_which")),
        ("OT-03-found-while-looking-for-A", "Somebody looked for the first order only and found it. That does not make it the first order's.",
         case(saw()), unknown("nobody_said_which")),
        ("OT-04-found-while-looking-for-the-other", "It was found while looking for the second order. For the first it is as open.",
         case(saw(asked_for="order-B")), unknown("nobody_said_which")),
        ("OT-05-only-one-order-known", "Only one open order is known here. There may be others.", case(saw(), orders=(A,)), unknown("nobody_said_which")),
        ("OT-06-same-amount-to-the-unit", "Both orders expect exactly 12, and one transfer of 12 is there.",
         case(saw(effect=EXACT), saw(asked_for="order-B", effect=EXACT), orders=exact), unknown("nobody_said_which")),
        # somebody said whose it is
        ("OT-07-memo-names-A-ask-A", "The payer's signed memo names the first order.", case(*both, belongs=[says("order-A")]), settled()),
        ("OT-08-memo-names-A-ask-B", "The same memo, asked about the second order.", case(*both, ask="order-B", belongs=[says("order-A")]), unknown("another_order")),
        ("OT-09-memo-names-an-order-not-known-here", "The memo names a third order that is not in the list.",
         case(saw(), belongs=[says("order-C")]), unknown("another_order")),
        ("OT-10-said-twice-the-same", "The memo and the store say the same.", case(saw(), belongs=[says("order-A"), says("order-A", by="the store")]), settled()),
        ("OT-11-said-twice-differently-ask-A", "The memo names the first order, the store the second.",
         case(saw(), belongs=[says("order-A"), says("order-B", by="the store")]), unknown("contested")),
        ("OT-12-said-twice-differently-ask-B", "The same, asked about the second.",
         case(saw(), ask="order-B", belongs=[says("order-A"), says("order-B", by="the store")]), unknown("contested")),
        ("OT-13-two-others-quarrel", "Two other orders claim it. For this one it is another order's in any case.",
         case(saw(), belongs=[says("order-B"), says("order-C")]), unknown("another_order")),
        ("OT-14-nobody-behind-the-claim", "Somebody says whose it is, and it is not written who.", case(saw(), belongs=[says("order-A", by="")]), unknown("nobody_said_which")),
        ("OT-15-a-nameless-claim-does-not-disturb", "The memo names the first order. A claim for the second does not say who makes it.",
         case(saw(), belongs=[says("order-A"), without(says("order-B"), "said_by")]), settled()),
        ("OT-16-said-and-never-seen", "The memo names a transfer that nobody has seen on the chain.", case(belongs=[says("order-A")]), unknown("not_seen")),
        ("OT-17-said-of-another-transfer", "The memo is about another transaction.", case(saw(), belongs=[says("order-A", tx="tx-2")]), unknown("nobody_said_which")),
        # written down earlier
        ("OT-18-kept-for-A-ask-A", "It was settled earlier, and the note is still there.", case(saw(), keep=[kept("order-A")]), settled("kept")),
        ("OT-19-kept-for-A-ask-B", "The transfer was kept for the first order. The second one does not get it again.",
         case(*both, ask="order-B", keep=[kept("order-A")]), unknown("another_order")),
        ("OT-20-kept-and-not-looked-up-again", "A new process has only the note.", case(keep=[kept("order-A")]), settled("kept")),
        ("OT-21-kept-and-found-again", "The same transfer is found three more times. It is one payment, and nothing is extra.",
         case(saw(), saw(), saw(asked_for="order-B"), keep=[kept("order-A")]), settled("kept")),
        ("OT-22-later-claim-by-B-ask-A", "It was kept for the first order. Later a memo names the second. Nothing is moved, and somebody has to look.",
         case(saw(), keep=[kept("order-A")], belongs=[says("order-B")]), unknown("contested")),
        ("OT-23-later-claim-by-B-ask-B", "The same, asked about the second order. The later claim does not win.",
         case(saw(), ask="order-B", keep=[kept("order-A")], belongs=[says("order-B")]), unknown("contested")),
        ("OT-24-later-memo-agrees", "Kept for the first order, and a memo says the same later.", case(saw(), keep=[kept("order-A")], belongs=[says("order-A")]), settled("kept")),
        ("OT-25-kept-twice", "The note names two orders for one transfer. That must not happen, and it did.",
         case(saw(), keep=[kept("order-A"), kept("order-B")]), unknown("contested")),
        ("OT-26-kept-for-less-than-expected", "The note says that it is settled, and the transfer on the chain is of 9.",
         case(saw(amount="9"), keep=[kept("order-A")]), unknown("no_match")),
        ("OT-27-kept-note-without-index", "The note does not say which transfer of the transaction it means.",
         case(saw(), keep=[without(kept("order-A"), "index")]), unknown("nobody_said_which")),
        # what makes a transfer one transfer
        ("OT-28-two-transfers-in-one-transaction-A", "One transaction holds two transfers, one for each order. Asked about the first.",
         case(saw(index=0), saw(index=1), belongs=[says("order-A", index=0), says("order-B", index=1)]), settled()),
        ("OT-29-two-transfers-in-one-transaction-B", "The same, asked about the second.",
         case(saw(index=0), saw(index=1), ask="order-B", belongs=[says("order-A", index=0), says("order-B", index=1)]), settled(by="tx-1 1")),
        ("OT-30-the-other-transfer-is-free", "The first transfer of the transaction is kept for the first order. Nobody said whose the second one is.",
         case(saw(index=0), saw(index=1), ask="order-B", keep=[kept("order-A", index=0)]), unknown("nobody_said_which")),
        ("OT-31-same-tx-on-another-network", "The same transaction id on another network is another transfer.",
         case(saw(network="chain-b"), ask="order-B", orders=(A, order("order-B", dict(MINIMUM, network="chain-b"))),
              keep=[kept("order-A")], belongs=[says("order-B", network="chain-b")]), settled(on="token-transfer chain-b ")),
        ("OT-32-same-tx-on-another-rail", "And on another rail.",
         case(saw(rail="card-push"), ask="order-B", orders=(A, order("order-B", dict(MINIMUM, rail="card-push"))),
              keep=[kept("order-A")], belongs=[says("order-B", rail="card-push")]), settled(on="card-push chain-a ")),
        ("OT-33-no-index", "It fits, and the answer does not say which transfer of the transaction it is.", case(bare(saw(), "index")), unknown("no_identity")),
        ("OT-34-no-index-and-a-memo", "The same, and the memo names the transaction. It cannot be joined.",
         case(bare(saw(), "index"), belongs=[without(says("order-A"), "index")]), unknown("no_identity")),
        ("OT-35-index-as-text", "The index is given as a text.", case(saw(index="0"), belongs=[says("order-A")]), unknown("no_identity")),
        ("OT-36-no-transaction-id", "It fits, and the transaction has no id.", case(saw(tx="")), unknown("no_identity")),
        ("OT-37-no-index-and-wrong-amount", "Without an index, and of 9.", case(bare(saw(amount="9"), "index")), unknown("no_match")),
        ("OT-38-seen-twice-and-not-the-same", "Two servers show the same transfer with two amounts, 12 and 11.",
         case(saw(), saw(amount="11"), belongs=[says("order-A")]), unknown("seen_differently")),
        ("OT-39-seen-by-ten", "Ten servers show the same transfer. It is one.", case(*[saw() for _ in range(10)], belongs=[says("order-A")]), settled()),
        # paid twice
        ("OT-40-paid-twice", "Two transfers, and the memo of each names the first order. One pays it, one is to be given back.",
         case(saw(), saw("tx-2"), belongs=[says("order-A"), says("order-A", "tx-2")]), settled(extra=1)),
        ("OT-41-paid-twice-second-was-kept", "The same, and the second one was kept earlier. It stays the one that paid.",
         case(saw(), saw("tx-2"), belongs=[says("order-A"), says("order-A", "tx-2")], keep=[kept("order-A", "tx-2")]), settled("kept", "tx-2 0", 1)),
        ("OT-42-paid-twice-in-one-transaction", "Both transfers are in one transaction. The index is a number: 9 comes before 10.",
         case(saw(index=10), saw(index=9), belongs=[says("order-A", index=10), says("order-A", index=9)]), settled(by="tx-1 9", extra=1)),
        ("OT-43-one-each-after-a-doubt", "One transfer is the first order's. Another one is contested. The clear one is enough.",
         case(saw(), saw("tx-2"), belongs=[says("order-A"), says("order-A", "tx-2"), says("order-B", "tx-2")]), settled()),
        ("OT-44-the-free-one-is-not-extra", "One transfer is the first order's, and nobody said whose the other one is.",
         case(saw(), saw("tx-2"), belongs=[says("order-A")]), settled()),
        ("OT-45-two-halves", "Two transfers of 6 for the first order. They are not added up.",
         case(saw(amount="6"), saw("tx-2", amount="6"), belongs=[says("order-A"), says("order-A", "tx-2")]), unknown("no_match")),
        # the payment has to fit all the same
        ("OT-46-memo-and-too-little", "The memo names the first order, and only 9 came.", case(saw(amount="9"), belongs=[says("order-A")]), unknown("no_match")),
        ("OT-47-memo-and-another-token", "The memo names the first order, and it is another token.", case(saw(asset="other-token"), belongs=[says("order-A")]), unknown("no_match")),
        ("OT-48-exactly-and-more-came", "The order expects exactly 12, and 13 came with a memo.",
         case(saw(amount="13", effect=EXACT), orders=exact, belongs=[says("order-A")]), unknown("no_match")),
        ("OT-49-a-very-large-amount", "An amount that no float holds, one unit too little.",
         case(saw(amount=BIG[:-1] + "4"), orders=(order("order-A", dict(MINIMUM, amount=BIG)),), belongs=[says("order-A")]), unknown("no_match")),
        ("OT-50-nothing-there", "No transfer, no note, no claim.", case(), unknown("nothing_seen")),
        ("OT-51-only-the-other-orders-transfer", "The only transfer is claimed for the second order, and nobody has seen it.", case(belongs=[says("order-B")]), unknown("nothing_seen")),
        ("OT-52-expected-payment-changed", "The expected payment of the first order was changed after the attempt. Its digest is another one.",
         case(saw(), orders=(order("order-A", dict(MINIMUM, amount="11"), sha(MINIMUM)), B), belongs=[says("order-A")]), unknown("effect_changed")),
        ("OT-53-the-other-orders-payment-changed", "The same happened to the second order. The first one is not touched by it.",
         case(saw(), orders=(A, order("order-B", dict(MINIMUM, amount="11"), sha(MINIMUM))), belongs=[says("order-A")]), settled()),
        ("OT-54-no-relation", "The expected payment does not say whether 10 is exact or a minimum.",
         case(saw(), orders=(order("order-A", without(MINIMUM, "relation")), B), belongs=[says("order-A")]), unknown("effect_unclear")),
    ]


def build():
    out = {"schema": "hs-tsunagi-one-transfer-corpus-v0", "corpus": NAME, "spec": "tools/order_one_transfer/SPEC.md",
           "from": "the question is fed8eb-arch's, in aaif/wg-agentic-commerce#17",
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
