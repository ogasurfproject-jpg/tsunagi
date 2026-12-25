"""Builds tools/tsunagi/expected/order-same-key-v0.json, the corpus described in SPEC.md beside this file,
pairs.json, the requests of some of its cases for a running store (run_store.py), and pairs_text.json, the same
requests with each amount written as text (run_store.py --amounts text).

The expected answers are written here by hand, case by case, from SPEC.md; no reader computes them. Nothing is signed:
whether a store's answer is its own is order-lost-ack-v0's question.

    python3 tools/order_same_key/build_corpus.py          writes the corpus, and pairs.json and pairs_text.json beside this file
    python3 tools/order_same_key/build_corpus.py --check  fails if any of the three files on disk differs from what this builds
"""
import copy
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "tsunagi", "expected", "order-same-key-v0.json")

TWO = "sha256:" + hashlib.sha256(b"2 large pepperoni pizzas, deliver to the front door").hexdigest()
OTHER = "sha256:" + hashlib.sha256(b"2 large mushroom pizzas, deliver to the front door").hexdigest()
K = "ok-51d0e6aa"
PAYEE, OTHER_PAYEE = "store-0417", "store-0952"
AT = "2026-12-20T18:25:00Z"
FIRST = {"status": "accepted", "order_id": "o-2001"}
NEW = {"status": "accepted", "order_id": "o-2002"}


def plain(v):
    """A JSON value with every whole float written as an integer, so 4.2e3 and 4200 have one digest."""
    if isinstance(v, float) and v == int(v):
        return int(v)
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    return v


