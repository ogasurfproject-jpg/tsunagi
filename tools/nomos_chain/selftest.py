#!/usr/bin/env python3
"""Offline test of the trust-chain cases: our reader gives every answer on new seeds, and readers that are wrong in one place do not.

    python3 tools/nomos_chain/selftest.py [how many seeds]"""
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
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
        {x for v in a.values() for x in v} == set(M.CHECKS) and sum(not v for v in a.values()) == 6 for a, _, _ in made))
    check("every kind of fault stands alone once, and nine times two stand together", all(
        {w for w in notes.values() if "; and " not in w} == set(M.FAULTS) | {"nothing wrong"} and sum("; and " in w for w in notes.values()) == 9 for _, _, notes in made))
    check("a batch says nothing about an answer: three texts and a number for a name", all(
        sorted(c) == ["allow", "deny", "jwks", "name"] and c["name"] == "n%02d" % i for _, b, _ in made for i, c in enumerate(b)))
    check("no identifier of a real bundle is in them", not any(x in json.dumps(b) for _, b, _ in made for x in ("feedoracle", "tooloracle", "agentnomos", "exr1_40c4bc9a9f61988b", "0x02a1d1dd")))
    some = made[:5]
    for name in M.CHECKS:
        never = lambda *x, name=name: [k for k in R.not_passing(*x) if k != name]                         # noqa: E731
        always = lambda *x, name=name: sorted(set(R.not_passing(*x)) | {name}, key=M.CHECKS.index)        # noqa: E731
        check("a reader that never, or always, reports %s is wrong on every seed" % name, all(
            answers(b, with_change(not_passing=f)) != a for a, b, _ in some for f in (never, always)))

    def numbers(text):
        return json.loads(text)

    again = lambda a, d, k: R.not_passing(R.read(json.dumps(a)), R.read(json.dumps(d)), k)   # noqa: E731
    check("a reader that reads 7.40 as 7.4 is wrong on every seed", all(answers(b, with_change(read=numbers, not_passing=again)) != a for a, b, _ in some))
    for what, f in (("keeps the order of the names it finds", lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))),
                    ("writes a space after each comma", lambda v: R.canon(v).replace(",", ", ")),
                    ("escapes what is not ASCII", lambda v: json.dumps(json.loads(R.canon(v)), sort_keys=True, separators=(",", ":")))):
        check("a reader that %s in its canonical form is wrong on every seed" % what, all(
            answers(b, with_change(canon=f)) != a for a, b, _ in some))
    q_answers, q, q_notes = M.questions(seeds[0])
    check("the open questions are answered as the document reads: nothing in them fails a check of its table", answers(q) == q_answers and set(map(tuple, q_answers.values())) == {()} and len(q) == len(q_notes) == 4)
    print("\n%s" % ("FAILED: %d" % len(FAILED) if FAILED else "ALL PASS"))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 20))
