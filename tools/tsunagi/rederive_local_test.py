#!/usr/bin/env python3
"""Offline: what rederive_local.py does inside its containers, run here in place on rows made by this test, and what
it checks on the machine before the run stage. No container engine and no network are needed.

  python3 tools/tsunagi/rederive_local_test.py              the tests
  python3 tools/tsunagi/rederive_local_test.py --mutants    each decision rederive_local.py makes, broken one at a time:
                                                            the tests must fail for every one (exit 1 if one survives)

The rows: one with a setup step and a command that reads what the setup made (as a pip, npm or dotnet setup does), and
one with a command only. Each step writes a line to a log outside the rows, so the test sees what ran and where.
"""
import base64, gzip, hashlib, importlib.util, json, lzma, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, "..", ".."))
UNDER_TEST = os.environ.get("TSUNAGI_LOCAL_UNDER_TEST") or os.path.join(HERE, "rederive_local.py")
FAILS = []

# (what it breaks, the text in rederive_local.py, what it becomes). Each must make some test below fail.
MUTANTS = [
    ("run: a container that can reach the network still runs the row",
     '    if network_reachable():\n        print("TSUNAGI_LOCAL_NETWORK reachable", flush=True)\n        say("this container',
     '    if False:\n        print("TSUNAGI_LOCAL_NETWORK reachable", flush=True)\n        say("this container'),
    ("run: a setup record of another row is taken",
     'or setup.get("implementation") != a.id:', ':'),
    ("run: a clone at another commit than the night's runs",
     '        if have != want:\n', '        if False:\n'),
    ("run: setup steps run again instead of being answered from gather",
     'if key.split("|", 1)[0] == "setup" and rb.TAPE_MODE == "record":', 'if False:'),
    ("run: a setup answer that was not gathered is passed over",
     '                missing.append(key)\n                raise SystemExit(4)', '                return orig_outside(iid, key, fn)'),
    ("run: the setup answer is not written into the row's record",
     '            rb.RECORDING["steps"][key] = val\n', ''),
    ("gather: commands run while gathering",
     '        return list(dummy[kind])', '        return list(fn())'),
    ("gather: setup answers are not kept",
     '            answers[key] = val\n', ''),
    ("scoring: a commit that was not gathered is fetched anyway",
     '        if src is None:\n            return False, "gather did not fetch',
     '        if src is None:\n            return orig_fetch(repo, dest, commit, timeout)\n        if False:\n            return False, "gather did not fetch'),
    ("scoring: the tags gather kept are not used",
     '            return orig_note(name, text)', '            return orig_note(name, None)'),
    ("check: a manifest made with another commit of this script is taken",
     'if man.get("tools_commit") != tc:', 'if False:'),
    ("check: a night board file that is not the night's is taken",
     'if sha256_file(night_board) != man.get("night_board_file_sha256"):', 'if False:'),
    ("check: a plan that is not the night's is taken",
     'if ids != man["plan"]["ids"] or heads != man["plan"]["heads"]:', 'if False:'),
    ("check: a missing setup record is passed over",
     '        if not os.path.isfile(sp):\n            raise Stop("missing: the setup record', '        if False:\n            raise Stop("missing: the setup record'),
    ("check: a setup record that is not the gathered one is taken",
     'if sha256_file(sp) != r["setup_sha256"]:', 'if False:'),
    ("check: a row gathered at another commit is taken",
     'if isinstance(want, str) and rec["head"].get("commit") != want and not rec["head"].get("clone_error"):', 'if False:'),
    ("check: a missing row image is passed over",
     'if eng.image_id(r["image"]) != r["image"]:', 'if False:'),
    ("check: a missing image of the board is passed over",
     'if eng.image_id(man["made_image"]) != man["made_image"]:', 'if False:'),
    ("check: a missing scoring commit is passed over",
     '        if head_of(os.path.join(fetch, e["dir"])) != e["commit"]:', '        if False:'),
    ("gather: the pinned corpus sources are not fetched",
     '            pins.append((repo, commit))\n', ''),
    ("gather: the verdict record's tags are not read",
     '                tags.append(repo)\n', ''),
    ("run: the row containers are not told they are offline (uv asks an index it cannot reach)",
     'ROW_ENV = ["-e", "UV_OFFLINE=1"]', 'ROW_ENV = []'),
    ("check: changed tags are taken",
     'if hashlib.sha256(idx.get("ls_remote", {}).get(repo, "").encode()).hexdigest() != sha:', 'if False:'),
    ("gather line: a record that does not match its sha256 is taken",
     'if hashlib.sha256(raw).hexdigest() != sha:\n        raise Stop("%s: its setup record', 'if False:\n        raise Stop("%s: its setup record'),
    ("cases: the row is not handed this run's cases",
     '(["--fresh-batches", C_CASES] if a.cases else [])', '[]'),
    ("cases: the scoring does not make them again",
     '(["--fresh-seed", open(C_SEED, encoding="ascii").read().strip()] if a.cases else [])', '[]'),
    ("cases: the seed is mounted in a row's container",
     '*(["-v", "%s:%s:ro" % (cases, C_CASES)] if cases else []),', '*(["-v", "%s:%s:ro" % (cases, C_CASES), "-v", "%s:%s:ro" % (os.path.join(os.path.dirname(os.path.dirname(cases)), "seed"), C_SEED)] if cases else []),'),
    ("cases: the container that makes them has the network",
     'return ["run", "--rm", "--network", "none", *safe_args(), "--memory", "2g"', 'return ["run", "--rm", *safe_args(), "--memory", "2g"'),
    ("cases: a seed that is not new each time", 'return secrets.token_hex(32), None', 'return "5" * 64, None'),
    ("cases: made for a night from before the board had them",
     'if not os.path.isfile(os.path.join(tsu, "fresh_cases.py")) or', 'if'),
    ("cases: made although none were asked for", 'if which == "none":', 'if False:'),
    ("cases: the night's are drawn here", 'if which == "own":', 'if True:'),
    ("cases: the night's seed is taken as it stands", 'isinstance(s, str) and HEX64.fullmatch(s)', 's'),
    ("gather line: two different records are taken",
     '    if len(found) != 1:\n        raise Stop("%s: its gather container', '    if not found:\n        raise Stop("%s: its gather container'),
]


