"""Builds tools/tsunagi/expected/order-one-night-v0.json, the corpus described in SPEC.md beside this file.

The keys are made from fixed seeds, so the file comes out byte for byte the same on every run. They are test keys and sign
nothing outside this corpus. The expected answers are written here by hand, case by case, from SPEC.md; no reader computes
them.

    python3 tools/order_one_night/build_corpus.py          writes the corpus
    python3 tools/order_one_night/build_corpus.py --check  fails if the file on disk differs from what this builds
"""
import hashlib
import json
import os
import sys

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "order-one-night-v0"
OUT = os.path.join(HERE, "..", "tsunagi", "expected", NAME + ".json")
OWNER, OTHER = (Ed25519PrivateKey.from_private_bytes(hashlib.sha256((NAME + " test key " + w).encode()).digest())
                for w in ("owner", "other"))
KID = "owner-1"
OPENS, CLOSES = "2026-12-18T17:00:00Z", "2026-12-19T01:00:00Z"
PIZZA, HUNDRED = 1500, 10000


def rule(customers=3, limit=None, since="2026-12-01T00:00:00Z", key=OWNER):
    p = {"type": "house_rule", "kid": KID, "since": since, "customers": customers, "limit": limit}
    text = json.dumps(p, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return {"payload": p, "sig_hex": key.sign(("%s house_rule\n%s" % (NAME, text)).encode("utf-8")).hex()}


def ticket(n, customer, taken_by, baked_by):
    return {"ticket": n, "customer": customer, "taken_by": taken_by, "baked_by": baked_by}


# the night: two people at the phone, two at the oven
TICKETS = [ticket("401", "Baker", "Ana", "Leo"), ticket("402", "Cole", "Ben", "Mia"), ticket("403", "Diaz", "Ana", "Mia"),
           ticket("404", "Evans", "Ben", "Leo"), ticket("405", "Ford", "Ana", "Leo"), ticket("406", None, "Ben", "Mia"),
           ticket("407", None, "Ana", "Leo"), ticket("408", "Baker", "Ben", "Mia")]


def gave(entry, ticket_no, at="19:10", why="complaint", amount=PIZZA):
    """at is a time of that evening, HH:MM; what comes after midnight is on the next day."""
    if isinstance(at, str) and len(at) == 5:
        at = "2026-12-%sT%s:00Z" % ("19" if at < "12:00" else "18", at)
    return {"entry": entry, "ticket": ticket_no, "at": at, "why": why, "amount": amount}


A, B, C = gave("g1", "401", "18:20"), gave("g2", "402", "19:40"), gave("g3", "403", "21:05")   # Baker, Cole, Diaz


def case(entries, the_rule=rule(), whole=True, tickets=None):
    public = OWNER.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    return {"owner_key": {"kid": KID, "ed25519_public_hex": public}, "rule": the_rule,
            "night": {"opens_at": OPENS, "closes_at": CLOSES}, "tickets": TICKETS if tickets is None else tickets,
            "book": {"whole": whole, "entries": list(entries)}}


def yes(n, shared=None):
    return {"tell": "yes", "because": "many_customers", "each": "allowed", "customers": n, "shared": shared}


def over(n, shared=None):
    return {"tell": "yes", "because": "over_limit", "each": "not_allowed", "customers": n, "shared": shared}


def no(n):
    return {"tell": "no", "because": "few_customers", "each": "allowed", "customers": n, "shared": None}


def open_(n, each="allowed"):
    return {"tell": "not_known", "because": "not_written_down", "each": each, "customers": n, "shared": None}


def no_rule(n):
    return {"tell": "not_known", "because": "no_rule", "each": "not_known", "customers": n, "shared": None}


def staff(**who):
    """The same night with other names at the phone or at the oven, ticket by ticket."""
    return [dict(t, **{k: v.get(t["ticket"], t[k]) for k, v in who.items()}) for t in TICKETS]


def cases():
    ana = staff(taken_by={"402": "Ana"})                                  # Ana took the three orders, Ben took others
    leo = staff(baked_by={"402": "Leo", "403": "Leo"})                    # Leo baked the three, Mia baked others
    all_ana = staff(taken_by={t["ticket"]: "Ana" for t in TICKETS})
    twenty = rule(limit=2000)
    return [
        ("ON-01-one-customer-100-dollars", "Nathan Strickland's: one customer was given $100 worth of food.",
         case([gave("g1", "401", amount=HUNDRED)]), no(1)),
        ("ON-02-three-customers-15-dollars", "Nathan Strickland's: three different customers were given a $15 pizza each. He agrees with "
         "every decision, and he wants to know.", case([A, B, C]), yes(3)),
        ("ON-03-one-person-took-the-three", "The same night, and Ana took all three orders. Ben took other orders.",
         case([A, B, C], tickets=ana), yes(3, "taken_by")),
        ("ON-04-one-person-took-every-order", "The same night, and Ana took every order there was.",
         case([A, B, C], tickets=all_ana), yes(3)),
        ("ON-05-one-person-baked-the-three", "The same night, and Leo baked all three. Mia baked others.",
         case([A, B, C], tickets=leo), yes(3, "baked_by")),
        ("ON-06-both", "Ana took the three orders and Leo baked them.",
         case([A, B, C], tickets=[dict(a, baked_by=b["baked_by"]) for a, b in zip(ana, leo)]), yes(3, "both")),
        ("ON-07-two-customers", "Two different customers.", case([A, B]), no(2)),
        ("ON-08-three-gifts-one-customer", "One customer complained three times, on two tickets.",
         case([A, gave("g2", "408", "20:15"), gave("g3", "401", "22:30")]), no(1)),
        ("ON-09-three-gifts-two-customers", "Three gifts, two customers.", case([A, B, gave("g3", "408", "20:15")]), no(2)),
        ("ON-10-five-gifts-four-customers", "Five gifts, four customers.",
         case([A, B, C, gave("g4", "404", "21:30"), gave("g5", "408", "22:00")]), yes(4)),
        ("ON-11-a-line-was-copied", "The second gift stands in the book twice, word for word.", case([A, B, B]), no(2)),
        ("ON-12-one-number-two-lines", "Two different lines carry the number g3. Somebody changed the book.",
         case([A, B, C, dict(C, ticket="404")]), open_(2)),
        ("ON-13-third-has-no-name", "Two customers are known, and nobody wrote down who the third was.",
         case([A, B, gave("g3", "406", "20:30")]), open_(2)),
        ("ON-14-nobody-has-a-name", "Two gifts, and nobody wrote down who the customers were. One, or two.",
         case([gave("g1", "406"), gave("g2", "407", "20:30")], rule(2)), open_(1)),
        ("ON-15-three-names-and-one-without", "Three known customers and one more without a name.",
         case([A, B, C, gave("g4", "406", "21:30")]), yes(3)),
        ("ON-16-no-name-one-ticket", "Three gifts on one ticket, and nobody wrote down whose it was. It is one customer.",
         case([gave("g1", "406"), gave("g2", "406", "19:30"), gave("g3", "406", "20:30")]), no(1)),
        ("ON-17-three-treats", "Three birthdays.", case([dict(x, why="treat") for x in (A, B, C)]), no(0)),
        ("ON-18-two-complaints-one-treat", "Two complaints and a birthday.", case([A, B, dict(C, why="treat")]), no(2)),
        ("ON-19-nobody-wrote-why", "Two complaints, and a third gift for which nobody wrote down why.",
         case([A, B, dict(C, why=None)]), open_(2)),
        ("ON-20-after-midnight", "One before midnight and two after it. It is one night.",
         case([gave("g1", "401", "23:50"), gave("g2", "402", "00:10"), gave("g3", "403", "00:40")]), yes(3)),
        ("ON-21-the-night-before", "The first of the three was the night before.",
         case([dict(A, at="2026-12-17T20:00:00Z"), B, C]), no(2)),
        ("ON-22-as-the-doors-open", "The first came in the very second the doors opened.", case([dict(A, at=OPENS), B, C]), yes(3)),
        ("ON-23-as-the-doors-close", "The third came in the very second the doors closed. That is no longer this night.",
         case([A, B, dict(C, at=CLOSES)]), no(2)),
        ("ON-24-no-time", "Nobody wrote down when the third gift was made.", case([A, B, dict(C, at=None)]), open_(2)),
        ("ON-25-book-not-whole-two", "Two customers are in the book, and the book is not whole.", case([A, B], whole=False), open_(2)),
        ("ON-26-book-not-whole-three", "Three customers are in the book, and the book is not whole. Three are enough.",
         case([A, B, C], whole=False), yes(3)),
        ("ON-27-book-not-whole-none", "The book is empty, and it is not whole.", case([], whole=False), open_(0)),
        ("ON-28-a-quiet-night", "The book is empty and whole.", case([]), no(0)),
        ("ON-29-each-below-the-limit", "The owner allows $20 at a time. Three customers with $15 each.", case([A, B, C], twenty), yes(3)),
        ("ON-30-one-above-the-limit", "The owner allows $20 at a time, and one customer was given $100.",
         case([gave("g1", "401", amount=HUNDRED)], twenty), over(1)),
        ("ON-31-exactly-the-limit", "The owner allows $15 at a time, and it was $15.", case([A], rule(limit=PIZZA)), no(1)),
        ("ON-32-one-cent-above", "The owner allows $14.99 at a time, and it was $15.", case([A], rule(limit=PIZZA - 1)), over(1)),
        ("ON-33-together-above-the-limit", "The owner allows $20 at a time. Two gifts of $15 are $30, and each is allowed.",
         case([A, B], twenty), no(2)),
        ("ON-34-a-treat-above-the-limit", "The owner allows $20 at a time, and a birthday got $100.",
         case([gave("g1", "401", why="treat", amount=HUNDRED)], twenty), over(0)),
        ("ON-35-many-and-above-the-limit", "Three customers, and one of them was given more than the owner allows.",
         case([A, B, dict(C, amount=HUNDRED)], twenty), over(3)),
        ("ON-36-this-owner-says-two", "Another owner wants to know at two customers.", case([A, B], rule(2)), yes(2)),
        ("ON-37-this-owner-says-five", "Another owner wants to know at five customers. Three were unhappy.",
         case([A, B, C], rule(5)), no(3)),
        ("ON-38-no-rule", "The owner never said when to call.", case([A, B, C], None), no_rule(3)),
        ("ON-39-somebody-elses-rule", "Somebody else signed the rule.", case([A, B, C], rule(5, key=OTHER)), no_rule(3)),
        ("ON-40-rule-written-that-night", "The rule was written at ten in the evening, after the third gift.",
         case([A, B, C], rule(5, since="2026-12-18T22:00:00Z")), no_rule(3)),
        ("ON-41-rule-as-the-doors-open", "The rule holds from the very second the doors opened.", case([A, B, C], rule(since=OPENS)), yes(3)),
        ("ON-42-rule-says-zero", "The rule says to call at zero customers.", case([A], rule(0)), no_rule(1)),
        ("ON-43-ticket-is-missing", "The third gift names a ticket that the night does not have.",
         case([A, B, gave("g3", "499", "20:30")]), open_(2)),
        ("ON-44-two-tickets-one-number", "Two tickets carry the number 403, one of them for a customer who is in the book already.",
         case([A, B, C], tickets=TICKETS + [ticket("403", "Cole", "Ben", "Leo")]), open_(2)),
        ("ON-45-doubtful-and-above-the-limit", "Nobody wrote down when $100 were given away, and the owner allows $20 at a time.",
         case([dict(A, at=None, amount=HUNDRED)], twenty), open_(0, "not_known")),
        ("ON-46-nobody-wrote-who-took-it", "Ana took two of the three orders, and nobody wrote down who took the other one.",
         case([A, B, C], tickets=staff(taken_by={"402": None})), yes(3)),
    ]


def build():
    out = {"schema": "hs-tsunagi-one-night-corpus-v0", "corpus": NAME, "spec": "tools/order_one_night/SPEC.md",
           "keys": "test keys made from fixed seeds in tools/order_one_night/build_corpus.py; they sign nothing else",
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
