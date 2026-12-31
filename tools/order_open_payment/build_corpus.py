"""Builds tools/tsunagi/expected/order-open-payment-v0.json, the corpus described in SPEC.md beside this file.

The expected answers are written here by hand from SPEC.md. Nothing in a case is a real address, order or transaction.

    python3 tools/order_open_payment/build_corpus.py          writes the corpus
    python3 tools/order_open_payment/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-open-payment-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")

EFFECT = {"rail": "token-transfer", "network": "chain-a", "asset": "dollar-token", "payer": "wallet-buyer", "destination": "wallet-store",
          "relation": "exact", "amount": "25000000", "finality": "finalized"}
MINIMUM = dict(EFFECT, relation="minimum")
MADE, END = 5000, 5150
ORDER = {"checkout_id": "co-1", "items": "3 pizzas", "note": "ring twice", "total": "25000000", "pay_to": "wallet-store"}


def sha(effect):
    return hashlib.sha256(json.dumps(effect, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def whole_order(effect, order):
    """The mistake of the first point: a digest of all the terms."""
    return sha({**order, "effect": effect})


def paid(effect=EFFECT, height=5040, level="finalized", source="node-1", checkout="co-1", digest=None, **moved):
    t = {k: effect[k] for k in ("rail", "network", "asset", "payer", "destination", "amount")}
    return {"checkout_id": checkout, "effect_sha256": digest or sha(effect), "source": source, "level": level, "height": height,
            "said": "transfer", "transfer": dict(t, **moved)}


def nothing(effect=EFFECT, height=5200, level="finalized", source="node-1", since=4990, checkout="co-1", digest=None):
    return {"checkout_id": checkout, "effect_sha256": digest or sha(effect), "source": source, "level": level, "height": height,
            "said": "nothing", "searched_from": since}


def refused(checkout="co-1", key="k-1", digest=None):
    return {"checkout_id": checkout, "key": key, "effect_sha256": digest or sha(EFFECT), "code": "already_open"}


def case(*answers, effect=EFFECT, digest=None, entry=None, refusal=None, order=None, made=MADE, end=END):
    d = digest or sha(effect)
    return {"attempt": {"checkout_id": "co-1", "key": "k-1", "effect": effect, "effect_sha256": d, "made_at_height": made,
                        "last_valid_height": end},
            "entry": dict({"checkout_id": "co-1", "key": "k-1", "effect_sha256": d}, **(entry or {})),
            "refusal": refusal, "order_now": order or ORDER, "answers": list(answers)}


def without(d, k):
    return {n: v for n, v in d.items() if n != k}


def settled(refusal="none"):
    return {"state": "settled", "because": "matching_transfer", "refusal": refusal}


def gone(refusal="none"):
    return {"state": "not_settled", "because": "nothing_can_come", "refusal": refusal}


def unknown(why, refusal="none"):
    return {"state": "unknown", "because": why, "refusal": refusal}


def cases():
    edited = dict(ORDER, note="ring three times", items="3 pizzas, cut in eight")
    dearer = dict(ORDER, total="27000000")
    noted = dict(EFFECT, note="ring twice")
    clean = without(EFFECT, "relation")
    big = dict(EFFECT, amount="9007199254740993")
    return [
        # the expected payment, and not all the terms
        ("OP-01-paid", "The connection dropped. The chain shows the payment that was expected.", case(paid()), settled()),
        ("OP-02-note-changed-later", "The same, and in the meantime the remark and the text of the order were changed. The payment is the same.",
         case(paid(), order=edited), settled()),
        ("OP-03-price-changed-later", "The store has raised the total since. The attempt is judged by what was expected when it was made.",
         case(paid(), order=dearer), settled()),
        ("OP-04-new-price-was-paid", "The store has raised the total, and somebody paid the new total. That is not the payment that was expected.",
         case(paid(amount="27000000"), order=dearer), unknown("no_match")),
        ("OP-05-new-address-was-paid", "The store shows another address today, and that address was paid.",
         case(paid(destination="wallet-new"), order=dict(ORDER, pay_to="wallet-new")), unknown("no_match")),
        ("OP-06-digest-of-the-whole-order", "The note carries a digest of the whole order and not of the expected payment. Nobody can say from it "
         "which payment was meant.", case(paid(), entry={"effect_sha256": whole_order(EFFECT, ORDER)}), unknown("effect_changed")),
        ("OP-07-effect-edited-after-the-digest", "Somebody has changed the amount in the attempt. The digest is still the old one.",
         case(paid(dict(EFFECT, amount="1")), effect=dict(EFFECT, amount="1"), digest=sha(EFFECT)), unknown("effect_changed")),
        ("OP-08-a-remark-inside-the-effect", "The expected payment has a remark in it. A remark is not part of what the chain can show.",
         case(paid(digest=sha(noted)), effect=noted), unknown("effect_unclear")),
        # exact or minimum
        ("OP-09-relation-not-written", "Nobody wrote down whether the amount is exact or a minimum. The chain shows just that amount, and still "
         "the reader would have to guess.", case(paid(digest=sha(clean)), effect=clean), unknown("effect_unclear")),
        ("OP-10-relation-in-other-words", "The relation is written as \"at least\", which is neither of the two words.",
         case(paid(digest=sha(dict(EFFECT, relation="at least"))), effect=dict(EFFECT, relation="at least")), unknown("effect_unclear")),
        ("OP-11-minimum-and-more", "The amount is a minimum, and the buyer paid more on purpose.", case(paid(MINIMUM, amount="25000001"), effect=MINIMUM), settled()),
        ("OP-12-exact-and-more", "The amount is exact, and one unit more was paid.", case(paid(amount="25000001")), unknown("no_match")),
        ("OP-13-minimum-and-one-unit-less", "The amount is a minimum, and one unit is missing.",
         case(paid(MINIMUM, amount="24999999"), effect=MINIMUM), unknown("no_match")),
        ("OP-14-exact-and-one-unit-less", "The amount is exact, and one unit is missing.", case(paid(amount="24999999")), unknown("no_match")),
        ("OP-15-minimum-with-more-digits", "A minimum of 25000000, and 100000000 was paid. Compared as text it would be less.",
         case(paid(MINIMUM, amount="100000000"), effect=MINIMUM), settled()),
        ("OP-16-minimum-with-fewer-digits", "A minimum of 25000000, and 9000000 was paid. Compared as text it would be more.",
         case(paid(MINIMUM, amount="9000000"), effect=MINIMUM), unknown("no_match")),
        ("OP-17-large-amount-one-unit-off", "An amount above 2^53, and one unit less was paid. As a floating point number the two are the same.",
         case(paid(big, amount="9007199254740992"), effect=big), unknown("no_match")),
        ("OP-18-large-amount", "The same amount above 2^53, paid to the unit.", case(paid(big), effect=big), settled()),
        ("OP-19-amount-with-a-fraction", "The amount is written as 25.0 and not in base units.",
         case(paid(digest=sha(dict(EFFECT, amount="25.0"))), effect=dict(EFFECT, amount="25.0")), unknown("effect_unclear")),
        ("OP-20-amount-of-zero", "The amount is zero. No payment can show that.",
         case(paid(digest=sha(dict(EFFECT, amount="0")), amount="0"), effect=dict(EFFECT, amount="0")), unknown("effect_unclear")),
        ("OP-21-two-halves", "Two transactions of half the amount each. Neither of them is the expected one.",
         case(paid(amount="12500000"), paid(amount="12500000", height=5041)), unknown("no_match")),
        ("OP-22-two-halves-of-a-minimum", "The same with a minimum.",
         case(paid(MINIMUM, amount="12500000"), paid(MINIMUM, amount="12500000", height=5041), effect=MINIMUM), unknown("no_match")),
        # what moved
        ("OP-23-another-payer", "The right amount to the right address, from somebody else's wallet.", case(paid(payer="wallet-other")), unknown("no_match")),
        ("OP-24-another-asset", "The right number of another token.", case(paid(asset="other-token")), unknown("no_match")),
        ("OP-25-another-network", "The same payment on another network.", case(paid(network="chain-b")), unknown("no_match")),
        ("OP-26-another-rail", "The same amount, moved in another way than the one that was agreed.", case(paid(rail="native-transfer")), unknown("no_match")),
        ("OP-27-a-wrong-one-and-the-right-one", "Two transactions. One is something else, the other one is the expected payment.",
         case(paid(amount="1"), paid()), settled()),
        # one id in the attempt, the note, the refusal and the evidence
        ("OP-28-refusal-of-this-attempt", "The store refused a second request for the same checkout, and the payment is on the chain.",
         case(paid(), refusal=refused()), settled("this_attempt")),
        ("OP-29-refusal-alone", "The store refused, and nobody has looked at the chain. A refusal does not say that nothing was paid.",
         case(refusal=refused()), unknown("no_answer", "this_attempt")),
        ("OP-30-refusal-of-another-checkout", "The agent started again in a new process. The refusal it holds names another checkout.",
         case(paid(), refusal=refused(checkout="co-2")), settled("another_attempt")),
        ("OP-31-refusal-of-another-key", "The refusal names the same checkout and another key.",
         case(refusal=refused(key="k-2")), unknown("no_answer", "another_attempt")),
        ("OP-32-refusal-of-other-terms", "The refusal names the same checkout and key, and another expected payment.",
         case(refusal=refused(digest=sha(MINIMUM))), unknown("no_answer", "another_attempt")),
        ("OP-33-note-of-another-checkout", "The note names another checkout than the attempt.",
         case(paid(), entry={"checkout_id": "co-2"}), unknown("another_attempt")),
        ("OP-34-note-of-another-key", "The note names another key than the attempt.", case(paid(), entry={"key": "k-2"}), unknown("another_attempt")),
        ("OP-35-evidence-of-another-checkout", "The buyer paid the same amount to the same store twice this week. This transaction belongs to the "
         "other checkout.", case(paid(checkout="co-2")), unknown("another_attempt")),
        ("OP-36-evidence-for-another-digest", "The answer names the right checkout and another expected payment.",
         case(paid(digest=sha(MINIMUM))), unknown("another_attempt")),
        # nothing is not absence
        ("OP-37-nothing-and-it-is-over", "The server searched from before the attempt, was past its last height, and found nothing.", case(nothing()), gone()),
        ("OP-38-nothing-too-early", "Nothing yet, and the payment could still arrive.", case(nothing(height=5100)), unknown("not_absence")),
        ("OP-39-nothing-at-the-last-height", "Nothing at the last height itself. The payment can still be in that block.",
         case(nothing(height=END)), unknown("not_absence")),
        ("OP-40-nothing-in-the-recent-part", "The server looked only at what it remembers from the last minutes.", case(nothing(since=5190)), unknown("not_absence")),
        ("OP-41-does-not-say-how-far-back", "Nothing, and the server does not say from where it searched.", case(nothing(since=None)), unknown("not_absence")),
        ("OP-42-forgot-the-first-blocks", "The server no longer holds the first blocks after the attempt.", case(nothing(since=5001)), unknown("not_absence")),
        ("OP-43-searched-from-the-attempt", "The server searched from the very height of the attempt.", case(nothing(since=MADE)), gone()),
        ("OP-44-nothing-not-final", "Nothing, at a level that can still be undone.", case(nothing(level="confirmed")), unknown("not_absence")),
        ("OP-45-no-last-height", "On this rail a payment has no last height, so it can arrive at any time.", case(nothing(), end=None), unknown("not_absence")),
        ("OP-46-start-not-written", "Nobody wrote down at which height the attempt was made.", case(nothing(since=0), made=None), unknown("not_absence")),
        ("OP-47-nobody-asked", "Nobody has looked at the chain.", case(), unknown("no_answer")),
        # who answered, and at which level
        ("OP-48-not-final-yet", "The payment is there, at a level that can still be undone.", case(paid(level="confirmed")), unknown("not_final")),
        ("OP-49-less-is-enough", "The same level, and the buyer and the store had agreed that it is enough.",
         case(paid(dict(EFFECT, finality="confirmed"), level="confirmed"), effect=dict(EFFECT, finality="confirmed")), settled()),
        ("OP-50-more-than-enough", "A final answer where a confirmed one would do.",
         case(paid(dict(EFFECT, finality="confirmed")), effect=dict(EFFECT, finality="confirmed")), settled()),
        ("OP-51-nobody-signed-for-it", "The payment is there, and the answer does not say who gave it.", case(paid(source="")), unknown("source_not_named")),
        ("OP-52-no-height", "The payment is there, and the answer does not say how far the server was.", case(without(paid(), "height")), unknown("source_not_named")),
        ("OP-53-no-level", "Nothing found, and the answer does not say at which level.", case(without(nothing(), "level")), unknown("source_not_named")),
        ("OP-54-two-servers-disagree", "One server shows the payment. Another one, past the last height, says that there is none.",
         case(paid(), nothing(source="node-2")), unknown("sources_disagree")),
        ("OP-55-disagree-the-other-way-round", "The same two answers in the other order. The later one does not simply win.",
         case(nothing(source="node-2"), paid()), unknown("sources_disagree")),
        ("OP-56-first-nothing-then-paid", "Nothing at first, too early to mean anything. Asked again, the server shows the payment.",
         case(nothing(height=5010), paid()), settled()),
        ("OP-57-not-final-and-too-early", "One server shows the payment, not final yet. Another one has nothing yet.",
         case(nothing(height=5030, source="node-2"), paid(level="processed", height=5032)), unknown("not_final")),
        ("OP-58-another-transfer-and-it-is-over", "The only transfer is of another amount, and the search is complete.",
         case(paid(amount="1"), nothing()), gone()),
        ("OP-59-other-checkout-says-over", "A complete search that found nothing, for another checkout.", case(nothing(checkout="co-2")), unknown("another_attempt")),
        ("OP-60-refused-and-it-is-over", "The store refused, and the chain shows that nothing can come any more.",
         case(nothing(), refusal=refused()), gone("this_attempt")),
    ]


def build():
    out = {"schema": "hs-tsunagi-open-payment-corpus-v0", "corpus": NAME, "spec": "tools/order_open_payment/SPEC.md",
           "from": "the three points are minia2auk's, in aaif/wg-agentic-commerce#16 and #17",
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
