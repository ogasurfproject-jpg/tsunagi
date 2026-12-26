"""A repeated exercise on the TSUNAGI board (parse "batch_kvrm_reference_referee"): nosai-kvrm-reference-v1-5a0ac2b2.

The question each night: did the author's own program give, tonight, the answers its author published? The corpus is
what KVRM (robertcprice/KVRM) published for the NOSAI KVRM x ReceiptOS v1 fixture at commit 5a0ac2b2, folder
docs/attribution/fixtures/kvrm-receiptos-v1, pinned beside this file (expected/nosai-kvrm-reference-v1-5a0ac2b2.json,
sha256 pinned below): three runs of kvrm_ai.receipt.verify_receipt over the same receipt.json, with the matching
registry and the runtime, with the runtime withheld, and with a drifted registry. For each run, the status, each check's
name and whether it passed (not its message), the four-column projection, the receipt's sha256, the registry digest the
runner recomputed, the registry file and whether a runtime was supplied.

The corpus holds two sets of answers, and a run of the registry names the one it is compared with ("answers"; without
it, the default). "published" is the fixture's own expected_kvrm_results.json. "after-d66aa464" is the author's answer
after commit d66aa464 (KVRM-COR-003, a report is never PASS when a check that applies did not run): run 02 is
VERIFY_PARTIAL with replay and scores in a new not_run field, and runs 01 and 03 are unchanged. The fixture's files were
left as published, so comparing the author's newest program with the published file would show the author's own fix as
a difference every night.

Two rows run it. The control row runs the runner, its code and its inputs at the pinned commit and is compared with the
published answers, which shows that the job itself still works. The current row runs the code and the runner from the
author's newest commit over a copy of the pinned inputs, compared with the answers after d66aa464, which shows whether
the author's own answer has moved again. If the control row does not pass, run_board.py says nothing about the current
row that night (control_gate).

The batch (@in) is [{"name": "01"}, {"name": "02"}, {"name": "03"}] and nothing about the answers. The board's adapter
(adapters/kvrm_reference.py) runs the author's run_kvrm_reference.py --write-expected in a copy of the fixture and
writes one JSON object keyed by run (@out). Each value is
{"run_id", "status", "checks": [[name, passed], ...], "not_run": [...], "four_column_checks": {four columns},
 "receipt_sha256", "registry_recomputed_digest", "registry_file", "runtime_supplied", "receipt_id", "exit"}
or {"error": "<why>"}. "code" may also be there: recorded, not scored. The board compares every finding of a run with
the corpus exactly; a run counts only when all of its findings match.

What a pass shows: that this program, at this commit, still gives the answers its author published for these inputs.
Not that the answers are right, and not anything about inputs the exercise does not hold. These rows detect changes;
they are not an independent assessment, a certification or a ranking.
"""
import hashlib
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"nosai-kvrm-reference-v1-5a0ac2b2": 3}
FILES = {"nosai-kvrm-reference-v1-5a0ac2b2": ("nosai-kvrm-reference-v1-5a0ac2b2.json",
                                              "94553eb6ecc2daddb6c2d4f169817ed9efb73ae25b470264873eba7c64f073c4")}
SCHEMA = "hs-tsunagi-kvrm-reference-corpus-v0"
COLUMNS = ("receipt_digest", "registry_binding", "gate_trace", "selector_scores")
STATES = ("passed", "failed", "never_ran")
STATUSES = ("PASS", "VERIFY_PARTIAL", "FAIL_INTEGRITY", "FAIL_REPLAY")
WATCH = ("02", "status")   # the run the author's fix moved: its status shows every night, even when nothing moves
KEPT = 160


def read_pinned(name):
    fn, pin = FILES[name]
    raw = open(os.path.join(HERE, "expected", fn), "rb").read()
    if hashlib.sha256(raw).hexdigest() != pin:
        raise ValueError("tools/tsunagi/expected/%s does not match its pinned sha256" % fn)
    return json.loads(raw.decode("utf-8"))


def _sha(v):
    return isinstance(v, str) and len(v) == 64 and all(c in "0123456789abcdef" for c in v)


def _case_ok(c, with_not_run):
    checks = c.get("checks")
    cols = c.get("four_column_checks")
    return (isinstance(c.get("run_id"), str) and c.get("status") in STATUSES
            and isinstance(checks, list) and checks
            and all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str) and isinstance(x[1], bool) for x in checks)
            and isinstance(cols, dict) and sorted(cols) == sorted(COLUMNS) and all(v in STATES for v in cols.values())
            and _sha(c.get("receipt_sha256")) and _sha(c.get("registry_recomputed_digest"))
            and isinstance(c.get("registry_file"), str) and isinstance(c.get("runtime_supplied"), bool)
            and (not with_not_run or (isinstance(c.get("not_run"), list) and all(isinstance(x, str) for x in c["not_run"])))
            and (with_not_run or "not_run" not in c))


