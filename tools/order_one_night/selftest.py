"""Self-test for order-one-night-v0: both readers answer every case as the corpus expects, `tell` is what every way to fill in the
missing facts says and `not_known` when they disagree, and each of fifteen plausible wrong readers is caught by at least one case.
Run from the repository root:

    python3 tools/order_one_night/selftest.py
"""
import copy
import itertools
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-one-night-v0.json")
FAILS = 0


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def every_way(case, rule, opens, closes):
    """What `tell` would be, for every way to fill in what nobody wrote down: whose a ticket was, why something was given, whether a
    doubtful line is true, and how many lines are missing from a book that is not whole."""
    sure, doubtful = reader.tonight(case, opens, closes)
    lines = [(e, (e["why"],) if e["why"] in ("complaint", "treat") else ("complaint", "treat")) for e in sure]
    lines += [(e, (None, e["why"]) if e["why"] in ("complaint", "treat") else (None, "complaint", "treat")) for e in doubtful]
    names, nameless = {x["customer"] for x in case["tickets"] if isinstance(x["customer"], str)}, []
    for i, (e, _) in enumerate(lines):
        own = reader.ticket_of(case, e)
        if own is None or not isinstance(own["customer"], str):
            mark = i if own is None else own["ticket"]
            mark in nameless or nameless.append(mark)
    names = sorted(names) + ["somebody %d" % i for i in range(len(nameless))]
    told = set()
    for whys in itertools.product(*(w for _, w in lines)):
        for who in itertools.product(names, repeat=len(nameless)):
            unhappy, above = set(), False
            for i, ((e, _), why) in enumerate(zip(lines, whys)):
                if why is None:
                    continue
                own = reader.ticket_of(case, e)
                mark = i if own is None else own["ticket"]
                above |= rule["limit"] is not None and e["amount"] > rule["limit"]
                if why == "complaint":
                    unhappy.add(who[nameless.index(mark)] if mark in nameless else own["customer"])
            missing = (0,) if case["book"]["whole"] is True else (0, rule["customers"])
            told |= {above or len(unhappy) + n >= rule["customers"] for n in missing}
    return "not_known" if len(told) == 2 else "yes" if True in told else "no"


WRONG = ("every decision was right, so there is nothing to tell", "it adds the money up", "every gift is a customer",
         "a treat is a complaint", "a customer without a name is another customer", "a customer without a name does not count",
         "the date is the night", "what is not in the book did not happen", "a copied line is another gift", "the number is always three",
         "anybody's signature will do", "a rule written afterwards will do", "whoever they share is named, also when it was everybody",
         "the limit is for the whole night", "many is not allowed")


def lax(name, new, case):
    """reader.read with one of its functions replaced."""
    keep = getattr(reader, name)
    setattr(reader, name, new(keep))
    try:
        return reader.read(case)
    finally:
        setattr(reader, name, keep)


def wrong(kind, case):
    """The answer of a reader with one plausible mistake."""
    right = reader.read(case)
    entries, rule = case["book"]["entries"], (case["rule"] or {"payload": {}})["payload"]
    few = dict(right, tell="no", shared=None)
    if kind == WRONG[0]:
        return few if right["because"] == "many_customers" else right
    if kind == WRONG[1]:
        return right if right["because"] == "no_rule" else dict(right, tell="yes" if sum(e["amount"] for e in entries) >= 4500 else "no")
    if kind == WRONG[2]:
        for i, e in enumerate(entries):
            case["tickets"].append({"ticket": "new %d" % i, "customer": "new %d" % i, "taken_by": None, "baked_by": None})
            e["ticket"] = "new %d" % i
        return dict(reader.read(case), shared=right["shared"])
    if kind == WRONG[3]:
        for e in entries:
            e["why"] = "complaint"
        return reader.read(case)
    if kind == WRONG[4]:
        for i, x in enumerate(case["tickets"]):
            x["customer"] = x["customer"] or "nobody %d" % i
        return reader.read(case)
    if kind == WRONG[5]:
        unnamed = {x["ticket"] for x in case["tickets"] if x["customer"] is None}
        case["book"]["entries"] = [e for e in entries if e["ticket"] not in unnamed]
        return reader.read(case)
    if kind == WRONG[6]:
        case["book"]["entries"] = [e for e in entries if str(e["at"])[:10] == case["night"]["opens_at"][:10]]
        return reader.read(case)
    if kind == WRONG[7]:
        case["book"]["whole"] = True
        return reader.read(case)
    if kind == WRONG[8]:      # counts lines, so that a copy makes one more
        n = sum(e["why"] == "complaint" for e in entries)
        return dict(right, tell="yes") if len(entries) > len({reader.canon(e) for e in entries}) and n >= rule.get("customers", n + 1) else right
    if kind == WRONG[9]:
        return lax("house_rule", lambda keep: lambda c, o: dict(keep(c, o) or {"limit": None}, customers=3), case)
    if kind == WRONG[10]:
        return lax("Ed25519PublicKey", lambda _: type("Any", (), {"from_public_bytes": staticmethod(
            lambda b: type("K", (), {"verify": lambda *a: None})())}), case)
    if kind == WRONG[11]:
        return lax("house_rule", lambda keep: lambda c, o: keep(c, reader.moment("9999-12-31T00:00:00Z")), case)
    if kind == WRONG[12]:
        case["tickets"].append({"ticket": "x", "customer": None, "taken_by": "somebody else", "baked_by": "somebody else"})
        return reader.read(case)
    if kind == WRONG[13]:
        limit = rule.get("limit")
        return dict(right, tell="yes", each="not_allowed") if limit is not None and sum(e["amount"] for e in entries) > limit else right
    if kind == WRONG[14]:
        return dict(right, each="not_allowed") if right["because"] == "many_customers" else right
    raise ValueError(kind)


