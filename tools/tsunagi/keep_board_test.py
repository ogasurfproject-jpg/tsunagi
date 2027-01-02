#!/usr/bin/env python3
"""Offline checks of keep_board.py: the board the keep job writes to main is one this registry could have made, and
nothing an implementation wrote reaches BOARD.md, the badges or IMPLEMENTATIONS.md as a link, a tag or a broken table.
Reads the board kept in this checkout (ops/tsunagi/) and tampers with copies of it."""
import calendar, copy, hashlib, json, os, shutil, subprocess, sys, tempfile, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import keep_board as kb

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
KEPT = os.path.join(ROOT, "ops", "tsunagi")
RB = kb.RB

fail = 0
def t(name, ok):
    global fail
    print(("ok   " if ok else "NG   ") + name); fail += (not ok)


def reseal(b):
    """What an attacker in the run job would do: recompute the board's own digests after changing it (a board made before
    2026-12-21 has no board_core_sha256)."""
    if "board_core_sha256" in b:
        b["board_core_sha256"] = RB.BOARD_CORE.core_sha256(b)
    b["board_sha256"] = hashlib.sha256(RB.canonical({k: v for k, v in b.items() if k != "board_sha256"}).encode()).hexdigest()
    return b


FR = RB.FRESH


def with_todays_cases(board):
    """The kept board's fresh cases, as this checkout's fresh_cases.py makes them from the same seed. On main the board
    is the last night's; a change of the maker since then would make other cases of its seed, and the keep job only ever
    sees a board made by its own checkout. What is remade is an honest night's record: every row right."""
    f = (board.get("differential") or {}).get("fresh")
    if not f:
        return board
    there, out = {c["corpus"]: c for c in f["corpora"]}, []
    for corpus in FR.CORPORA:
        if corpus in there:
            c = there[corpus]
            answers, batch, _ = FR.make(corpus, f["seed"])
            n, sha = len(answers), FR.digest(answers, batch)
            if (c["cases"], c["cases_sha256"]) != (n, sha):
                c = dict(c, cases=n, cases_sha256=sha, all_right=n if c["rows"] else None, rows=[
                    {"implementation": r["implementation"], "ours": r["ours"], "right": n, "of": n, "wrong": []} for r in c["rows"]])
            out.append(c)
    if out == f["corpora"]:
        return board
    return reseal(dict(board, differential=dict(board["differential"], fresh=dict(f, corpora=out))))


def registry_of(board, spec):
    """The registry as the board's run read it. In the keep job the board and the registry come from one commit. Here
    the kept board can be older than this checkout's implementations.json (a row added, a total raised since), so the
    fields keep_board.py compares are taken from the board, in the order its runs came, over this checkout's rows.
    Every tampering below changes a copy of the board after this, so it is checked against the board's own registry."""
    rows = {i["id"]: copy.deepcopy(i) for i in spec["implementations"]}
    # the rows that read fresh cases that night, by corpus: they are the ones whose parse the keep job compares by name
    read = {c["corpus"]: {r["implementation"] for r in c["rows"]} | set(c["skipped"])
            for c in ((board.get("differential") or {}).get("fresh") or {"corpora": []})["corpora"]}

    def parse(x):
        its = FR.CORPORA.get(x["corpus"], (None,))[0]
        if x["scored_by"] != "board":
            return "count_line"
        return its if x["implementation"] in read.get(x["corpus"], ()) else next(p for p in RB.BOARD_SCORED if p != its)
    order = []
    for r in board["runs"]:
        if r["implementation"] not in order:
            order.append(r["implementation"])
    out = []
    for iid in order:
        h = board["implementations"][iid]
        row = rows.get(iid) or {"id": iid}
        for f in ("author", "repo", "language", "license", "ours", "own_ci"):
            if h.get(f) is None:
                row.pop(f, None)
            else:
                row[f] = h[f]
        if h.get("pinned"):
            row["pin"] = h["pinned"]
        else:
            row.pop("pin", None)
        # parse: whether the board scores it (scored_by) and whether it reads fresh cases; mode: only when declared
        row["runs"] = [dict({"corpus": x["corpus"], "total": x["expected_total"], "parse": parse(x)},
                            **({"mode": x["mode"]} if x.get("mode_declared") else {}))
                       for x in board["runs"] if x["implementation"] == iid]
        out.append(row)
    pairs = [{"corpus": p["corpus"], "a": p["a"], "b": p["b"], "what": p.get("what")} for p in board.get("pairs", [])]
    return dict(spec, implementations=out, pairs=pairs)


