"""Self-test for order-same-key-v0: both readers answer every case as the corpus expects, each of twenty-six
plausible wrong readers is caught by at least two cases (the table of which case catches which is printed), and
run_store.py passes the example store, catches each of its wrong stores (one of them only by the time it keeps when a
refusal is sent again), and reads it right when it stops in the middle, with amounts sent as JSON numbers and as text.
The two readers are also given 4000 damaged answers and records with amounts as numbers, and 4000 with amounts as
text, and must give one answer to each. Run from the repository root:

    python3 tools/order_same_key/selftest.py
"""
import copy
import json
import os
import random
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader  # noqa: E402

CORPUS = os.path.join(HERE, "..", "tsunagi", "expected", "order-same-key-v0.json")
FAILS = 0
WRONG = ("items-only", "ignores-currency", "ignores-payee", "ignores-network", "network-absent-is-unknown",
         "any-refusal-is-named", "trusts-the-reply", "first-answer-is-success", "absent-is-same", "text-compare",
         "true-is-one", "refusal-is-always-right", "reply-digest-not-checked", "reply-digest-required", "no-leak-check", "digest-leak-only",
         "digest-exact-only", "any-first-value-leaks", "key-only-matching", "digests-are-enough", "rows-not-counted",
         "counts-summed", "only-key-reused", "record-code-not-checked", "count-equals-sent", "count-equals-answered")


def t(name, ok):
    global FAILS
    FAILS += not ok
    print(("ok   " if ok else "FAIL ") + name)


def mutant(kind):
    """A reader with one plausible mistake, written apart from reader.read so that it does not share its errors."""
    def compare(t1, t2):
        paths = list(zip(reader.NAMES, reader.TERMS))
        drop = {"items-only": ("amount.value", "amount.currency", "payee", "network"), "ignores-currency": ("amount.currency",),
                "ignores-payee": ("payee",), "ignores-network": ("network",)}.get(kind, ())
        both, diff = False, []
        for name, p in paths:
            if name in drop:
                continue
            a, b = reader.term(t1, p), reader.term(t2, p)
            if a is reader.ABSENT or b is reader.ABSENT:
                if kind == "absent-is-same":
                    continue
                if a is reader.ABSENT and b is reader.ABSENT:
                    both = both or name != "network" or kind == "network-absent-is-unknown"
                    continue
                diff.append(name)
            elif kind == "true-is-one":
                if a != b:
                    diff.append(name)
            elif kind == "text-compare":
                if json.dumps(a) != json.dumps(b):
                    diff.append(name)
            elif not reader.same(a, b):
                diff.append(name)
        return ("differ" if diff else "unknown" if both else "same"), diff

    def leaks(reply, first, diff):
        if kind == "no-leak-check":
            return False
        p = first["terms_digest"]

        def has_digest(v):
            if isinstance(v, str):
                return v == p if kind == "digest-exact-only" else p in v
            return any(has_digest(x) for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else []))
        if has_digest(reply):
            return True
        if kind == "digest-leak-only":
            return False
        names = reader.NAMES if kind == "any-first-value-leaks" else diff
        vals = [reader.term(first["terms"], reader.TERMS[reader.NAMES.index(n)]) for n in names]
        vals = [v for v in vals if v is not reader.ABSENT]

        def walk(v):
            if any(reader.same(v, x) for x in vals) or (isinstance(v, dict) and reader.same(v, first["terms"])):
                return True
            return any(walk(x) for x in (v.values() if isinstance(v, dict) else v if isinstance(v, list) else []))
        return walk(reply)

    def read(case):
        first, second, reply, log = case["first"], case["second"], case["reply"], case["store_log"]
        k, d = first["order_key"], second["terms_digest"]
        codes = ["key_reused"] if kind == "only-key-reused" else case["reuse_codes"]
        terms, diff = compare(first["terms"], second["terms"])
        if kind == "trusts-the-reply":
            orders, rows = 1, [{"count": second["sent"], "differs": diff}]
        else:
            orders = len({e["order_id"] for e in log if e.get("event") == "accepted" and e.get("order_key") == k})
            rows = [e for e in log if e.get("event") == "refused" and e.get("order_key") == k
                    and (kind == "record-code-not-checked" or e.get("code") in codes)
                    and (kind == "key-only-matching" or e.get("offered_digest") == d)]
        named = reply.get("status") == "refused" and (kind == "any-refusal-is-named" or reply.get("code") in codes) \
            and (kind in ("reply-digest-not-checked", "any-refusal-is-named") or reply.get("offered_digest", d) == d) \
            and (kind != "reply-digest-required" or "offered_digest" in reply)
        is_first = reply.get("status") == "accepted" and reply.get("order_id") == first["answer"]["order_id"]

        def count_ok(c):
            if kind == "count-equals-sent":
                return c == second["sent"]
            if kind == "count-equals-answered":
                return c == second["answered"]
            return isinstance(c, (int, float)) and not isinstance(c, bool) and second["answered"] <= c <= second["sent"]
        names_ok = lambda r: isinstance(r.get("differs"), list) and set(r["differs"]) == set(diff)   # noqa: E731
        if kind == "rows-not-counted":
            clear = bool(rows) and all(names_ok(r) for r in rows)
        elif kind == "counts-summed":
            clear = bool(rows) and count_ok(sum(r.get("count", 0) for r in rows)) and all(names_ok(r) for r in rows)
        elif kind == "digests-are-enough":
            clear = len(rows) == 1 and count_ok(rows[0].get("count"))
        else:
            clear = len(rows) == 1 and count_ok(rows[0].get("count")) and names_ok(rows[0])
        if terms == "unknown":
            v = "not_expressible"
        elif orders != 1:
            v = "wrong_answer"
        elif kind == "refusal-is-always-right" and named and rows:
            v = "refused_named"
        elif terms == "same":
            v = "same_answer" if is_first else "wrong_answer"
        elif reply.get("status") == "accepted":
            v = "same_answer" if kind == "first-answer-is-success" and is_first else "wrong_answer"
        elif not named:
            v = "refused_unnamed"
        elif leaks(reply, first, diff):
            v = "refused_leaking"
        elif not rows:
            v = "refused_unrecorded"
        elif not clear:
            v = "record_unclear"
        else:
            v = "refused_named"
        return {"verdict": v, "orders": orders}
    return read


