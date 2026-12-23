"""A repeated exercise on the TSUNAGI board (parse "batch_receiptos_referee"): nosai-kvrm-receiptos-v1-1691f0d0.

The question each night: did the author's own program give, tonight, the answers its author published? The corpus is
the answers ReceiptOS (pipavlo82/erc8373-independent-review) published for the NOSAI KVRM receipt exercise of
2026-12-20, folder nosai-kvrm-receiptos-v1-20261220 at commit 1691f0d0, pinned beside this file
(expected/nosai-kvrm-receiptos-v1-1691f0d0.json, sha256 pinned below): three runs, for each the four check states, the
outcome, its reason code and whether the selector was invoked, and the nine canonical files the program writes, by
sha256 and length, as the folder's own SHA256SUMS lists them.

Two rows run it. The control row runs the program and its inputs at the pinned commit, which shows that the job itself
still works. The current row runs the program from the author's newest commit over a copy of the pinned inputs, which
shows whether the author's own answer has moved. If the control row does not pass, run_board.py says nothing about the
current row that night (control_gate).

The batch (@in) is [{"name": "01"}, {"name": "02"}, {"name": "03"}] and nothing about the answers. The board's adapter
(adapters/receiptos_batch.py) runs the author's check.py with --emit into a new folder and the author's audit.mjs, and
writes one JSON object keyed by run (@out). Each value is
{"files": {"evidence.json": {"sha256", "bytes"}, "receipt.json": {...}, "result.json": {...}},
 "checks": {check name: state}, "outcome", "reasonCode", "selectorInvoked",
 "audit": {"outcome", "result_digest_matches"}, "audit_summary"}
or {"error": "<why>"}. "evaluator" and "exits" may also be there: recorded, not scored. The board compares every finding
of a run with the corpus exactly; a run counts only when all of its findings match.

What a pass shows: that this program, at this commit, still gives the answers its author published for these inputs.
Not that the answers are right, and not anything about inputs the exercise does not hold. These rows detect changes;
they are not an independent assessment, a certification or a ranking.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"nosai-kvrm-receiptos-v1-1691f0d0": 3}
FILES = {"nosai-kvrm-receiptos-v1-1691f0d0": ("nosai-kvrm-receiptos-v1-1691f0d0.json",
                                              "31f7c12ec6f9a4cba44c6e4d3b856b3887f9d74f61888ed7edc8e6d6119703e6")}
SCHEMA = "hs-tsunagi-receiptos-corpus-v0"
FILE_NAMES = ("evidence.json", "receipt.json", "result.json")
STATES = ("passed", "failed", "never_ran")
OUTCOMES = ("VERIFIED", "UNVERIFIABLE", "REFUTED")
WATCH = ("02", "selector_scores")   # the authors asked that this one state stay in view: it shows even when nothing moves
KEPT = 160


def read_pinned(name):
    fn, pin = FILES[name]
    raw = open(os.path.join(HERE, "expected", fn), "rb").read()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def from_doc(C, count=None):
    """(cases {run: what the author published}, batch [{name}]) from a corpus document. The batch carries no answer."""
    if C.get("schema") != SCHEMA or not isinstance(C.get("cases"), list):
        raise ValueError("not a %s document" % SCHEMA)
    names = C.get("check_names")
    if not (isinstance(names, list) and names and all(isinstance(n, str) for n in names)):
        raise ValueError("%s: check_names is malformed" % C.get("corpus"))
    if not isinstance(C.get("audit_summary"), str):
        raise ValueError("%s: audit_summary is malformed" % C.get("corpus"))
    cases, batch = {}, []
    for c in C["cases"]:
        n = c.get("name")
        if not isinstance(n, str) or n in cases:
            raise ValueError("%s names a run twice or not at all" % C.get("corpus"))
        f = c.get("files")
        ok = (isinstance(f, dict) and sorted(f) == sorted(FILE_NAMES)
              and all(isinstance(v, dict) and isinstance(v.get("sha256"), str) and len(v["sha256"]) == 64
                      and isinstance(v.get("bytes"), int) for v in f.values())
              and isinstance(c.get("checks"), dict) and sorted(c["checks"]) == sorted(names)
              and all(s in STATES for s in c["checks"].values())
              and c.get("outcome") in OUTCOMES and isinstance(c.get("reasonCode"), str)
              and isinstance(c.get("selectorInvoked"), bool))
        if not ok:
            raise ValueError("%s: run %s is malformed" % (C.get("corpus"), n))
        cases[n] = dict(c, check_names=list(names), audit_summary=C["audit_summary"])
        batch.append({"name": n})
    if count is not None and len(cases) != count:
        raise ValueError("%s holds %d runs, not %d" % (C.get("corpus"), len(cases), count))
    return cases, batch


def load(name):
    C = read_pinned(name)
    if C.get("corpus") != name:
        raise ValueError("the pinned file is not the corpus %s" % name)
    return from_doc(C, CORPORA[name])


def _txt(v):
    """An answer value as the board keeps it: short, and never anything but a string, a bool, a number or None."""
    if v is None or isinstance(v, bool) or (isinstance(v, int) and abs(v) < 1 << 53):
        return v
    return str(v)[:KEPT]


def findings(want, a):
    """{finding: {ok, result, want}} for one run: the three files, each check state, the outcome, its reason code,
    whether the selector was invoked, and what audit.mjs printed for the run and at its end."""
    out = {}

    def put(k, got, w):
        out[k] = {"ok": got is not None and type(got) is type(w) and got == w, "result": _txt(got), "want": w}
    files = a.get("files") if isinstance(a.get("files"), dict) else {}
    for f in FILE_NAMES:
        g = files.get(f) if isinstance(files.get(f), dict) else {}
        w = want["files"][f]
        got = ("sha256:%s, %s bytes" % (g.get("sha256"), g.get("bytes"))) if g else None
        put("file " + f, got, "sha256:%s, %s bytes" % (w["sha256"], w["bytes"]))
    checks = a.get("checks") if isinstance(a.get("checks"), dict) else {}
    for k in want["check_names"]:
        put("check " + k, checks.get(k), want["checks"][k])
    put("outcome", a.get("outcome"), want["outcome"])
    put("reasonCode", a.get("reasonCode"), want["reasonCode"])
    put("selectorInvoked", a.get("selectorInvoked"), want["selectorInvoked"])
    audit = a.get("audit") if isinstance(a.get("audit"), dict) else {}
    put("audit outcome", audit.get("outcome"), want["outcome"])
    put("audit resultDigest", audit.get("result_digest_matches"), True)
    put("audit summary", a.get("audit_summary"), want["audit_summary"])
    return out


def score(name, cases, result, total):
    per, n = {}, 0
    ok_out = isinstance(result, dict)
    for k, want in cases.items():
        a = result.get(k) if ok_out else None
        e = {"reason": None}
        if not isinstance(a, dict):
            e.update({"ok": False, "result": None, "want": "every finding as published",
                      "problem": "missing" if a is None else "not an answer object"})
        elif "error" in a:
            e.update({"ok": False, "result": None, "want": "every finding as published",
                      "problem": "error: " + str(a["error"])[:KEPT]})
        else:
            fs = findings(want, a)
            bad = [f for f, v in fs.items() if not v["ok"]]
            e.update({"ok": not bad, "result": ("all %d findings match" % len(fs)) if not bad else "differs: " + ", ".join(bad),
                      "want": "all %d findings match" % len(fs), "findings": fs})
            for extra in ("evaluator", "exits"):   # recorded beside the findings, never scored
                if isinstance(a.get(extra), dict):
                    e[extra] = {str(x)[:40]: _txt(y) for x, y in list(a[extra].items())[:8]}
        n += e["ok"]
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    run, check = WATCH
    if run in cases:
        a = result.get(run) if ok_out else None
        got = a.get("checks", {}).get(check) if isinstance(a, dict) and isinstance(a.get("checks"), dict) else None
        out["watch"] = {"run %s %s" % (run, check): got if got in STATES else ("not answered" if got is None else "something else")}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by run"
    return out
