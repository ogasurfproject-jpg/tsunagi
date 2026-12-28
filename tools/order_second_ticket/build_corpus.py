"""Builds tools/tsunagi/expected/order-second-ticket-v0.json, the corpus described in SPEC.md beside this file.

The keys are made from fixed seeds, so the file comes out byte for byte the same on every run. They are test keys and sign
nothing outside this corpus. The expected answers are written here by hand, case by case, from SPEC.md; no reader computes
them.

    python3 tools/order_second_ticket/build_corpus.py          writes the corpus
    python3 tools/order_second_ticket/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-second-ticket-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")
CUSTOMER, OTHER = (Ed25519PrivateKey.from_private_bytes(hashlib.sha256((NAME + " test key " + w).encode()).digest())
                   for w in ("customer", "other"))
KID = "customer-1"


def digest(what):
    return "sha256:" + hashlib.sha256(what).hexdigest()


SIX = digest(b"4 cheese, 2 pepperoni, pickup 7 pm")
OTHER_SIX = digest(b"6 pepperoni, pickup 7 pm")
PRICE = 9600
T1, T2, T3 = "2026-12-18T18:17:00Z", "2026-12-18T18:18:00Z", "2026-12-18T18:21:00Z"   # the register's clock, ticket by ticket
ASKED = "2026-12-18T18:22:00Z"


def signed(payload, key=CUSTOMER):
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"payload": payload, "sig_hex": key.sign(("%s %s\n%s" % (NAME, payload["type"], text)).encode("utf-8")).hex()}


def approval(name, orders=1, limit=PRICE, items=SIX, at="2026-12-18T18:16:30Z", key=CUSTOMER):
    return signed({"type": "approval", "kid": KID, "approval_id": name, "items_digest": items, "orders": orders, "limit": limit,
                   "approved_at": at}, key)


def listed(count, as_of=ASKED, key=CUSTOMER):
    """What the customer signs: up to as_of there are count approvals for this restaurant."""
    return signed({"type": "approval_list", "kid": KID, "as_of": as_of, "count": count}, key)


def ticket(n, request, approval_id, items=SIX, amount=PRICE):
    return {"ticket": n, "request_key": request, "approval_id": approval_id, "items_digest": items, "amount": amount,
            "accepted_at": {418: T1, 419: T2, 420: T3}[n]}


def charges(*what, whole=True):
    return {"whole": whole, "charges": [{"charge_id": "ch-%d" % (i + 1), "amount": a, "state": s} for i, (a, s) in enumerate(what)]}


PAID, BACK, UNKNOWN = (PRICE, "captured"), (PRICE, "reversed"), (PRICE, "unknown")
TWICE, ONCE = charges(PAID, PAID), charges(PAID)
FIRST = ticket(418, "rq-a17", "A17")
A17, B18 = approval("A17"), approval("B18", at="2026-12-18T18:17:40Z")
TO_100 = approval("A17", limit=10000)


def case(second, approvals, approval_list, payments, first=FIRST, more=()):
    public = CUSTOMER.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return {"customer_key": {"kid": KID, "ed25519_public_hex": public},
            "tickets": [t for t in [first, second] + list(more) if t], "approvals": list(approvals), "approval_list": approval_list,
            "payments": payments}


def want(batch, because, orders=None, give_back=None):
    return {"batch": batch, "because": because, "orders": orders, "give_back": give_back}


def cases():
    again = ticket(419, "rq-a17", "A17")       # the app sent the same request again
    own = ticket(419, "rq-b18", "B18")         # a request of its own, for an approval of its own
    spent = ticket(419, "rq-b18", "A17")       # a request of its own, for the first approval
    bare = ticket(419, None, None)             # names nothing
    unnamed = ticket(419, "rq-b18", None)      # a request of its own, and no approval
    half = charges(PAID, UNKNOWN, whole=False)
    held = want("hold", "not_known")
    return [
        ("ST-01-case-a", "Nathan Strickland's case A. One approval. The confirmation got lost and the app sent the same request again.",
         case(again, [A17], listed(1), TWICE), want("stop", "same_request", 1, PRICE)),
        ("ST-02-case-b", "Nathan Strickland's case B. The customer approved six more for the other team.",
         case(own, [A17, B18], listed(2), TWICE), want("make", "approved", 2, 0)),
        ("ST-03-case-c", "Nathan Strickland's case C. Only the first approval can be seen, the second ticket names nothing, and nobody "
         "knows what became of the second charge.",
         case(bare, [A17], None, half), held),
        ("ST-04-case-d", "Nathan Strickland's case D. One approval of up to $100. After a timeout the app made a second request of its "
         "own under it.",
         case(spent, [TO_100], listed(1), TWICE), want("stop", "approval_used", 1, PRICE)),
        ("ST-05-case-a-hidden", "Case A, second round: the customer's approvals are hidden. The register still shows one request twice.",
         case(again, [], None, TWICE), want("stop", "same_request", 1, PRICE)),
        ("ST-06-case-b-hidden", "Case B, second round. The ticket says that there is a second approval, and nobody can see it.",
         case(own, [], None, TWICE), held),
        ("ST-07-case-c-hidden", "Case C, second round. Now the first approval cannot be seen either.",
         case(bare, [], None, half), held),
        ("ST-08-case-d-hidden", "Case D, second round. Both tickets name one approval, and nobody can see how many orders it is good for.",
         case(spent, [], None, TWICE), held),
        ("ST-09-b-and-d-are-one", "Cases B and D, second round, at a register that does not write down which approval a ticket names. The "
         "two nights are the same record.",
         case(unnamed, [], None, TWICE, first=ticket(418, "rq-a17", None)), held),
        ("ST-10-a-charged-once", "Case A, and the customer was charged once. There is nothing to pay back.",
         case(again, [A17], listed(1), ONCE), want("stop", "same_request", 1, 0)),
        ("ST-11-d-charged-once", "Case D, and the customer was charged once. It is still one order.",
         case(spent, [TO_100], listed(1), ONCE), want("stop", "approval_used", 1, 0)),
        ("ST-12-b-charged-once", "Case B, and the second charge has not come yet. The other team is still hungry.",
         case(own, [A17, B18], listed(2), ONCE), want("make", "approved", 2, 0)),
        ("ST-13-room-in-the-limit", "One order of up to $200. Two times $96 would fit, and it is still one order.",
         case(spent, [approval("A17", limit=20000)], listed(1), TWICE), want("stop", "approval_used", 1, PRICE)),
        ("ST-14-two-approved-at-once", "One approval for two orders of up to $200 in all, and a request for each.",
         case(spent, [approval("A17", 2, 20000)], listed(1), TWICE), want("make", "approved", 2, 0)),
        ("ST-15-two-for-one-hundred", "One approval for two orders of up to $100 in all. Each is below it, and together they are not.",
         case(spent, [approval("A17", 2, 10000)], listed(1), TWICE), want("stop", "over_limit", 1, PRICE)),
        ("ST-16-exactly-the-limit", "One approval for two orders of up to $192 in all, to the cent.",
         case(spent, [approval("A17", 2, 2 * PRICE)], listed(1), TWICE), want("make", "approved", 2, 0)),
        ("ST-17-one-cent-over", "The same with a limit that is one cent lower.",
         case(spent, [approval("A17", 2, 2 * PRICE - 1)], listed(1), TWICE), want("stop", "over_limit", 1, PRICE)),
        ("ST-18-third-of-two", "One approval for two orders, and a third ticket under it.",
         case(spent, [approval("A17", 2, 50000)], listed(1), charges(PAID, PAID, PAID), more=[ticket(420, "rq-c19", "A17")]),
         want("stop", "approval_used", 2, PRICE)),
        ("ST-19-third-approval", "Three approvals and three tickets.",
         case(own, [A17, B18, approval("C19", at="2026-12-18T18:20:10Z")], listed(3), charges(PAID, PAID, PAID),
              more=[ticket(420, "rq-c19", "C19")]), want("make", "approved", 3, 0)),
        ("ST-20-only-one-ticket", "There is no second ticket. The first one rests on its approval.",
         case(None, [A17], listed(1), ONCE), want("make", "approved", 1, 0)),
        ("ST-21-same-key-other-pizzas", "Six other pizzas came under the first request's key.",
         case(ticket(419, "rq-a17", "A17", items=OTHER_SIX), [A17], listed(1), TWICE), want("hold", "key_reused")),
        ("ST-22-same-key-other-amount", "The same pizzas at twice the amount came under the first request's key.",
         case(ticket(419, "rq-a17", "A17", amount=2 * PRICE), [A17], listed(1), charges(PAID, (2 * PRICE, "captured"))),
         want("hold", "key_reused")),
        ("ST-23-same-key-second-approval", "The customer did approve six more, and the app sent them under the first request's key. "
         "Stopping it would leave the other team hungry.",
         case(ticket(419, "rq-a17", "B18"), [A17, B18], listed(2), TWICE), want("hold", "key_reused")),
        ("ST-24-same-key-names-nothing", "The first request again, and this time the app did not send the approval along.",
         case(ticket(419, "rq-a17", None), [A17], listed(1), TWICE), want("stop", "same_request", 1, PRICE)),
        ("ST-25-no-keys-at-all", "Neither ticket has a request key. Two missing keys are not the same key, and the approval is used up.",
         case(ticket(419, None, "A17"), [TO_100], listed(1), TWICE, first=ticket(418, None, "A17")),
         want("stop", "approval_used", 1, PRICE)),
        ("ST-26-approved-other-pizzas", "The second approval is for six other pizzas.",
         case(own, [A17, approval("B18", items=OTHER_SIX)], listed(2), TWICE), want("hold", "other_items")),
        ("ST-27-forged-and-listed", "Somebody else signed the second approval, and the customer's own list has one.",
         case(own, [A17, approval("B18", key=OTHER)], listed(1), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-28-forged-no-list", "Somebody else signed the second approval, and there is no list.",
         case(own, [A17, approval("B18", key=OTHER)], None, TWICE), held),
        ("ST-29-approved-no-list", "The customer signed the second approval. A list is not needed for a yes.",
         case(own, [A17, B18], None, TWICE), want("make", "approved", 2, 0)),
        ("ST-30-app-made-the-name-up", "The ticket names an approval, and the customer's list has only the first one.",
         case(own, [A17], listed(1), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-31-names-nothing-one-approval", "The ticket names nothing, and the customer's list has only the first approval.",
         case(bare, [A17], listed(1), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-32-names-nothing-one-left", "The ticket names nothing, and the second approval is there and not used.",
         case(unnamed, [A17, B18], listed(2), TWICE), want("hold", "which_approval")),
        ("ST-33-names-nothing-other-pizzas-left", "The ticket names nothing, and the approval that is left is for other pizzas.",
         case(unnamed, [A17, approval("B18", items=OTHER_SIX)], listed(2), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-34-names-nothing-too-little-left", "The ticket names nothing, and the approval that is left is for up to $95.99.",
         case(unnamed, [A17, approval("B18", limit=PRICE - 1)], listed(2), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-35-list-before-the-ticket", "The customer's list ends one second before the second ticket. An approval may have come after it.",
         case(bare, [A17], listed(1, "2026-12-18T18:17:59Z"), TWICE), held),
        ("ST-36-list-at-the-ticket", "The customer's list ends in the very second of the second ticket.",
         case(bare, [A17], listed(1, T2), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-37-list-names-no-time", "The customer's list does not say up to when it holds.",
         case(bare, [A17], listed(1, None), TWICE), held),
        ("ST-38-one-is-missing", "The customer's list has two approvals, and one of them has not reached the kitchen.",
         case(bare, [A17], listed(2), TWICE), held),
        ("ST-39-list-by-somebody-else", "Somebody else signed the list.",
         case(bare, [A17], listed(1, key=OTHER), TWICE), held),
        ("ST-40-same-approval-twice", "The first approval arrived twice. It is one approval.",
         case(bare, [A17, A17], listed(1), TWICE), want("stop", "no_approval", 1, PRICE)),
        ("ST-41-two-under-one-name", "The customer signed two different approvals with the same name, for one order and for two.",
         case(spent, [A17, approval("A17", 2, 20000)], listed(2), TWICE), held),
        ("ST-42-approved-for-no-order", "The second approval says that it is good for 0 orders.",
         case(own, [A17, approval("B18", 0)], listed(2), TWICE), held),
        ("ST-43-not-all-charges", "Case A, and the payment history is not whole. The oven does not have to wait for it, the money does.",
         case(again, [A17], listed(1), charges(PAID, whole=False)), want("stop", "same_request", 1)),
        ("ST-44-charge-unknown", "Case D, and nobody knows yet whether the second charge went through.",
         case(spent, [TO_100], listed(1), charges(PAID, UNKNOWN)), want("stop", "approval_used", 1)),
        ("ST-45-already-paid-back", "Case A, and the second charge was already reversed.",
         case(again, [A17], listed(1), charges(PAID, BACK)), want("stop", "same_request", 1, 0)),
        ("ST-46-charged-more-the-second-time", "Case A, and the second charge was $106. All of it goes back.",
         case(again, [A17], listed(1), charges(PAID, (10600, "captured"))), want("stop", "same_request", 1, 10600)),
    ]


def build():
    out = {"schema": "hs-tsunagi-second-ticket-corpus-v0", "corpus": NAME, "spec": "tools/order_second_ticket/SPEC.md",
           "keys": "test keys made from fixed seeds in tools/order_second_ticket/build_corpus.py; they sign nothing else",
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
