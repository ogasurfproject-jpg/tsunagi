"""Self-test for run_race.py: the example store holds in every one of 20 rounds (50 is the default; 20 keeps this
test within a minute); each of its four wrong stores that are
right one request at a time is caught within 50 rounds, by the group and the problem it is wrong in; a store that answers
"in progress" is sent again with --busy-codes and is caught without it; amounts sent as text hold, the wrong store that
reads them as doubles is caught, and a store that does not read amounts as JSON numbers is counted apart as not read;
and run_race.py judges 4000 damaged answers and records with amounts as numbers, 4000 with amounts as text, and a
store that answers anything at all, without stopping. Run from the repository root:

    python3 tools/order_same_key/race_selftest.py
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_race  # noqa: E402

FAILS = 0
EX = "%s -I %s" % (sys.executable, os.path.join(HERE, "example_store.py"))
ODD = [None, True, False, 0, 1, 1.0, 4200, "", "key_reused", "refused", "accepted", [], {}, ["amount.value"], "o-2001",
       9007199254740993, "in_progress", "4200", "1000000000000000000", "amount_not_text"]


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def race(store, *args, codes="key_reused"):
    """(exit status, {group: [problems of each round]}, rounds run, stderr) of run_race.py."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "race.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_race.py"), "--store", store, "--reuse-codes", codes,
                            "--json", out] + list(args), capture_output=True, text=True, timeout=600, encoding="utf-8")
        rounds = json.load(open(out, encoding="utf-8"))["rounds"] if os.path.exists(out) else []
    groups = {}
    for x in rounds:
        for g in x["groups"]:
            groups.setdefault(g["group"], []).append(g["problems"])
    return r.returncode, groups, len(rounds), r.stderr


def caught(groups, g, words):
    return any(any(words in p for p in ps) for ps in groups.get(g, []))


def stores():
    t0 = time.time()
    rc, groups, n, err = race(EX, "--rounds", "20")
    t("example store: held in all 20 rounds of groups A, B and C (%.0f s)" % (time.time() - t0),
      rc == 0 and n == 20 and sorted(groups) == ["A", "B", "C"] and not any(p for ps in groups.values() for p in ps))
    rc, groups, n, err = race(EX + " --code-only", "--rounds", "3", "--big-amounts")
    t("example store that refuses with its code only, with the amounts above 2^53: held in 3 rounds",
      rc == 0 and n == 3 and sorted(groups) == ["A", "B", "C", "D"] and not any(p for ps in groups.values() for p in ps))
    for wrong, g, words in (("read-then-write", "A", "answers are not the order's id"),
                            ("refusal-rows", "B", "refusal entries for the other terms, not one"),
                            ("lost-count", "B", "the refusal entry counts"),
                            ("double-amounts", "D", "was answered as the order of")):
        rc, groups, n, err = race("%s --wrong %s" % (EX, wrong), "--rounds", "50", "--until-broken",
                                  *(["--big-amounts"] if g == "D" else []))
        t("wrong store '%s' is caught within 50 rounds (in round %d), in group %s: %s" % (wrong, n, g, words),
          rc == 1 and 1 <= n <= 50 and caught(groups, g, words))
    rc, groups, n, err = race(EX + " --in-progress", "--rounds", "3", "--busy-codes", "in_progress")
    t("a store that answers in_progress while it makes the order: held in 3 rounds when in_progress is a busy code",
      rc == 0 and n == 3 and not any(p for ps in groups.values() for p in ps))
    rc, groups, n, err = race(EX + " --in-progress", "--rounds", "50", "--until-broken")
    t("the same store without --busy-codes: its in_progress answers are caught (round %d)" % n,
      rc == 1 and caught(groups, "A", "answers are not the order's id"))


def texts():
    rc, groups, n, err = race(EX, "--rounds", "3", "--big-amounts", "--amounts", "text")
    t("example store, amounts as text: held in 3 rounds of the four groups",
      rc == 0 and n == 3 and sorted(groups) == ["A", "B", "C", "D"] and not any(p for ps in groups.values() for p in ps))
    rc, groups, n, err = race(EX + " --wrong text-as-double", "--rounds", "50", "--until-broken", "--big-amounts", "--amounts", "text")
    t("wrong store 'text-as-double' is caught (round %d) in group D: the 18 decimals are one number to it" % n,
      rc == 1 and caught(groups, "D", "was answered as the order of") and not any(groups.get(g, [[]])[0] for g in "ABC"))
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "r.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_race.py"), "--store", EX + " --text-only",
                            "--reuse-codes", "key_reused", "--unreadable-codes", "amount_not_text", "--rounds", "2",
                            "--big-amounts", "--json", out], capture_output=True, text=True, timeout=600, encoding="utf-8")
        rounds = json.load(open(out, encoding="utf-8"))["rounds"] if os.path.exists(out) else []
    t("a store that reads only text, sent numbers: every group is counted apart as not read, exit 3",
      r.returncode == 3 and len(rounds) == 2 and all(g.get("not_read") and not g["problems"] for x in rounds for g in x["groups"])
      and "groups not read by the store: 8" in r.stdout)


