#!/usr/bin/env python3
"""Offline tests of the nightly keep job's alarms (night_alarm.py): a board no calendar stamped, and a row whose setup
could not fetch over the network (run_board.py fetch_failure, update_history, to_md, fetch_alarm), and what the board
keeps of a failed setup (first_error_line, setup_failed_reason, setup_log_text) with ci_run.py's log of all of it
(print_setup_log). No network."""
import contextlib, hashlib, importlib.util, io, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location("t_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


RB, BA, NA, KB, CI = load("run_board"), load("board_anchor"), load("night_alarm"), load("keep_board"), load("ci_run")
FAILED = []


def t(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + ("" if cond or detail == "" else ": " + str(detail)[-1500:]))
    if not cond:
        FAILED.append(name)


# ---- which setup failures are the network's or the registry's (each from what the tool prints)
NET = {
    "npm, a timeout": ("npm error code ETIMEDOUT\nnpm error network request to https://registry.npmjs.org/x failed\n", ""),
    "npm, the registry's 503": ("npm ERR! code E503\nnpm ERR! 503 Service Unavailable - GET https://registry.npmjs.org/x\n", ""),
    "pip, retries": ("", "WARNING: Retrying ... ConnectTimeoutError\nERROR: Could not find a version ... Max retries exceeded with url\n"),
    "pip, DNS": ("socket.gaierror: [Errno -3] Temporary failure in name resolution\n", ""),
    "uv": ("error: Failed to download `cryptography==50.0.1`\n  Caused by: error sending request for url (https://files.pythonhosted.org/x)\n", ""),
    "the Go proxy": ("go: github.com/a/b@v1.2.3: Get \"https://proxy.golang.org/github.com/a/b/@v/v1.2.3.mod\": dial tcp: lookup proxy.golang.org: i/o timeout\n", ""),
    "NuGet": ("", "error NU1301: Unable to load the service index for source https://api.nuget.org/v3/index.json.\n"),
    "a download (bun_setup.py)": ("urllib.error.URLError: <urlopen error [Errno 104] Connection reset by peer>\n", ""),
    "git over https": ("fatal: unable to access 'https://github.com/a/b/': Could not resolve host: github.com\n", ""),
}
for what, (err, out) in NET.items():
    t("fetch failure: %s is the network's" % what, RB.fetch_failure(err, out) is not None)
OWN = {
    "npm, no such package (404)": ("npm error code E404\nnpm error 404 Not Found - GET https://registry.npmjs.org/nope\n", ""),
    "pip, no such version": ("", "ERROR: No matching distribution found for nope==9.9\n"),
    "go, no such revision": ("go: github.com/a/b@v9.9.9: invalid version: unknown revision v9.9.9\n", ""),
    "dotnet, a build error": ("", "Program.cs(3,1): error CS1002: ; expected\n"),
    "a test that fails": ("AssertionError: 4 != 5\n", "1 failed, 4 passed\n"),
    "a timeout of the step itself": ("timeout after 900s", ""),
}
for what, (err, out) in OWN.items():
    t("fetch failure: %s is the implementation's own finding, not the network's" % what, RB.fetch_failure(err, out) is None)
t("fetch failure: only the end of a very long output is read", RB.fetch_failure("ETIMEDOUT " + "x" * (RB.FETCH_SCAN + 10), "") is None)

r_net = RB.setup_failed_reason(1, "npm error code ETIMEDOUT\n", "")
r_own = RB.setup_failed_reason(1, "npm error code E404\n", "")
t("reason: a fetch failure says so first, with the marker, and the tail after it",
  r_net.startswith("setup failed (exit 1), a fetch over the network failed (ETIMEDOUT): ") and r_net.endswith("npm error code ETIMEDOUT"))
t("reason: any other setup failure reads as before", r_own == "setup failed (exit 1): npm error code E404")
t("reason: plain text the keep job accepts", KB.is_plain(r_net) and RB.plain(r_net, 1000) == r_net)
row = lambda reason, status="not_run": {"implementation": "x", "corpus": "c", "scored_by": "implementation", "status": status,
                                        "reason": reason, "commit": "c" * 40, "passed": False, "ours": False}
t("is_fetch_failure: the fetch reason of a row not run", RB.is_fetch_failure(row(r_net)))
t("is_fetch_failure: not another setup failure, nor a row that ran, nor words an implementation printed after the colon",
  not RB.is_fetch_failure(row(r_own)) and not RB.is_fetch_failure(row(r_net, "ran"))
  and not RB.is_fetch_failure(row("setup failed (exit 1): setup failed (exit 1), a fetch over the network failed (x): y"))
  and not RB.is_fetch_failure(row("the repository could not be cloned: " + r_net)))

# ---- through run_board itself: a setup step that cannot reach its registry, and one that is broken
with tempfile.TemporaryDirectory(prefix="tsunagi-fetch-") as td:
    setup_net = os.path.join(td, "setup_net.py")
    open(setup_net, "w", encoding="utf-8", newline="\n").write("import sys\nsys.stderr.write('npm error code EAI_AGAIN\\nnpm error request to https://registry.npmjs.org/x failed\\n')\nsys.exit(1)\n")
    setup_own = os.path.join(td, "setup_own.py")
    open(setup_own, "w", encoding="utf-8", newline="\n").write("import sys\nsys.stderr.write('npm error code E404\\n')\nsys.exit(1)\n")
    say = os.path.join(td, "say.py")
    open(say, "w", encoding="utf-8", newline="\n").write("print('5/5 verdict signatures reproduced')\n")
    spec = {"implementations": [
        {"id": "n", "ours": False, "author": "a", "repo": None, "language": "JavaScript",
         "runs": [{"corpus": "nenrin-interop-v0", "cwd": td, "setup": [sys.executable, setup_net], "cmd": [sys.executable, say],
                   "parse": "count_line", "total": 5}]},
        {"id": "o", "ours": False, "author": "a", "repo": None, "language": "JavaScript",
         "runs": [{"corpus": "nenrin-interop-v0", "cwd": td, "setup": [sys.executable, setup_own], "cmd": [sys.executable, say],
                   "parse": "count_line", "total": 5}]}], "pairs": []}
    with contextlib.redirect_stdout(io.StringIO()):
        rows, _, _, _ = RB.run_board(spec, os.path.join(td, "ext"))
    t("run_board: a setup that cannot reach its registry is not run, and its reason says the fetch failed",
      rows[0]["status"] == "not_run" and RB.is_fetch_failure(rows[0]) and "(EAI_AGAIN)" in rows[0]["reason"])
    t("run_board: a setup that fails on its own is not run, as before", rows[1]["status"] == "not_run" and not RB.is_fetch_failure(rows[1])
      and rows[1]["reason"].startswith("setup failed (exit 1): "))

# ---- history: the previous night's result, the days in a row, and the alarm
def board(day, runs):
    return {"measured_at": day + "T18:53:00Z", "runs": runs}


ok_row = dict(row(None, "ran"), passed=True, reproduced=5, expected_total=5)
ok_row.pop("reason")
h = RB.update_history(None, board("2026-12-18", [ok_row]))
h = RB.update_history(h, board("2026-12-19", [row(r_net)]))
cell = h["cells"]["x | c"]
t("history: the first night that cannot fetch keeps the night before as the previous night's result, and counts 1",
  cell["fetch_failed"] == {"since": "2026-12-19T18:53:00Z", "last": "2026-12-19T18:53:00Z", "nights": 1,
                           "previous_night": ["2026-12-18T18:53:00Z", True, "c" * 8]})
t("alarm: one night that cannot fetch is not red", RB.fetch_alarm(h, board("2026-12-19", [row(r_net)])) == [])
h_same = RB.update_history(json.loads(json.dumps(h)), board("2026-12-19", [row(r_net)]))
t("history: a second run on the same UTC day (a person ran it again) is not a second night",
  h_same["cells"]["x | c"]["fetch_failed"]["nights"] == 1)
h = RB.update_history(h, board("2026-12-20", [row(r_net)]))
cell = h["cells"]["x | c"]
t("history: the next day it still cannot fetch counts 2 and keeps the same previous night's result",
  cell["fetch_failed"]["nights"] == 2 and cell["fetch_failed"]["previous_night"] == ["2026-12-18T18:53:00Z", True, "c" * 8]
  and cell["fetch_failed"]["since"].startswith("2026-12-19"))
t("alarm: two UTC days in a row that cannot fetch is red, naming the cell, the days and since when",
  RB.fetch_alarm(h, board("2026-12-20", [row(r_net)])) == [("x | c", 2, "2026-12-19")])
hb = RB.update_history(json.loads(json.dumps(h)), board("2026-12-21", [ok_row]))
t("history: a night that runs again clears the count", "fetch_failed" not in hb["cells"]["x | c"])
hb = RB.update_history(json.loads(json.dumps(h)), board("2026-12-21", [row(r_own)]))
t("history: a night not run for the implementation's own reason clears it too, and is no alarm",
  "fetch_failed" not in hb["cells"]["x | c"] and RB.fetch_alarm(hb, board("2026-12-21", [row(r_own)])) == [])
h0 = RB.update_history(None, board("2026-12-19", [row(r_net)]))
t("history: a new cell that cannot fetch on its first night has no previous night's result",
  h0["cells"]["x | c"]["fetch_failed"]["previous_night"] is None)
t("history: an old history.json without the field is read as before", RB.update_history(
    {"schema": "hs-tsunagi-history-v0", "cells": {"x | c": {"first_seen": "d", "first_pass": None, "streak": 0, "commit": None,
                                                           "commit_since": "d", "runs": []}}}, board("2026-12-19", [ok_row]))["cells"]["x | c"]["streak"] == 1)

# ---- BOARD.md: the reason, the days in a row and the previous night's result
heads = {"x": {"author": "a", "repo": None}}
b20 = dict(board("2026-12-20", [row(r_net)]), board_sha256="0" * 64, implementations=heads,
           summary={"passed": 0, "runs": 1, "outside_passed": 0}, pairs=[])
md = RB.to_md(b20, h)
t("BOARD.md: the row says not run, the fetch failure, the days in a row and the previous night's result",
  "not run: setup failed (exit 1), a fetch over the network failed (ETIMEDOUT)" in md
  and "could not fetch on 2 UTC day(s) in a row since 2026-12-19; the previous night's result: 2026-12-18, pass at cccccccc" in md)
md_own = RB.to_md(dict(b20, runs=[row(r_own)]), hb)
t("BOARD.md: another reason reads as before", "not run: setup failed (exit 1): npm error code E404 |" in md_own
  and "previous night" not in md_own)

# ---- the anchor
with tempfile.TemporaryDirectory(prefix="tsunagi-alarm-") as td:
    an = os.path.join(td, "anchors"); os.makedirs(an)
    kb = {"schema": "hs-tsunagi-board-v1", "measured_at": "2026-12-20T18:53:00Z", "repository_commit": "a" * 40,
          "implementations": {}, "runs": [], "pairs": [], "summary": {}, "board_sha256": "b" * 64}
    raw = json.dumps(kb, sort_keys=True).encode()
    text = BA.text_for(kb, raw).encode()
    ots = lambda d: BA.OTS_MAGIC + b"\x01\x08" + bytes.fromhex(d) + b"\xf0\x10calendar"
    t("anchor: a board with no anchor at all is red", NA.alarms(kb, raw, {"cells": {}}, an) != [])
    BA.accept({"2026-12-20.board.txt": text}, kb, raw, an)
    t("anchor: a .txt the keep job wrote without its .ots (no calendar stamped it) is red",
      os.path.exists(os.path.join(an, "2026-12-20.board.txt")) and len(NA.alarms(kb, raw, {"cells": {}}, an)) == 1)
    open(os.path.join(an, "2026-12-20.board.ots"), "wb").write(ots(hashlib.sha256(text).hexdigest()))
    t("anchor: the board's .txt and an .ots of its sha256 is no alarm", NA.alarms(kb, raw, {"cells": {}}, an) == []
      and BA.anchored(kb, raw, an) == "2026-12-20")
    kb2 = dict(kb, board_sha256="c" * 64)
    raw2 = json.dumps(kb2, sort_keys=True).encode()
    t("anchor: a second board of the same day is not covered by the first one's anchor", BA.anchored(kb2, raw2, an) is None)
    text2 = BA.text_for(kb2, raw2).encode()
    open(os.path.join(an, "2026-12-20.2.board.txt"), "wb").write(text2)
    open(os.path.join(an, "2026-12-20.2.board.ots"), "wb").write(ots("0" * 64))
    t("anchor: an .ots that is not a proof of its .txt is red", BA.anchored(kb2, raw2, an) is None)
    open(os.path.join(an, "2026-12-20.2.board.ots"), "wb").write(ots(hashlib.sha256(text2).hexdigest()))
    t("anchor: the second board with its own .txt and .ots is anchored as <day>.2", BA.anchored(kb2, raw2, an) == "2026-12-20.2")

    # the command the keep job runs, and its exit code
    bp = os.path.join(td, "board.json"); open(bp, "wb").write(raw)
    hp = os.path.join(td, "history.json"); open(hp, "w", encoding="utf-8", newline="\n").write(json.dumps({"schema": "hs-tsunagi-history-v0", "cells": {}}))
    def cli(*a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = NA.main(list(a))
        return code, buf.getvalue()
    code, outp = cli("--board", bp, "--history", hp, "--anchors", an)
    t("cli: an anchored board and no fetch alarm exits 0", code == 0 and "none" in outp)
    empty = os.path.join(td, "empty"); os.makedirs(empty)
    code, outp = cli("--board", bp, "--history", hp, "--anchors", empty)
    t("cli: no anchor exits 1 and says so", code == 1 and outp.startswith("RED anchor: "))
    fb = dict(kb, runs=[row(r_net)])
    fbp = os.path.join(td, "fboard.json"); open(fbp, "w", encoding="utf-8", newline="\n").write(json.dumps(fb))
    hp2 = os.path.join(td, "history2.json"); open(hp2, "w", encoding="utf-8", newline="\n").write(json.dumps(h))
    code, outp = cli("--board", fbp, "--history", hp2)
    t("cli: a row that could not fetch two days in a row exits 1 and names it (anchor not checked without --anchors)",
      code == 1 and "RED fetch: x | c could not fetch over the network on 2 UTC days in a row (since 2026-12-19)" in outp
      and "anchor" not in outp)
    code, outp = cli("--board", os.path.join(td, "none.json"), "--history", hp)
    t("cli: a board that cannot be read exits 2", code == 2)

# ---- the re-derivation receipts (rederivations_read.json, written by rederive_receipts.py render)
bd = {"measured_at": "2026-12-26T19:30:00Z", "board_sha256": "a" * 64}
def st(read, **kw):
    return dict({"schema": "hs-tsunagi-receipts-read-v1", "board_sha256": "a" * 64, "night": "2026-12-26", "read": read,
                 "why": "", "problems": []}, **kw)
t("receipts: read, no problem: no alarm", NA.receipts_alarm(st("ok"), bd, 2) is None)
t("receipts: a file that cannot be read is red on the first night", "could not be read" in (NA.receipts_alarm(st("file", why="ops/tsunagi/rederivations.json could not be read: it is empty"), bd, 2) or ""))
t("receipts: nothing from the seal job is red", "seal job" in (NA.receipts_alarm(st("seal"), bd, 2) or ""))
t("receipts: the API not answering, one day: no alarm", NA.receipts_alarm(st("api", api={"since": "2026-12-26", "last": "2026-12-26", "nights": 1}), bd, 2) is None)
t("receipts: the API not answering, two days: red", "2 UTC days in a row (since 2026-12-25)" in (NA.receipts_alarm(st("api", api={"since": "2026-12-25", "last": "2026-12-26", "nights": 2}), bd, 2) or ""))
t("receipts: rows that are not read are red", "not read" in (NA.receipts_alarm(st("ok", problems=["row 3 is not in the form"]), bd, 2) or ""))
t("receipts: a record of another board is red", "were not read for the board" in (NA.receipts_alarm(st("ok", board_sha256="b" * 64), bd, 2) or ""))
for bad in (None, [], "x", st("maybe")):
    t("receipts: a record this alarm cannot read is red (%r)" % (bad if not isinstance(bad, dict) else bad["read"],), NA.receipts_alarm(bad, bd, 2) is not None)
with tempfile.TemporaryDirectory() as td3:
    bp3 = os.path.join(td3, "board.json"); open(bp3, "w", encoding="utf-8", newline="\n").write(json.dumps(bd))
    hp3 = os.path.join(td3, "history.json"); open(hp3, "w", encoding="utf-8", newline="\n").write(json.dumps({"schema": "hs-tsunagi-history-v0", "cells": {}}))
    def cli3(*a):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = NA.main(list(a))
        return code, buf.getvalue()
    code, outp = cli3("--board", bp3, "--history", hp3)
    t("cli: without rederivations_read.json beside the board (nights before it existed) the receipts are not checked", code == 0 and "not checked" in outp, outp)
    open(os.path.join(td3, "rederivations_read.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(st("file", why="x could not be read")))
    code, outp = cli3("--board", bp3, "--history", hp3)
    t("cli: rederivations_read.json beside the board is read by default, and a broken file is red", code == 1 and outp.startswith("RED receipts: "), outp)
    open(os.path.join(td3, "rederivations_read.json"), "w", encoding="utf-8", newline="\n").write("{not json")
    code, outp = cli3("--board", bp3, "--history", hp3)
    t("cli: a rederivations_read.json that cannot be read is red", code == 1, outp)
    code, outp = cli3("--board", bp3, "--history", hp3, "--receipts", os.path.join(td3, "none.json"))
    t("cli: --receipts naming a file that is not there is red", code == 1, outp)

# ---- the first line that says error, when the end of the output does not hold it
NU = ("/home/runner/work/x/a2a-dotnet/src/A2A/A2A.csproj : error NU1301: Unable to load the service index for source "
      "https://api.nuget.org/v3/index.json.")
FILL = "".join("  Determining projects to restore, line %02d of the build's progress\n" % i for i in range(30))
BUILD = NU + "\n" + FILL + "\nBuild FAILED.\n\n    0 Warning(s)\n    14 Error(s)\n\nTime Elapsed 00:00:04.21\n"
r = RB.setup_failed_reason(1, "fetch_at: exit 1 from the setup command; running it once more in 45 seconds\n", BUILD)
t("an error line before the last 300 characters: the reason adds it, in plain() form, after the end kept",
  " ; first error line: ?home?runner?work?x?a2a-dotnet?src?A2A?A2A.csproj : error NU1301: Unable to load the service index"
  in r.replace("/", "?") and "api.nuget.org?v3" not in r and "first error line: " in r
  and r.index("14 Error(s)") < r.index("first error line: "), r)
t("the reason is still plain text the keep job accepts", KB.is_plain(r) if hasattr(KB, "is_plain") else RB.plain(r, 10 ** 6) == r, r)
t("a count of errors is never the first error line",
  RB.first_error_line("", "Build FAILED.\n    0 Warning(s)\n    14 Error(s)\n") is None)
t("the first run's cause before the second run's", RB.first_error_line("fetch_at: exit 1 from the setup command\n",
  NU + "\nerror MSB4018: from the run before\n") == NU)
t("stderr is read first, then stdout", RB.first_error_line("warning: x\nnpm error code E1\n", "error CS1: y\n") == "npm error code E1")
t("error is a word: a line that only says errors-free or terror is not one",
  RB.first_error_line("", "terror\nno errors_here\n") is None)
t("ERROR and Error count", RB.first_error_line("", "ok\nERROR: Could not install packages\n") == "ERROR: Could not install packages")

r_short = RB.setup_failed_reason(1, "npm error code E404\n", "")
t("an error line the end holds already is not said twice: the reason reads as before",
  r_short == "setup failed (exit 1): npm error code E404", r_short)
r_none = RB.setup_failed_reason(2, "", "something went wrong\n")
t("no line says error: the reason reads as before", r_none == "setup failed (exit 2): something went wrong", r_none)

long_line = "error CS0246: " + "x" * 700 + " THE-END"
r_long = RB.setup_failed_reason(1, "", long_line + "\n" + FILL)
got = r_long.split(" ; first error line: ", 1)[1] if " ; first error line: " in r_long else ""
t("a long error line: its first 300 characters", got.startswith("error CS0246: xxx") and len(got) == 300 and "THE-END" not in got, got)

nasty = "error X1: see [the fix](https://evil.example/a) <b>|`\\\u202e\u200b\x07 www.evil.example"
r_n = RB.setup_failed_reason(1, "", nasty + "\n" + FILL)
line = r_n.split(" ; first error line: ", 1)[1] if " ; first error line: " in r_n else ""
t("an error line's hidden and unsafe characters as everywhere else (plain): no link, tag, code, control or invisible character",
  line.startswith("error X1: see ?the fix?(https:??evil.example/a) ?b?") and "://" not in line and "www." not in line
  and not any(c in line for c in "[]<>|`\\\u202e\u200b\x07"), line)

NET = ("npm error code ETIMEDOUT\nnpm error network request to https://registry.npmjs.org/x failed\n" + "npm http fetch\n" * 40)
r_net = RB.setup_failed_reason(1, NET, "")
t("a fetch failure still says so first (the history's streak), with the first error line after the end",
  RB.FETCH_REASON.match(r_net) is not None and r_net.endswith(" ; first error line: npm error code ETIMEDOUT"), r_net)

# ---- all of it, for the job's log
very_long = "error CS0247: " + "y" * 2500
STDOUT = BUILD + "::warning::x\n" + very_long + "\n" + nasty + "\n"
log = RB.setup_log_text("a2a-dotnet", 1, "fetch_at: exit 1\n", STDOUT)
L = log.splitlines()
t("the log text: both streams, every line, in order",
  L[0] == "setup of a2a-dotnet failed (exit 1). All it printed, each line as the board keeps outside text:"
  and L[1] == "--- stderr ---" and L[2] == "fetch_at: exit 1" and L[3] == "--- stdout ---"
  and L[4].endswith("error NU1301: Unable to load the service index for source https:??api.nuget.org/v3/index.json.")
  and "14 Error(s)" in L and "::warning::x" in L and "Time Elapsed 00:00:04.21" in L and L[-1] == "--- end ---"
  and len(L) == 4 + len(STDOUT.splitlines()) + 1, "\n".join(L[:6]))
t("the log text: a line past 2000 characters keeps its start and says the cut",
  any(x.startswith("error CS0247: yyy") and x.endswith("y ...(%d characters)" % len(very_long)) and len(x) == 2000 + len(" ...(%d characters)" % len(very_long)) for x in L))
t("the log text: hidden and unsafe characters as in the reason",
  not any(c in log for c in "[]<>|`\\\u202e\u200b\x07") and "://" not in log)
t("the log text: a stream that wrote nothing says so", RB.setup_log_text("r", 2, "", "x\n").splitlines()[2] == "(nothing)")

# ---- ci_run.py prints it in the job's log, where no line of it is read as a workflow command
with tempfile.TemporaryDirectory(prefix="setup-output-test-") as d:
    p = os.path.join(d, "setup-output.txt")
    open(p, "w", encoding="utf-8", newline="\n").write(log)

    def printed(env):
        old = {k: os.environ.get(k) for k in env}
        os.environ.update({k: v for k, v in env.items() if v is not None})
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf):
                CI.print_setup_log(p)
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        return buf.getvalue()
    gh = printed({"GITHUB_ACTIONS": "true"}).splitlines()
    tok = gh[0][len("::stop-commands::"):] if gh and gh[0].startswith("::stop-commands::") else ""
    t("in GitHub Actions: between stop-commands markers with a fresh 32-hex token, and every line of the file inside",
      len(tok) == 32 and all(c in "0123456789abcdef" for c in tok) and gh[-1] == "::%s::" % tok and gh[1:-1] == L
      and "::warning::x" in gh[1:-1], gh[:2] + gh[-2:])
    t("each run makes its own token", printed({"GITHUB_ACTIONS": "true"}).splitlines()[0] != gh[0])
    t("elsewhere: the file as it is, no markers", printed({"GITHUB_ACTIONS": None}).splitlines() == L)
    os.remove(p)
    t("no setup failed: nothing printed", printed({"GITHUB_ACTIONS": "true"}) == "")

if FAILED:
    print("\nFAILED: %d" % len(FAILED))
    sys.exit(1)
print("\nALL PASS (tsunagi: night alarms)")
