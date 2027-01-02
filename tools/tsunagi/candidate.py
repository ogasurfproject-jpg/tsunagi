#!/usr/bin/env python3
"""TSUNAGI candidate: one commit of an official A2A SDK, measured on the signed Agent Cards before it reaches main.

    candidate.py --sdk python|js|go|dotnet --commit <40 hex> --out DIR
    candidate.py --check-inputs --sdk ... --commit ...

Point it at one commit of one of the four official SDKs (a2aproject/a2a-python, a2a-js, a2a-go, a2a-dotnet; no other
repository can be named) and it answers, card by card, the 63 signed cards of a2a-card-sign-v01 that the board reads
for that SDK every night (s0-control, s1-default-valued, s2-absent-required, s3-unknown-fields, s3-unknown-isolated,
s5-rule1-seven-inputs), with the board's own row for that SDK in implementations.json, its own adapter and its own
setup. In the same run it measures the head of that SDK's main branch, resolved once here, the same way, and it
compares:

  - the commit with main: the cards whose answer changed;
  - the commit with the other three SDKs, as recorded in horizon-shield's verdicts_20261223/four_sdks.json (fetched at
    one commit and checked by sha256): the cards where it answers differently from each;
  - the commit with the readings of section 8.4.1 that the corpus names: for each group, every reading under which each
    card's accept_under or reject_under gives exactly the answer it gave.

Each measure runs run_board.py --record --only <the SDK's row>, with a pin, so the answers are read from the tape: the
SDK's code runs inside run_board.py as it does on the board, and this script reads what it printed. The board itself,
its history and this repository are not written. The result is DIR/candidate.json and a summary on stdout.

Exit 0: both the commit and main were measured on every card. Exit 1: "could not measure" (the commit or main could not
be fetched, set up or run, or a card has no answer); no comparison is made from a run where a card has no answer, and a
run with no answers is never a pass. Exit 2: the inputs are not an SDK name and a full 40-hex commit.
"""
import argparse
import copy
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SCHEMA = "tsunagi-candidate-v1"
SDKS = {
    "python": ("a2aproject-a2a-python", "https://github.com/a2aproject/a2a-python.git"),
    "js": ("a2aproject-a2a-js", "https://github.com/a2aproject/a2a-js.git"),
    "go": ("a2aproject-a2a-go", "https://github.com/a2aproject/a2a-go.git"),
    "dotnet": ("a2aproject-a2a-dotnet", "https://github.com/a2aproject/a2a-dotnet.git"),
}
GROUPS = ("s0-control", "s1-default-valued", "s2-absent-required", "s3-unknown-fields", "s3-unknown-isolated",
          "s5-rule1-seven-inputs")
CARDS = 63
# The answers of all four SDKs on the same 63 cards, measured once on 2026-12-23 and kept in horizon-shield.
OTHERS = {"repo": "https://github.com/ogasurfproject-jpg/horizon-shield.git",
          "commit": "e110e69d26af0d21da9e2bf231e20d092d6f42bb",
          "path": "workers/a2a-card-sign/interop-matrix/verdicts_20261223/four_sdks.json",
          "sha256": "28a1b4836a7733c490ada213f7f735a8288691eae85417fd71bad8c30fac670e"}
HEX40 = re.compile(r"[0-9a-f]{40}")
GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_LFS_SKIP_SMUDGE": "1"}


def load_board():
    """run_board.py: the board's corpus loader and its reading of a verdict. It is imported here and not at the top of this
    file, because it reads files that fetch_hs.py brings, and --check-inputs runs before anything is fetched."""
    import run_board
    return run_board


def check_inputs(sdk, commit):
    """None when sdk is one of the four names and commit a full lowercase 40-hex sha, else why not."""
    if sdk not in SDKS:
        return "sdk must be one of %s, not %r" % (", ".join(SDKS), sdk)
    if not isinstance(commit, str) or not HEX40.fullmatch(commit):
        return "commit must be a full 40-hex commit sha in lowercase, not %r" % (commit,)
    return None