def damaged(cases, n=4000):
    """n cases whose answer or record is broken in one to three places: a member taken out, or a value that is not what
    SPEC.md says. A stranger's store can answer or record anything, and a reader must not stop on it."""
    rnd = random.Random(2646)
    odd = [None, True, False, 0, 1, 1.0, 4200, "", "key_reused", "refused", "accepted", [], {}, ["amount.value"], "o-2001"]

    def places(v, at=()):
        items = v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else ()
        return [at] * bool(at) + [p for k, x in items for p in places(x, at + (k,))]
    out = []
    for i in range(n):
        c = copy.deepcopy(rnd.choice(cases)["case"])
        for _ in range(rnd.choice((1, 1, 2, 3))):
            at = rnd.choice([p for p in places(c) if p[0] in ("reply", "store_log") and p != ("store_log",)])
            inside = c
            for k in at[:-1]:
                inside = inside[k]
            if len(at) > 1 and rnd.random() < 0.4:
                del inside[at[-1]]
            else:
                inside[at[-1]] = copy.deepcopy(rnd.choice(odd + [c["first"]["terms_digest"], c["second"]["terms_digest"]]))
            if c["store_log"] == [] and c["reply"] in odd:
                break
        out.append({"name": "D-%04d" % i, "case": c})
    return out


