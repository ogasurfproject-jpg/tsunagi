"""The order corpora on the TSUNAGI board (parse "batch_lostack_referee"): order-lost-ack-v0, order-second-approval-v0,
order-second-answer-v0, order-withdrawn-v0, order-record-holder-v0, order-late-arrival-v0, order-second-ticket-v0,
order-one-night-v0, order-open-payment-v0, order-one-transfer-v0, order-one-transfer-v1, order-same-key-v0 and
order-forgotten-key-v0.

The board scores it itself. It reads the corpus pinned beside this file (expected/order-lost-ack-v0.json, sha256 pinned
below, built by tools/order_lost_ack/build_corpus.py from tools/order_lost_ack/SPEC.md): one customer approval per case and
what the agent holds about it (its attempts, the store's signed receipts and lookup answers), with the answer SPEC.md gives.

The batch (@in) is a JSON array [{"name", "case"}] and carries no answer. The answer file (@out) is one JSON object keyed
by case name; each value is {"state", "orders", "may_send", "tell_customer"} or {"error": "<why>"}. The board compares all
four fields with the corpus exactly: a missing case, an error, an answer of another shape and an extra case count against
the implementation.

What a pass shows: that this checker, at this commit, keeps "no confirmation came back" apart from "no order exists" on
these cases, refuses evidence that is not the store's or is older than the attempt it would speak for, and counts one
approval ordered under two keys as two orders. Not that any store keeps such records, nor anything outside the cases.

order-second-approval-v0 (since 2026-12-22, tools/order_second_approval/SPEC.md) is about the customer's next approval,
read after the first: the same batch, the same comparison, and an answer of {"first_state", "second", "orders"}. A pass
shows that the checker, on these cases, tells a second order the customer wants from one that rests on a wrong or missing
answer about the first.

order-same-key-v0 (since 2026-12-25, tools/order_same_key/SPEC.md) is about the store: a second request came under a key
it had already used, the same or with other terms, and the case holds what the store answered and recorded. The same
batch, the same comparison, and an answer of {"verdict", "orders"}. A pass shows that the checker, on these cases,
compares every term, tells a refusal that names the reused key from one that only says it failed, does not let a refusal
give the first terms away, and finds the refusal in the store's own record.

order-forgotten-key-v0 (since 2026-12-26, tools/order_forgotten_key/SPEC.md) is order-lost-ack-v0's question asked late: the
store may have forgotten the key, and its "not found" says how far back it remembers. The same batch, the same comparison,
and an answer of {"state", "orders", "resend"}. A pass shows that the checker, on these cases, does not take a store that
has forgotten for a store that never got the order, and sends nothing when a second order could come of it.

order-second-answer-v0 (since 2026-12-27, tools/order_second_answer/SPEC.md) is about the agent: what came back for an order
it had sent before, at one of 14 places in ACP, UCP, AP2, x402, MPP and the IETF idempotency key draft, where one status
has different meanings. The same batch, the same comparison, and an answer of {"means", "may_send"}. A pass shows that the
checker, on these cases, keeps those meanings apart by protocol and lets nothing go out when a second order could come of
it.

order-withdrawn-v0 (since 2026-12-28, tools/order_withdrawn/SPEC.md) is about a customer who withdraws the approval while the
answer is missing, for the agent and for the store. The same batch, the same comparison, and an answer of {"approval",
"outcome", "next"}. A pass shows that the checker, on these cases, sends nothing once it holds a withdrawal, tells
the customer at once that an order is still open and once more how it ended, goes on asking where it can, reads a withdrawal
by its declared bound, and gives a key the store knows its first answer.

order-record-holder-v0 (since 2026-12-28, tools/order_record_holder/SPEC.md) is about a signed record of an order that somebody
else keeps, who returns it, returns something else, or does not answer. The same batch, the same comparison, and an answer of
{"holder", "copy", "record", "next"}. A pass shows that the checker, on these cases, does not call a record invalid because
nobody returned it, reads the bytes as they came, and does not take another signed record for the one in dispute.

order-late-arrival-v0 (since 2026-12-28, tools/order_late_arrival/SPEC.md) is about a request that is still on its way when the
store says that it has no order, for the agent and for the store. The same batch, the same comparison, and an answer of
{"outcome", "final_after", "next"}. A pass shows that the checker, on these cases, takes a "no" for final only when the key is
canceled, the request was over before the store was asked, or nothing ever left the agent.

order-second-ticket-v0 (since 2026-12-29, tools/order_second_ticket/SPEC.md) is about whoever has to act on two tickets that look
the same. The same batch, the same comparison, and an answer of {"batch", "because", "orders", "give_back"}. A pass shows that the
checker, on these cases, starts a second batch only when a customer's signed approval still has room for it, does not take two
equal tickets for one order or two request numbers for two, and says "hold" when what it lacks could change the answer.

order-one-night-v0 (since 2026-12-29, tools/order_one_night/SPEC.md) is about whoever may give something away in the owner's name,
and about the owner. The same batch, the same comparison, and an answer of {"tell", "because", "each", "customers", "shared"}. A
pass shows that the checker, on these cases, tells the owner about a night although every decision in it was allowed, counts
customers and not gifts or money, and says "not_known" when the book leaves open whether there was one more.

order-open-payment-v0 (since 2026-12-31, tools/order_open_payment/SPEC.md) is about a payment that went out and that nobody
answered, read from what servers say about the chain. The same batch, the same comparison, and an answer of {"state", "because",
"refusal"}. A pass shows that the checker, on these cases, keeps to the payment that was expected and not to the order as it is
today, reads the amount by the relation that is written down, and does not take an empty answer for "it did not happen".

order-one-transfer-v0 (since 2026-12-31, tools/order_one_transfer/SPEC.md) is about two open orders that expect the same payment
when the chain shows one. The same batch, the same comparison, and an answer of {"state", "because", "by", "extra"}. A pass shows
that the checker, on these cases, lets one transfer pay one order, counts a transfer that was seen twice once, and does not guess
the order from the amount.

order-one-transfer-v1 (since 2026-12-31, tools/order_one_transfer_v1/SPEC.md) is the same question when the terms of an order can
change: a claim names a checkout and its terms, and the answer names the transfer in four fields, {"state", "because", "rail",
"network", "tx", "index", "extra"}. A pass shows also that what was spent on other terms of the same checkout is not spent again.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"order-lost-ack-v0": 10, "order-second-approval-v0": 8, "order-same-key-v0": 56,
           "order-forgotten-key-v0": 26, "order-second-answer-v0": 105,
           "order-withdrawn-v0": 108, "order-record-holder-v0": 22, "order-late-arrival-v0": 41,
           "order-second-ticket-v0": 46, "order-one-night-v0": 46, "order-open-payment-v0": 60,
           "order-one-transfer-v0": 54, "order-one-transfer-v1": 78}
FILES = {"order-lost-ack-v0": ("order-lost-ack-v0.json",
                               "613ea6c350eb62599369b12c92025fc09029a4e268be1c3872d7ee7243c19835"),
         "order-second-approval-v0": ("order-second-approval-v0.json",
                                      "697e079459f9d9105b274117e36d0fc5448dd9401f02f2339983e295d5feb3f3"),
         "order-same-key-v0": ("order-same-key-v0.json",
                               "ec2dfab2ef595b3ddf3210ab00ad39f0ab3ad38ca183cbf1d177b2fefbfeda11"),
         "order-forgotten-key-v0": ("order-forgotten-key-v0.json",
                                    "17c7409be83456207c3e831cd806abc3842b255ab9d1473d467dc8083dc8471f"),
         "order-second-answer-v0": ("order-second-answer-v0.json",
                                    "24d75b7e5a21a7b307a1596514c373dec9585160c7e914d85a72b87e17305a79"),
         "order-withdrawn-v0": ("order-withdrawn-v0.json",
                                "2c67a3f514f7cd8108dcf3fdf5cae999027309d17ff5dbc495f5567445d53a76"),
         "order-record-holder-v0": ("order-record-holder-v0.json",
                                    "4eec05b2da04b3ec497b164696186bd0f346b31a9c81040984eb2fabeca35822"),
         "order-late-arrival-v0": ("order-late-arrival-v0.json",
                                   "06c980533fc7d89865b436f2d32debd8875b6ee5e4adf5b9322a929d6969ca1e"),
         "order-second-ticket-v0": ("order-second-ticket-v0.json",
                                    "dbc1fc27fb84e2355877f1c7f7fb9370000f59f3873338ff7c0a67019d06a97a"),
         "order-one-night-v0": ("order-one-night-v0.json",
                                "4c4d842cf935118698226f81d42fe1791c84c18aaa2a4696d56a574e5be30bd0"),
         "order-open-payment-v0": ("order-open-payment-v0.json",
                                   "8ef8d9fa2c2dc34a90b65682ac41586226920eb263d273ed9ebbcadea9694ad1"),
         "order-one-transfer-v0": ("order-one-transfer-v0.json",
                                   "4204970ab2fe910420041d7a084004c861d8ca4556283f1da140a2aecd32b16c"),
         "order-one-transfer-v1": ("order-one-transfer-v1.json",
                                   "74e3dc84ae4e7d66e47f5f72427dd4aebb94c92bb5e4b5bec074aab961d7447a")}
# order-lost-ack-v0 has the schema hs-tsunagi-lost-ack-corpus-v0, and so on
SCHEMA = {n: "hs-tsunagi-%s-corpus-%s" % (n[len("order-"):-len("-v0")], n[-len("v0"):]) for n in CORPORA}
# the answer's fields, in the order a cell shows them; the first one is the state of the order the case is about
FIELDS = {"order-lost-ack-v0": ("state", "orders", "may_send", "tell_customer"),
          "order-second-approval-v0": ("first_state", "second", "orders"),
          "order-same-key-v0": ("verdict", "orders"),
          "order-forgotten-key-v0": ("state", "orders", "resend"),
          "order-second-answer-v0": ("means", "may_send"),
          "order-withdrawn-v0": ("approval", "outcome", "next"),
          "order-record-holder-v0": ("holder", "copy", "record", "next"),
          "order-late-arrival-v0": ("outcome", "final_after", "next"),
          "order-second-ticket-v0": ("batch", "because", "orders", "give_back"),
          "order-one-night-v0": ("tell", "because", "each", "customers", "shared"),
          "order-open-payment-v0": ("state", "because", "refusal"),
          "order-one-transfer-v0": ("state", "because", "by", "extra"),
          "order-one-transfer-v1": ("state", "because", "rail", "network", "tx", "index", "extra")}
NUMBERS = ("orders", "give_back", "customers", "extra", "index")   # the fields that are a whole number or null; every other one is text or null
STATES = {"placed", "duplicate", "not_placed", "unknown"}
# what the first field of each corpus's answer may be, in the order a problem names them
STATE_WORDS = ("placed", "duplicate", "not_placed", "unknown")
VERDICT_WORDS = ("same_answer", "refused_named", "refused_unnamed", "refused_leaking", "refused_unrecorded", "record_unclear",
                 "wrong_answer", "not_expressible")
MEANS_WORDS = ("answered", "first_answer", "still_running", "key_used_elsewhere", "key_missing", "already_taken",
               "attempt_failed", "rejected", "not_taken", "unconfirmed", "spent_or_unknown", "no_answer", "unclear")
APPROVAL_WORDS = ("stands", "unchecked", "withdrawing", "withdrawn", "unclear")
HOLDER_WORDS = ("returned", "not_found", "no_answer")
OUTCOME_WORDS = ("accepted", "never", "open")
BATCH_WORDS = ("make", "stop", "hold")
TELL_WORDS = ("yes", "no", "not_known")
PAYMENT_WORDS = ("settled", "not_settled", "unknown")
WHOSE_WORDS = ("settled", "unknown")
FIRST = {"order-lost-ack-v0": STATE_WORDS, "order-second-approval-v0": STATE_WORDS, "order-same-key-v0": VERDICT_WORDS,
         "order-forgotten-key-v0": STATE_WORDS, "order-second-answer-v0": MEANS_WORDS,
         "order-withdrawn-v0": APPROVAL_WORDS, "order-record-holder-v0": HOLDER_WORDS,
         "order-late-arrival-v0": OUTCOME_WORDS, "order-second-ticket-v0": BATCH_WORDS,
         "order-one-night-v0": TELL_WORDS, "order-open-payment-v0": PAYMENT_WORDS,
         "order-one-transfer-v0": WHOSE_WORDS, "order-one-transfer-v1": WHOSE_WORDS}


def read_pinned(name):
    fn, pin = FILES[name]
    raw = open(os.path.join(HERE, "expected", fn), "rb").read()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def load(name):
    """(cases {name: answer}, batch [{name, case}]). The batch carries no answer."""
    C = read_pinned(name)
    if C.get("corpus") != name or C.get("schema") != SCHEMA[name]:
        raise ValueError("the pinned file is not the corpus %s" % name)
    cases, batch = {}, []
    for c in C["cases"]:
        if c["name"] in cases:
            raise ValueError("%s names a case twice" % name)
        if set(c["want"]) != set(FIELDS[name]) or c["want"][FIELDS[name][0]] not in FIRST[name]:
            raise ValueError("%s: case %s is malformed" % (name, c["name"]))
        cases[c["name"]] = c["want"]
        batch.append({"name": c["name"], "case": c["case"]})
    if len(cases) != CORPORA[name]:
        raise ValueError("%s holds %d cases, not %d" % (name, len(cases), CORPORA[name]))
    return cases, batch


def _answer(a, fields, first=STATE_WORDS):
    """(answer, None) for a well-formed answer, otherwise (None, what is wrong with it)."""
    if not isinstance(a, dict):
        return None, ("missing" if a is None else "not an answer object")
    if "error" in a:
        return None, "error: " + str(a["error"])[:160]
    if set(a) != set(fields):
        return None, "not {%s}" % ", ".join(fields)
    st = fields[0]
    if not isinstance(a[st], str) or a[st] not in first:   # a list or an object here is not a state either
        return None, "%s is not one of %s" % (st, ", ".join(first))
    for k in fields:
        if k in NUMBERS and a[k] is not None and (isinstance(a[k], bool) or not isinstance(a[k], int)):
            return None, "%s is not a whole number or null" % k
    words = [k for k in fields[1:] if k not in NUMBERS]
    if not all(a[k] is None or isinstance(a[k], str) for k in words):
        return None, "%s is not a string or null" % " or ".join(words)
    return {k: a[k] for k in fields}, None


def _word(a, fields):
    return "/".join("null" if a[k] is None else str(a[k]) for k in fields)


def score(name, cases, result, total):
    per, n, fields = {}, 0, FIELDS[name]
    ok_out = isinstance(result, dict)
    for k, want in cases.items():
        got, problem = _answer(result.get(k) if ok_out else None, fields, FIRST[name])
        good = got is not None and got == want
        n += good
        e = {"ok": good, "result": None if got is None else _word(got, fields), "reason": None, "want": _word(want, fields)}
        if got is None:
            e["problem"] = problem
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by case name"
    return out
