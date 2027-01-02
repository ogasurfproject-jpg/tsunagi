#!/usr/bin/env python3
"""Offline test of the trust-chain cases: our reader gives every answer on new seeds, and readers that are wrong in one place do not.

    python3 tools/nomos_chain/selftest.py [how many seeds]"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import compare as C  # noqa: E402
import make_cases as M  # noqa: E402
import reader as R  # noqa: E402

FAILED = []


def check(what, ok):
    print(("ok  " if ok else "NG  ") + what)
    if not ok:
        FAILED.append(what)


def answers(batch, module=R):
    return {c["name"]: module.not_passing(module.read(c["allow"]), module.read(c["deny"]), json.loads(c["jwks"])) for c in batch}


def with_change(**names):
    """Our reader with some of its functions replaced, as a module of its own."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("changed_reader", os.path.join(HERE, "reader.py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    for k, v in names.items():
        setattr(m, k, v)
    return m


def main(n):
    seeds = [hashlib.sha256(b"nomos-chain-selftest-%d" % i).hexdigest() for i in range(n)]
    made = [M.make(s) for s in seeds]
    check("%d seeds, %d cases: our reader gives every answer" % (n, sum(len(b) for _, b, _ in made)), all(answers(b) == a for a, b, _ in made))
    check("the same seed gives the same bytes, another seed other ones", M.make(seeds[0]) == made[0] and made[0] != made[1])
    check("each of the 21 checks is the one that must not pass at least once on every seed, and some bundles have nothing wrong", all(
        {x for v in a.values() for x in v} == set(M.CHECKS) and sum(not v for v in a.values()) == M.ALONE for a, _, _ in made))
    check("every kind of fault stands alone once, and %d different pairs stand together" % M.PAIRS, all(
        sorted(w for w in notes.values() if "; and " not in w) == sorted([*M.FAULTS, *["nothing wrong"] * M.ALONE])
        and len({w for w in notes.values() if "; and " in w}) == M.PAIRS == len(notes) - len(M.FAULTS) - M.ALONE for _, _, notes in made))
    check("a batch says nothing about an answer: three texts and a number for a name", all(
        sorted(c) == ["allow", "deny", "jwks", "name"] and c["name"] == "n%02d" % i for _, b, _ in made for i, c in enumerate(b)))
    check("no identifier of a real bundle is in them", not any(x in json.dumps(b) for _, b, _ in made for x in ("feedoracle", "tooloracle", "agentnomos", "exr1_40c4bc9a9f61988b", "0x02a1d1dd")))
    forms = {("consumer_id",): "L-L", ("subject_id",): r"L\.example", ("route",): "/v1/L/L", ("audience",): "L", ("nonce",): "H{32}", ("intent_id",): "int1_H{32}",
             ("request_id",): "rq-H{16}", ("key_id",): r"L-L\.kH{6}", ("duration_ms",): r"[0-9]+\.[0-9]{1,2}0?(e1|E-1)?",
             ("admission_policy_version", "policy_version"): r"20H{2}-[0-9]{2}-[0-9]{2}\.r[0-9]{1,2}"}
    forms = {k: re.compile(x.replace("L", "[a-z0-9]{3,10}").replace("H", "[0-9a-f]")) for ks, x in forms.items() for k in ks}

    def fields(v):
        for k, x in v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ():
            if k in forms and isinstance(x, str):
                yield k, str.__str__(x)
            yield from fields(x)
    check("no field shows by its form that something was done to it", all(
        forms[k].fullmatch(x) for _, b, _ in made for c in b for t in ("allow", "deny") for k, x in fields(R.read(c[t]))))
    check("most bundles with nothing wrong hold a digest that no table names, and the receipt does not hold it", sum(
        any(k.split(".")[-1] in ("digest", "source", "ref") and k not in R.NAMED and x.startswith("sha256:") for k, x in R.leaves(R.read(c["allow"])).items())
        for a, b, _ in made for c in b if not a[c["name"]]) > len(made) * M.ALONE / 3)
    some = made[:5]
    for name in M.CHECKS:
        never = lambda *x, name=name: [k for k in R.not_passing(*x) if k != name]                         # noqa: E731
        always = lambda *x, name=name: sorted(set(R.not_passing(*x)) | {name}, key=M.CHECKS.index)        # noqa: E731
        check("a reader that never, or always, reports %s is wrong on each of five seeds" % name, all(
            answers(b, with_change(not_passing=f)) != a for a, b, _ in some for f in (never, always)))

    def numbers(text):
        return json.loads(text)

    again = lambda a, d, k: R.not_passing(R.read(json.dumps(a)), R.read(json.dumps(d)), k)   # noqa: E731
    check("a reader that reads 7.40 as 7.4 is wrong on each of five seeds", all(answers(b, with_change(read=numbers, not_passing=again)) != a for a, b, _ in some))
    for what, f in (("keeps the order of the names it finds", lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))),
                    ("writes a space after each comma", lambda v: R.canon(v).replace(",", ", ")),
                    ("escapes what is not ASCII", lambda v: json.dumps(json.loads(R.canon(v)), sort_keys=True, separators=(",", ":")))):
        check("a reader that %s in its canonical form is wrong on each of five seeds" % what, all(
            answers(b, with_change(canon=f)) != a for a, b, _ in some))
    for name, places in R.SAID_TWICE.items():
        for here in places:
            less = {k: {x: y for x, y in v.items() if x != here} for k, v in R.SAID_TWICE.items()}
            check("a reader that does not look at %s is wrong on each of five seeds" % here, all(answers(b, with_change(SAID_TWICE=less)) != a for a, b, _ in some))
    everywhere = {k: v for k, v in zip("ab", (set(R.NAMED) | {"%s.%s" % (x, y) for x in ("security_evidence", "authorization", "outcome", "governance") for y in ("digest", "source", "ref")}, set()))}
    check("a reader that lets a signed digest stand anywhere, and one that lets it stand nowhere but in the receipt, are wrong on each of five seeds", all(
        answers(b, with_change(NAMED=x)) != a for a, b, _ in some for x in everywhere.values()))
    check("a check that was not run did not pass, and an answer that is not whole is none", C.names({"fail": ["a"], "not_run": ["b"]}) == ["a", "b"] and C.names([]) == []
          and C.names({"error": "x"}) is None and C.names({"fail": []}) is None and C.names(None) is None)
    print("\n%s" % ("FAILED: %d" % len(FAILED) if FAILED else "ALL PASS"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