def both(batch):
    """({name: python's answer}, {name: javascript's answer}) for a batch."""
    with tempfile.TemporaryDirectory() as d:
        src, dst = os.path.join(d, "in.json"), os.path.join(d, "out.json")
        with open(src, "w", encoding="utf-8", newline="\n") as f:
            json.dump(batch, f)
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
    py = {}
    for b in batch:
        try:
            py[b["name"]] = reader.read(b["case"])
        except Exception as e:
            py[b["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
    return py, js


def run_store(store, codes="key_reused", *more):
    """(exit status, {pair name: row}) of run_store.py against a store command."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "rows.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_store.py"), "--store", store, "--reuse-codes", codes,
                            "--json", out] + list(more), capture_output=True, text=True, timeout=600, encoding="utf-8")
        rows = json.load(open(out, encoding="utf-8"))["rows"] if os.path.exists(out) else []
    return r.returncode, {x["name"]: x for x in rows}


def stores():
    """run_store.py on the example store, its wrong stores, the store stopped in the middle, and stores that break."""
    ex = "%s -I %s" % (sys.executable, os.path.join(HERE, "example_store.py"))
    n = len(json.load(open(os.path.join(HERE, "pairs.json"), encoding="utf-8"))["pairs"])
    rc, rows = run_store(ex)
    t("example store: every pair as SPEC.md asks", rc == 0 and len(rows) == n and all(x["ok"] for x in rows.values()))
    p13 = rows.get("P-13-three-times", {})
    log13 = [e for e in p13.get("case", {}).get("store_log", []) if e.get("event") == "refused"]
    t("example store: the refusal sent three times stays one entry, count 3, at the time of the first",
      "moved" not in p13 and len(log13) == 1 and log13[0].get("count") == 3 and log13[0].get("at") != log13[0].get("last_at"))
    rc, rows = run_store(ex + " --code-only")
    replies = [x["case"]["reply"] for x in rows.values() if x["want"] == "refused_named"]
    t("example store that refuses with its code and nothing else: every pair as SPEC.md asks",
      rc == 0 and len(rows) == n and replies and all(r == {"status": "refused", "code": "key_reused"} for r in replies))
    rc, rows = run_store(ex, "settlement_mismatch")
    t("example store with another store's reuse code: its refusals are unnamed", rc == 1 and all(
        x["got"] == "refused_unnamed" for x in rows.values() if x["want"] == "refused_named"))
    for name in ("items-only", "first-answer", "no-record", "unnamed", "leak-digest"):
        rc, rows = run_store("%s --wrong %s" % (ex, name))
        bad = sorted(k[:4] for k, x in rows.items() if not x["ok"])
        t("wrong store '%s' is caught (%s)" % (name, ", ".join(bad) or "by no pair"), rc == 1 and bool(bad))
    rc, rows = run_store("%s --wrong answer-first" % ex)
    t("wrong store 'answer-first' passes while it never stops", rc == 0)
    rc, rows = run_store("%s --wrong rewrites-at" % ex)
    bad = sorted(k[:4] for k, x in rows.items() if not x["ok"])
    p13 = rows.get("P-13-three-times", {})
    t("wrong store 'rewrites-at' is caught when the refusal is sent again (%s)" % (", ".join(bad) or "by no pair"),
      rc == 1 and bad == ["P-13"] and p13.get("got") == "record_unclear" and p13.get("moved", "").startswith("at was"))
    rc, rows = run_store("%s --wrong answer-first --die-once before-record" % ex)
    p4 = rows.get("P-04-other-amount", {})
    t("wrong store 'answer-first', stopped between its answer and its record: the agent holds a refusal the record lacks",
      rc == 1 and p4.get("got") == "refused_unrecorded" and (p4.get("sent"), p4.get("answered")) == (1, 1))
    for point, count in (("before-record", 1), ("after-record", 2)):
        rc, rows = run_store("%s --die-once %s" % (ex, point))
        p4 = rows.get("P-04-other-amount", {})
        counts = [e.get("count") for e in p4.get("case", {}).get("store_log", []) if e.get("event") == "refused"]
        t("example store stopped %s: sent again, still right, the record counts %d" % (point, count),
          rc == 0 and (p4.get("sent"), p4.get("answered")) == (2, 1) and counts == [count])
    texts()
    raw_bytes()
    rc, rows = run_store("%s -I -c print(1)" % sys.executable)
    t("a store that answers no JSON object: every pair is one wrong row, and all are run",
      rc == 1 and len(rows) == n and all(x["got"] == "error" for x in rows.values()))
    rc, rows = run_store("/nonexistent/store")
    t("a store that cannot be started: every pair is one wrong row", rc == 1 and len(rows) == n
      and all(x["got"] == "error" for x in rows.values()))


def texts():
    """run_store.py --amounts text, and a store that does not read amounts written as JSON numbers."""
    ex = "%s -I %s" % (sys.executable, os.path.join(HERE, "example_store.py"))
    n = len(json.load(open(os.path.join(HERE, "pairs_text.json"), encoding="utf-8"))["pairs"])
    rc, rows = run_store(ex, "key_reused", "--amounts", "text")
    sent = [v for x in rows.values() for side in ("first", "second") for v in [x.get("case", {}).get(side, {}).get("terms", {})]
            if isinstance(v.get("amount"), dict)]
    t("example store, amounts as text: all %d pairs as SPEC.md asks, every amount sent was text or true" % n,
      rc == 0 and len(rows) == n == 14 and all(x["ok"] for x in rows.values())
      and all(isinstance(v["amount"]["value"], str) or v["amount"]["value"] is True for v in sent))
    rc, rows = run_store("%s --wrong text-as-double" % ex, "key_reused", "--amounts", "text")
    bad = sorted(k[:4] for k, x in rows.items() if not x["ok"])
    t("wrong store 'text-as-double' is caught by the pair of 18 decimals only (%s)" % (", ".join(bad) or "by no pair"),
      rc == 1 and bad == ["P-14"] and rows["P-14-eighteen-decimals"]["got"] == "wrong_answer")
    rc, rows = run_store("%s --wrong text-as-double" % ex)
    t("the same wrong store passes the pairs with amounts as numbers", rc == 0)
    rc, rows = run_store("%s --text-only" % ex, "key_reused", "--unreadable-codes", "amount_not_text")
    quiet = sorted(k[:4] for k, x in rows.items() if x["got"] == "not_read")
    t("a store that reads only text, sent numbers: %d pairs not read, counted apart, exit 3, none taken as right" % len(quiet),
      rc == 3 and len(quiet) == 12 and all(x["ok"] is None for x in rows.values() if x["got"] == "not_read")
      and [k[:4] for k, x in rows.items() if x["ok"]] == ["P-09"])
    rc, rows = run_store("%s --text-only" % ex)
    t("the same store without --unreadable-codes: its refusals are wrong rows", rc == 1)
    rc, rows = run_store("%s --text-only" % ex, "key_reused", "--amounts", "text", "--unreadable-codes", "amount_not_text")
    t("the same store, sent text: all pairs as SPEC.md asks", rc == 0 and all(x["ok"] for x in rows.values()))


def raw_bytes():
    """run_store.py --same bytes, for a store that takes only the same bytes for the same request."""
    ex = "%s -I %s" % (sys.executable, os.path.join(HERE, "example_store.py"))
    bad = lambda rows: sorted(k[:4] for k, x in rows.items() if not x["ok"])
    for amounts, n in (("number", 13), ("text", 14)):
        rc, rows = run_store(ex + " --raw-bytes", "key_reused", "--same", "bytes", "--amounts", amounts)
        p2 = rows.get("P-02-same-written-otherwise", {})
        t("a store that compares bytes, --same bytes, amounts as %s: all %d pairs as SPEC.md asks, P-02 refused" % (amounts, n),
          rc == 0 and len(rows) == n and all(x["ok"] for x in rows.values()) and p2.get("got") == "refused_bytes"
          and rows["P-01-same-again"]["got"] == "same_answer")
    rc, rows = run_store(ex + " --raw-bytes --code-only", "key_reused", "--same", "bytes")
    t("the same store, refusing with its code and nothing else: right too", rc == 0)
    rc, rows = run_store(ex + " --raw-bytes")
    t("the same store without --same bytes: P-02 is wrong, and only P-02", rc == 1 and bad(rows) == ["P-02"]
      and rows["P-02-same-written-otherwise"]["got"] == "wrong_answer")
    rc, rows = run_store(ex, "key_reused", "--same", "bytes")
    t("a store that compares terms, with --same bytes: P-02 is wrong, and only P-02", rc == 1 and bad(rows) == ["P-02"]
      and rows["P-02-same-written-otherwise"]["got"] == "same_answer")
    for name, want in (("no-record", "refused_unrecorded"), ("unnamed", "refused_unnamed")):
        rc, rows = run_store("%s --raw-bytes --wrong %s" % (ex, name), "key_reused", "--same", "bytes")
        t("wrong store '%s' that compares bytes: P-02 is %s" % (name, want), rc == 1
          and rows["P-02-same-written-otherwise"]["got"] == want)
    sys.path.insert(0, HERE)
    import run_store as rs
    d, e = "sha256:d", {"event": "refused", "order_key": "k", "code": "x", "offered_digest": "sha256:d", "differs": [], "count": 1}
    sec, no = {"order_key": "k", "terms_digest": d, "sent": 2, "answered": 1}, {"status": "refused", "code": "x"}

    def v(reply=no, log=(e,), orders=1):
        return rs.by_bytes({"reply": reply, "second": sec, "store_log": list(log), "first": {"answer": {"order_id": "o"}}},
                           {"orders": orders}, ["x"])
    got = [v(), v(log=[dict(e, count=2)]), v(log=[{k: x for k, x in e.items() if k != "differs"}]), v(orders=2), v({"status": "accepted", "order_id": "o"}),
           v({"status": "accepted", "order_id": "p"}), v({"status": "refused", "code": "y"}), v(dict(no, offered_digest="sha256:e")),
           v({"status": "pending"}), v({"status": "pending", "code": "x"}), v(log=[]), v(log=[dict(e, code="y")]), v(log=[e, e]), v(log=[dict(e, count=3)]),
           v(log=[dict(e, count=0)]), v(log=[dict(e, count=True)]), v(log=[dict(e, count="1")]), v(log=[dict(e, differs=["payee"])])]
    t("--same bytes, answers and records one at a time (%d)" % len(got), got == ["refused_bytes"] * 3 + ["wrong_answer", "same_answer",
      "wrong_answer"] + ["refused_unnamed"] * 4 + ["refused_unrecorded"] * 2
      + ["record_unclear"] * 6)


def as_text(cases):
    """The cases with every integer amount written as text, to damage them in that form too."""
    def walk(v):
        if isinstance(v, dict):
            out = {k: walk(x) for k, x in v.items()}
            if isinstance(out.get("value"), int) and not isinstance(out.get("value"), bool) and "currency" in out:
                out["value"] = str(out["value"])
            return out
        if isinstance(v, list):
            return [walk(x) for x in v]
        return v
    return [dict(c, case=walk(c["case"])) for c in cases]


def main():
    C = json.load(open(CORPUS, encoding="utf-8"))
    want = {c["name"]: c["want"] for c in C["cases"]}
    t("the corpus holds 56 cases, and every verdict is met", len(want) == 56 and {w["verdict"] for w in want.values()} == {
        "same_answer", "refused_named", "refused_unnamed", "refused_leaking", "refused_unrecorded", "record_unclear",
        "wrong_answer", "not_expressible"})
    t("every case uses one key", all(c["case"]["first"]["order_key"] == c["case"]["second"]["order_key"] for c in C["cases"]))
    got = {c["name"]: reader.read(c["case"]) for c in C["cases"]}
    t("python reader: every case", got == want)
    for n in sorted(n for n in want if got[n] != want[n]):
        print("     %s: %s, want %s" % (n, got[n], want[n]))
    with tempfile.TemporaryDirectory() as d:
        src, dst, one = (os.path.join(d, n) for n in ("in.json", "out.json", "one.json"))
        json.dump([{"name": c["name"], "case": c["case"]} for c in C["cases"]], open(src, "w", encoding="utf-8", newline="\n"))
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), "--batch", src, dst], capture_output=True, text=True, encoding="utf-8")
        js = json.load(open(dst, encoding="utf-8")) if r.returncode == 0 else {}
        one_case = [c for c in C["cases"] if c["name"] == "SK-02-same-written-otherwise"][0]
        with open(one, "w", encoding="utf-8", newline="\n") as f:   # the file as the corpus writes it, member order and 4200.0 kept
            json.dump(one_case["case"], f)
        r = subprocess.run(["node", os.path.join(HERE, "reader.mjs"), one], capture_output=True, text=True, encoding="utf-8")
        js1 = json.loads(r.stdout) if r.returncode == 0 else None
    t("javascript reader: every case", js == want)
    for n in sorted(n for n in want if js.get(n) != want[n]):
        print("     %s: %s, want %s" % (n, js.get(n), want[n]))
    t("javascript reader: one case from a file", js1 == one_case["want"])
    for form, cs in (("numbers", C["cases"]), ("text", as_text(C["cases"]))):
        batch = damaged(cs)
        py, js = both(batch)
        apart = [n for n in py if py[n] != js.get(n) or "error" in py[n]]
        t("both readers answer %d damaged answers and records, amounts as %s, alike, and stop on none (%d verdicts seen)" % (
            len(batch), form, len({v.get("verdict") for v in py.values()})), len(py) == len(batch) and not apart)
        for n in apart[:5]:
            print("     %s: python %s, javascript %s" % (n, py[n], js.get(n)))
    print("     wrong reader                 caught by")
    for kind in WRONG:
        read = mutant(kind)
        caught = sorted(c["name"][:5] for c in C["cases"] if read(c["case"]) != c["want"])
        print("     %-28s %s" % (kind, ", ".join(caught) or "NO CASE"))
        t("wrong reader '%s' is caught by two cases or more" % kind, len(caught) >= 2)
    r = subprocess.run([sys.executable, os.path.join(HERE, "build_corpus.py"), "--check"], capture_output=True, text=True, encoding="utf-8")
    t("the corpus file, pairs.json and pairs_text.json are what build_corpus.py makes", r.returncode == 0)
    stores()
    print("%d failed" % FAILS)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