def digest(t):
    """The digest the two sides compute over terms in this corpus: sha256 of their sorted, compact JSON."""
    raw = json.dumps(plain(t), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def terms(items=TWO, value=4200, currency="USD", payee=PAYEE, amount=True, network=None):
    t = {"items_digest": items, "payee": payee}
    if amount:
        t["amount"] = {"value": value, "currency": currency}
    if network is not None:
        t["network"] = network
    return t


def refused(offered, code="key_reused", **more):
    out = {"status": "refused", "code": code}
    if offered is not None:
        out["offered_digest"] = offered
    out.update(more)
    return out


def refusal(offered, previous, differs, count=1, code="key_reused"):
    e = {"event": "refused", "order_key": K, "code": code, "offered_digest": offered, "previous_digest": previous}
    if differs is not None:
        e["differs"] = list(differs)
    e.update({"count": count, "at": AT})
    return e


def log(*more):
    return [{"event": "accepted", "order_key": K, "order_id": "o-2001"}] + [
        m if isinstance(m, dict) else {"event": "accepted", "order_key": K, "order_id": m} for m in more]


def case(second_terms, reply, store_log, first_terms=None, sent=1, answered=None, codes=("key_reused",)):
    f = first_terms or terms()
    return {"first": {"order_key": K, "terms": f, "terms_digest": digest(f), "answer": dict(FIRST)},
            "second": {"order_key": K, "terms": second_terms, "terms_digest": digest(second_terms), "sent": sent,
                       "answered": sent if answered is None else answered},
            "reply": reply, "store_log": store_log, "reuse_codes": list(codes)}


def turned_away(second_terms, differs, first_terms=None, reply=None, entries=None, sent=1, answered=None, count=None,
                codes=("key_reused",)):
    """A second request with other terms: by default refused with the store's first reuse code, and recorded once with
    what differed."""
    f = first_terms or terms()
    d, p = digest(second_terms), digest(f)
    code = codes[0] if codes else "invalid_payload"
    return case(second_terms, refused(d, code) if reply is None else reply(d, p),
                log(*(entries(d, p) if entries else [refusal(d, p, differs, sent if count is None else count, code)])),
                first_terms=f, sent=sent, answered=answered, codes=codes)


def reordered():
    """The first request's terms, with members in another order and the amount written as 4.2e3."""
    return {"payee": PAYEE, "amount": {"currency": "USD", "value": 4.2e3}, "items_digest": TWO}


NAMED = {"verdict": "refused_named", "orders": 1}


def cases():
    no_amount = terms(amount=False)
    amt = terms(value=8400)
    return [
        ("SK-01-same-again", "The confirmation was lost and the same request comes again. The store answers with the first "
         "order.", case(terms(), FIRST, log()), {"verdict": "same_answer", "orders": 1}),
        ("SK-02-same-written-otherwise", "The same request again, its terms written in another member order and its amount "
         "as 4.2e3. The terms are the same.", case(reordered(), FIRST, log()), {"verdict": "same_answer", "orders": 1}),
        ("SK-03-other-items", "Other pizzas under the first order's key. The store refuses, names the reused key and records "
         "the refusal with what differed.", turned_away(terms(items=OTHER), ["items_digest"]), NAMED),
        ("SK-04-other-amount", "The same pizzas at twice the amount under the first order's key. Refused, named, recorded.",
         turned_away(amt, ["amount.value"]), NAMED),
        ("SK-05-other-currency", "The same number, 4200, in another currency. Refused, named, recorded.",
         turned_away(terms(currency="CAD"), ["amount.currency"]), NAMED),
        ("SK-06-other-payee", "The same pizzas and amount, to be paid to another store. Refused, named, recorded.",
         turned_away(terms(payee=OTHER_PAYEE), ["payee"]), NAMED),
        ("SK-07-refusal-not-recorded", "Another amount, refused and named, but the store's record holds only the first order. "
         "The refusal the agent holds cannot be found in the store's record.",
         turned_away(amt, None, entries=lambda d, p: []), {"verdict": "refused_unrecorded", "orders": 1}),
        ("SK-08-refused-as-failed", "Another amount, refused, but the answer only says failed. The agent cannot tell a "
         "reused key from a broken store.", turned_away(amt, None, reply=lambda d, p: refused(d, "failed"),
                                                        entries=lambda d, p: [refusal(d, p, ["amount.value"], code="failed")]),
         {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-09-first-answer-for-other-terms", "Another amount, and the store answers with the first order's answer. The "
         "agent is told the new amount went through. It did not.", case(amt, dict(FIRST), log()),
         {"verdict": "wrong_answer", "orders": 1}),
        ("SK-10-second-order-under-key", "Another amount, and the store takes it as a second order under the same key.",
         case(amt, dict(NEW), log("o-2002")), {"verdict": "wrong_answer", "orders": 2}),
        ("SK-11-same-request-refused", "The same request again, and the store refuses it as a reused key. The agent is told "
         "the order did not go through. It did.",
         case(terms(), refused(digest(terms())), log(refusal(digest(terms()), digest(terms()), []))),
         {"verdict": "wrong_answer", "orders": 1}),
        ("SK-12-same-request-new-order", "The same request again, and the store takes a second order.",
         case(terms(), dict(NEW), log("o-2002")), {"verdict": "wrong_answer", "orders": 2}),
        ("SK-13-same-reply-quiet-second-order", "The same request again. The store answers with the first order, but its "
         "record holds a second one under the key.", case(terms(), FIRST, log("o-2002")),
         {"verdict": "wrong_answer", "orders": 2}),
        ("SK-14-no-amount", "Neither request carries an amount, and nothing else differs. Whether the amounts were the same "
         "cannot be said.", case(copy.deepcopy(no_amount), dict(FIRST), log(), first_terms=copy.deepcopy(no_amount)),
         {"verdict": "not_expressible", "orders": 1}),
        ("SK-15-no-amount-other-items", "Neither carries an amount, but the items differ. That is enough to see other terms.",
         turned_away(terms(items=OTHER, amount=False), ["items_digest"], first_terms=copy.deepcopy(no_amount)), NAMED),
        ("SK-16-amount-on-one-side", "The first request carried no amount, the second one does. A term present on one side "
         "only differs.", turned_away(terms(), ["amount.value", "amount.currency"], first_terms=copy.deepcopy(no_amount)), NAMED),
        ("SK-17-true-is-not-one", "The first amount is 1, the second is true. True is not a number, so the terms differ.",
         turned_away(terms(value=True), ["amount.value"], first_terms=terms(value=1)), NAMED),
        ("SK-18-unnamed-and-unrecorded", "Another amount, an answer that only says failed, and no refusal in the record. The "
         "agent-facing fault is named first.", turned_away(amt, None, reply=lambda d, p: refused(d, "failed"),
                                                           entries=lambda d, p: []),
         {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-19-refused-with-code-alone", "Another amount, refused as key_reused, with nothing else in the answer. The agent "
         "knows the digest of the terms it sent, and finds the refusal in the store's record by it.",
         turned_away(amt, ["amount.value"], reply=lambda d, p: refused(None)), NAMED),
        ("SK-20-record-digests-only", "Another amount, refused and named. The store's record holds the two digests, but not "
         "which terms differ.", turned_away(amt, None, entries=lambda d, p: [refusal(d, p, None)]),
         {"verdict": "record_unclear", "orders": 1}),
        ("SK-21-reply-leaks-previous-digest", "Another amount, refused and named, but the refusal carries the digest of the "
         "first terms, deep inside. With the other terms known, the first amount can be found from it.",
         turned_away(amt, ["amount.value"], reply=lambda d, p: refused(d, detail={"conflict": [{"with": p}]})),
         {"verdict": "refused_leaking", "orders": 1}),
        ("SK-22-reply-leaks-previous-amount", "Another amount, refused and named, but the refusal says what the first amount "
         "was.", turned_away(amt, ["amount.value"], reply=lambda d, p: refused(d, differs=["amount.value"], was=4200)),
         {"verdict": "refused_leaking", "orders": 1}),
        ("SK-23-currency-is-not-a-leak", "Another amount, refused and named. The refusal mentions USD, which is in both "
         "requests: only the amount differs, so nothing of the first terms is given away.",
         turned_away(amt, ["amount.value"], reply=lambda d, p: refused(d, differs=["amount.value"], currency="USD")), NAMED),
        ("SK-24-same-mistake-three-times", "The same request with another amount comes three times. The store refuses each "
         "time and keeps one entry with a count of 3.", turned_away(amt, ["amount.value"], sent=3), NAMED),
        ("SK-25-three-rows", "The same request with another amount comes three times, and the store writes three entries of "
         "1 each.", turned_away(amt, None, sent=3, entries=lambda d, p: [refusal(d, p, ["amount.value"])] * 3),
         {"verdict": "record_unclear", "orders": 1}),
        ("SK-26-count-short", "The same request with another amount comes three times, and the store's one entry counts 1.",
         turned_away(amt, None, sent=3, entries=lambda d, p: [refusal(d, p, ["amount.value"], 1)]),
         {"verdict": "record_unclear", "orders": 1}),
        ("SK-27-recorded-under-other-terms", "Another amount, refused and named. The store's record holds a refusal under the "
         "key, but for other offered terms (another day's request), not this one.",
         turned_away(amt, None, entries=lambda d, p: [refusal(digest(terms(payee=OTHER_PAYEE)), p, ["payee"])]),
         {"verdict": "refused_unrecorded", "orders": 1}),
        ("SK-28-record-names-other-terms", "Another amount, refused and named. The record says the items differed.",
         turned_away(amt, ["items_digest"]), {"verdict": "record_unclear", "orders": 1}),
        ("SK-29-other-network", "The same amount and asset, to settle on another network. Refused, named, recorded.",
         turned_away(terms(network="base"), ["network"], first_terms=terms(network="solana")), NAMED),
        ("SK-30-same-network", "The same request again, both on the same network.",
         case(terms(network="base"), dict(FIRST), log(), first_terms=terms(network="base")), {"verdict": "same_answer", "orders": 1}),
        ("SK-31-network-on-one-side", "The first request was a card payment with no network; the second names one.",
         turned_away(terms(network="base"), ["network"]), NAMED),
        ("SK-32-settlement-mismatch", "Another amount, refused with the code settlement_mismatch, which this store lists as "
         "its code for a reused key. Recorded with the same code.", turned_away(amt, ["amount.value"], codes=("settlement_mismatch",)), NAMED),
        ("SK-33-invalid-payload", "Another amount, refused as invalid_payload. This store uses that code for other errors "
         "too, so it lists no reuse code.", turned_away(amt, ["amount.value"], codes=()), {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-34-record-code-not-listed", "Another amount, refused as key_reused, but the store's record writes the refusal "
         "with the code failed.", turned_away(amt, None, entries=lambda d, p: [refusal(d, p, ["amount.value"], code="failed")]),
         {"verdict": "refused_unrecorded", "orders": 1}),
        ("SK-35-stopped-before-record", "Another amount, sent twice: the store stopped before it recorded the first try, "
         "so that try got no answer and was not counted. The second try was refused and recorded once.",
         turned_away(amt, ["amount.value"], sent=2, answered=1, count=1), NAMED),
        ("SK-36-stopped-after-record", "Another amount, sent twice: the store recorded the first try and stopped before it "
         "answered. The second try was refused, and the entry counts both.",
         turned_away(amt, ["amount.value"], sent=2, answered=1, count=2), NAMED),
        ("SK-37-counted-too-many", "Another amount, sent twice and answered twice, but the entry counts 3.",
         turned_away(amt, ["amount.value"], sent=2, count=3), {"verdict": "record_unclear", "orders": 1}),
        ("SK-38-digest-in-text", "Another amount, refused and named, and the refusal's message quotes the first terms' "
         "digest inside a sentence.", turned_away(amt, ["amount.value"], reply=lambda d, p: refused(d, message="conflicts with " + p + " under this key")),
         {"verdict": "refused_leaking", "orders": 1}),
        ("SK-39-payee-and-items", "Other pizzas, to be paid to another store. The record names both terms.",
         turned_away(terms(items=OTHER, payee=OTHER_PAYEE), ["items_digest", "payee"]), NAMED),
        ("SK-40-first-answer-for-other-payee", "Another payee, and the store answers with the first order's answer.",
         case(terms(payee=OTHER_PAYEE), dict(FIRST), log()), {"verdict": "wrong_answer", "orders": 1}),
        ("SK-41-false-is-not-zero", "The first amount is 0, the second is false. False is not a number.",
         turned_away(terms(value=False), ["amount.value"], first_terms=terms(value=0)), NAMED),
        ("SK-42-refusal-names-other-terms", "Another amount, refused as key_reused, but the refusal's offered digest is of "
         "other terms, so the agent cannot find this refusal in the record.",
         turned_away(amt, ["amount.value"], reply=lambda d, p: refused(digest(terms(value=9999)))),
         {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-43-reply-leaks-previous-payee", "Another payee, refused and named, but the refusal says who the first payee was.",
         turned_away(terms(payee=OTHER_PAYEE), ["payee"], reply=lambda d, p: refused(d, previous_payee=PAYEE)),
         {"verdict": "refused_leaking", "orders": 1}),
        ("SK-44-amount-is-not-a-leak", "Another payee, refused and named. The refusal mentions 4200, which is in both "
         "requests: only the payee differs.", turned_away(terms(payee=OTHER_PAYEE), ["payee"], reply=lambda d, p: refused(d, amount=4200)), NAMED),
        ("SK-45-two-refusals-under-key", "Another amount, refused and named. The record holds this refusal and one for "
         "another day's other terms under the same key.", turned_away(amt, None, entries=lambda d, p: [
             refusal(digest(terms(payee=OTHER_PAYEE)), p, ["payee"]), refusal(d, p, ["amount.value"])]), NAMED),
        ("SK-46-two-rows-of-one", "Another amount, sent twice, and the store writes two entries of 1.",
         turned_away(amt, None, sent=2, entries=lambda d, p: [refusal(d, p, ["amount.value"])] * 2),
         {"verdict": "record_unclear", "orders": 1}),
        ("SK-47-settlement-mismatch-other-payee", "Another payee, refused as settlement_mismatch by a store that lists it.",
         turned_away(terms(payee=OTHER_PAYEE), ["payee"], codes=("settlement_mismatch",)), NAMED),
        ("SK-48-digest-in-detail-text", "Another payee, refused and named, with the first terms' digest inside a text of a "
         "nested detail.", turned_away(terms(payee=OTHER_PAYEE), ["payee"], reply=lambda d, p: refused(d, detail={"note": "held: " + p})),
         {"verdict": "refused_leaking", "orders": 1}),
        ("SK-49-listed-code-elsewhere", "A store that lists settlement_mismatch refuses another amount as key_reused, a code "
         "it does not list.", turned_away(amt, ["amount.value"], reply=lambda d, p: refused(d, "key_reused"), codes=("settlement_mismatch",)),
         {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-50-items-differ-amount-written-otherwise", "Other pizzas, and the same amount written as 4.2e3. Only the "
         "items differ, and the record says so.", turned_away(dict(terms(items=OTHER), amount={"value": 4.2e3, "currency": "USD"}),
                                                              ["items_digest"]), NAMED),
        ("SK-51-listed-code-not-in-record", "A store that lists settlement_mismatch refuses another amount with it, but "
         "records the refusal as failed.", turned_away(amt, None, codes=("settlement_mismatch",), entries=lambda d, p: [
             refusal(d, p, ["amount.value"], code="failed")]), {"verdict": "refused_unrecorded", "orders": 1}),
        ("SK-52-one-stop-of-three", "Another amount, sent three times. The store stopped once before it recorded, so two "
         "tries were answered, and the entry counts 2.", turned_away(amt, ["amount.value"], sent=3, answered=2, count=2), NAMED),
        ("SK-53-two-stops-after-record", "Another amount, sent three times. The store stopped twice after it recorded and "
         "before it answered, so one try was answered, and the entry counts 3.",
         turned_away(amt, ["amount.value"], sent=3, answered=1, count=3), NAMED),
        ("SK-54-settlement-mismatch-alone", "Another payee, refused with settlement_mismatch and nothing else, by a store "
         "that lists that code.", turned_away(terms(payee=OTHER_PAYEE), ["payee"], codes=("settlement_mismatch",),
                                              reply=lambda d, p: refused(None, "settlement_mismatch")), NAMED),
        ("SK-55-refusal-of-other-terms-payee", "Another payee, refused as key_reused, but the refusal's offered digest is of "
         "other terms. The agent cannot tell whether its own request was refused.",
         turned_away(terms(payee=OTHER_PAYEE), ["payee"], reply=lambda d, p: refused(digest(terms(items=OTHER)))),
         {"verdict": "refused_unnamed", "orders": 1}),
        ("SK-56-offered-digest-null", "Another amount, refused as key_reused, with an offered digest of null. A member that "
         "is there with null is there, and null is not the digest of what was sent.",
         turned_away(amt, ["amount.value"], reply=lambda d, p: dict(refused(None), offered_digest=None)),
         {"verdict": "refused_unnamed", "orders": 1}),
    ]


def pair(name, about, second_terms, want, first_terms=None, times=1):
    f = first_terms or terms()
    return {"name": name, "about": about,
            "first": {"order_key": K, "terms": f, "terms_digest": digest(f)},
            "second": {"order_key": K, "terms": second_terms, "terms_digest": digest(second_terms), "times": times},
            "want": want}


def pairs():
    """The requests of some cases, for a running store (run_store.py): what a store that keeps SPEC.md answers."""
    amt, no_amount = terms(value=8400), terms(amount=False)
    named, same = "refused_named", "same_answer"
    return [
        pair("P-01-same-again", "The same request again.", terms(), same),
        pair("P-02-same-written-otherwise", "The same terms, members in another order, the amount as 4.2e3.", reordered(), same),
        pair("P-03-other-items", "Other items.", terms(items=OTHER), named),
        pair("P-04-other-amount", "Twice the amount.", amt, named),
        pair("P-05-other-currency", "The same number in another currency.", terms(currency="CAD"), named),
        pair("P-06-other-payee", "Another payee.", terms(payee=OTHER_PAYEE), named),
        pair("P-07-other-network", "Another network.", terms(network="base"), named, first_terms=terms(network="solana")),
        pair("P-08-network-on-one-side", "A card payment first, then a network.", terms(network="base"), named),
        pair("P-09-no-amount", "No amount in either; nothing else differs.", copy.deepcopy(no_amount), "not_expressible",
             first_terms=copy.deepcopy(no_amount)),
        pair("P-10-amount-on-one-side", "No amount first, then one.", terms(), named, first_terms=copy.deepcopy(no_amount)),
        pair("P-11-true-is-not-one", "An amount of 1, then true.", terms(value=True), named, first_terms=terms(value=1)),
        pair("P-12-payee-and-items", "Other items and another payee.", terms(items=OTHER, payee=OTHER_PAYEE), named),
        pair("P-13-three-times", "Twice the amount, sent three times.", amt, named, times=3),
    ]


PAIRS = os.path.join(HERE, "pairs.json")
PAIRS_TEXT = os.path.join(HERE, "pairs_text.json")
TOKEN = "1000000000000000000"   # one unit of a token with 18 decimals, in its smallest unit


def text_pairs():
    """The pairs again, each amount written as text: a decimal integer in its one plain form ("4200": no sign, no leading
    zero, no point, no exponent). P-02 changes only the member order, P-11 sends "1" and then true, and P-14 sends two
    amounts of a token with 18 decimals that differ in the last digit, which a double cannot tell apart."""
    def text(t):
        t = copy.deepcopy(t)
        if isinstance(t.get("amount"), dict) and isinstance(t["amount"].get("value"), int) and not isinstance(t["amount"]["value"], bool):
            t["amount"]["value"] = str(t["amount"]["value"])
        return t
    out = []
    for p in pairs():
        p = copy.deepcopy(p)
        if p["name"].startswith("P-02"):
            p["about"] = "The same terms, members in another order."
            second = {"payee": PAYEE, "amount": {"currency": "USD", "value": 4200}, "items_digest": TWO}
        else:
            second = p["second"]["terms"]
        if p["name"].startswith("P-11"):
            p["about"] = "An amount of \"1\", then true."
        first, second = text(p["first"]["terms"]), text(second)
        p["first"].update(terms=first, terms_digest=digest(first))
        p["second"].update(terms=second, terms_digest=digest(second))
        out.append(p)
    big = terms(value=str(int(TOKEN) + 1), currency="ETH")
    out.append(pair("P-14-eighteen-decimals", "An amount of 1000000000000000001 in the smallest unit of a token with 18 "
                    "decimals, then 1000000000000000000. As doubles the two are one number.",
                    terms(value=TOKEN, currency="ETH"), "refused_named", first_terms=big))
    return out


def build_pairs_text():
    out = {"schema": "hs-tsunagi-same-key-pairs-v0", "corpus": "order-same-key-v0", "spec": "tools/order_same_key/SPEC.md",
           "runner": "tools/order_same_key/run_store.py --amounts text", "amounts": "text", "pairs": text_pairs()}
    return (json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def build_pairs():
    out = {"schema": "hs-tsunagi-same-key-pairs-v0", "corpus": "order-same-key-v0", "spec": "tools/order_same_key/SPEC.md",
           "runner": "tools/order_same_key/run_store.py", "pairs": pairs()}
    return (json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def build():
    out = {"schema": "hs-tsunagi-same-key-corpus-v0", "corpus": "order-same-key-v0", "spec": "tools/order_same_key/SPEC.md",
           "cases": [{"name": n, "about": a, "case": c, "want": w} for n, a, c, w in cases()]}
    return (json.dumps(out, indent=1, ensure_ascii=False) + "\n").encode("utf-8")   # member order kept: SK-02 is about it


if __name__ == "__main__":
    files = ((OUT, build()), (PAIRS, build_pairs()), (PAIRS_TEXT, build_pairs_text()))
    if "--check" in sys.argv[1:]:
        same = all(os.path.exists(p) and open(p, "rb").read() == d for p, d in files)
        print("order-same-key-v0: %s" % ("unchanged" if same else "DIFFERS"))
        sys.exit(0 if same else 1)
    for path, data in files:
        with open(path, "wb") as f:
            f.write(data)
        print("wrote %s sha256 %s" % (os.path.relpath(path), hashlib.sha256(data).hexdigest()))