spec_now = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
board0 = json.load(open(os.path.join(KEPT, "board.json"), encoding="utf-8"))
hist0 = json.load(open(os.path.join(KEPT, "history.json"), encoding="utf-8"))
# The board on main names its core as board_core.py defined it the night it was made. Here it stands for tonight's board,
# and the keep job takes only today's definition, so a board from before a change of it is named again under today's.
if RB.BOARD_CORE.named_schema(board0) not in (None, RB.BOARD_CORE.SCHEMA):
    reseal(board0)
asked = copy.deepcopy(board0)
board0 = with_todays_cases(board0)
spec = registry_of(board0, spec_now)
commit = board0["repository_commit"]
older = dict(board0, measured_at="2000-01-01T00:00:00Z")   # a kept board from before
NOW = calendar.timegm(time.strptime(board0["measured_at"], "%Y-%m-%dT%H:%M:%SZ")) + 3600   # the keep job, an hour after

# ---- for an honest board, what it writes is what the board says ---------------------------------------------------
t("render: making every string plain changes nothing in BOARD.md for the kept board",
  RB.to_md(kb.deep_plain(board0), kb.deep_plain(hist0)) == RB.to_md(board0, hist0))
t("registry: every implementation on the kept board is a row of this checkout's implementations.json, or one it retired",
  set(board0["implementations"]) <= {i["id"] for i in spec_now["implementations"]} | {r["id"] for r in spec_now.get("retired", [])})
t("registry: a retired id is not also a row", not ({i["id"] for i in spec_now["implementations"]} & {r["id"] for r in spec_now.get("retired", [])}))
same = True
for iid, b in RB.badges(board0).items():
    p = os.path.join(KEPT, "badges", iid + ".json")
    same = same and os.path.exists(p) and open(p, encoding="utf-8").read() == json.dumps(b, sort_keys=True) + "\n"
t("render: every badge is the one kept", same)
t("check: the kept board passes against its own commit and this registry", kb.check(board0, spec, commit, older, NOW) == [])