def row_spec(spec, sdk, commit):
    """implementations.json cut to the board's row for this SDK, its card runs only, pinned to commit."""
    iid, repo = SDKS[sdk]
    rows = [i for i in spec["implementations"] if i["id"] == iid]
    if len(rows) != 1:
        raise ValueError("implementations.json has %d rows with the id %s" % (len(rows), iid))
    impl = copy.deepcopy(rows[0])
    if impl.get("repo") != repo:
        raise ValueError("the row %s points at %r, not %s" % (iid, impl.get("repo"), repo))
    impl["runs"] = [r for r in impl["runs"] if r["parse"] == "a2a_card_readings"]
    groups = sorted(r["corpus"].split("/", 1)[1] for r in impl["runs"])
    if groups != sorted(GROUPS) or any(len(r["readings"]) != 1 for r in impl["runs"]):
        raise ValueError("the row %s does not read the six groups, one reading each: %s" % (iid, groups))
    impl["pin"] = commit
    out = {k: v for k, v in spec.items() if k not in ("implementations", "pairs", "differential", "retired")}
    out["implementations"] = [impl]
    return out


def corpus():
    """{group: {card id: case}} from this checkout's copy of the groups, each checked against its pin by run_board."""
    return {g: load_board().load_a2a_card_corpus("a2a-card-sign-v01/" + g)[0] for g in GROUPS}


def answers_from(tape, board, spec):
    """What one measure answered: {"commit", "cards": {card id: "admitted" | "refused" | None}, "called", "problems"}.
    Read from the tape (the SDK's own printed report) and the board run made with it; a card is None when there is no
    verdict for it (missing, an error, the run did not happen)."""
    rb = load_board()
    impl = spec["implementations"][0]
    iid = impl["id"]
    problems, cards, called = [], {}, None
    head = (tape or {}).get("head") or {}
    info = ((board or {}).get("implementations") or {}).get(iid) or {}
    commit = head.get("commit") or info.get("commit")
    err = head.get("clone_error") or info.get("clone_error")
    if err:
        problems.append("could not be fetched: " + str(err)[:300])
    elif commit != impl["pin"]:
        problems.append("ran commit %r, not %s" % (commit, impl["pin"]))
    steps = (tape or {}).get("steps") or {}
    rows = {r.get("corpus"): r for r in (board or {}).get("runs") or [] if r.get("implementation") == iid}
    for ri, run in enumerate(impl["runs"]):
        g = run["corpus"].split("/", 1)[1]
        cases = sorted(rb.load_a2a_card_corpus(run["corpus"])[0])
        for cid in cases:
            cards[cid] = None
        row = rows.get(run["corpus"]) or {}
        if row.get("status") != "ran":
            problems.append("%s: not run: %s" % (g, str(row.get("reason") or "no row on the board")[:300]))
            continue
        step = steps.get("cmd|%d|%s" % (ri, run["corpus"]))
        out = step[1] if isinstance(step, list) and len(step) >= 2 and isinstance(step[1], str) else ""
        try:
            report = json.loads(out[out.index("{"):])
        except (ValueError, RecursionError):
            report = None
        if not isinstance(report, dict) or not isinstance(report.get("results"), list):
            problems.append("%s: no report (exit %s): %s" % (g, row.get("exit"), str(row.get("stderr_tail") or "")[:300]))
            continue
        if called is None and isinstance(report.get("called"), dict):
            called = report["called"]
        seen = set()
        for r in report["results"]:
            if not isinstance(r, dict) or r.get("id") not in cards or r.get("id") not in cases:
                problems.append("%s: an answer for a card not in the group: %r" % (g, r.get("id") if isinstance(r, dict) else r))
                continue
            if r["id"] in seen:
                problems.append("%s: %s answered twice" % (g, r["id"]))
                cards[r["id"]] = None
                continue
            seen.add(r["id"])
            a = rb._a2a_card_got(r, run["readings"][0], True)
            if a is None:
                problems.append("%s: %s has no verdict: %s" % (g, r["id"], str(r.get("error") or "no admitted")[:200]))
            cards[r["id"]] = None if a is None else ("admitted" if a else "refused")
        for cid in cases:
            if cid not in seen:
                problems.append("%s: %s is not in the report" % (g, cid))
    if len(cards) != CARDS:
        problems.append("%d cards, not %d" % (len(cards), CARDS))
    return {"commit": commit, "cards": cards, "called": called, "problems": problems}


def readings(cases_by_group, cards):
    """{group: [every reading under which each card of the group gives exactly the answer in cards]}. A reading a card
    does not name (neither accept_under nor reject_under) cannot fit that group. Empty when a card has no answer."""
    out = {}
    for g in GROUPS:
        cases = cases_by_group[g]
        if any(cards.get(cid) is None for cid in cases):
            out[g] = []
            continue
        names = sorted({n for c in cases.values() for n in c["accept_under"] + c["reject_under"]})
        if g == "s0-control":
            names = ["*"] + names
        out[g] = [n for n in names if all(load_board().a2a_card_want(c, n) == cards[cid] for cid, c in cases.items())]
    return out