def samples():
    """What the example store answered and recorded in one round, group by group, as run_race.py judges them."""
    store = EX.split()
    out = []
    with tempfile.TemporaryDirectory() as s:
        k = "s-a"
        sent = run_race.at_once(store, s, [run_race.request(k, run_race.terms(4200))] * 4, [], 30)
        out.append(("A", k, sent, run_race.record(store, s, 30)))
    with tempfile.TemporaryDirectory() as s:
        k = "s-b"
        sent = run_race.at_once(store, s, [run_race.request(k, run_race.terms(4200)), run_race.request(k, run_race.terms(5100))] * 2,
                                [], 30)
        out.append(("B", k, sent, run_race.record(store, s, 30)))
    with tempfile.TemporaryDirectory() as s:
        keys = ["s-c%d" % i for i in range(4)]
        sent = run_race.at_once(store, s, [run_race.request(k, run_race.terms(4200)) for k in keys], [], 30)
        out.append(("C", keys, sent, run_race.record(store, s, 30)))
    with tempfile.TemporaryDirectory() as s:
        k = "s-d"
        big = run_race.BIG_TEXT if run_race.AMOUNTS[0] == "text" else run_race.BIG
        a = run_race.send(store, s, run_race.request(k, run_race.terms(big[0])), [], 30)
        b = run_race.send(store, s, run_race.request(k, run_race.terms(big[1])), [], 30)
        out.append(("D", k, [a, b], run_race.record(store, s, 30)))
    return out


def judge(g, k, sent, log):
    if g == "A":
        return run_race.judge_same(k, sent, log)
    if g == "B":
        return run_race.judge_two(k, sent, log, ["key_reused"])
    if g == "C":
        return run_race.judge_many(k, sent, log)
    return run_race.judge_big(k, sent[0], sent[1], log, ["key_reused"])


def damaged(n=4000, label="numbers"):
    """The answers and records of samples(), broken in one to three places: a member taken out, or a value that is not
    what SPEC.md says, the same kinds of damage selftest.py gives the readers. run_race.py must judge each, and stop on none."""
    base = samples()
    t("the samples, amounts as %s, hold as they are" % label, all(judge(*x) == [] for x in base))
    rnd = random.Random(2646)

    def places(v, at=()):
        items = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()
        return [at] * bool(at) + [p for k, x in items for p in places(x, at + (k,))]
    stopped, seen, broken = [], set(), 0
    for i in range(n):
        g, k, sent, log = copy.deepcopy(rnd.choice(base))
        box = {"answers": [r["answer"] for r in sent], "log": log}
        for _ in range(rnd.choice((1, 1, 2, 3))):
            spots = places(box)
            at = rnd.choice(spots) if spots else ("log",)
            inside = box
            for x in at[:-1]:
                inside = inside[x]
            if len(at) > 1 and isinstance(inside, dict) and rnd.random() < 0.4:
                del inside[at[-1]]
            else:
                inside[at[-1]] = copy.deepcopy(rnd.choice(ODD))
        answers = box["answers"] if isinstance(box["answers"], list) else [box["answers"]] * len(sent)
        for r, a in zip(sent, answers):
            r["answer"] = a
        log = box["log"] if not isinstance(box["log"], list) else [e for e in box["log"] if isinstance(e, dict)]
        log = log if isinstance(log, list) else None
        try:
            got = judge(g, k, sent, log)
            ok = isinstance(got, list) and all(isinstance(p, str) for p in got)
            broken += bool(got)
            seen.update(p.split(" ")[0] for p in got)
        except Exception as e:   # noqa: BLE001  the point is that nothing escapes
            ok = False
            got = "%s: %s" % (type(e).__name__, e)
        if not ok:
            stopped.append((g, got))
    t("run_race.py judges %d damaged answers and records, amounts as %s, and stops on none (%d judged broken)" % (n, label, broken),
      not stopped and broken > 0)
    for g, e in stopped[:5]:
        print("     group %s: %s" % (g, e))


CHAOS = r'''
import json, os, random, sys
rnd = random.Random(os.getpid())
odd = %r
what, state = sys.argv[1], sys.argv[2]
if what == "request":
    sys.stdin.read()
    v = rnd.choice(odd + [{"status": "accepted", "order_id": rnd.choice(odd)}, {"status": "refused", "code": rnd.choice(odd)}])
else:
    v = rnd.choice(odd + [[rnd.choice(odd), {"event": "accepted", "order_key": rnd.choice(odd), "order_id": rnd.choice(odd)},
                           {"event": "refused", "order_key": rnd.choice(odd), "count": rnd.choice(odd), "differs": rnd.choice(odd)}]])
if rnd.random() < 0.1:
    print("not json")
elif rnd.random() < 0.05:
    sys.exit(3)
else:
    print(json.dumps(v))
'''


def chaos():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "chaos_store.py")
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(CHAOS % (ODD,))
        rc, groups, n, err = race("%s -I %s" % (sys.executable, p), "--rounds", "3", "--width", "4", "--big-amounts",
                                  "--busy-codes", "in_progress")
    t("a store that answers and records anything: run_race.py runs all 3 rounds, finds them broken, and does not stop",
      rc == 1 and n == 3 and "Traceback" not in err and all(len(groups.get(g, [])) == 3 for g in "ABCD"))
    rc, groups, n, err = race("/nonexistent/store", "--rounds", "2")
    t("a store that cannot be started: every round is broken, and all are run", rc == 1 and n == 2 and "Traceback" not in err)


def main():
    t0 = time.time()
    stores()
    texts()
    damaged()
    run_race.AMOUNTS[0] = "text"
    damaged(label="text")
    run_race.AMOUNTS[0] = "number"
    chaos()
    print("%d failed (%.0f s)" % (FAILS, time.time() - t0))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
