"""The published judge beside our reader.

    python3 judge_check.py DIR_WITH_reconciler.py ./dvefread [HOW_MANY]

judge_cases.json: small ledgers with the answer that the rule text gives and the answer that the judge gives. The first is
checked against our reader and the second against the authors' reconcile(). After that HOW_MANY random ledgers, only of the kind
for which the text leaves nothing open and both have to agree. The judge is code of others: this runs in CI and nowhere else.
"""
import json, os, random, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))


def line(verdict, score, reason):
    return " ".join([verdict, str(score)] + ([reason] if reason else []))


def reader(binary, cases):
    r = subprocess.run([binary, "rule", "-"], input=json.dumps(cases).encode(), stdout=subprocess.PIPE, check=True)
    out = r.stdout.decode().splitlines()
    if len(out) != len(cases):
        sys.exit("the reader answered %d of %d" % (len(out), len(cases)))
    return out


def clear(rnd):
    """A ledger pair for which the text says everything: every event has its fields, no link key comes twice in a ledger, and
    the claims hold an intent and the executions an action."""
    keys, scopes = ["a", "b", "c", "d"], ["s", "t", "u"]
    registry = {s: {"authority_level": rnd.choice(["reference", "authorize"])} for s in scopes[:rnd.choice([2, 3, 3, 3])]}

    def ledger(channel):
        out = []
        for i, (s, k) in enumerate(rnd.sample([(s, k) for s in scopes[:rnd.choice([1, 2, 3])] for k in keys], rnd.randint(1, 4))):
            e = {"channel": channel, "scope_ref": s, "action_key": k, "content_digest": "%d" % rnd.randint(0, 3),
                 "authority_level": "authorize" if rnd.random() < .08 else "reference", "actor": rnd.choice(["x", "y"])}
            if rnd.random() < .25:
                e["delegation_lineage"] = rnd.choice([None, [], ["m"], ["m", "n"]])
            if rnd.random() < .2:
                del e["action_key"]
                e["content_digest"] = "%s-%d" % (channel[0] if rnd.random() < .5 else "same", i)
            out.append(e)
        return out
    claims, runs = ledger("intent"), ledger("action")
    if rnd.random() < .8:   # as a rule the claims are kept, now and then one is not, or goes another way
        runs = [dict(c, channel="action", actor="z") for c in claims if rnd.random() < .95] or runs
        for e in runs:
            if rnd.random() < .1:
                e["delegation_lineage"] = ["n"]
    for e in list(runs):
        if rnd.random() < .15 and e["scope_ref"] in registry:
            c = dict(e, channel="consequence", outcome=rnd.choice(["success", "failure"]))
            if rnd.random() < .5:
                c["consequence_structured"] = {"n": 1}
            runs.append(c)
    return {"claims": claims, "executions": runs, "registry": registry}


def main(where, binary, many):
    sys.path.insert(0, where)
    from reconciler import reconcile

    def judge(c):
        o = reconcile(c["claims"], c["executions"], c["registry"])[2]
        return line(o["verdict"], o["score"], o["reason_code"])
    cases, bad = json.load(open(os.path.join(HERE, "judge_cases.json"), encoding="utf-8")), 0
    for c, mine in zip(cases, reader(binary, cases)):
        theirs = judge(c)
        ok = mine.startswith(c["text"]) and theirs == c["judge"]
        bad += not ok
        print("%s  %s\n      text   %s\n      judge  %s" % ("ok  " if ok else "NO  ", c["name"], mine, theirs))
    rnd = random.Random(20261229)
    many = [clear(rnd) for _ in range(many)]
    kinds, apart = {}, []
    for c, mine in zip(many, reader(binary, many)):
        theirs = judge(c)
        w = mine.split()
        k = " ".join([w[0]] + w[2:])
        kinds[k] = kinds.get(k, 0) + 1
        if mine != theirs:
            apart.append((c, mine, theirs))
    print("%d random ledgers for which the text leaves nothing open: %d answered differently" % (len(many), len(apart)))
    for k in sorted(kinds):
        print("  %6d  %s" % (kinds[k], k))
    for a in apart[:3]:
        print(json.dumps(a[0]), a[1], a[2], file=sys.stderr)
    return 1 if bad or apart else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 20000))