def differ(a, b, ids):
    """The ids, in order, where a and b both answer and the answers differ."""
    return [i for i in ids if a.get(i) is not None and b.get(i) is not None and a[i] != b[i]]


def compare(sdk, cand, main, others, cases_by_group):
    """The comparisons of the summary, from two measures and four_sdks.json."""
    order = [cid for g in GROUPS for cid in sorted(cases_by_group[g])]
    group_of = {cid: g for g in GROUPS for cid in cases_by_group[g]}
    rec = {x["id"]: x["answers"] for x in others["cards"]}
    other = {s: {cid: (rec.get(cid) or {}).get(s) for cid in order} for s in SDKS if s != sdk}
    recorded_self = {cid: (rec.get(cid) or {}).get(sdk) for cid in order}
    changed = differ(cand["cards"], main["cards"], order)
    return {
        "cards": [dict({"group": group_of[cid], "id": cid, "commit": cand["cards"].get(cid), "main": main["cards"].get(cid)},
                       **{s: other[s][cid] for s in other}) for cid in order],
        "changed_from_main": {"count": len(changed), "ids": changed},
        "differs_from": {s: {"count": len(d), "ids": d} for s, d in ((s, differ(cand["cards"], other[s], order)) for s in other)},
        "main_differs_from_recorded": differ(main["cards"], recorded_self, order),
        "readings": {g: {"commit": r, "main": m} for g, r, m in
                     ((g, readings(cases_by_group, cand["cards"])[g], readings(cases_by_group, main["cards"])[g]) for g in GROUPS)},
        "by_group": {g: {"cards": len(cases_by_group[g]),
                         "changed_from_main": sum(1 for cid in changed if group_of[cid] == g),
                         **{"differs_from_" + s: sum(1 for cid in differ(cand["cards"], other[s], order) if group_of[cid] == g)
                            for s in other}} for g in GROUPS},
    }


def summary(res):
    """The job summary, markdown. The first line says measured or could not measure."""
    L = []
    c, m = res["commit"], res.get("main_commit") or "?"
    if not res["measured"]:
        L.append("**could not measure** %s %s (main %s)" % (res["sdk"], c[:12], m[:12]))
        L.append("")
        for p in res["problems"][:40]:
            L.append("- " + p)
        return "\n".join(L) + "\n"
    cmp_ = res["compare"]
    L.append("measured %s %s on %d cards, with main %s" % (res["sdk"], c[:12], CARDS, m[:12]))
    L.append("")
    L.append("changed from main: %d%s" % (cmp_["changed_from_main"]["count"],
                                         (" (" + ", ".join(cmp_["changed_from_main"]["ids"]) + ")") if cmp_["changed_from_main"]["ids"] else ""))
    for s, d in cmp_["differs_from"].items():
        L.append("differs from %s: %d%s" % (s, d["count"], (" (" + ", ".join(d["ids"]) + ")") if d["ids"] else ""))
    if cmp_["main_differs_from_recorded"]:
        L.append("main today differs from main as recorded in four_sdks.json on: " + ", ".join(cmp_["main_differs_from_recorded"]))
    L.append("")
    others = list(cmp_["differs_from"])
    L.append("| group | cards | changed from main | %s | readings it fits | readings main fits |" % " | ".join("differs from " + s for s in others))
    L.append("|---|---|---|%s---|---|" % ("---|" * len(others)))
    for g in GROUPS:
        b, r = cmp_["by_group"][g], cmp_["readings"][g]
        L.append("| %s | %d | %d | %s | %s | %s |" % (g, b["cards"], b["changed_from_main"],
                                                      " | ".join(str(b["differs_from_" + s]) for s in others),
                                                      ", ".join(r["commit"]) or "none", ", ".join(r["main"]) or "none"))
    L.append("")
    L.append("| card | commit | main | %s |" % " | ".join(others))
    L.append("|---|---|---|%s" % ("---|" * len(others)))
    for x in cmp_["cards"]:
        L.append("| %s | %s | %s | %s |" % (x["id"], x["commit"], x["main"], " | ".join(str(x[s]) for s in others)))
    return "\n".join(L) + "\n"


