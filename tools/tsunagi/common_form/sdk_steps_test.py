#!/usr/bin/env python3
"""How census.py and measure.py set an SDK up and ask it, in one step or in two, with a stand-in for run_board.py: no SDK, no
network, no git.

    sdk_steps_test.py

What it checks: prepare then ask --impl gives the same answers as the old ask; ask --impl on a folder that prepare did not
set up gives "-" for every copy and exit 1; what census.py ask writes is what answers_in.py keeps; prepare with a fixed
root does not touch the root's other files when the setup fails; prepare reads no card (the cards folder is not there).
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SDKS = ("python", "js", "go", "dotnet")

FAKE_RB = r'''
import json, os
CALLS = []
FAIL_SETUP = set()
def expand(s, impl_dir, board_dir, vectors, io=None):
    return s.replace("@hs", "/hs").replace("@impl", impl_dir or "/nonexistent").replace("@board", board_dir) if isinstance(s, str) else s
def clone(repo, dest, pin=None, what="pinned commit"):
    CALLS.append(("clone", repo, dest))
    os.makedirs(os.path.join(dest, ".git"))
    with open(os.path.join(dest, ".git", "HEAD"), "w") as f:
        f.write(pin)
    return True, ""
def sh(cmd, cwd=None, env=None, timeout=1):
    CALLS.append(("sh", cmd[0], cwd))
    if cmd[0] == "fake-setup":
        return (1 if os.path.basename(os.path.dirname(cwd)) in FAIL_SETUP else 0), "setup said this", "", 0.0
    if cmd[0] == "fake-sdk":
        names = sorted(n[:-5] for n in os.listdir(cmd[1]) if n.endswith(".json"))
        return 0, "noise before " + json.dumps({"results": [{"id": n, "admitted": n.endswith("0")} for n in names]}), "", 0.0
    return 127, "", "unknown", 0.0
def head(dest):
    with open(os.path.join(dest, ".git", "HEAD")) as f:
        return f.read().strip()
'''


def build(work):
    board = os.path.join(work, "tools", "tsunagi")
    cf = os.path.join(board, "common_form")
    os.makedirs(cf)
    for n in ("census.py", "measure.py", "answers_in.py", "common_form.py", "readings.py", "make_cards.py"):
        shutil.copy(os.path.join(HERE, n), cf)
    with open(os.path.join(board, "run_board.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write(FAKE_RB)
    sys.path.insert(0, cf)
    import measure
    rows = []
    for v in SDKS:
        iid = measure.VERSIONS[v][0]
        rows.append({"id": iid, "repo": "https://github.com/a2aproject/%s.git" % iid.split("-", 1)[1],
                     "runs": [{"corpus": "a2a-card-sign/s3-unknown-fields", "cwd": "@impl", "setup": ["fake-setup"],
                               "cmd": ["fake-sdk", "@hs/workers/a2a-card-sign/interop-matrix/vectors/a2a-card-sign-v01/s3-unknown-fields"]}]})
    with open(os.path.join(board, "implementations.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"implementations": rows}, f)
    return cf


def main(work):
    cf = build(work)
    import census
    import measure
    import answers_in
    import run_board as rb
    measure.time.sleep = lambda s: None
    results = []

    def check(cond, what):
        results.append(bool(cond))
        print("%s  %s" % ("ok" if cond else "NG", what))
    not_run = []

    def skip(what, why):   # Windows only: said, counted, and never counted as ok
        not_run.append(what)
        print("NOT RUN (Windows)  %s: %s" % (what, why))

    census_dir = os.path.join(work, "census")
    os.makedirs(os.path.join(census_dir, "cards"))
    names = ["N00000-0", "N00000-1", "N00002-0"]
    for n in names:
        with open(os.path.join(census_dir, "cards", n + ".json"), "w", encoding="utf-8", newline="\n") as f:
            f.write('{"id":"%s","served_card":{}}' % n)
    with open(os.path.join(census_dir, "foreseen.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({n: {s: True for s in SDKS} for n in names}, f)

    # prepare reads no card: the folder it is given for the cards does not exist
    root = os.path.join(work, "impl", "python")
    os.makedirs(root)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = census.main(["prepare", "python", root])
    check(code == 0 and os.path.isdir(os.path.join(root, "sdk", ".git")), "prepare sets up ROOT/sdk (exit %s): %s" % (code, out.getvalue().strip()))
    check(all(c[0] != "sh" or c[1] != "fake-sdk" for c in rb.CALLS), "prepare runs the setup only, never the SDK's command")

    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = census.main(["ask", census_dir, "python", "--impl", os.path.join(root, "sdk")])
    check(code == 0, "ask --impl answers every copy (exit %s): %s" % (code, out.getvalue().strip()))
    clone_count = sum(c[0] == "clone" for c in rb.CALLS)
    check(clone_count == 1, "ask --impl fetches nothing (clones in all: %d)" % clone_count)
    with open(os.path.join(census_dir, "answers_python.json"), encoding="utf-8") as f:
        new = json.load(f)

    # the old path, unchanged: ask without --impl fetches, sets up and asks in one
    old_dir = os.path.join(work, "census_old")
    shutil.copytree(census_dir, old_dir, ignore=shutil.ignore_patterns("answers_*"))
    with contextlib.redirect_stdout(io.StringIO()):
        code = census.main(["ask", old_dir, "python"])
    with open(os.path.join(old_dir, "answers_python.json"), encoding="utf-8") as f:
        old = json.load(f)
    check(code == 0 and {k: v for k, v in old.items() if k != "measured_at"} == {k: v for k, v in new.items() if k != "measured_at"},
          "ask without --impl gives the same answers as prepare then ask --impl")

    # what census.py ask wrote is what answers_in.py keeps
    out_dir = os.path.join(work, "taken")
    os.makedirs(out_dir)
    if os.name == "nt":
        skip("answers_in.py keeps what census.py ask wrote, value for value", "answers_in.py takes a file only as the SDKs' own Linux user wrote it (st_uid, O_NOFOLLOW, dir_fd); Windows has none of these")
    else:
        doc = answers_in.take(census_dir, "python", os.path.join(census_dir, "foreseen.json"), os.path.join(out_dir, "answers_python.json"), os.getuid())
        check(doc == new, "answers_in.py keeps what census.py ask wrote, value for value")

    # a folder that prepare did not set up: every copy without an answer, exit 1, and the form is still kept
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = census.main(["ask", census_dir, "js", "--impl", os.path.join(work, "impl", "js", "sdk")])
    with open(os.path.join(census_dir, "answers_js.json"), encoding="utf-8") as f:
        js = json.load(f)
    check(code == 1 and set(js["answers"].values()) == {"-"}, "ask --impl on a folder never set up: all '-', exit 1 (%s)" % out.getvalue().strip())
    if os.name == "nt":
        skip("answers_in.py keeps the form of a week an SDK could not be set up", "answers_in.py takes a file only as the SDKs' own Linux user wrote it (st_uid, O_NOFOLLOW, dir_fd); Windows has none of these")
    else:
        doc = answers_in.take(census_dir, "js", os.path.join(census_dir, "foreseen.json"), os.path.join(out_dir, "answers_js.json"), os.getuid())
        check(doc == js, "answers_in.py keeps the form of a week an SDK could not be set up")

    # a setup that fails twice: ROOT keeps its other files, ROOT/sdk is gone, exit 1
    rb.FAIL_SETUP.add("go")
    root = os.path.join(work, "impl", "go")
    os.makedirs(root)
    with open(os.path.join(root, "kept"), "w", encoding="utf-8", newline="\n") as f:
        f.write("x")
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = census.main(["prepare", "go", root])
    check(code == 1 and os.path.exists(os.path.join(root, "kept")) and not os.path.exists(os.path.join(root, "sdk")),
          "a failed prepare leaves ROOT's other files, removes ROOT/sdk, exit 1")
    check(out.getvalue().count("attempt") == 2, "a failed prepare tries twice and says so")

    # measure.ask, the board's own path, still returns (report, code, where)
    rep, code, where = measure.ask("dotnet", os.path.join(census_dir, "cards"), show=0)
    check(code == 0 and len(rep["results"]) == 3 and where["commit"] == measure.VERSIONS["dotnet"][1], "measure.ask still returns (report, code, where)")
    print("SDK_STEPS_TEST checks=%d ok=%d NG=%d" % (len(results), sum(results), len(results) - sum(results))
          + (" NOT_RUN_ON_WINDOWS=%d" % len(not_run) if not_run else ""))
    return 1 if not all(results) else 77 if not_run else 0


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="sdk-steps-") as work:
        code = main(work)
    sys.exit(code)