def answer_sets(C):
    """The names of the answer sets a corpus document holds, the default first."""
    sets = C.get("answers")
    if not isinstance(sets, dict) or C.get("default_answers") not in sets:
        raise ValueError("%s: the answer sets are malformed" % C.get("corpus"))
    return [C["default_answers"]] + sorted(k for k in sets if k != C["default_answers"])


def from_doc(C, answers=None, count=None):
    """(cases {run: what the author published}, batch [{name}]) from a corpus document, for one of its answer sets (the
    default when answers is None). The batch carries no answer."""
    if C.get("schema") != SCHEMA:
        raise ValueError("not a %s document" % SCHEMA)
    names = answer_sets(C)
    which = names[0] if answers is None else answers
    if which not in names:
        raise ValueError("%s holds no answer set %r" % (C.get("corpus"), str(which)[:60]))
    rid = C.get("receipt_id")
    if not (isinstance(rid, str) and rid.startswith("kvrx-") and _sha(rid[5:])):
        raise ValueError("%s: receipt_id is malformed" % C.get("corpus"))
    S = C["answers"][which]
    if not isinstance(S, dict) or not isinstance(S.get("cases"), list):
        raise ValueError("%s: answer set %s is malformed" % (C.get("corpus"), which))
    with_not_run = which != C["default_answers"]
    cases, batch = {}, []
    for c in S["cases"]:
        n = c.get("name") if isinstance(c, dict) else None
        if not isinstance(n, str) or n in cases:
            raise ValueError("%s names a run twice or not at all" % C.get("corpus"))
        if not _case_ok(c, with_not_run):
            raise ValueError("%s: run %s of %s is malformed" % (C.get("corpus"), n, which))
        cases[n] = dict(c, receipt_id=C["receipt_id"], answers=which)
        batch.append({"name": n})
    if count is not None and len(cases) != count:
        raise ValueError("%s holds %d runs, not %d" % (C.get("corpus"), len(cases), count))
    return cases, batch


def load(name, answers=None):
    C = read_pinned(name)
    if C.get("corpus") != name:
        raise ValueError("the pinned file is not the corpus %s" % name)
    return from_doc(C, answers, CORPORA[name])


def answers_of(name):
    """The answer sets the pinned corpus holds, the default first."""
    return answer_sets(read_pinned(name))


def _txt(v):
    """An answer value as the board keeps it: short, and never anything but a string, a bool, a number or None."""
    if v is None or isinstance(v, bool) or (isinstance(v, int) and abs(v) < 1 << 53):
        return v
    return str(v)[:KEPT]


def _checks_txt(v):
    """A checks list as one string, "digest:passed, registry:failed", or None when it is not a list of [name, bool]."""
    if not isinstance(v, list) or not all(isinstance(x, list) and len(x) == 2 and isinstance(x[0], str)
                                         and isinstance(x[1], bool) for x in v):
        return None
    return ", ".join("%s:%s" % (x[0], "passed" if x[1] else "failed") for x in v)


def _list_txt(v):
    if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
        return None
    return ", ".join(v) if v else "(none)"


def findings(want, a):
    """{finding: {ok, result, want}} for one run: the run id, the status, every check's name and result in order, the
    checks not run (in the answer set that has them), the four columns, the receipt's sha256, the registry digest, the
    registry file, whether a runtime was supplied, the receipt id and the runner's exit code."""
    out = {}

    def put(k, got, w, ok=None):
        out[k] = {"ok": (got is not None and type(got) is type(w) and got == w) if ok is None else ok, "result": _txt(got), "want": w}
    put("run_id", a.get("run_id"), want["run_id"])
    put("status", a.get("status"), want["status"])
    got = _checks_txt(a.get("checks"))   # shown as text, compared as the list itself
    put("checks", got, _checks_txt(want["checks"]), ok=got is not None and a["checks"] == want["checks"])
    if "not_run" in want:
        got = _list_txt(a.get("not_run"))
        put("not_run", got, _list_txt(want["not_run"]), ok=got is not None and a["not_run"] == want["not_run"])
    cols = a.get("four_column_checks") if isinstance(a.get("four_column_checks"), dict) else {}
    for k in COLUMNS:
        put(k, cols.get(k), want["four_column_checks"][k])
    for k in ("receipt_sha256", "registry_recomputed_digest", "registry_file", "runtime_supplied", "receipt_id"):
        put(k, a.get(k), want[k])
    put("exit", a.get("exit"), 0)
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
            if isinstance(a.get("code"), dict):   # recorded beside the findings, never scored
                e["code"] = {str(x)[:60]: _txt(y) for x, y in list(a["code"].items())[:8]}
        n += e["ok"]
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    run, field = WATCH
    if run in cases:
        a = result.get(run) if ok_out else None
        got = a.get(field) if isinstance(a, dict) else None
        out["watch"] = {"run %s %s" % (run, field): got if got in STATUSES else ("not answered" if got is None else "something else")}
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by run"
    return out