def main():
    C = json.load(open(CORPUS, encoding="utf-8"))
    want, by = {c["name"]: c["want"] for c in C["cases"]}, {c["name"]: c["case"] for c in C["cases"]}
    t("the corpus holds 46 cases", len(want) == 46 and len(C["cases"]) == 46)
    one, three = want["ON-01-one-customer-100-dollars"], want["ON-02-three-customers-15-dollars"]
    paid = [sum(e["amount"] for e in by[n]["book"]["entries"]) for n in sorted(by)[:2]]
    t("Nathan Strickland's two nights: more money and nothing to tell, less money and the phone rings, every decision allowed",
      paid[0] > paid[1] and (one["tell"], three["tell"]) == ("no", "yes") and one["each"] == three["each"] == "allowed")
    t("python reader: every case", all(reader.read(c["case"]) == c["want"] for c in C["cases"]))
    off, n = [], 0
    for name, case in by.items():
        opens, closes = (reader.moment(case["night"][k]) for k in ("opens_at", "closes_at"))
        rule = reader.house_rule(case, opens)
        if rule is not None:
            n += 1
            every_way(case, rule, opens, closes) == want[name]["tell"] or off.append(name)
    t("tell is what every way to fill in the missing facts says, and not_known when they disagree (%d cases with a rule)%s"
      % (n, ": " + ", ".join(off) if off else ""), n == 42 and not off)
    with tempfile.TemporaryDirectory() as d:
        src, dst, alone = (os.path.join(d, x) for x in ("in.json", "out.json", "one.json"))
        json.dump([{"name": c["name"], "case": c["case"]} for c in C["cases"]] + [{"name": "broken", "case": {}}], open(src, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
        p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "reader.py"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        py = json.load(open(dst, encoding="utf-8")) if p.returncode == 0 else {}
        json.dump(by["ON-03-one-person-took-the-three"], open(alone, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), alone], capture_output=True, text=True, encoding="utf-8")
        js1 = json.loads(r.stdout) if r.returncode == 0 else None
    broken = [set(x.pop("broken", {})) for x in (js, py)]
    t("javascript reader: every case", js == want)
    t("python reader as a program: every case", py == want)
    t("a broken case is an error of its own in both and does not take the others with it", broken == [{"error"}, {"error"}])
    t("javascript reader: one case from a file", js1 == want["ON-03-one-person-took-the-three"])
    for kind in WRONG:
        acts = lambda a: {k: v for k, v in a.items() if k != "because"}   # noqa: E731  another reason for the same answer is not counted
        caught = sorted(c["name"][:5] for c in C["cases"] if acts(wrong(kind, copy.deepcopy(c["case"]))) != acts(c["want"]))
        t("wrong reader '%s' is caught (%s)" % (kind, ", ".join(caught) or "by no case"), bool(caught))
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file is what build_corpus.py makes", r.returncode == 0)
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