def t(name, ok):
    print(("ok   " if ok else "FAIL ") + name, flush=True)
    if not ok:
        FAILS.append(name)


def load(path):
    spec = importlib.util.spec_from_file_location("rederive_local_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def capture(fn, *args):
    """Run fn(*args) in a child process (it replaces sys.argv and loads run_board fresh) and return (exit, stdout)."""
    if not hasattr(os, "fork"):
        return capture_here(fn, *args)
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        os.dup2(w, 1)
        code = 1
        try:
            code = fn(*args) or 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
        except BaseException as e:   # noqa: BLE001
            print("EXCEPTION %s: %s" % (type(e).__name__, e), flush=True)
            code = 99
        sys.stdout.flush()
        os._exit(code)
    os.close(w)
    out = b""
    while True:
        b = os.read(r, 1 << 16)
        if not b:
            break
        out += b
    os.close(r)
    _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status), out.decode("utf-8", "replace")


def capture_here(fn, *args):
    """capture() where there is no os.fork (Windows): fn runs in this process with file descriptor 1 on a file, and what
    a child would have taken with it is put back afterwards: sys.argv, the modules it loaded, the environment and the
    working directory."""
    import io
    argv, mods, env, cwd = sys.argv[:], dict(sys.modules), dict(os.environ), os.getcwd()
    sys.stdout.flush()
    saved = os.dup(1)
    with tempfile.TemporaryFile() as f:
        os.dup2(f.fileno(), 1)
        code = 1
        try:
            code = fn(*args) or 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 1
        except BaseException as e:   # noqa: BLE001
            print("EXCEPTION %s: %s" % (type(e).__name__, e), flush=True)
            code = 99
        finally:
            sys.stdout.flush()
            os.dup2(saved, 1)
            os.close(saved)
            sys.argv[:] = argv
            for k in set(sys.modules) - set(mods):
                del sys.modules[k]
            sys.modules.update(mods)
            os.environ.clear()
            os.environ.update(env)
            os.chdir(cwd)
        f.seek(0)
        out = f.read().decode("utf-8", "replace")
    return code, out.replace("\r\n", "\n")


class A:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeEngine:
    name = "fake"

    def __init__(self, images):
        self.images = images

    def image_id(self, ref):
        return ref if ref in self.images else None


def g(src, *a):
    return subprocess.run(["git", "-C", src] + list(a), capture_output=True, text=True, check=True, encoding="utf-8").stdout.strip()


def main():
    rl = load(UNDER_TEST)
    td = tempfile.mkdtemp(prefix="tsunagi-local-")
    try:
        return run_tests(rl, td)
    finally:
        shutil.rmtree(td, ignore_errors=True)


