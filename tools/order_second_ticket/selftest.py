"""Self-test for order-second-ticket-v0: both readers answer every case as the corpus expects, the two tickets of Nathan
Strickland's four nights read the same, nights B and D become the same record once the approvals and their names are gone, and
each of thirteen plausible wrong readers is caught by at least one case. Run from the repository root:

    python3 tools/order_second_ticket/selftest.py
"""
import copy
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-second-ticket-v0.json")
FAILS = 0


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def answer(case, batch, because):
    """What a reader that decides so would answer for the orders and the money."""
    n = {"make": len(case["tickets"]), "stop": len(case["tickets"]) - 1, "hold": None}[batch]
    if n is None:
        return {"batch": batch, "because": because, "orders": None, "give_back": None}
    pay = case["payments"]
    known = pay["whole"] is True and all(c["state"] in ("captured", "reversed") for c in pay["charges"])
    taken = sum(c["amount"] for c in pay["charges"] if c["state"] == "captured")
    return {"batch": batch, "because": because, "orders": n,
            "give_back": max(0, taken - sum(x["amount"] for x in case["tickets"][:n])) if known else None}


WRONG = ("two equal tickets are one order", "another request number is another order", "every charge is an order",
         "a charge below the limit is approved", "what is not seen does not exist", "what the register took is approved",
         "the name on the ticket is enough", "anybody's signature will do", "the list need not be new", "the list need not be complete",
         "no name, so it is the approval that is left", "one key is one order, whatever came with it", "the second charge always goes back")


def wrong(kind, case):
    """The answer of a reader with one plausible mistake."""
    right, last, before = reader.read(case), case["tickets"][-1], case["tickets"][:-1]
    new_key = isinstance(last["request_key"], str) and last["request_key"] not in [x["request_key"] for x in before]
    if kind == WRONG[0]:      # leaves the other team hungry
        twin = any((x["items_digest"], x["amount"]) == (last["items_digest"], last["amount"]) for x in before)
        return answer(case, "stop", "same_request") if twin else right
    if kind == WRONG[1]:
        return answer(case, "make", "approved") if new_key else right
    if kind == WRONG[2]:
        n = sum(c["state"] == "captured" for c in case["payments"]["charges"])
        return answer(case, "make" if n >= len(case["tickets"]) else "stop", right["because"])
    if kind == WRONG[3]:      # looks at each ticket alone
        limits = [i["payload"]["limit"] for i in case["approvals"] if i["payload"]["approval_id"] == last["approval_id"]]
        return answer(case, "make", "approved") if new_key and limits and last["amount"] <= max(limits) else right
    if kind == WRONG[4]:
        return answer(case, "stop", "no_approval") if right["because"] == "not_known" else right
    if kind == WRONG[5]:
        return answer(case, "make", "approved") if right["because"] == "not_known" else right
    if kind == WRONG[6]:
        used = [x["approval_id"] for x in before]
        return answer(case, "make", "approved") if isinstance(last["approval_id"], str) and last["approval_id"] not in used else right
    if kind == WRONG[7]:
        keep = reader.Ed25519PublicKey
        reader.Ed25519PublicKey = type("Any", (), {"from_public_bytes": staticmethod(lambda b: type("K", (), {"verify": lambda *a: None})())})
        try:
            return reader.read(case)
        finally:
            reader.Ed25519PublicKey = keep
    if kind in (WRONG[8], WRONG[9]):
        keep = reader.seen_all

        def lax(c, known, ticket):
            p = reader.signed(c["approval_list"], c["customer_key"], "approval_list")
            as_of = reader.moment(p.get("as_of")) if p else None
            new = as_of is not None and as_of >= reader.moment(ticket["accepted_at"])
            return bool(p) and (p["count"] == len(known) if kind == WRONG[8] else new)
        reader.seen_all = lax
        try:
            return reader.read(case)
        finally:
            reader.seen_all = keep
    if kind == WRONG[10]:
        return answer(case, "make", "approved") if right["because"] == "which_approval" else right
    if kind == WRONG[11]:
        return answer(case, "stop", "same_request") if right["because"] == "key_reused" else right
    if kind == WRONG[12]:
        return dict(right, give_back=last["amount"]) if right["batch"] == "stop" else right
    raise ValueError(kind)


def main():
    C = json.load(open(CORPUS, encoding="utf-8"))
    want = {c["name"]: c["want"] for c in C["cases"]}
    by = {c["name"]: c["case"] for c in C["cases"]}
    t("the corpus holds 46 cases", len(want) == 46 and len(C["cases"]) == 46)
    faces = set()
    for c in C["cases"][:8]:
        a, b = c["case"]["tickets"]
        faces.add((a["items_digest"], a["amount"]) == (b["items_digest"], b["amount"]))
    t("the two tickets of the four nights read the same", faces == {True})
    t("and the nights are decided differently", [want[c["name"]]["batch"] for c in C["cases"][:8]]
      == ["stop", "make", "hold", "stop", "stop", "hold", "hold", "hold"])
    bare = {}
    for n in ("ST-06-case-b-hidden", "ST-08-case-d-hidden"):
        x = copy.deepcopy(by[n])
        for k in x["tickets"]:
            k["approval_id"] = None
        bare[n] = x
    t("without the approvals and their names nights B and D are one record, ST-09",
      bare["ST-06-case-b-hidden"] == bare["ST-08-case-d-hidden"] == by["ST-09-b-and-d-are-one"])
    t("python reader: every case", all(reader.read(c["case"]) == c["want"] for c in C["cases"]))
    with tempfile.TemporaryDirectory() as d:
        src, dst, one = (os.path.join(d, n) for n in ("in.json", "out.json", "one.json"))
        json.dump([{"name": c["name"], "case": c["case"]} for c in C["cases"]] + [{"name": "broken", "case": {}}], open(src, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "reader.py"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        py = json.load(open(dst, encoding="utf-8")) if p.returncode == 0 else {}
        json.dump(by["ST-02-case-b"], open(one, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), one], capture_output=True, text=True, encoding="utf-8")
        js1 = json.loads(r.stdout) if r.returncode == 0 else None
    broken = [set(x.pop("broken", {})) for x in (js, py)]
    t("javascript reader: every case", js == want)
    t("python reader as a program: every case", py == want)
    t("a broken case is an error of its own in both and does not take the others with it", broken == [{"error"}, {"error"}])
    t("javascript reader: one case from a file", js1 == want["ST-02-case-b"])
    for kind in WRONG:
        acts = lambda a: (a["batch"], a["orders"], a["give_back"])   # noqa: E731  another reason for the same act is not counted
        caught = sorted(c["name"][:5] for c in C["cases"] if acts(wrong(kind, copy.deepcopy(c["case"]))) != acts(c["want"]))
        t("wrong reader '%s' is caught (%s)" % (kind, ", ".join(caught) or "by no case"), bool(caught))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
