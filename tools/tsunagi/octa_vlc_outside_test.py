#!/usr/bin/env python3
"""The OCTA row's made-up day, graded by the author's own checker and adapters instead of the stand-in.

    python3 -I tools/tsunagi/octa_vlc_outside_test.py        (GitHub Actions only)

octa_vlc_test.py grades its made-up day with a stand-in for conformance.py. On the row's first run on the author's days
the stand-in and the real checker counted N for --expect-prefix-head differently, so every log came out L0 while the
offline tests passed. This file closes that gap: it builds the same made-up day (octa_vlc_test.py's world, without
running its checks), fetches conformance.py and the four OCTA adapters the author grades chain-v2 days with, all at the
commit pinned in octa_vlc.py and checked by sha256, and runs the row on that day. It asks that:
  - every log grades at structural L4 or above and at least attested L1, exits 0, and reports END's hash as its head,
  - the N the row passed is the records before END less the root record,
  - both Annex A controls (truncate-tail, flip-byte) come out at L0 with that same N,
  - N passed as the records before END (the first run's mistake) comes out at L0 under the real checker too,
  - both front doors pair one to one,
  - the author's own pairing (tools/reconcile_pairs_day.py and reconcile_day.py, at the commit pinned for step 9 and
    checked by sha256) agrees with the reader at both doors, and writes the same bytes as octa_vlc_test.py's stand-in
    wrote for the made-up day (so the stand-in the offline test uses pairs as the author's tool does),
  - on one of the author's own days (2026-12-19, the first he paired and committed), the whole row is ok, and his
    committed pairs.json and site-pairs.json are the bytes read when this test was written, agree with the reader,
    and are what the pinned pairing tool writes on that day's anchored logs, byte for byte (step 10 on real files),
  - the made-up day with a DROP record of 3 in both site logs grades at structural L4 or above under the editions the
    author added for such days (octa-edge-site v5 and octa-witness-site v3, read at the commit pinned for them) and the
    pinned 1.4.20-draft checker, with both controls at L0; the reader finds the 3 in both logs, and the author's
    pairing still agrees with the reader,
  - on 2026-12-20, the day his absent.jsonl names the site door, the row runs, grades the office door and is ok, and
    keeps the sha256 of his two lines; on 2026-12-21 all four logs are graded and nothing is absent.
conformance.py and the pairing tool are code this project did not write. They run only inside GitHub Actions (GITHUB_ACTIONS=true), with the
row's own fetcher (GET only, fixed hosts, no redirects), never on a maintainer's computer.
"""
import copy, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

if os.environ.get("GITHUB_ACTIONS") != "true":
    print("octa_vlc_outside_test.py runs the author's conformance.py, so it runs only in GitHub Actions")
    sys.exit(2)

import octa_vlc as ov  # noqa: E402

LV = ov.LV
FAILS = []

# step 10 on the author's own files: the first day he paired and committed, as read on 2026-12-21
REAL_DAY = "2026-12-19"
REAL_PAIRS = {"office": "179b37043ad047533e86abf07b0648d018bb2f621d3fc225532cebe8379b4691",
              "site": "1ad54ee5a11465817895a602161518fec80c01f407b1d6a4c379769beaf7a4a3"}

# the editions the author grades chain-v2 days with (as on 2026-12-18 and 12-19), each one of the pinned adapters
CURRENT = {
    "journal": "06800ad7dde357e2cf531f77ac7ce9a5d5d6acbcd311edf4e393bf608727f206",
    "witness": "eb9aacb864f6448a9ee4f09a3016dc10f9d9ff629fb0da3577d4d7bf7fc5089c",
    "site-journal": "93d66503701e55d3ac971efade332b329ca378586aec7b0690a727c812dc09c9",
    "site-witness": "3a5ecaf521596a2463382d363cb9d94e84bd04774f40998ca5884f8e9816bdd9",
}


# the editions the author added for site days that hold a DROP record (vlc-1 e528eda), each one of the pinned adapters
DROP_EDITIONS = {
    "site-journal": "51b9d86dc1a63b4586fa661096ed5fa4d7a39fccfcb2ba7587c026a8551c35b2",
    "site-witness": "5c4b290a3f50c7d26e2f7afabd028cd99e9c34ae33e8ac82c99dcfc1c04de2f3",
}
# his two lines for 2026-12-20 in absent.jsonl, as read on 2026-12-23
ABSENT_1220 = {"site-journal": "d8ac0b54ae146275d1b259b753eb6126946bd3f015d24af3e0a327cc7405fcf0",
               "site-witness": "accf7abc4862ae1a7a21fba5d14f03cb77f4d5470465643ffa040d5033bbb048"}