def run_tests(rl, td):
    log = os.path.join(td, "ran.log")
    src = os.path.join(td, "row-src")
    os.makedirs(src)
    subprocess.run(["git", "init", "-q", src], check=True)
    g(src, "config", "user.email", "t@t"); g(src, "config", "user.name", "t"); g(src, "config", "uploadpack.allowAnySHA1InWant", "true")
    with open(os.path.join(src, "setup.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("import sys\nopen(sys.argv[1], 'a').write('setup ' + sys.argv[2] + '\\n')\nopen('made-by-setup', 'w').write('5')\n"
                "print('installed')\n")
    with open(os.path.join(src, "count.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("import sys\nopen(sys.argv[1], 'a').write('cmd ' + sys.argv[2] + '\\n')\n"
                "n = open('made-by-setup').read().strip()\nprint('%s/5 verdict signatures reproduced' % n)\n")
    with open(os.path.join(src, "plain.py"), "w", encoding="utf-8", newline="\n") as f:
        f.write("import sys\nopen(sys.argv[1], 'a').write('cmd plain\\n')\nprint('5/5 verdict signatures reproduced')\n")
    g(src, "add", "."); g(src, "commit", "-q", "-m", "rows"); row_head = g(src, "rev-parse", "HEAD")
    py = sys.executable
    spec = {"implementations": [
        {"id": "with-setup", "ours": False, "author": "someone", "repo": ("file:///" + src.replace("\\", "/") if os.name == "nt" else "file://" + src), "language": "Python",
         "runs": [{"corpus": "nenrin-interop-v0", "cwd": "@impl", "setup": [py, "setup.py", log, "with-setup"],
                   "cmd": [py, "count.py", log, "with-setup"], "parse": "count_line", "total": 5}]},
        {"id": "plain", "ours": False, "author": "someone", "repo": ("file:///" + src.replace("\\", "/") if os.name == "nt" else "file://" + src), "language": "Python",
         "runs": [{"corpus": "nenrin-interop-v0", "cwd": "@impl", "cmd": [py, "plain.py", log], "parse": "count_line", "total": 5}]}],
        "pairs": []}
    sp = os.path.join(td, "spec.json")
    json.dump(spec, open(sp, "w", encoding="utf-8", newline="\n"))
    os.environ["TSUNAGI_LOCAL_TEST_SPEC"] = sp
    plan = os.path.join(td, "plan")
    os.makedirs(plan)
    ids = ["with-setup", "plain"]
    heads = {"with-setup": row_head, "plain": row_head}
    json.dump(ids, open(os.path.join(plan, "ids.json"), "w", encoding="utf-8", newline="\n"))
    json.dump(heads, open(os.path.join(plan, "heads.json"), "w", encoding="utf-8", newline="\n"))
    fetch = os.path.join(td, "fetch")
    os.makedirs(fetch)
    json.dump({"commits": [], "ls_remote": {}}, open(os.path.join(fetch, "index.json"), "w", encoding="utf-8", newline="\n"))
    rl.C_MADE, rl.C_PLAN, rl.C_FETCH = TOOLS, plan, fetch
    ran = lambda: open(log, encoding="utf-8").read().splitlines() if os.path.exists(log) else []  # noqa: E731

    # the night, as the nightly jobs make it: each row recorded in place, the board scored from the tapes
    night_logs = os.path.join(td, "night-logs")
    os.makedirs(night_logs)
    jobs = []
    for n, iid in enumerate(ids, 1):
        ext = os.path.join(td, "night-ext")
        p = subprocess.run([py, os.path.join(TOOLS, "tools", "tsunagi", "run_board.py"), "--implementations", sp,
                            "--record", os.path.join(td, "night-%s.json" % iid), "--only", iid, "--heads", os.path.join(plan, "heads.json"),
                            "--no-ledger-vlc", "--no-differential", "--ext-dir", ext, "--out", os.path.join(td, "night-rec")],
                           capture_output=True, text=True, timeout=900, encoding="utf-8")
        open(os.path.join(night_logs, "%d.txt" % n), "w", encoding="utf-8", newline="\n").write(p.stdout)
        jobs.append("%d\timpl (%s)\tcompleted\tsuccess" % (n, iid))
    open(os.path.join(td, "night-jobs.tsv"), "w", encoding="utf-8", newline="\n").write("\n".join(jobs) + "\n")
    subprocess.run([py, os.path.join(TOOLS, "tools", "tsunagi", "tape_gate.py"), "--ids", os.path.join(plan, "ids.json"),
                    "--jobs", os.path.join(td, "night-jobs.tsv"), "--logs", night_logs, "--out", os.path.join(td, "night-tapes")],
                   check=True, capture_output=True)
    subprocess.run([py, os.path.join(TOOLS, "tools", "tsunagi", "run_board.py"), "--implementations", sp, "--replay",
                    os.path.join(td, "night-tapes"), "--heads", os.path.join(plan, "heads.json"), "--no-ledger-vlc", "--no-differential",
                    "--ext-dir", os.path.join(td, "night-ext2"), "--out", os.path.join(td, "night-board")], check=True, capture_output=True)
    night_board = os.path.join(td, "night-board", "board.json")
    nb = json.load(open(night_board, encoding="utf-8"))
    t("the night made here: both rows pass", nb["summary"]["passed"] == 2)
    open(log, "w", encoding="utf-8", newline="\n").close()

    # gather: setup steps only, in each row's own container (here: in place, with its own clone directory)
    setups = {}
    for iid in ids:
        rl.C_EXT = os.path.join(td, "ext-" + iid)
        code, out = capture(rl.inside_gather, A(id=iid))
        lp = os.path.join(td, "gather-%s.txt" % iid)
        open(lp, "w", encoding="utf-8", newline="\n").write(out)
        try:
            setups[iid] = json.loads(rl.read_gather_line(lp, iid))
        except rl.Stop as e:
            setups[iid] = None
            print(out[-1500:], e)
    t("gather: the setup step ran, and no command did", ran() == ["setup with-setup"])
    t("gather: the row's setup record holds the setup step's answer and the night's commit",
      setups["with-setup"] is not None and list(setups["with-setup"]["steps"]) == ["setup|0|nenrin-interop-v0"]
      and setups["with-setup"]["steps"]["setup|0|nenrin-interop-v0"][0] == 0
      and setups["with-setup"]["head"]["commit"] == row_head and setups["plain"] is not None and setups["plain"]["steps"] == {})
    for iid in ids:
        open(os.path.join(td, "setup-%s.json" % iid), "w", encoding="utf-8", newline="\n").write(json.dumps(setups[iid] or {}))
    open(log, "w", encoding="utf-8", newline="\n").close()

    # run: commands with no network, setup steps answered from gather
    rl.network_reachable = lambda: False
    run_logs = os.path.join(td, "run-logs")
    os.makedirs(run_logs)

    def run_row(iid, setup_path=None, logs=run_logs, n=None):
        rl.C_EXT = os.path.join(td, "ext-" + iid)
        rl.C_SETUP = setup_path or os.path.join(td, "setup-%s.json" % iid)
        code, out = capture(rl.inside_run, A(id=iid, cases=False))
        if n is not None:
            open(os.path.join(logs, "%d.txt" % n), "w", encoding="utf-8", newline="\n").write(out)
        return code, out
    codes = [run_row(iid, n=n)[0] for n, iid in enumerate(ids, 1)]
    t("run: both rows ran; the setup step did not run again, the commands did",
      codes == [0, 0] and ran() == ["cmd with-setup", "cmd plain"])
    rec_ok = False
    sys.path.insert(0, os.path.join(TOOLS, "tools", "tsunagi"))
    import tape_gate
    seen = tape_gate.read_log(os.path.join(run_logs, "1.txt"), "with-setup")
    if seen and len(seen[1]) == 1:
        raw, _ = tape_gate.rebuild(seen[1])
        tape = json.loads(raw) if raw else {}
        rec_ok = (tape.get("steps", {}).get("setup|0|nenrin-interop-v0") == setups["with-setup"]["steps"]["setup|0|nenrin-interop-v0"]
                  and "cmd|0|nenrin-interop-v0" in tape.get("steps", {}))
    t("run: the row's record holds the gathered setup answer and the command's own answer", rec_ok)
    open(os.path.join(td, "run-jobs.tsv"), "w", encoding="utf-8", newline="\n").write("".join("%d\timpl (%s)\tcompleted\tsuccess\n" % (n, i) for n, i in enumerate(ids, 1)))

    def score(logs, jobs_tsv, name):
        out = os.path.join(td, name)
        os.makedirs(out)
        runs = os.path.join(td, name + "-in")
        os.makedirs(runs)
        shutil.copytree(logs, os.path.join(runs, "logs"))
        shutil.copy2(jobs_tsv, os.path.join(runs, "jobs.tsv"))
        rl.C_RUNS, rl.C_NIGHT, rl.C_TOOLS, rl.C_OUT = runs, night_board, TOOLS, out
        code, text = capture(rl.inside_score, A(board_commit="a" * 40, tools_commit="b" * 40, cases=False))
        res = json.load(open(os.path.join(out, "tsunagi-rederivation.json"), encoding="utf-8")) if os.path.isfile(os.path.join(out, "tsunagi-rederivation.json")) else {}
        return code, text, res
    code, text, res = score(run_logs, os.path.join(td, "run-jobs.tsv"), "score1")
    t("score: the board made again here is the night's: same", code == 0 and res.get("verdict") == "same"
      and res.get("schema") == "hs-tsunagi-rederivation-v1" and res.get("board_core_sha256") == nb["board_core_sha256"])
    t("score: it prints the TSUNAGI_REDERIVED line with the night's core", ("TSUNAGI_REDERIVED %s %s %s same" % (res.get("night"), nb["board_core_sha256"], nb["board_core_sha256"])) in text)

    # a record with one answer changed: differs, and the cell is named
    bad_logs = os.path.join(td, "bad-logs")
    shutil.copytree(run_logs, bad_logs)
    seen = tape_gate.read_log(os.path.join(run_logs, "2.txt"), "plain")
    raw, _ = tape_gate.rebuild(seen[1])
    tape = json.loads(raw)
    step = tape["steps"]["cmd|0|nenrin-interop-v0"]
    step[1] = step[1].replace("5/5", "4/5")
    raw2 = (json.dumps(tape, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode()
    b64 = base64.b64encode(gzip.compress(raw2, 9, mtime=0)).decode()
    parts = [b64[i:i + 1000] for i in range(0, len(b64), 1000)]
    open(os.path.join(bad_logs, "2.txt"), "w", encoding="utf-8", newline="\n").write("".join("TSUNAGI_TAPE_PART plain %d/%d %s\n" % (i, len(parts), c) for i, c in enumerate(parts, 1))
                                                     + "TSUNAGI_TAPE plain %s\n" % hashlib.sha256(raw2).hexdigest())
    code, text, res = score(bad_logs, os.path.join(td, "run-jobs.tsv"), "score2")
    cells = [m.get("cell", "") + " " + m.get("path", "") for m in res.get("mismatches", [])]
    t("score: one changed answer gives differs and names that row's cell",
      res.get("verdict") == "differs" and any("plain" in c and "nenrin-interop-v0" in c for c in cells))

    # run refuses: a container that reaches the network, another row's setup record, a missing setup answer, a clone at
    # another commit
    rl.network_reachable = lambda: True
    code, out = run_row("with-setup")
    t("run: a container that can reach the network refuses to run (exit 3), and says so",
      code == 3 and "TSUNAGI_LOCAL_NETWORK reachable" in out)
    rl.network_reachable = lambda: False
    code, out = run_row("with-setup", setup_path=os.path.join(td, "setup-plain.json"))
    t("run: another row's setup record is refused (exit 3)", code == 3)
    empty = dict(setups["with-setup"], steps={})
    open(os.path.join(td, "setup-empty.json"), "w", encoding="utf-8", newline="\n").write(json.dumps(empty))
    open(log, "w", encoding="utf-8", newline="\n").close()
    code, out = run_row("with-setup", setup_path=os.path.join(td, "setup-empty.json"))
    t("run: a setup answer that was not gathered stops the row and names the step (exit 4), and nothing runs",
      code == 4 and "TSUNAGI_LOCAL_MISSING with-setup setup|0|nenrin-interop-v0" in out and ran() == [])
    ext = os.path.join(td, "ext-plain", "plain")
    g(ext, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "moved")
    code, out = run_row("plain")
    t("run: a gathered clone at another commit than the night's is refused (exit 3)", code == 3)

    test_cases(rl, td)

    # what the scoring would fetch, answered from what gather fetched
    class RB:
        pass
    rb = RB()
    calls = []
    rb.fetch_commit = lambda repo, dest, commit, timeout=600: (calls.append(repo), (True, ""))[1]

    class VR:
        PINS = {"vr": {"repo": "https://example.invalid/vr.git", "commit": "c" * 40}}

        @staticmethod
        def tag_note(name, ls_remote=None):
            return {"seen": ls_remote}
    rb.VR = VR
    f2 = os.path.join(td, "fetch2")
    os.makedirs(os.path.join(f2, "x"))
    json.dump({"commits": [{"url": "https://example.invalid/a.git", "commit": "d" * 40, "dir": "x"}],
               "ls_remote": {"https://example.invalid/vr.git": "abc\trefs/tags/v1"}}, open(os.path.join(f2, "index.json"), "w", encoding="utf-8", newline="\n"))
    rl.patch_offline(rb, f2)
    ok1 = rb.fetch_commit("https://example.invalid/a.git", "/nowhere", "d" * 40) == (True, "") and calls == [("file:///" + os.path.join(f2, "x").replace("\\", "/") if os.name == "nt" else "file://" + os.path.join(f2, "x"))]
    ok2 = rb.fetch_commit("https://example.invalid/b.git", "/nowhere", "e" * 40)[0] is False and len(calls) == 1
    t("scoring: a gathered commit is fetched from gather's copy, one that was not gathered is not fetched at all", ok1 and ok2)
    t("scoring: the verdict record's tags are the ones gather read", rb.VR.tag_note("vr") == {"seen": "abc\trefs/tags/v1"})

    # what gather fetches for the scoring: the corpora built from authors' repositories, read from this checkout
    wants, tag_repos = rl.scoring_fetches(TOOLS, {})
    pinned = {}
    for mod in ("mhw_corpus", "vr_corpus"):
        m = rl.load_module(os.path.join(TOOLS, "tools", "tsunagi", mod + ".py"), "t_" + mod)
        pinned[mod] = {(p["repo"], p[k]) for p in m.PINS.values() for k in ("commit", "reveal_commit") if k in p}
    t("gather: every pinned corpus source (MHW-0, verdict record) is fetched, and the verdict record's tags are read",
      pinned and all(x in wants for s in pinned.values() for x in s)
      and tag_repos == sorted({r for r, _ in pinned.get("vr_corpus", set())}))

    # the machine's checks before the run stage
    test_checks(rl, td)

    # the containers' own arguments: only the run stage's row containers are told they are offline (uv)
    ra = rl.run_argv("sha256:img", "r1", "/p", "/f", "/s.json")
    ga = rl.gather_argv("n", "img", "r1", "/p")
    env_of = lambda argv: [argv[i + 1] for i, x in enumerate(argv) if x == "-e"]  # noqa: E731
    t("run container: --network none, and UV_OFFLINE=1 in its environment",
      "UV_OFFLINE=1" in env_of(ra) and ra[ra.index("--network") + 1] == "none" and "--cap-drop" in ra)
    t("gather container: not told it is offline (its setup steps need the network)", "UV_OFFLINE=1" not in env_of(ga) and "--network" not in ga)

    # the gather line
    lp = os.path.join(td, "gl.txt")
    raw = b'{"x": 1}\n'
    b64 = base64.b64encode(gzip.compress(raw)).decode()
    open(lp, "w", encoding="utf-8", newline="\n").write("%s r1 %s %s\n" % (rl.GATHER_MARK, "0" * 64, b64))
    try:
        rl.read_gather_line(lp, "r1"); bad = False
    except rl.Stop:
        bad = True
    t("gather line: a record that does not match its sha256 stops", bad)
    good = "%s r1 %s %s\n" % (rl.GATHER_MARK, hashlib.sha256(raw).hexdigest(), b64)
    other = base64.b64encode(gzip.compress(b'{"x": 2}\n')).decode()
    open(lp, "w", encoding="utf-8", newline="\n").write(good + "%s r1 %s %s\n" % (rl.GATHER_MARK, hashlib.sha256(b'{"x": 2}\n').hexdigest(), other))
    try:
        rl.read_gather_line(lp, "r1"); bad = False
    except rl.Stop:
        bad = True
    t("gather line: two different records stop", bad)
    open(lp, "w", encoding="utf-8", newline="\n").write(good + "%s r2 %s %s\n" % (rl.GATHER_MARK, "1" * 64, b64))
    t("gather line: a line about another row is not read", rl.read_gather_line(lp, "r1") == raw)

    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


ANSWERS = """import json, sys
b = json.load(open(sys.argv[1], encoding="utf-8"))
b = b if isinstance(b, list) else b.get("vectors", b.get("cases"))
right = json.load(open("right.json"))
json.dump({i: right.get(i, {"value": "pass"}) for i in (c.get("id") or c.get("name") for c in b)}, open(sys.argv[2], "w"))
"""


def test_cases(rl, td):
    """Fresh cases of the run's own: made from the seed in a container that runs no row, handed to the row without it, and made
    again where the answers are scored. The row here knows the published answers and, by this test's doing, the answers to this
    seed's cases but one."""
    import fresh_cases as F
    import keep_board as KB
    RB, corpus, seed = KB.RB, "trace-anchor-inclusion-v1", "cd" * 32
    d = os.path.join(td, "cases")
    src = os.path.join(d, "src")
    os.makedirs(src)
    frozen = RB.TRACE.load(corpus)[0]
    answers, batch, _ = F.make(corpus, seed)
    off = sorted(k for k in answers if answers[k] == "fail")[0]
    right = {**{k: {"value": v} for k, v in frozen.items()}, **{k: {"value": v if k != off else "pass"} for k, v in answers.items()}}
    json.dump(right, open(os.path.join(src, "right.json"), "w"))
    open(os.path.join(src, "answers.py"), "w", encoding="utf-8", newline="\n").write(ANSWERS)
    subprocess.run(["git", "init", "-q", src], check=True)
    g(src, "config", "uploadpack.allowAnySHA1InWant", "true")
    g(src, "add", "."); g(src, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "row"); head = g(src, "rev-parse", "HEAD")
    spec = {"implementations": [{"id": "reads", "ours": False, "author": "someone", "repo": "file://" + src, "language": "Python",
                                 "runs": [{"corpus": corpus, "cwd": "@impl", "cmd": [sys.executable, "answers.py", "@in", "@out"],
                                           "parse": F.CORPORA[corpus][0], "total": len(frozen)}]}], "pairs": []}
    sp = os.path.join(d, "spec.json")
    json.dump(spec, open(sp, "w"))
    was = os.environ.get("TSUNAGI_LOCAL_TEST_SPEC"), rl.C_PLAN, rl.C_EXT, rl.C_SETUP, rl.C_RUNS, rl.C_NIGHT, rl.C_OUT
    os.environ["TSUNAGI_LOCAL_TEST_SPEC"] = sp
    plan = os.path.join(d, "plan")
    os.makedirs(plan)
    json.dump(["reads"], open(os.path.join(plan, "ids.json"), "w"))
    json.dump({"reads": head}, open(os.path.join(plan, "heads.json"), "w"))
    rl.C_PLAN, rl.C_EXT = plan, os.path.join(d, "ext")
    try:
        code, out = capture(rl.inside_gather, A(id="reads"))
        lp = os.path.join(d, "gather.txt")
        open(lp, "w", encoding="utf-8", newline="\n").write(out)
        rl.C_SETUP = os.path.join(d, "setup.json")
        open(rl.C_SETUP, "wb").write(rl.read_gather_line(lp, "reads"))
        rl.C_SEED, rl.C_OUT = os.path.join(d, "seed"), os.path.join(d, "made")
        os.makedirs(rl.C_OUT)
        open(rl.C_SEED, "w").write(seed + "\n")
        code, out = capture(rl.inside_cases, A())
        rl.C_CASES = os.path.join(rl.C_OUT, "cases.xz")
        raw = open(rl.C_CASES, "rb").read() if os.path.isfile(rl.C_CASES) else b""
        got = F.read_batches(raw) if raw else {}
        t("cases: the file holds every corpus's cases of this seed, and not the seed",
          code == 0 and set(got) == set(F.CORPORA) and F.batch_sha256(got[corpus]) == F.batch_sha256(batch)
          and seed.encode() not in lzma.decompress(raw) and seed not in out and "TSUNAGI_LOCAL_CASES" in out)

        def board_of(name, cases, night):
            logs = os.path.join(d, name + "-in", "logs")
            os.makedirs(logs)
            held = os.path.join(d, "seed-away")
            os.rename(rl.C_SEED, held)          # no row's container has it
            try:
                code, out = capture(rl.inside_run, A(id="reads", cases=cases))
            finally:
                os.rename(held, rl.C_SEED)
            open(os.path.join(logs, "1.txt"), "w", encoding="utf-8", newline="\n").write(out)
            open(os.path.join(d, name + "-in", "jobs.tsv"), "w", encoding="utf-8", newline="\n").write("1\timpl (reads)\tcompleted\tsuccess\n")
            rl.C_RUNS, rl.C_NIGHT, rl.C_OUT = os.path.join(d, name + "-in"), night, os.path.join(d, name)
            os.makedirs(rl.C_OUT)
            code2, text = capture(rl.inside_score, A(board_commit="a" * 40, tools_commit="b" * 40, cases=cases))
            p = os.path.join(rl.C_OUT, "tsunagi-rederivation.json")
            return code, code2, text, (json.load(open(p)) if os.path.isfile(p) else {}), os.path.join(rl.C_OUT, "board-out", "board.json"), seed in out
        # the night: a board without cases, made here the same way; its own comparison is with an empty one and is not read
        empty = os.path.join(d, "empty.json")
        json.dump({"schema": "hs-tsunagi-board-v1", "measured_at": "2026-01-01T00:00:00Z", "implementations": {}, "runs": [], "pairs": []}, open(empty, "w"))
        night = board_of("plain", False, empty)[4]
        c1, c2, text, res, _, told = board_of("with", True, night)
        f = res.get("fresh") or {}
        n = len(answers)
        t("cases: the row answers them in its own container, which never holds the seed", c1 == 0 and not told and [r["implementation"] for r in f.get("rows", [])] == ["reads"])
        t("cases: one wrong answer is counted and named, and the board core is still the night's: same",
          c2 == 0 and res.get("verdict") == "same" and (f.get("cases"), f.get("answers"), f.get("right")) == (sum(len(F.make(c, seed)[0]) for c in F.CORPORA if c == corpus), n, n - 1)
          and [(w["case"], w["want"], w["got"]) for w in f["rows"][0]["wrong"]] == [(off, "fail", "pass")] and "TSUNAGI_OWN_CASES %d %d %d" % (n, n - 1, n) in text)
        t("cases: the result names the seed, so anyone can make them again", f.get("seed") == seed and f["corpora"][0]["cases_sha256"] == F.digest(answers, batch))
        t("cases: a run without them says nothing about any", "fresh" not in board_of("none", False, night)[3])
        # the night's own seed: as that night, and not
        nb = json.load(open(os.path.join(d, "with", "board-out", "board.json")))
        p = os.path.join(d, "fresh-night.json")
        json.dump(nb, open(p, "w"))
        t("cases: the night's own seed gives the night's answers, and the result says so", board_of("again", True, p)[3]["fresh"].get("as_the_night") is True)
        nb["differential"]["fresh"]["corpora"][0]["rows"][0]["right"] -= 1
        json.dump(nb, open(p, "w"))
        x = board_of("again2", True, p)
        t("cases: and it says so when they are not", x[3]["fresh"].get("as_the_night") is False and x[3]["verdict"] == "same" and " not-as-the-night" in x[2])
    finally:
        os.environ["TSUNAGI_LOCAL_TEST_SPEC"], rl.C_PLAN, rl.C_EXT, rl.C_SETUP, rl.C_RUNS, rl.C_NIGHT, rl.C_OUT = was

    # which seed, and who is given it
    made = os.path.join(d, "old")
    os.makedirs(os.path.join(made, "tools", "tsunagi"))
    open(os.path.join(made, "tools", "tsunagi", "run_board.py"), "w").write('ap.add_argument("--fresh-batches")\n')
    board = {"differential": {"fresh": {"seed": seed}}}
    a, b = rl.seed_for("own", board, TOOLS)[0], rl.seed_for("own", board, TOOLS)[0]
    t("cases: a run's own seed is new each time, and never the night's", all(rl.HEX64.fullmatch(x) for x in (a, b)) and len({a, b, seed}) == 3)
    t("cases: the night's seed is the one its board names", rl.seed_for("night", board, TOOLS) == (seed, None))
    t("cases: a board that names none, or something else, gives none",
      all(rl.seed_for("night", x, TOOLS)[0] is None for x in ({}, {"differential": None}, {"differential": {"fresh": {"seed": "zz"}}}, {"differential": {"fresh": {"seed": 5}}}, {"differential": [1]}, {"differential": {"fresh": "x"}})))
    t("cases: none are made when none are asked for", rl.seed_for("none", board, TOOLS) == (None, "not asked for"))
    t("cases: none are made for a night from before the board had them", rl.seed_for("own", board, made)[0] is None and rl.seed_for("night", board, made)[0] is None)
    mounts = lambda argv: [argv[i + 1] for i, x in enumerate(argv) if x == "-v"]  # noqa: E731
    ra, ca = rl.run_argv("img", "r1", "/p", "/f", "/s.json", "/runs/x/cases/out/cases.xz"), rl.cases_argv("img", "/runs/x/cases/seed", "/runs/x/cases/out")
    t("cases: a row's container is given the file of cases and not the seed", any("cases.xz" in m for m in mounts(ra)) and not any("seed" in m for m in mounts(ra)) and ra[-1] == "--cases")
    t("cases: without them nothing is mounted or said", len(mounts(rl.run_argv("img", "r1", "/p", "/f", "/s.json"))) == 3 and "--cases" not in rl.run_argv("img", "r1", "/p", "/f", "/s.json"))
    t("cases: the container that makes them has no network", ca[ca.index("--network") + 1] == "none" if "--network" in ca else False)


def test_checks(rl, td):
    """check_gathered on a gathered directory made here: each piece missing or changed stops, naming it."""
    d = os.path.join(td, "gathered")
    night = os.path.join(d, "src", "night")
    made = os.path.join(d, "src", "made")
    for p in (night, made):
        os.makedirs(p)
        subprocess.run(["git", "init", "-q", p], check=True)
        g(p, "config", "user.email", "t@t"); g(p, "config", "user.name", "t")
    os.makedirs(os.path.join(made, "tools", "tsunagi"))
    spec = {"implementations": [{"id": "r1", "ours": False, "author": "x", "repo": "https://example.invalid/r1.git", "runs": []},
                                {"id": "r2", "ours": True, "author": "x", "repo": None, "runs": []}]}
    json.dump(spec, open(os.path.join(made, "tools", "tsunagi", "implementations.json"), "w", encoding="utf-8", newline="\n"))
    g(made, "add", "."); g(made, "commit", "-q", "-m", "made"); rc = g(made, "rev-parse", "HEAD")
    c1 = "1" * 40
    board = {"schema": "hs-tsunagi-board-v1", "repository_commit": rc, "measured_at": "2026-12-24T18:00:00Z",
             "implementations": {"r1": {"commit": c1, "clone_error": None}, "r2": {"commit": rc, "clone_error": None}}, "runs": []}
    os.makedirs(os.path.join(night, "ops", "tsunagi"))
    json.dump(board, open(os.path.join(night, "ops", "tsunagi", "board.json"), "w", encoding="utf-8", newline="\n"))
    g(night, "add", "."); g(night, "commit", "-q", "-m", "night"); bc = g(night, "rev-parse", "HEAD")
    rederive = rl.load_module(os.path.join(TOOLS, "tools", "tsunagi", "rederive.py"), "tsunagi_rederive_t")
    ids, heads = rederive.plan(board, spec)
    os.makedirs(os.path.join(d, "plan"))
    json.dump(ids, open(os.path.join(d, "plan", "ids.json"), "w", encoding="utf-8", newline="\n"))
    json.dump(heads, open(os.path.join(d, "plan", "heads.json"), "w", encoding="utf-8", newline="\n"))
    os.makedirs(os.path.join(d, "gather", "setup"))
    rows, images = {}, {"sha256:made"}
    for iid in ids:
        rec = {"schema": rl.SETUP_SCHEMA, "implementation": iid, "repository_commit": rc,
               "head": {"commit": c1 if iid == "r1" else rc, "clone_error": None}, "steps": {}}
        p = os.path.join(d, "gather", "setup", iid + ".json")
        json.dump(rec, open(p, "w", encoding="utf-8", newline="\n"))
        tag = rl.row_tag(bc[:12], iid)
        images.add("sha256:" + iid)
        rows[iid] = {"image": "sha256:" + iid, "tag": tag, "setup_sha256": rl.sha256_file(p), "commit": rec["head"]["commit"]}
    fsrc = os.path.join(d, "fetch", "f1")
    os.makedirs(fsrc)
    subprocess.run(["git", "init", "-q", fsrc], check=True)
    g(fsrc, "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "f")
    fc = g(fsrc, "rev-parse", "HEAD")
    entries = [{"url": "https://example.invalid/f.git", "commit": fc, "dir": "f1"}]
    tags = {"https://example.invalid/vr.git": "x\trefs/tags/v1"}
    json.dump({"commits": entries, "ls_remote": tags}, open(os.path.join(d, "fetch", "index.json"), "w", encoding="utf-8", newline="\n"))
    nbp = os.path.join(night, "ops", "tsunagi", "board.json")
    man = {"schema": rl.MANIFEST_SCHEMA, "board_commit": bc, "repository_commit": rc, "tools_commit": "t" * 40,
           "night_board_file_sha256": rl.sha256_file(nbp), "made_image": "sha256:made", "made_tag": "tsunagi-local:x-made",
           "plan": {"ids": ids, "heads": heads}, "rows": rows,
           "fetch": {"commits": entries, "ls_remote_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in tags.items()}}}
    mp = os.path.join(d, "manifest.json")
    json.dump(man, open(mp, "w", encoding="utf-8", newline="\n"))
    eng = FakeEngine(images)
    rl.TOOLS_SAVED = rl.TOOLS

    def check(e=eng, tc="t" * 40):
        try:
            rl.check_gathered(d, e, tc)
            return None
        except rl.Stop as x:
            return str(x)
    t("check: everything gathered is what manifest.json names", check() is None)
    t("check: another commit of this script stops", "now at" in (check(tc="u" * 40) or ""))

    def with_changed(path, change, restore=True):
        before = open(path, "rb").read()
        change()
        r = check()
        if restore:
            open(path, "wb").write(before)
        return r or ""
    sp1 = os.path.join(d, "gather", "setup", "r1.json")
    t("check: a missing setup record stops and names the row",
      "missing: the setup record of r1" in with_changed(sp1, lambda: os.remove(sp1)))
    t("check: a changed setup record stops",
      "setup record of r1 is not" in with_changed(sp1, lambda: open(sp1, "a", encoding="utf-8", newline="\n").write(" ")))

    def regather_r1_at(commit):
        rec = json.load(open(sp1, encoding="utf-8"))
        rec["head"]["commit"] = commit
        json.dump(rec, open(sp1, "w", encoding="utf-8", newline="\n"))
        m = json.load(open(mp, encoding="utf-8"))
        m["rows"]["r1"]["setup_sha256"] = rl.sha256_file(sp1)
        m["rows"]["r1"]["commit"] = commit
        json.dump(m, open(mp, "w", encoding="utf-8", newline="\n"))
    mbefore = open(mp, "rb").read()
    r = with_changed(sp1, lambda: regather_r1_at("2" * 40))
    open(mp, "wb").write(mbefore)
    t("check: a row gathered at another commit than the night's stops and names both", "r1 was gathered at 222222222222" in r)

    def plan_changed():
        m = json.load(open(mp, encoding="utf-8"))
        m["plan"]["heads"]["r1"] = "3" * 40
        json.dump(m, open(mp, "w", encoding="utf-8", newline="\n"))
    t("check: a plan that is not the night's stops", "the plan made again" in with_changed(mp, plan_changed))
    t("check: a changed night board stops", "not the night's board" in with_changed(nbp, lambda: open(nbp, "a", encoding="utf-8", newline="\n").write(" ")))
    imgs = set(images) - {"sha256:r2"}
    t("check: a missing row image stops and names the row", "missing: the image of r2" in (check(FakeEngine(imgs)) or ""))
    imgs = set(images) - {"sha256:made"}
    t("check: a missing image of the board stops", "missing: the image tsunagi-local:x-made" in (check(FakeEngine(imgs)) or ""))
    fidx = os.path.join(d, "fetch", "index.json")
    t("check: a scoring commit gone from fetch/ stops and names it",
      "missing: https://example.invalid/f.git" in with_changed(fidx, lambda: shutil.move(os.path.join(fsrc, ".git"), os.path.join(d, "moved.git"))))
    shutil.move(os.path.join(d, "moved.git"), os.path.join(fsrc, ".git"))

    def tags_changed():
        x = json.load(open(fidx, encoding="utf-8"))
        x["ls_remote"]["https://example.invalid/vr.git"] += "\nnew\trefs/tags/v2"
        json.dump(x, open(fidx, "w", encoding="utf-8", newline="\n"))
    t("check: changed tags stop", "tags kept" in with_changed(fidx, tags_changed))
    t("check: a missing manifest.json stops", "missing: manifest.json" in with_changed(mp, lambda: os.remove(mp)))


def mutants():
    text = open(os.path.join(HERE, "rederive_local.py"), encoding="utf-8").read()
    survived = []
    for name, old, new in MUTANTS:
        if text.count(old) != 1:
            print("MUTANT TEXT NOT FOUND ONCE: %s" % name)
            survived.append(name)
            continue
        with tempfile.TemporaryDirectory(prefix="tsunagi-mutant-") as d:
            p = os.path.join(HERE, ".rederive_local_mutant_%d.py" % os.getpid())
            try:
                open(p, "w", encoding="utf-8", newline="\n").write(text.replace(old, new))
                r = subprocess.run([sys.executable, os.path.abspath(__file__)], env=dict(os.environ, TSUNAGI_LOCAL_UNDER_TEST=p),
                                   capture_output=True, text=True, timeout=1800, cwd=d, encoding="utf-8")
            finally:
                if os.path.exists(p):
                    os.remove(p)
        caught = r.returncode != 0
        print(("caught   " if caught else "SURVIVED ") + name, flush=True)
        if not caught:
            survived.append(name)
    print("%d of %d mutants caught" % (len(MUTANTS) - len(survived), len(MUTANTS)))
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(mutants() if "--mutants" in sys.argv[1:] else main())