def run_keep(board, kept_board=older, kept_hist=None, commit=commit, expect=None, raw=None, now=NOW):
    tin, tout = tempfile.mkdtemp(), tempfile.mkdtemp()
    try:
        with open(os.path.join(tin, "board.json"), "wb") as f:
            f.write(raw if raw is not None else (json.dumps(board, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        with open(os.path.join(tin, "BOARD.md"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[click here](https://example.invalid)\n")   # never read
        os.makedirs(os.path.join(tin, "badges"))
        with open(os.path.join(tin, "badges", "zzz-not-registered.json"), "w", encoding="utf-8", newline="\n") as f:
            f.write('{"message": "owned"}\n')                       # never read
        if kept_board is not None:
            with open(os.path.join(tout, "board.json"), "w", encoding="utf-8", newline="\n") as f:
                json.dump(kept_board, f)
        if kept_hist is not None:
            with open(os.path.join(tout, "history.json"), "w", encoding="utf-8", newline="\n") as f:
                json.dump(kept_hist, f)
        code, lines = kb.keep(tin, tout, spec, commit, expect, now)
        files = sorted(os.path.relpath(os.path.join(dp, f), tout).replace(os.sep, "/") for dp, _, fs in os.walk(tout) for f in fs)
        out = {f: open(os.path.join(tout, f), "rb").read() for f in files}
        return code, lines, out
    finally:
        shutil.rmtree(tin); shutil.rmtree(tout)


code, lines, out = run_keep(board0, kept_hist={"schema": "hs-tsunagi-history-v0", "cells": {}})
t("keep: an honest board is kept (exit 0)", code == 0 and lines[0].startswith("kept board"))
t("keep: board.json is written as the bytes it accepted",
  json.loads(out["board.json"].decode()) == board0)
t("keep: BOARD.md and badges come from this checkout's code, not from board-out",
  b"example.invalid" not in out["BOARD.md"] and "badges/zzz-not-registered.json" not in out
  and all(("badges/%s.json" % iid) in out for iid in RB.badges(board0)))
code, lines, out = run_keep(board0, kept_board=board0)
t("keep: the same board again is left as it is", code == 0 and lines[0].startswith("already kept") and set(out) == {"board.json"})
code, lines, out = run_keep(board0, expect=board0["board_sha256"])
t("keep: the board the scoring job reported (its job output) is kept", code == 0 and lines[0].startswith("kept board"))
code, lines, out = run_keep(board0, expect="0" * 64)
t("keep: any other board handed over, even an honest one, is refused and nothing is written",
  code == 1 and "not the board the scoring job made" in lines[0] and set(out) == {"board.json"} and json.loads(out["board.json"]) == older)
p = subprocess.run([sys.executable, os.path.join(kb.HERE, "keep_board.py"), "--in", "/nonexistent", "--out", "/nonexistent",
                    "--expect-board-sha", ""], capture_output=True, text=True, encoding="utf-8")
t("keep: a scoring job that reported no board (empty output) is refused before anything is read",
  p.returncode == 1 and "reported no board" in p.stdout)


def refused(name, mutate, expect):
    b = copy.deepcopy(board0)
    mutate(b)
    reseal(b)
    code, lines, out = run_keep(b)
    ok = code == 1 and any(expect in line for line in lines) and set(out) == {"board.json"} \
        and json.loads(out["board.json"].decode()) == older
    t("refuse: " + name, ok)
    if not ok:
        print("     " + " / ".join(lines)[:400])


first = board0["runs"][0]["implementation"]
outside = next(r["implementation"] for r in board0["runs"] if not r["ours"])
b = copy.deepcopy(board0); b["summary"]["passed"] -= 1   # not resealed
code, lines, _ = run_keep(b)
t("refuse: a board whose sha256 does not recompute", code == 1 and any("board_sha256" in x for x in lines))
if "board_core_sha256" in board0:
    b = copy.deepcopy(board0); b["board_core_sha256"] = "0" * 64
    b["board_sha256"] = hashlib.sha256(RB.canonical({k: v for k, v in b.items() if k != "board_sha256"}).encode()).hexdigest()
    code, lines, out = run_keep(b)
    t("refuse: a board whose core digest does not recompute, with its own sha256 made to fit",
      code == 1 and any("board_core_sha256 does not recompute" in x for x in lines))
refused("an implementation that is not in the registry", lambda b: b["implementations"].update(
    {"evil-impl": dict(b["implementations"][first], id="evil-impl")}), "not a row of implementations.json")
refused("a path in an implementation id", lambda b: b["implementations"].update(
    {"../../x": dict(b["implementations"][first], id="../../x")}), "not a row of implementations.json")
refused("a repository that is not the registry's", lambda b: b["implementations"][outside].update(
    {"repo": "https://example.invalid/evil.git"}), "repo is not the registry's")
refused("an author with a link in it", lambda b: b["implementations"][outside].update(
    {"author": "[trusted](https://example.invalid)"}), "author is not the registry's")
refused("a run the registry does not have", lambda b: b["runs"][0].update({"corpus": "made-up-corpus"}), "registry's runs")
refused("a run left out", lambda b: b["runs"].pop(), "registry's runs")
refused("a count past the expected total, with no count of its own", lambda b: b["runs"][0].update(
    {"reproduced": b["runs"][0]["expected_total"] + 5, "of": None, "passed": False}), "reproduced is more than the expected total")
refused("a pass with a count past the expected total", lambda b: b["runs"][0].update(
    {"reproduced": b["runs"][0]["expected_total"] + 5}), "passed, but reproduced")
refused("a pass whose count is short", lambda b: b["runs"][0].update({"reproduced": 0, "passed": True}), "passed, but reproduced")
refused("a commit that is not 40 hex", lambda b: b["runs"][0].update({"commit": "deadbeef"}), "commit is not 40 hex")
refused("a reason with a Markdown link", lambda b: b["runs"][0].update(
    {"status": "not_run", "passed": False, "reason": "setup failed: see [the fix](https://example.invalid)"}), "reason is not plain text")
refused("a stderr tail that closes a code fence", lambda b: b["runs"][0].update({"stderr_tail": "```\nok"}), "stderr_tail is not plain text")
refused("a clone error with an HTML tag", lambda b: b["implementations"][outside].update(
    {"clone_error": "<img src=x>"}), "clone_error is not plain text")
refused("a differential answer with a newline", lambda b: b["differential"].update(
    {"disagreements": [{"case": "c1", "by": {i: ("ok" if n else "x\n| y |") for n, i in enumerate(b["differential"]["implementations"])}}]}),
    "disagreement")
refused("a summary that is not what the runs say", lambda b: b["summary"].update({"outside_passed": 999}), "summary")
refused("a board made at another commit", lambda b: b.update({"repository_commit": "0" * 40}), "repository_commit")
refused("a board older than the one kept", lambda b: b.update({"measured_at": "1999-12-31T23:59:59Z"}), "older than the board already kept")
refused("a local working copy", lambda b: b["implementations"][first].update({"local": True}), "local working copy")

# ---- the team's red team of 12-08 (FROM_TEAM_811a, R1 to R16): each one is refused ----------------------------
def resum(b):
    s = b["summary"]
    s.update({"runs": len(b["runs"]), "passed": sum(1 for r in b["runs"] if r.get("passed")),
              "outside_passed": sum(1 for r in b["runs"] if r.get("passed") and not r["ours"]),
              "outside_authors_passing": sorted({b["implementations"][r["implementation"]]["author"] for r in b["runs"] if r.get("passed") and not r["ours"]}),
              "refereed_passed": sum(1 for r in b["runs"] if r.get("passed") and r.get("scored_by") == "board"),
              "not_run": sum(1 for r in b["runs"] if r.get("status") != "ran")})


SELF = next(n for n, r in enumerate(board0["runs"]) if r["scored_by"] == "implementation")
if "ledger_vlc" in board0:
    refused("R1 the ledger's adapter repo becomes a link", lambda b: b["ledger_vlc"]["adapter"].update(
        {"repo": "https://example.invalid/phish"}), "adapter is not the pinned adapter")
    refused("R2 a link in the ledger's text", lambda b: b["ledger_vlc"].update({"reason": "see https://example.invalid"}), "ledger_vlc: not plain")
    refused("R15 a ledger number past any range", lambda b: b["ledger_vlc"].update({"seconds": 10 ** 15}), "ledger_vlc: not plain or out of range")
refused("R3 a registered implementation left off", lambda b: (b["implementations"].pop(outside),
        b.__setitem__("runs", [r for r in b["runs"] if r["implementation"] != outside]),
        b.__setitem__("pairs", [p for p in b["pairs"] if outside not in (p["a"], p["b"])]), resum(b)), "missing from the board")
refused("R5 a pass with no count", lambda b: (b["runs"][0].update({"passed": True, "reproduced": None}), resum(b)), "passed, but")
refused("R6 a count past of", lambda b: (b["runs"][0].update({"passed": False, "reproduced": 10 ** 9}), resum(b)), "past any corpus")
refused("R7 a bare URL in a reason", lambda b: (b["runs"][0].update({"status": "not_run", "passed": False,
        "reason": "see https://example.invalid"}), resum(b)), "reason is not plain text")
refused("R7 a www. word in a stderr tail", lambda b: b["runs"][0].update({"stderr_tail": "go to www.example.invalid"}), "stderr_tail is not plain text")
refused("R8 a pair the registry does not have", lambda b: b["pairs"].append(dict(b["pairs"][0], same=999, of=1)), "registry's pairs")
refused("R9 a differential count that does not add up", lambda b: b["differential"].update(
    {"bundles": 1000, "agree": 3}), "differential")
refused("R10 a board from the future", lambda b: b.update({"measured_at": "2099-01-01T00:00:00Z"}), "after this keep job's own clock")
refused("R11 a right-to-left override", lambda b: (b["runs"][0].update({"status": "not_run", "passed": False,
        "reason": "ok \u202e SSAP"}), resum(b)), "reason is not plain text")
refused("R14 a self-scored run shown as scored by the board", lambda b: (b["runs"][SELF].update({"scored_by": "board"}), resum(b)),
        "scored_by is not what the registry's parse makes it")
refused("a key the board does not have", lambda b: b.update({"note": "trust me"}), "unexpected keys")
if "ledger_vlc" in board0:
    bl = copy.deepcopy(board0)
    bl["ledger_vlc"]["reason"] = "the checker wheel could not be fetched: https://files.pythonhosted.org/x\nnext line"
    bl = reseal(RB.tidy(bl))
    code, lines, out = run_keep(bl)
    t("keep: a ledger row whose own text held a URL and a line break is kept, once the board has tidied it (red team 6)",
      code == 0 and lines[0].startswith("kept board"))
OCTA_NOT_RUN = RB.OCTA_VLC.board_row(RB.octa_not_run("no record from the OCTA row's own job"))
bo = copy.deepcopy(board0); bo["octa_vlc"] = copy.deepcopy(OCTA_NOT_RUN); bo = reseal(RB.tidy(bo))
code, lines, out = run_keep(bo)
hist_o = json.loads(out.get("history.json", b"{}").decode()) if code == 0 else {}
t("keep: a board with OCTA's row is kept, history.json gets OCTA's night and BOARD.md its section",
  code == 0 and lines[0].startswith("kept board") and len(hist_o.get("octa_vlc") or []) >= 1
  and "## OCTA, graded by its author's checker" in out.get("BOARD.md", b"").decode())
bo = copy.deepcopy(board0); bo["octa_vlc"] = copy.deepcopy(OCTA_NOT_RUN)
bo["octa_vlc"]["reason"] = "the anchors could not be fetched: https://raw.githubusercontent.com/x\nnext line"
bo = reseal(RB.tidy(bo))
code, lines, out = run_keep(bo)
t("keep: an OCTA row whose own text held a URL and a line break is kept, once the board has tidied it",
  code == 0 and lines[0].startswith("kept board"))
refused("OCTA's pin points at another repository", lambda b: b.update({"octa_vlc": dict(copy.deepcopy(OCTA_NOT_RUN),
        pin=dict(OCTA_NOT_RUN["pin"], repo="https://example.invalid/phish"))}), "octa_vlc: pin is not the pinned checker")
bo = copy.deepcopy(board0); bo["octa_vlc"] = copy.deepcopy(OCTA_NOT_RUN)
bo["octa_vlc"]["pin"]["pairs"] = {"commit": "d" * 40, "tool_sha256": "e" * 64, "lib_sha256": "f" * 64}
code, lines, out = run_keep(reseal(RB.tidy(bo)))
t("keep: an OCTA pin that a later step adds its own hex pin to is kept", code == 0 and lines[0].startswith("kept board"))
refused("a link in the rest of OCTA's pin", lambda b: b.update({"octa_vlc": dict(copy.deepcopy(OCTA_NOT_RUN),
        pin=dict(OCTA_NOT_RUN["pin"], pairs={"commit": "https://example.invalid/phish"}))}), "octa_vlc: not plain")
refused("a link in OCTA's text", lambda b: b.update({"octa_vlc": dict(copy.deepcopy(OCTA_NOT_RUN), reason="see https://example.invalid")}),
        "octa_vlc: not plain")
refused("an OCTA number past any range", lambda b: b.update({"octa_vlc": dict(copy.deepcopy(OCTA_NOT_RUN), seconds=10 ** 15)}),
        "octa_vlc: not plain or out of range")
refused("an OCTA row of another shape", lambda b: b.update({"octa_vlc": {"schema": "x", "status": "ran"}}),
        "octa_vlc: not a ran or not_run row")
code, lines, out = run_keep(board0, now=NOW + 40 * 3600)
t("refuse: a board measured more than 36 hours before the keep job", code == 1 and any("36 hours" in x for x in lines))
code, lines, out = run_keep(dict(board0, summary=dict(board0["summary"])), kept_board=dict(board0, board_sha256="0" * 64))
t("refuse: another board with the measured_at of the one already kept", code == 1 and any("this measured_at" in x for x in lines))
raw0 = (json.dumps(board0, ensure_ascii=False, sort_keys=True) + "\n").encode()
code, lines, out = run_keep(None, raw=raw0.replace(b'"seconds": ', b'"seconds": NaN, "x": ', 1))
t("refuse R12: NaN in board.json", code == 1 and "read one way only" in lines[0])
code, lines, out = run_keep(None, raw=b'{"schema": "x", "schema": "hs-tsunagi-board-v1"}')
t("refuse R13: a key twice in one object", code == 1 and "appears twice" in lines[0])
keep_max = kb.MAX_BOARD
kb.MAX_BOARD = 100
code, lines, out = run_keep(board0)
kb.MAX_BOARD = keep_max
t("refuse R15: a board.json larger than any night's", code == 1 and "more than" in lines[0])

# ---- the night's fresh cases on the kept board ---------------------------------------------------------------------
if (board0.get("differential") or {}).get("fresh"):
    fresh = lambda b: b["differential"]["fresh"]   # noqa: E731
    asked_first = lambda b: next(c for c in fresh(b)["corpora"] if c["rows"])   # noqa: E731
    refused("fresh cases: a corpus left out", lambda b: fresh(b)["corpora"].pop(), "not the corpora this checkout makes cases for")
    refused("fresh cases: a wrong answer not listed", lambda b: asked_first(b)["rows"][0].update(right=asked_first(b)["cases"] - 1, wrong=[]),
            "the counts do not add up")
    refused("fresh cases: a row left out", lambda b: asked_first(b)["rows"].pop(), "not the registry's rows")
    refused("fresh cases: another seed than the cases are from", lambda b: fresh(b).update(
        seed=("0" if fresh(b)["seed"][0] != "0" else "1") + fresh(b)["seed"][1:]), "not the cases the seed gives")
    was = copy.deepcopy(asked)   # a board of a night before a change of the maker: other cases of its seed, one corpus fewer
    fresh(was)["corpora"] = fresh(was)["corpora"][1:]
    for c in fresh(was)["corpora"][:2]:
        c.update(cases=c["cases"] - 1, cases_sha256="0" * 64, all_right=c["cases"] - 1)
        for r in c["rows"]:
            r.update(right=c["cases"], of=c["cases"])
    was = with_todays_cases(reseal(was))
    t("fresh cases: a kept board made by an older maker of cases is read as today's maker gives them",
      kb.check(was, registry_of(was, spec_now), commit, older, NOW) == [] and len(fresh(was)["corpora"]) == len(fresh(board0)["corpora"]) - 1)

# ---- plain(): what run_board.py makes of outside text ----------------------------------------------------------
p = RB.plain("a|b [c](d) <e> `f` \\g\nh\ti\x07j")
t("plain: | [ ] < > ` \\ and control characters become ?, line breaks become spaces",
  p == "a?b ?c?(d) ?e? ?f? ?g h i?j" and kb.is_plain(p))
t("plain: keeps the last 300 characters", RB.plain("x" * 299 + "y" * 10) == "x" * 290 + "y" * 10)
t("plain: an honest reason keeps its words, and the URL in it can no longer become a link",
  RB.plain("setup failed (exit 1): error: could not compile `serde` (lib)") != "" and
  RB.plain("the repository could not be cloned: fatal: repository 'https://github.com/x/y.git/' not found")
  == "the repository could not be cloned: fatal: repository 'https:??github.com/x/y.git/' not found"
  and kb.is_plain(RB.plain("see https://example.invalid/fix and www.example.invalid or a@b.example")))
t("plain: hidden and reordering characters become ?", RB.plain("ok \u202e SSAP\u200b\u00ad") == "ok ? SSAP??")

# ---- sh(): a process an implementation leaves running is ended with its command ------------------------------------
if os.name == "posix":
    code, out, err, secs = RB.sh(["sh", "-c", "sleep 60 >/dev/null 2>&1 & echo $!"], timeout=30)
    pid = int(out.strip() or 0)
    import time
    time.sleep(0.3)
    alive = True
    try:
        os.kill(pid, 0)
        # a zombie of an ended process is not running; read its state when /proc is there
        st = open("/proc/%d/stat" % pid, encoding="utf-8").read().split()[2] if os.path.exists("/proc/%d/stat" % pid) else "R"
        alive = st not in ("Z", "X")
    except ProcessLookupError:
        alive = False
    t("sh: a background process the command left running is ended with it", code == 0 and pid > 0 and not alive and secs < 20)
    code, out, err, secs = RB.sh(["sh", "-c", "sleep 30"], timeout=1)
    t("sh: a command past its time is ended, and says so", code == 124 and "timeout" in err and secs < 20)
elif os.name == "nt":   # the same two, without sh: the job object must end what the command left
    left = ("import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], "
            "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); print(p.pid)")
    code, out, err, secs = RB.sh([sys.executable, "-c", left], timeout=30)
    pid = int(out.strip() or 0)
    time.sleep(0.3)
    seen = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    alive = seen.returncode != 0 or ('"%d"' % pid) in seen.stdout   # tasklist that cannot answer is not "ended"
    t("sh (Windows): a background process the command left running is ended with it", code == 0 and pid > 0 and not alive and secs < 20)
    code, out, err, secs = RB.sh([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)
    t("sh (Windows): a command past its time is ended, and says so", code == 124 and "timeout" in err
      and "not seen to end" not in err and secs < 20)

    # A command is in its job before it runs an instruction. cmd.exe starts "start /b" at once, far sooner than a Python
    # would; and while the step that puts it into the job takes a second, it has written nothing.
    def gone(mark):   # no process whose command line holds the mark
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "@(Get-CimInstance Win32_Process -Filter \"Name='ping.exe'\" | "
                            "Where-Object { $_.CommandLine -like '*%s*' }).Count" % mark], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        return r.returncode == 0 and r.stdout.strip() == "0"
    there = subprocess.Popen(["ping", "-n", "47", "127.0.0.1"], stdout=subprocess.DEVNULL)
    seen = gone("-n 47")
    there.kill()
    there.wait(timeout=15)
    t("the question below sees such a process while it runs", seen is False)
    code, out, err, secs = RB.sh(["cmd", "/c", "start", "/b", "ping", "-n", "47", "127.0.0.1"], timeout=5)
    time.sleep(0.3)
    t("sh (Windows): what cmd.exe starts at once is ended with it", code in (0, 124) and "not seen to end" not in err
      and gone("-n 47") and secs < 20)
    with tempfile.TemporaryDirectory() as td:
        real, wrote, asked = RB._job_windows, os.path.join(td, "wrote"), []

        class K32:   # kernel32 as it is, but for the one call named
            def __init__(self, k32, **instead):
                self.__dict__.update(instead, k32=k32)

            def __getattr__(self, name):
                return getattr(self.k32, name)

        def slow():
            k32, nt, job = real()

            def assign(j, h):
                time.sleep(1)
                asked.append(os.path.exists(wrote))
                return k32.AssignProcessToJobObject(j, h)
            return K32(k32, AssignProcessToJobObject=assign), nt, job
        RB._job_windows = slow
        code, out, err, secs = RB.sh(["cmd", "/c", "echo x> wrote"], cwd=td)
        t("sh (Windows): a command runs nothing before it is in its job", code == 0 and asked == [False] and os.path.exists(wrote))
        os.remove(wrote)

        def never():
            k32, nt, job = real()
            return K32(k32, AssignProcessToJobObject=lambda j, h: 0), nt, job
        RB._job_windows = never
        code, out, err, secs = RB.sh(["cmd", "/c", "echo x> wrote"], cwd=td)
        time.sleep(0.5)
        t("sh (Windows): a command that no job takes is not run, exit 126, and says so", code == 126
          and err.startswith("not started: AssignProcessToJobObject failed") and not os.path.exists(wrote))

        def asleep():   # a process that the system does not let go
            k32, nt, job = real()
            return k32, K32(nt, NtResumeProcess=lambda h: -1073741823), job   # 0xc0000001, as the signed number it comes back as
        RB._job_windows = asleep
        code, out, err, secs = RB.sh(["cmd", "/c", "echo x> wrote"], cwd=td)
        time.sleep(0.5)
        t("sh (Windows): a command that cannot be let go is not run either, exit 126, with the system's number", code == 126
          and err == "not started: NtResumeProcess failed (0xc0000001)" and not os.path.exists(wrote))
        RB._job_windows, waits = never, subprocess.Popen.wait

        def no_end(self, timeout=None):
            raise subprocess.TimeoutExpired("cmd", timeout)
        subprocess.Popen.wait = no_end
        code, out, err, secs = RB.sh(["cmd", "/c", "echo x> wrote"], cwd=td)
        subprocess.Popen.wait = waits
        t("sh (Windows): and when its end is not seen, that is said and the board goes on", code == 126 and not os.path.exists(wrote)
          and err.startswith("not started: AssignProcessToJobObject failed") and err.endswith("it was ended, and not seen to end"))

        def weak():   # a job whose end does nothing until it is closed
            k32, nt, job = real()

            def close(h):
                k32.TerminateJobObject(h, 1)
                return k32.CloseHandle(h)
            return K32(k32, TerminateJobObject=lambda h, c: 0, CloseHandle=close), nt, job
        RB._job_windows = weak
        code, out, err, secs = RB.sh(["cmd", "/c", "start", "/b", "ping", "-n", "47", "127.0.0.1"], timeout=2)
        t("sh (Windows): what is still running in the job is counted, and said", code == 124
          and "not seen to end: still running in its job object 10 seconds after it was ended: 1" in err)
        RB._job_windows = real

        ending, RB._end_tree_windows = RB._end_tree_windows, lambda p, job: (ending(p, job)[0] and False, "1 left")
        code, out, err, secs = RB.sh(["cmd", "/c", "echo answer"], cwd=td)
        RB._end_tree_windows = ending
        t("sh (Windows): an answer beside something that did not end is not read", (code, out) == (125, "")
          and err == "ended; not seen to end: 1 left")

print("")
if fail:
    print("FAIL %d (tsunagi keep)" % fail); sys.exit(1)
print("ALL PASS (tsunagi: what the keep job writes to main)")