def drop_day(T, W, day):
    """the made-up day with a DROP record of 3 before END in both site logs: re-chained, re-anchored, graded as stated with
    the editions for DROP days, its reconcile and its pairs file (the offline stand-in's) written again"""
    D = copy.deepcopy(W)
    lines = [json.loads(x) for x in D["anchors.jsonl"].decode().splitlines()]
    heads = {}
    for log in ("site-journal", "site-witness"):
        recs = [json.loads(x) for x in D["live/%s/%s.jsonl" % (day, log)].decode().splitlines()]
        recs.insert(len(recs) - 1, {"class": "DROP", "lost": 3, "at": 1797650000})
        recs[-1]["lost_total"] = 3
        recs = T["chained"](recs)
        b = T["dump"](recs)
        D["live/%s/%s.jsonl" % (day, log)] = b
        heads[log] = recs[-1]["hash"]
        for a in lines:
            if a["log"] == log:
                a.update(export_sha256=T["sha"](b), head=recs[-1]["head"], records_before_end=len(recs) - 1, events=recs[-1]["records"])
        k = "live/%s/%s.grade.json" % (day, log)
        g = json.loads(D[k]); g.update(adapter_sha256=DROP_EDITIONS[log], head=recs[-1]["hash"]); D[k] = json.dumps(g).encode()
    D["anchors.jsonl"] = ("\n".join(json.dumps(a, sort_keys=True) for a in lines) + "\n").encode()
    k = "live/%s/site-reconcile.json" % day
    rc = json.loads(D[k]); rc.update(journal_head=heads["site-journal"], witness_head=heads["site-witness"]); D[k] = json.dumps(rc).encode()
    _, D["live/%s/site-pairs.json" % day] = T["pair_with"](T["PAIRS_TOOL"].encode(), T["PAIRS_LIB"].encode(), "site",
                                                          D["live/%s/site-journal.jsonl" % day], D["live/%s/site-witness.jsonl" % day])
    return D


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + (("  (" + detail + ")") if detail else ""))
    ok or FAILS.append(name)


def world_module():
    """octa_vlc_test.py's world builders, read up to its first check so none of its checks run here."""
    path = os.path.join(HERE, "octa_vlc_test.py")
    src = open(path, encoding="utf-8").read()
    cut = src.index("\nW0 = world()\n")
    ns = {"__file__": path, "__name__": "octa_vlc_test_world"}
    exec(compile(src[:cut], path, "exec"), ns)
    return ns


def fetch(url, limit, what):
    st, b = LV.http_get(url, limit)
    if st != 200:
        raise SystemExit("%s answered HTTP %s" % (what, st))
    return b


