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
    and are what the pinned pairing tool writes on that day's anchored logs, byte for byte (step 10 on real files).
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

    def get(url, limit):
        if url == ov.ANCHORS_URL:
            return 200, W["anchors.jsonl"]
        if url == base + pin["checker"]["path"]:
            return 200, checker
        if url == ov.RAW + pp["commit"] + "/" + pp["tool"]["path"]:
            return 200, ptool
        if url == ov.RAW + pp["commit"] + "/" + pp["lib"]["path"]:
            return 200, plib
        if url.startswith(base + "registry/live/adapters/") and url[len(base + "registry/live/adapters/"):] in adapters:
            return 200, adapters[url[len(base + "registry/live/adapters/"):]]
        p = url[len(ov.RAW + "live-anchors/"):] if url.startswith(ov.RAW + "live-anchors/") else None
        if p in W:
            return 200, W[p]
        return 404, b"not found"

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