def git(args, cwd=None, timeout=600):
    r = subprocess.run(["git", "-c", "core.symlinks=false", "-c", "core.hooksPath=/dev/null"] + args, cwd=cwd,
                       env=dict(os.environ, **GIT_ENV), capture_output=True, text=True, timeout=timeout, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError("git %s: %s" % (args[0], (r.stderr or r.stdout).strip()[-300:]))
    return r.stdout


def main_head(repo):
    """The commit the SDK's main branch points at now, resolved once for this run."""
    line = git(["ls-remote", repo, "refs/heads/main"], timeout=120).split("\n")[0]
    sha = line.split("\t")[0]
    if not HEX40.fullmatch(sha):
        raise RuntimeError("the head of %s could not be resolved" % repo)
    return sha


def fetch_others(work):
    """four_sdks.json at its pinned commit, checked by sha256; nothing in it runs."""
    d = os.path.join(work, "four_sdks")
    git(["init", "-q", d])
    git(["-C", d, "remote", "add", "origin", OTHERS["repo"]])
    git(["-C", d, "fetch", "-q", "--depth", "1", "--no-tags", "--filter=blob:none", "origin", OTHERS["commit"]])
    raw = subprocess.run(["git", "-C", d, "cat-file", "blob", OTHERS["commit"] + ":" + OTHERS["path"]],
                         env=dict(os.environ, **GIT_ENV), capture_output=True, timeout=300).stdout
    return parse_others(raw)


def parse_others(raw):
    if hashlib.sha256(raw).hexdigest() != OTHERS["sha256"]:
        raise RuntimeError("four_sdks.json is not the one pinned (sha256 %s)" % OTHERS["sha256"][:12])
    return json.loads(raw.decode("utf-8"))


def run_board(spec, work, name, extra=()):
    """One measure: run_board.py --record on the cut registry. Returns (tape, board), either None when missing. extra is
    for the offline test (--local, a stand-in for the SDK's checkout)."""
    d = os.path.join(work, name)
    os.makedirs(d, exist_ok=True)
    reg, tape, out = os.path.join(d, "implementations.json"), os.path.join(d, "tape.json"), os.path.join(d, "out")
    with open(reg, "w", encoding="utf-8", newline="\n") as f:
        json.dump(spec, f, indent=1)
    iid = spec["implementations"][0]["id"]
    with open(os.path.join(d, "run_board.log"), "wb") as log:
        subprocess.run([sys.executable, os.path.join(HERE, "run_board.py"), "--implementations", reg, "--only", iid,
                        "--record", tape, "--no-ledger-vlc", "--no-octa-vlc", "--no-differential",
                        "--ext-dir", os.path.join(d, "ext"), "--out", out] + list(extra), stdout=log, stderr=subprocess.STDOUT)

    def load(p):
        try:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError, RecursionError):
            return None
    return load(tape), load(os.path.join(out, "board.json"))


def measure(sdk, commit, out_dir, run=run_board, head=main_head, others=fetch_others, work=None):
    """Both measures and the comparison. Returns (exit code, result). run, head and others are the network and the
    SDK's code; the offline test gives stand-ins."""
    spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
    cases_by_group = corpus()   # read and checked against its pins before any outside code runs
    iid, repo = SDKS[sdk]
    work = work or tempfile.mkdtemp(prefix="tsunagi-candidate-")
    res = {"schema": SCHEMA, "sdk": sdk, "implementation": iid, "repo": repo, "commit": commit, "main_commit": None,
           "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "four_sdks": dict(OTHERS),
           "measured": False, "problems": []}
    try:
        main_sha = head(repo)
        res["main_commit"] = main_sha
        rec = others(work)
    except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as e:
        res["problems"].append(str(e)[:300])
        return 1, res
    got = {}
    for name, sha in (("commit", commit), ("main", main_sha)):
        s = row_spec(spec, sdk, sha)
        tape, board = run(s, work, name)
        got[name] = answers_from(tape, board, s)
        res[name + "_called"] = got[name]["called"]
        res["problems"] += ["%s %s: %s" % (name, sha[:12], p) for p in got[name]["problems"]]
    res["answers"] = {name: got[name]["cards"] for name in got}
    if res["problems"]:
        return 1, res
    res["measured"] = True
    res["compare"] = compare(sdk, got["commit"], got["main"], rec, cases_by_group)
    return 0, res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sdk", required=True)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--out")
    ap.add_argument("--check-inputs", action="store_true", help="only check the inputs, fetch nothing")
    a = ap.parse_args(argv)
    why = check_inputs(a.sdk, a.commit)
    if why:
        print("could not measure: " + why)
        return 2
    if a.check_inputs:
        print("inputs: %s %s" % (a.sdk, a.commit))
        return 0
    if not a.out:
        ap.error("--out is needed")
    code, res = measure(a.sdk, a.commit, a.out)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "candidate.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    sys.stdout.write(summary(res))
    return code


if __name__ == "__main__":
    sys.exit(main())