def main():
    T = world_module()
    pin = ov.PIN
    base = ov.RAW + pin["commit"] + "/"
    checker = fetch(base + pin["checker"]["path"], ov.LIMITS["checker"], "conformance.py")
    check("conformance.py at the pinned commit is the pinned one", LV.sha(checker) == pin["checker"]["sha256"], LV.sha(checker)[:16])
    adapters = {}
    for log, h in CURRENT.items():
        ad = pin["adapters"].get(h)
        kind = "witness" if log.endswith("witness") else "journal"
        door = "site" if log.startswith("site") else "office"
        check("%s: the edition used is pinned, for a %s at the %s door" % (log, kind, door), bool(ad) and ad[1] == kind and ad[2] == door)
        b = fetch(base + "registry/live/adapters/" + ad[0], ov.LIMITS["adapter"], ad[0])
        check("%s: %s is the pinned bytes" % (log, ad[0]), LV.sha(b) == h)
        adapters[ad[0]] = b
    later = {}   # the editions added after the pinned commit, each at the commit pinned for it
    for log, h in DROP_EDITIONS.items():
        ad = pin["adapters"].get(h)
        check("%s on a DROP day: the edition is pinned, for the site door, at its own commit" % log,
              bool(ad) and len(ad) > 3 and ad[2] == "site")
        b = fetch(ov.RAW + ad[3] + "/registry/live/adapters/" + ad[0], ov.LIMITS["adapter"], ad[0])
        check("%s: %s at %s is the pinned bytes" % (log, ad[0], ad[3][:7]), LV.sha(b) == h)
        later[ov.RAW + ad[3] + "/registry/live/adapters/" + ad[0]] = b
    pp = pin["pairs"]
    ptool = fetch(ov.RAW + pp["commit"] + "/" + pp["tool"]["path"], ov.LIMITS["tool"], pp["tool"]["path"])
    plib = fetch(ov.RAW + pp["commit"] + "/" + pp["lib"]["path"], ov.LIMITS["tool"], pp["lib"]["path"])
    check("%s at the commit pinned for step 9 is the pinned one" % pp["tool"]["path"], LV.sha(ptool) == pp["tool"]["sha256"], LV.sha(ptool)[:16])
    check("%s at that commit is the pinned one" % pp["lib"]["path"], LV.sha(plib) == pp["lib"]["sha256"], LV.sha(plib)[:16])
    if FAILS:
        return 1

    W = T["world"]()
    day = T["DAY"]
    for log, h in CURRENT.items():
        k = "live/%s/%s.grade.json" % (day, log)
        g = json.loads(W[k]); g["adapter_sha256"] = h; W[k] = json.dumps(g).encode()

    def get_in(Wd, url, limit):
        if url == ov.ANCHORS_URL:
            return 200, Wd["anchors.jsonl"]
        if url == base + pin["checker"]["path"]:
            return 200, checker
        if url == ov.RAW + pp["commit"] + "/" + pp["tool"]["path"]:
            return 200, ptool
        if url == ov.RAW + pp["commit"] + "/" + pp["lib"]["path"]:
            return 200, plib
        if url.startswith(base + "registry/live/adapters/") and url[len(base + "registry/live/adapters/"):] in adapters:
            return 200, adapters[url[len(base + "registry/live/adapters/"):]]
        if url in later:
            return 200, later[url]
        p = url[len(ov.RAW + "live-anchors/"):] if url.startswith(ov.RAW + "live-anchors/") else None
        if p in Wd:
            return 200, Wd[p]
        return 404, b"not found"

    def get(url, limit):
        return get_in(W, url, limit)

    r = ov.run(day=day, get=get, pin=pin)
    check("the row runs on the made-up day", r["status"] == "ran", str(r.get("reason")))
    if r["status"] != "ran":
        return 1
    for log, L in r["logs"].items():
        g = L.get("grade") or {}
        lv = "structural L%s, attested L%s, exit %s, N %s of %s before END" % (
            g.get("structural_level"), g.get("attested_level"), g.get("exit"), L.get("n_checked"), L.get("records_before_end"))
        check("%s: graded at structural L4 or above and attested L1 or above by the real checker" % log,
              g.get("exit") == 0 and (g.get("structural_level") or 0) >= 4 and (g.get("attested_level") or 0) >= 1, lv)
        if (g.get("structural_level") or 0) < 4:
            print("     requirements: %s" % json.dumps(g.get("requirements"))[:1500])
            print("     stderr: %s" % g.get("stderr_tail"))
        check("%s: the checker reports END's hash as the head" % log, g.get("head_reported") == L.get("end_hash"))
        check("%s: N is the records before END less the root record" % log,
              L.get("n_checked") == L.get("records_before_end") - 1 and L.get("root_kind") == "canonical_first_record")
        c = L.get("controls") or {}
        check("%s: truncate-tail and flip-byte come out at L0 with the same N" % log, bool(L.get("controls_ok")), json.dumps(c))
    for door, D in r["doors"].items():
        check("%s: journal and witness pair one to one" % door, D["consistent"], json.dumps(D["problems"])[:300])
        Pr = D.get("pairs") or {}
        check("%s: the author's pairing, run here, agrees with the reader (verdict, paired, clock)" % door,
              bool(Pr.get("agrees_with_reader")), json.dumps({k: Pr.get(k) for k in ("exit", "verdict", "paired", "clock", "stderr_tail")}))
        check("%s: and writes the same bytes as the offline test's stand-in" % door, Pr.get("stated_agrees") is True, str(Pr.get("sha256")))

    # step 10 on the author's own day: the row as the board runs it, every byte from vlc-1
    rr = ov.run(day=REAL_DAY, pin=pin)
    check("%s: the row runs on the author's own day and is ok" % REAL_DAY, rr["status"] == "ran" and rr["ok"],
          str(rr.get("reason") or ov.summary(rr))[:600])
    for door, D in (rr.get("doors") or {}).items():
        q = (D.get("pairs") or {}).get("published") or {}
        check("%s %s: his committed %s is the file read on 2026-12-21" % (REAL_DAY, door, ov.PAIRS_STATED[door]),
              q.get("sha256") == REAL_PAIRS[door], str(q.get("sha256")))
        check("%s %s: it agrees with the reader, and is what the pinned tool writes here, byte for byte" % (REAL_DAY, door),
              bool(q.get("agrees_with_reader") and q.get("agrees_with_tool") and q.get("same_bytes")), json.dumps(q)[:400])

    # a DROP day (made up): 3 asks declared lost in both site logs, graded under the editions for such days
    D = drop_day(T, W, day)
    r = ov.run(day=day, get=lambda url, limit: get_in(D, url, limit), pin=pin)
    check("DROP day: the row runs", r["status"] == "ran", str(r.get("reason")))
    for log in ("site-journal", "site-witness"):
        L = (r.get("logs") or {}).get(log) or {}
        g = L.get("grade") or {}
        check("DROP day, %s: graded under %s at structural L4 or above and attested L1 or above by the pinned checker" % (log, L.get("adapter")),
              g.get("exit") == 0 and (g.get("structural_level") or 0) >= 4 and (g.get("attested_level") or 0) >= 1
              and L.get("adapter") == pin["adapters"][DROP_EDITIONS[log]][0],
              "structural L%s, attested L%s, exit %s" % (g.get("structural_level"), g.get("attested_level"), g.get("exit")))
        if (g.get("structural_level") or 0) < 4:
            print("     requirements: %s" % json.dumps(g.get("requirements"))[:1500])
        check("DROP day, %s: both controls at L0" % log, bool(L.get("controls_ok")), json.dumps(L.get("controls")))
    S = (r.get("doors") or {}).get("site") or {}
    check("DROP day: the reader finds 3 declared lost in both logs, and the same in both",
          (S.get("drop") or {}).get("lost") == 3 and not (S.get("drop") or {}).get("problems"),
          ov.summary(r)[:600] if r.get("status") == "ran" else "")
    check("DROP day: the author's pairing, run here, agrees with the reader", bool((S.get("pairs") or {}).get("agrees_with_reader")),
          json.dumps({k: (S.get("pairs") or {}).get(k) for k in ("exit", "verdict", "paired", "stderr_tail")}))

    # the author's own days around his first absence record that this row reads
    r20 = ov.run(day="2026-12-20", pin=pin)
    ga = (r20.get("doors_absent") or {}).get("site") or {}
    check("2026-12-20: the row runs, grades the office door and is ok, and leaves the site door to his absent.jsonl",
          r20["status"] == "ran" and r20["ok"] and list(r20.get("doors") or {}) == ["office"] and ga.get("both"),
          str(r20.get("reason") or ov.summary(r20))[:600])
    check("2026-12-20: the row keeps the sha256 of his two lines, as read on 2026-12-23",
          {k: v.get("line_sha256") for k, v in (ga.get("logs") or {}).items()} == ABSENT_1220, json.dumps(ga)[:400])
    r21 = ov.run(day="2026-12-21", pin=pin)
    check("2026-12-21: all four logs graded, nothing absent, and the row is ok",
          r21["status"] == "ran" and r21["ok"] and sorted(r21.get("logs") or {}) == sorted(CURRENT) and not r21.get("doors_absent"),
          str(r21.get("reason") or ov.summary(r21))[:600])

    # the first run's mistake, under the real checker: N passed as the records before END
    with tempfile.TemporaryDirectory(prefix="tsunagi-octa-outside-") as td:
        ck = os.path.join(td, "conformance.py")
        open(ck, "wb").write(checker)
        for log, h in CURRENT.items():
            name = pin["adapters"][h][0]
            adp = os.path.join(td, name)
            open(adp, "wb").write(adapters[name])
            b = W["live/%s/%s.jsonl" % (day, log)]
            lg = os.path.join(td, log + ".jsonl")
            open(lg, "wb").write(b)
            recs = [json.loads(x) for x in b.decode().splitlines()]
            code, rep, _ = ov.check(sys.executable, ck, adp, lg, "%s@%d" % (recs[-1]["head"], len(recs) - 1))
            check("%s: N = records before END (the first run's mistake) comes out at L0 under the real checker" % log,
                  LV._level(rep, "structural_level") == 0, "exit %s" % code)

    print("%d checks failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
