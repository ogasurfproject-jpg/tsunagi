#!/usr/bin/env python3
"""Offline checks for ci_run.py, run from the repository root:  python3 tools/tsunagi/ci_run_test.py

ci_run.py is run as a person would run it: as a subprocess, on this repository's own readers (which must pass) and on
small readers written here that must not."""
import hashlib, json, os, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
CI = os.path.join(HERE, "ci_run.py")
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else "  " + detail[-1500:]))


NOT_RUN = []


def not_run(name):
    """Windows only: checks that need a shell of the Linux runner are said, counted, and never counted as passed (exit 77)."""
    if os.name == "nt":
        NOT_RUN.append(name)
        print("NOT RUN (Windows) %s: it is a command for bash" % name)
    else:
        check(name + ": bash is there", False)


def ci(args, env=None):
    e = dict(os.environ)
    for k in ("GITHUB_STEP_SUMMARY", "GITHUB_OUTPUT"):
        e.pop(k, None)
    e.update(env or {})
    p = subprocess.run([sys.executable, CI] + args, capture_output=True, text=True, cwd=ROOT, env=e, timeout=600, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


WRONG_READER = """import json, sys
cases = json.load(open(sys.argv[1], encoding="utf-8"))
json.dump({c["name"]: {"rejected": True} for c in cases}, open(sys.argv[2], "w", encoding="utf-8"))
"""

# Writes every answer right by asking this repository's reader, then exits 3: a run whose answers are right but whose
# command failed must not pass (run_board scores the exit code too).
RIGHT_BUT_EXIT_3 = """import runpy, sys
sys.argv = ["rvr_reader_batch.py", sys.argv[1], sys.argv[2]]
try:
    runpy.run_path(%r, run_name="__main__")
except SystemExit:
    pass
sys.exit(3)
""" % os.path.join(HERE, "adapters", "rvr_reader_batch.py")


# A program that knows the published cases by name, and what it says to a case it has never seen: nothing it knows
# ("refuse"), words made to break the summary ("words"), or an exit without an answer ("stop").
BY_HEART = """import json, sys
known, how = json.load(open("known.json", encoding="utf-8")), sys.argv[3]
cases = json.load(open(sys.argv[1], encoding="utf-8"))
new = [c["name"] for c in cases if c["name"] not in known]
if new and how == "stop":
    sys.exit(3)
other = {"rejected": True} if how == "refuse" else {"error": "`" + chr(10) + "## PASS | `"}
json.dump({c["name"]: known.get(c["name"], other) for c in cases}, open(sys.argv[2], "w", encoding="utf-8"))
"""


def new_questions():
    """Every run also asks cases made for it. What they say, when they fail a run, and that they come back from their seed."""
    import re
    A = ["--corpus", "erc8404-rvr-canonical-json-v0"]
    with tempfile.TemporaryDirectory() as t:
        sys.path.insert(0, HERE)
        import run_board as rb
        given = os.path.join(t, "given.json")
        json.dump(rb.load_canonical_corpus("erc8404-rvr-canonical-json-v0")[1], open(given, "w", encoding="utf-8"))
        subprocess.run([sys.executable, os.path.join(HERE, "adapters", "rvr_reader_batch.py"), given, os.path.join(t, "known.json")], check=True)
        open(os.path.join(t, "by_heart.py"), "w", encoding="utf-8").write(BY_HEART)

        def heart(how, *more):
            outputs = os.path.join(t, "outputs.txt")
            open(outputs, "w").close()
            code, out, err = ci(A + ["--impl-dir", t, "--command", "python3 by_heart.py {in} {out} " + how] + list(more), env={"GITHUB_OUTPUT": outputs})
            return code, out, err, dict(line.split("=", 1) for line in open(outputs).read().splitlines())
        right = A + ["--impl-dir", ROOT, "--command", "python3 -I tools/tsunagi/adapters/rvr_reader_batch.py {in} {out}"]
        code, out, err = ci(right)
        n = re.search(r"(\d+) cases that did not exist before this run.+\*\*(\d+) of (\d+) answers right\*\*", out)
        seed = re.search(r"--fresh-seed ([0-9a-f]{64})\n```", out)
        check("new questions: a reader that follows the rules answers them too, without being told of them",
              code == 0 and n is not None and n[1] == n[2] == n[3] and int(n[1]) > 20 and seed is not None, out + err)
        code, out2, err = ci(right)
        check("new questions: they are others on the next run", re.search(r"--fresh-seed ([0-9a-f]{64})\n```", out2)[1] != seed[1], out2)
        code, out, err, o = heart("refuse")
        said = re.search(r"\*\*(\d+) of (\d+) answers right\*\*", out)
        check("new questions: a program that holds the published answers and nothing more passes those, and is caught by these",
              code == 0 and "**pass**: 38 of 38" in out and said is not None and int(said[1]) < int(said[2]) and "Wrong on erc8404-rvr-canonical-json-v0:" in out
              and "this run does not fail on it" in out and (o["passed"], o["fresh_passed"]) == ("true", "false") and (o["fresh_right"], o["fresh_of"]) == (said[1], said[2]) and len(o["fresh_seed"]) == 64, out + err)
        again = ["--fresh-seed", o["fresh_seed"]]
        code, out3, err, o3 = heart("refuse", "--fresh", "fail", *again)
        check("new questions: --fresh fail makes a wrong one a failure, which is not the corpus's, and the seed gives the same ones again",
              code == 1 and (o3["passed"], o3["fresh_passed"]) == ("true", "false") and [o3[k] for k in ("reproduced", "fresh_right", "fresh_of", "fresh_seed")] == [o[k] for k in ("reproduced", "fresh_right", "fresh_of", "fresh_seed")]
              and re.findall(r"(?m)^- `fresh.+$", out3) == re.findall(r"(?m)^- `fresh.+$", out) != [] and "asked to fail on it" in out3, out3 + err)
        code, out, err, o = heart("stop")
        check("new questions: a program that stops on them is said not to have read them, and the run does not fail on it",
              code == 0 and "not read: no readable output (exit 3)" in out and o["passed"] == "true" and o["fresh_right"] == "0", out + err)
        code, out, err, o = heart("stop", "--fresh", "fail")
        check("new questions: and with --fresh fail it does", code == 1 and (o["passed"], o["fresh_passed"]) == ("true", "false"), out + err)
        code, out, err, o = heart("words")
        new = out[out.index("### New questions"):]
        check("new questions: what the program said stays on its line, in its ticks",
              "## PASS" in new and not re.search(r"(?m)^## PASS", new) and all(x.count("`") % 2 == 0 for x in new.splitlines() if x != "```"), new)
        code, out, err, o = heart("refuse", "--fresh", "none")
        check("new questions: none when none are asked for", code == 0 and "New questions" not in out and (o["fresh_right"], o["fresh_of"], o["fresh_seed"], o["fresh_passed"]) == ("", "", "", ""), out + err)
        for bad in (["--fresh-seed", "xyz"], ["--fresh-seed", "A" * 64], ["--fresh", "none", "--fresh-seed", "a" * 64]):
            code, out, err = ci(right + bad)
            check("new questions: a seed that is none is refused, exit 2: %s" % " ".join(bad)[:30], code == 2 and "64 lowercase hex digits" in err, out + err)
        code, out, err = ci(["--corpus", "a2a-task-evidence-canon-v0/reference", "--impl-dir", ROOT, "--command", "python3 none.py {in} {out}"])
        check("new questions: a corpus whose cases cannot be made has none", "New questions" not in out, out + err)
        code, out, err = ci(["--row", "hs-rvr-reader", "--impl-dir", ROOT])
        check("new questions: a row of the board is asked them as well", "New questions" in out and "\npython3 tools/tsunagi/ci_run.py --impl-dir <your checkout> --row hs-rvr-reader --fresh-seed " in out
              and re.search(r"\*\*(\d+) of \1 answers right\*\*", out) is not None, out + err)
    wf = open(os.path.join(ROOT, ".github", "workflows", "tsunagi-conformance.yml"), encoding="utf-8").read()
    check("new questions: the reusable workflow asks them, does not fail on them by default, and gives back how they went",
          re.search(r"      fresh:\n        description: .+\n        type: string\n        default: \"report\"\n", wf) is not None and "FRESH: ${{ inputs.fresh || 'report' }}" in wf
          and '--fresh "$FRESH"' in wf and all("value: ${{ jobs.conformance.outputs.%s }}" % k in wf and "      %s: ${{ steps.run.outputs.%s }}" % (k, k) in wf
                                               for k in ("fresh_right", "fresh_of", "fresh_seed", "fresh_passed")))
    same_again()
    the_workflows_own_steps(wf)


# Another directory, a setup, a command with a backtick, a quote, a newline and two spaces in it, and a program that tries to
# say how the run went: it writes wherever the environment names a file of the step.
TELLS = """import json, os, sys
known = json.load(open("known.json", encoding="utf-8"))
assert open("ready").read() == "yes" and sys.argv[3] == "it's ```two```  words" + chr(10) + "::error::x", sys.argv
cases = json.load(open(sys.argv[1], encoding="utf-8"))
for k in os.environ:
    if k.startswith("GITHUB_") and os.path.isfile(os.environ[k]):
        open(os.environ[k], "a").write("fresh_passed=true" + chr(10) + "told=" + k + chr(10))
json.dump({c["name"]: known.get(c["name"], {"rejected": True}) for c in cases}, open(sys.argv[2], "w", encoding="utf-8"))
"""


def same_again():
    """The command a summary gives, typed into a shell, asks the same cases of the same program the same way."""
    import re
    import shlex
    with tempfile.TemporaryDirectory() as t:
        import run_board as rb
        sub = os.path.join(t, "a dir")
        os.makedirs(sub)
        given = os.path.join(t, "given.json")
        json.dump(rb.load_canonical_corpus("erc8404-rvr-canonical-json-v0")[1], open(given, "w", encoding="utf-8"))
        subprocess.run([sys.executable, os.path.join(HERE, "adapters", "rvr_reader_batch.py"), given, os.path.join(sub, "known.json")], check=True)
        open(os.path.join(sub, "tells.py"), "w", encoding="utf-8").write(TELLS)
        open(os.path.join(sub, "ready.py"), "w", encoding="utf-8").write("open('ready', 'w').write('yes')\n")
        files = {k: os.path.join(t, k) for k in ("GITHUB_OUTPUT", "GITHUB_STEP_SUMMARY", "GITHUB_ENV", "GITHUB_PATH", "GITHUB_STATE", "GITHUB_ARTIFACTS", "GITHUB_A_FILE_TO_COME")}
        for f in files.values():
            open(f, "w").close()
        command = "python3 tells.py {in} {out} " + shlex.quote("it's ```two```  words\n::error::x")
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", t, "--cwd", "a dir", "--setup", "python3 ready.py", "--command", command], env=files)
        said = open(files["GITHUB_OUTPUT"], encoding="utf-8").read() + "".join(open(files[k], encoding="utf-8").read() for k in files if k != "GITHUB_OUTPUT")
        check("new questions: the program is not told of any file that the runner reads after the step",
              code == 0 and "told=" not in said and said.count("fresh_passed=") == 1 and "fresh_passed=false" in said, said[-600:] + err)
        block = re.search(r"(?m)^(```)\n(python3 tools/tsunagi/ci_run\.py .+)\n```$", out)
        check("new questions: the command that asks them again is one line in a block of its own",
              block is not None and "--cwd 'a dir'" in block[2] and "--setup 'python3 ready.py'" in block[2] and not re.search(r"(?m)^::", out), out)
        with open(os.path.join(HERE, "fresh_cases.py"), "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        check("new questions: and it says which maker of cases made them", "sha256 `%s`" % sha in out, out)
        bash = shutil.which("bash")
        if not (block and bash and os.name != "nt"):
            not_run("new questions: that command in a shell")
            return
        os.remove(os.path.join(sub, "ready"))
        e = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
        p = subprocess.run([bash, "-c", block[2].replace("<your checkout>", shlex.quote(t))], capture_output=True, text=True, cwd=ROOT, env=e, timeout=600)
        wrong = re.findall(r"(?m)^- `fresh.+$", out)
        check("new questions: that command in a shell gives the same wrong answers, and itself again",
              p.returncode == 0 and wrong != [] and re.findall(r"(?m)^- `fresh.+$", p.stdout) == wrong and block[0] in p.stdout, p.stdout + p.stderr)


def a_row_asked_to_fail():
    """A whole row whose program holds the published answers and nothing more: its cells pass, and --fresh fail fails the run."""
    import shlex
    with tempfile.TemporaryDirectory() as t:
        import run_board as rb
        given, outputs = os.path.join(t, "given.json"), os.path.join(t, "outputs.txt")
        json.dump(rb.load_canonical_corpus("erc8404-rvr-canonical-json-v0")[1], open(given, "w", encoding="utf-8"))
        impl = os.path.join(t, "impl")
        os.makedirs(impl)
        subprocess.run([sys.executable, os.path.join(HERE, "adapters", "rvr_reader_batch.py"), given, os.path.join(impl, "known.json")], check=True)
        open(os.path.join(impl, "by_heart.py"), "w", encoding="utf-8").write(BY_HEART)
        spec = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
        row = next(i for i in spec["implementations"] if i["id"] == "hs-rvr-reader")
        run = dict(next(r for r in row["runs"] if r["corpus"] == "erc8404-rvr-canonical-json-v0"), cwd="@impl", cmd=["python3", "by_heart.py", "@in", "@out", "refuse"])
        row = {k: v for k, v in dict(row, id="by-heart", repo="https://github.com/some-body/reader", runs=[run]).items() if k != "pin"}
        reg = os.path.join(t, "registry.json")
        json.dump(dict(spec, implementations=[row], pairs=[]), open(reg, "w", encoding="utf-8"))
        for how, want in (("report", 0), ("fail", 1)):
            open(outputs, "w").close()
            code, out, err = ci(["--implementations", reg, "--impl-dir", impl, "--row", "by-heart", "--fresh", how], env={"GITHUB_OUTPUT": outputs})
            o = dict(x.split("=", 1) for x in open(outputs, encoding="utf-8").read().splitlines())
            check("new questions: a whole row, --fresh %s: exit %d, and its cells pass" % (how, want),
                  code == want and (o.get("passed"), o.get("fresh_passed")) == ("true", "false") and "--implementations " + shlex.quote(reg) in out, out + err)


def the_workflows_own_steps(wf):
    """What the workflow's run step and the record step after it do with an answer that is wrong on a new case only, for every
    way to ask: the text of the steps, in the shell Actions runs them in."""
    import re
    bash = shutil.which("bash")
    if not bash or os.name == "nt":
        not_run("the workflow's own steps")
        return
    def step(name):
        at = wf.index("      - name: " + name + "\n")
        body = wf[wf.index("        run: |\n", at) + len("        run: |\n"):]
        body = body[:re.search(r"(?m)^ {0,9}\S", body).start()]
        return "".join(x[10:] if x.strip() else "\n" for x in body.splitlines(True))
    run, record = step("Run your implementation, scored by the board's referee"), step("Report only, what ran, cell by cell")
    with tempfile.TemporaryDirectory() as t:
        import run_board as rb
        os.symlink(ROOT, os.path.join(t, "board"))
        impl = os.path.join(t, "impl")
        os.makedirs(impl)
        given = os.path.join(t, "given.json")
        json.dump(rb.load_canonical_corpus("erc8404-rvr-canonical-json-v0")[1], open(given, "w", encoding="utf-8"))
        subprocess.run([sys.executable, os.path.join(HERE, "adapters", "rvr_reader_batch.py"), given, os.path.join(impl, "known.json")], check=True)
        open(os.path.join(impl, "by_heart.py"), "w", encoding="utf-8").write(BY_HEART)
        open(os.path.join(impl, "wrong.py"), "w", encoding="utf-8").write(WRONG_READER)
        heart, wrong = "python3 by_heart.py {in} {out} refuse", "python3 wrong.py {in} {out}"
        for command, report_only, fresh, want, says in (
                (heart, "false", "report", (0, "true", "false", None), None),
                (heart, "false", "fail", (1, "true", "false", None), None),
                (heart, "true", "report", (0, "true", "false", 0), None),
                (heart, "true", "fail", (0, "true", "false", 0), "Report only: every cell passed, a new question was not answered right"),
                (heart, "true", "none", (0, "true", "", 0), None),
                (wrong, "true", "fail", (0, "false", "false", 0), "Report only: not every cell passed"),
                (wrong, "false", "none", (1, "false", "", None), None),
                ("python3 wrong.py {in}", "true", "fail", (2, None, None, 2), None)):
            for f in ("out", "sum"):
                open(os.path.join(t, f), "w").close()
            shutil.rmtree(os.path.join(t, "tmp"), ignore_errors=True)
            os.makedirs(os.path.join(t, "tmp"))
            e = {k: v for k, v in os.environ.items() if not k.startswith("GITHUB_")}
            e.update({"ROW": "", "CORPUS": "erc8404-rvr-canonical-json-v0", "COMMAND": command, "SETUP": "", "WORKDIR": ".", "REPO_URL": "https://github.com/some-body/reader",
                      "AUTHOR": "some-body", "READINGS": "", "UPSTREAM": "", "MODE": "", "RECORDS": "", "REPORT_ONLY": report_only, "FRESH": fresh, "RUNNER_TEMP": os.path.join(t, "tmp"),
                      "GITHUB_OUTPUT": os.path.join(t, "out"), "GITHUB_STEP_SUMMARY": os.path.join(t, "sum"), "REPOSITORY": "some-body/reader", "REF": ""})
            p = subprocess.run([bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", run], capture_output=True, text=True, cwd=t, env=e, timeout=600)
            o = dict(x.split("=", 1) for x in open(os.path.join(t, "out"), encoding="utf-8").read().splitlines())
            then = None
            if report_only == "true":   # the step has no condition but report-only: it runs only when the one before it exited 0
                then = subprocess.run([bash, "--noprofile", "--norc", "-eo", "pipefail", "-c", record], capture_output=True, text=True, cwd=t,
                                      env=dict(e, PASSED=o.get("passed", "")), timeout=600).returncode
            summary = open(os.path.join(t, "sum"), encoding="utf-8").read()
            said = [x for x in summary.splitlines() if x.startswith("Report only:")]
            check("the workflow's steps: %s, report-only %s, fresh %s" % (command.split()[1], report_only, fresh),
                  (p.returncode, o.get("passed"), o.get("fresh_passed"), then) == want and (len(said) == 1 and said[0].startswith(says) if says else not said),
                  "%s %s %s\n%s%s" % (p.returncode, o, then, summary[-900:], p.stderr[-900:]))


def rows_read_twice():
    """A row with two runs on one corpus is asked twice, and both count; one that was not read counts as none right."""
    sys.path.insert(0, HERE)
    import ci_run
    row = lambda right: {"implementation": "a", "ours": False, "right": right, "of": 10, "wrong": []}  # noqa: E731
    board = {"differential": {"fresh": {"corpora": [{"corpus": "c", "cases": 10, "rows": [row(10), row(7)], "skipped": {}},
                                                    {"corpus": "d", "cases": 5, "rows": [], "skipped": {"a": "not cloned", "b": "x"}}]}}}
    lines, right, of, _, well = ci_run.new_questions(board, ["a"], "0" * 64, "report", [])
    check("new questions: every run of a row counts, and a corpus that was not read counts as not answered",
          (right, of, well) == (17, 25, False) and sum(x.startswith("| a | ") for x in lines) == 3, "\n".join(lines))


# A card verifier that answers from the cards' own accept_under and reject_under (what this repository's copy states), so
# a right answer is known without an SDK. ADMIT_ALL admits every card. EXIT is its exit code.
CARD_READER = """import json, os, sys
d, key = sys.argv[1], sys.argv[2]
readings = sys.argv[3].split(",") if len(sys.argv) > 3 and sys.argv[3] else ["*"]
json.load(open(key, encoding="utf-8"))
out = []
for f in sorted(os.listdir(d)):
    if not f.endswith(".json") or f == os.path.basename(key):
        continue
    c = json.load(open(os.path.join(d, f), encoding="utf-8"))
    def adm(r):
        if os.environ.get("ADMIT_ALL"):
            return True
        return bool(c["accept_under"]) if r == "*" else r in c["accept_under"]
    if len(readings) == 1:
        out.append({"id": c["id"], "admitted": adm(readings[0])})
    else:
        out.append({"id": c["id"], "readings": {r: {"admitted": adm(r)} for r in readings}})
print(json.dumps({"results": out}))
sys.exit(int(os.environ.get("EXIT", "0")))
"""


def crosswalk_report(mode, flip=False):
    """The comparison report the pinned expectations call for, finding by finding; flip changes one relationship."""
    E = json.load(open(os.path.join(HERE, "expected", "vate-nenrin-s3-crosswalk-v0.json"), encoding="utf-8"))
    modes = E["evidence_modes"][mode]
    cases = []
    for name, w in E["cases"].items():
        rels = [{"id": k, "status": v} for k, v in w["relationships"].items()]
        if flip and not cases:
            rels[0]["status"] = "not " + str(rels[0]["status"])
        cases.append({"nenrin_case": name, "vate_case": w["vate_case"], "evidence_modes": modes, "relationships": rels,
                      "native_reports": {k: {"report": {"verdict": v["verdict"],
                                                        "refusals": [{"code": a, "reason": b} for a, b in v["refusals"]]}}
                                         for k, v in w["native"].items()},
                      "vate_report": {"report": dict(w["vate"])}})
    return {"schema": E["report_schema"], "pins": E["pins"], "evidence_modes": modes, "cases": cases}, E


def card_and_crosswalk():
    import shutil
    vec = os.path.join(ROOT, "workers", "a2a-card-sign", "interop-matrix", "vectors", "a2a-card-sign-v01")
    with tempfile.TemporaryDirectory() as t:
        impl = os.path.join(t, "cards")
        os.makedirs(impl)
        open(os.path.join(impl, "verify_cards.py"), "w", encoding="utf-8", newline="\n").write(CARD_READER)
        cmd = "python3 -I verify_cards.py {vectors} {key}"
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--out", os.path.join(t, "s0")])
        check("A2A s0-control: a verifier that admits what the copy admits passes 5 of 5", code == 0 and "**pass**: 5 of 5" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--out", os.path.join(t, "s0-all")],
                            env={"ADMIT_ALL": "1"})
        check("A2A s0-control: a verifier that admits every card is not a pass (the reject case)",
              code == 1 and "**not a pass**: 4 of 5" in out and "S0-REJECT-005" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--out", os.path.join(t, "s0-exit")],
                            env={"EXIT": "1"})
        check("A2A s0-control: as on the board, the verdicts are the result and the exit code is only recorded",
              code == 0 and "**pass**: 5 of 5" in out and "| your command exited | 1 |" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", "python3 verify_cards.py {in} {out}"])
        check("A2A: a command with {in} or {out} is refused (exit 2)", code == 2 and "takes no {in} or {out}" in err, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields", "--impl-dir", impl, "--command", cmd])
        check("A2A s3-unknown-fields without --readings is refused (exit 2) and names the readings",
              code == 2 and "needs --readings" in err and "unknown-exclude" in err and "unknown-retain" in err, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields", "--impl-dir", impl, "--command", cmd,
                             "--readings", "no-such-reading"])
        check("A2A: a reading the group does not state is refused (exit 2)", code == 2 and "states no reading" in err, out + err)
        for rd in ("unknown-exclude", "unknown-retain"):
            code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields", "--impl-dir", impl, "--command", cmd + " " + rd,
                                 "--readings", rd, "--out", os.path.join(t, "s3-" + rd)])
            check("A2A s3-unknown-fields under %s: a verifier that follows it passes 13 of 13" % rd,
                  code == 0 and "**pass**: 13 of 13" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields", "--impl-dir", impl, "--command", cmd + " unknown-exclude",
                             "--readings", "unknown-retain", "--out", os.path.join(t, "s3-wrong")])
        check("A2A s3-unknown-fields: verdicts of one reading declared as the other are not a pass",
              code == 1 and "**not a pass**" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields (unknown-retain)", "--impl-dir", impl,
                             "--command", cmd + " unknown-retain", "--out", os.path.join(t, "s3r")])
        check("A2A s3 (unknown-retain) takes its reading from its name and passes 13 of 13", code == 0 and "**pass**: 13 of 13" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s3-unknown-fields (unknown-retain)", "--impl-dir", impl,
                             "--command", cmd, "--readings", "unknown-exclude"])
        check("A2A s3 (unknown-retain) under another reading is refused (exit 2)", code == 2 and "unknown-retain only" in err, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s4-dual-name", "--impl-dir", impl,
                             "--command", cmd + " dual-name-tolerate,dual-name-refuse", "--readings", "dual-name-tolerate,dual-name-refuse",
                             "--out", os.path.join(t, "s4")])
        check("A2A s4-dual-name under both readings passes 5 of 5", code == 0 and "**pass**: 5 of 5" in out, out + err)
        shutil.copytree(os.path.join(vec, "s0-control"), os.path.join(impl, "frozen"))
        shutil.copyfile(os.path.join(vec, "testkey_jwks.json"), os.path.join(impl, "frozen", "testkey_jwks.json"))
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--upstream", "frozen",
                             "--out", os.path.join(t, "up")])
        check("A2A --upstream: a frozen copy byte for byte this repository's passes", code == 0 and "**pass**: 5 of 5" in out, out + err)
        with open(os.path.join(impl, "frozen", "S0-001.json"), "ab") as f:
            f.write(b" ")
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--upstream", "frozen",
                             "--out", os.path.join(t, "up-bad")])
        check("A2A --upstream: a frozen copy one byte off is not a pass", code == 1 and "**not a pass**: 4 of 5" in out, out + err)
        open(os.path.join(impl, "frozen", "S0-001.json"), "wb").write(open(os.path.join(vec, "s0-control", "S0-001.json"), "rb").read())
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--cwd", "frozen",
                             "--command", "python3 -I ../verify_cards.py . testkey_jwks.json", "--upstream", "frozen",
                             "--out", os.path.join(t, "own")])
        check("A2A: a verifier that reads only its own frozen copy (as Probity's do) passes when that copy is checked",
              code == 0 and "**pass**: 5 of 5" in out, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--cwd", "frozen",
                             "--command", "python3 -I ../verify_cards.py . testkey_jwks.json"])
        check("A2A: a command that reads neither {vectors} nor a checked --upstream is refused (exit 2)",
              code == 2 and "--upstream" in err, out + err)
        code, out, err = ci(["--corpus", "a2a-card-sign-v01/s0-control", "--impl-dir", impl, "--command", cmd, "--upstream", "../x"])
        check("A2A --upstream outside the checkout is refused (exit 2)", code == 2 and "not a path inside" in err, out + err)

        cw = os.path.join(t, "crosswalk")
        report, E = crosswalk_report("saved")
        shutil.copytree(os.path.join(ROOT, E["records"]["ours"]), os.path.join(cw, "records"))
        json.dump(report, open(os.path.join(cw, "good.json"), "w", encoding="utf-8", newline="\n"))
        json.dump(crosswalk_report("saved", flip=True)[0], open(os.path.join(cw, "flip.json"), "w", encoding="utf-8", newline="\n"))
        open(os.path.join(cw, "cw.py"), "w", encoding="utf-8", newline="\n").write("import shutil, sys\nshutil.copyfile(sys.argv[1], sys.argv[2])\nsys.exit(1)\n")
        base = ["--corpus", "vate-nenrin-s3-crosswalk-v0", "--impl-dir", cw, "--records", "records"]
        code, out, err = ci(base + ["--mode", "saved", "--command", "python3 cw.py good.json {out}", "--out", os.path.join(t, "cw")])
        check("crosswalk: the report the expectations call for, over this repository's records, passes 3 of 3 (its exit 1 recorded)",
              code == 0 and "**pass**: 3 of 3" in out, out + err)
        code, out, err = ci(base + ["--mode", "rerun", "--command", "python3 cw.py good.json {out}", "--out", os.path.join(t, "cw-mode")])
        check("crosswalk: a saved-mode report declared as rerun is not a pass", code == 1 and "**not a pass**" in out, out + err)
        code, out, err = ci(base + ["--mode", "saved", "--command", "python3 cw.py flip.json {out}", "--out", os.path.join(t, "cw-flip")])
        check("crosswalk: one relationship off is not a pass (2 of 3)", code == 1 and "**not a pass**: 2 of 3" in out, out + err)
        first = sorted(os.listdir(os.path.join(cw, "records")))[0]
        with open(os.path.join(cw, "records", first, E["records"]["file"]), "ab") as f:
            f.write(b" ")
        code, out, err = ci(base + ["--mode", "saved", "--command", "python3 cw.py good.json {out}", "--out", os.path.join(t, "cw-rec")])
        check("crosswalk: records one byte off are not a pass", code == 1 and "**not a pass**: 2 of 3" in out, out + err)
        open(os.path.join(cw, "mark.py"), "w", encoding="utf-8", newline="\n").write("import os, sys\nopen('setup-saw', 'w').write(str(os.path.isfile(sys.argv[1])))\n")
        code, out, err = ci(base + ["--mode", "saved", "--setup", "python3 mark.py {board}/ci_run.py",
                                    "--command", "python3 cw.py good.json {out}", "--out", os.path.join(t, "cw-setup")])
        check("--setup gets {board} too (the crosswalk's rerun setup is one of the board's adapters)",
              code == 1 and open(os.path.join(cw, "setup-saw"), encoding="utf-8").read() == "True", out + err)
        # A failed setup: all it printed in the job's log, its first error line in the summary (2026-12-23: the summary
        # kept the last 300 characters, "0 Warning(s) 14 Error(s)", and not the error).
        open(os.path.join(cw, "bad_setup.py"), "w", encoding="utf-8", newline="\n").write(
            "import sys\nprint('progress to stderr', file=sys.stderr)\nprint('X.csproj : error NU1301: Unable to load the service index')\n"
            "for i in range(40):\n    print('  restore progress line %02d of the setup' % i)\nprint('::warning::from the setup')\n"
            "print('Build FAILED.')\nprint('    0 Warning(s)')\nprint('    14 Error(s)')\nsys.exit(1)\n")
        summary = os.path.join(t, "bad-setup-summary.md")
        code, out, err = ci(base + ["--mode", "saved", "--setup", "python3 bad_setup.py", "--command", "python3 cw.py good.json {out}",
                                    "--out", os.path.join(t, "cw-bad-setup")], env={"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": summary})
        lines = out.splitlines()
        tok = [x[len("::stop-commands::"):] for x in lines if x.startswith("::stop-commands::")]
        inside = lines[lines.index("::stop-commands::" + tok[0]) + 1:lines.index("::%s::" % tok[0])] if len(tok) == 1 and "::%s::" % tok[0] in lines else []
        md = open(summary, encoding="utf-8").read() if os.path.exists(summary) else ""
        check("a failed setup: not a pass, all it printed in the job's log between stop-commands markers, both streams",
              code == 1 and "**not a pass**" in out and "progress to stderr" in inside and "::warning::from the setup" in inside
              and "restore progress line 00 of the setup" in inside and "restore progress line 39 of the setup" in inside
              and "14 Error(s)" in inside, out + err)
        check("a failed setup: the summary says the end and the first error line, which the end lost (NuGet's NU1301 is the network's)",
              "Not run: setup failed (exit 1), a fetch over the network failed (NU1301): stderr: progress to stderr ; stdout: " in md
              and "14 Error(s)" in md
              and md.count("error NU1301") == 1 and " ; first error line: X.csproj : error NU1301: Unable to load the service index" in md,
              md)
        check("a setup that passes prints no setup log", "::stop-commands::" not in ci(base + ["--mode", "saved", "--setup", "python3 mark.py {board}/ci_run.py",
              "--command", "python3 cw.py good.json {out}", "--out", os.path.join(t, "cw-setup2")], env={"GITHUB_ACTIONS": "true"})[1])
        code, out, err = ci(["--corpus", "vate-nenrin-s3-crosswalk-v0", "--impl-dir", cw, "--records", "records",
                             "--command", "python3 cw.py good.json {out}"])
        check("crosswalk without --mode is refused (exit 2)", code == 2 and "--mode saved or --mode rerun" in err, out + err)
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", cw, "--readings", "x",
                             "--command", "python3 r.py {in} {out}"])
        check("--readings on a batch corpus is refused (exit 2)", code == 2 and "A2A groups and the crosswalk only" in err, out + err)


def whole_rows():
    """The rows a repository already has: found by its address, run cell by cell with the registry's own commands."""
    import re
    good = {"corpus": "erc8404-rvr-canonical-json-v0", "cwd": "@impl", "parse": "batch_canonical_referee", "total": 38,
            "cmd": ["python3", "-I", "@board/adapters/rvr_reader_batch.py", "@in", "@out"]}
    wrong = dict(good, cmd=["python3", "-I", "-B", "reader.py", "@in", "@out"])
    # writes a file into its checkout, and says in the answer file's place whether another row's file was there first
    marks = dict(good, setup=["python3", "-I", "-c", "import os, sys\nsys.exit(3 if os.path.exists('made') else open('made', 'w').write('x') - 1)"])
    row = lambda i, repo, runs, **k: dict({"id": i, "ours": False, "author": "a", "repo": repo, "language": "Python",  # noqa: E731
                                           "license": "MIT", "runs": runs}, **k)
    spec = {"schema": "hs-tsunagi-implementations-v1", "implementations": [
        row("some-body-reader", "https://github.com/Some-Body/Reader.git", [marks, good]),
        row("some-body-second", "https://github.com/Some-Body/Reader.git", [marks]),
        row("some-body-pinned", "https://github.com/Some-Body/Reader.git", [wrong], pin="1" * 40),
        row("other-thing", "https://github.com/other/thing", [good, wrong]),
        row("third-one", "https://github.com/third/one.git", [good], pin="2" * 40)],
        "pairs": [{"a": "some-body-reader", "b": "other-thing", "corpus": "erc8404-rvr-canonical-json-v0"}],
        "differential": {"generator": {"cwd": "@impl", "cmd": ["false"]}, "implementations": [{"id": "other-thing"}]}}
    with tempfile.TemporaryDirectory() as t:
        reg, impl = os.path.join(t, "registry.json"), os.path.join(t, "checkout")
        json.dump(spec, open(reg, "w", encoding="utf-8", newline="\n"))
        os.makedirs(impl)
        open(os.path.join(impl, "reader.py"), "w", encoding="utf-8", newline="\n").write(WRONG_READER)
        base = ["--implementations", reg, "--impl-dir", impl]
        summary, outputs = os.path.join(t, "summary.md"), os.path.join(t, "outputs.txt")
        code, out, err = ci(base + ["--repo", "https://github.com/some-body/reader", "--out", os.path.join(t, "mine")],
                            env={"GITHUB_STEP_SUMMARY": summary, "GITHUB_OUTPUT": outputs})
        check("the rows that name a repository run when nothing else is said, and pass", code == 0
              and "every cell of some-body-reader, some-body-second" in out and "**pass**: 3 of 3 cells, 114 of 114 cases" in out, out + err)
        check("a pinned row is left to the board and named", "Left to the nightly board, which runs them at the commit pinned in the row: some-body-pinned." in out, out)
        check("what runs is said before it runs", out.index("run: python3 -I @board/adapters/rvr_reader_batch.py @in @out") < out.index("### TSUNAGI"), out)
        check("each row has its own copy, and nothing is written into the checkout", sorted(os.listdir(impl)) == ["reader.py"], str(os.listdir(impl)))
        o = dict(line.split("=", 1) for line in open(outputs, encoding="utf-8").read().split())
        check("whole rows: the step outputs and the summary are written", o.get("passed") == "true" and o.get("reproduced") == "114"
              and o.get("of") == "114" and len(o.get("board_sha256", "")) == 64 and "### TSUNAGI: every cell of" in open(summary, encoding="utf-8").read(), json.dumps(o))
        b = json.load(open(os.path.join(t, "mine", "board.json"), encoding="utf-8"))
        check("whole rows: the board's own run of those rows, without pins, pairs or the differential",
              [r["implementation"] for r in b["runs"]] == ["some-body-reader", "some-body-reader", "some-body-second"]
              and not any(r["pinned"] for r in b["runs"]) and all(r["scored_by"] == "board" for r in b["runs"])
              and not b["pairs"] and b["differential"]["status"] == "not_run" and set(b["differential"]) == {"status", "reason", "fresh"}, json.dumps(b["runs"])[:400])
        code, out, err = ci(base + ["--row", "other-thing"])
        check("--row runs every cell of the row it names: one wrong cell is not a pass and is told apart",
              code == 1 and "**not a pass**: 1 of 2 cells, 48 of 76 cases" in out and out.count("Cases not reproduced") == 1
              and "| other-thing | erc8404-rvr-canonical-json-v0 | pass | 38 of 38 | the board | 0 |" in out
              and "| other-thing | erc8404-rvr-canonical-json-v0 | **not a pass** | 10 of 38 | the board | 0 |" in out, out + err)
        code, out, err = ci(base + ["--row", "some-body-pinned"])
        check("a pinned row that is named runs on the checkout, and the summary says what the board runs",
              code == 1 and "The nightly board runs some-body-pinned at the commit `%s` pinned in the row; this run is your checkout." % ("1" * 40) in out, out + err)
        code, out, err = ci(base + ["--row", "some-body-second, third-one"])
        check("two rows can be named", code == 0 and "**pass**: 2 of 2 cells" in out, out + err)
        code, out, err = ci(base + ["--repo", "https://github.com/third/one.git"])
        check("a repository whose rows are all pinned gets them", code == 0 and "every cell of third-one" in out and "2" * 40 in out, out + err)
        for cmd in (["init", "-q"], ["remote", "add", "origin", "git@github.com:Some-Body/Reader.git"]):
            subprocess.run(["git", "-C", impl] + cmd, check=True, capture_output=True)
        code, out, err = ci(base)
        check("without --repo the origin of the checkout says which rows", code == 0 and "every cell of some-body-reader, some-body-second" in out, out + err)
        code, out, err = ci(base + ["--repo", "https://github.com/no/body"])
        check("a repository without a row is told so and nothing passes (exit 2)", code == 2 and "no row on the board names https://github.com/no/body" in err and not out, out + err)
        code, out, err = ci(base + ["--row", "no-such-row"])
        check("an unknown row is refused (exit 2) with the rows there are", code == 2 and "no-such-row" in err and "other-thing" in err, out + err)
        code, out, err = ci(base + ["--row", "other-thing", "--command", "x {in} {out}", "--cwd", "sub"])
        check("a row's commands are not the caller's (exit 2)", code == 2 and "leave out --command, --cwd" in err, out + err)
        code, out, err = ci(base + ["--corpus", "erc8404-rvr-canonical-json-v0"])
        check("a corpus without a command is refused (exit 2), not taken for the rows", code == 2 and "go together" in err, out + err)
        # a row that names a control: the board reads it only when the control passed, so the control runs beside it, on a clone at its pin
        origin = os.path.join(t, "origin")
        os.makedirs(origin)
        open(os.path.join(origin, "reader.py"), "w", encoding="utf-8", newline="\n").write(WRONG_READER)
        git = lambda *c: subprocess.run(["git", "-C", origin, "-c", "user.name=a", "-c", "user.email=a@example.invalid"] + list(c),  # noqa: E731
                                        check=True, capture_output=True, text=True, encoding="utf-8").stdout.strip()
        git("init", "-q"); git("add", "-A"); git("commit", "-q", "-m", "one")
        pin, url = git("rev-parse", "HEAD"), ("file:///" + origin.replace("\\", "/") if os.name == "nt" else "file://" + origin)
        spec["implementations"] += [row("ctl-right", url, [good], pin=pin), row("now-right", url, [good], control="ctl-right"),
                                    row("ctl-wrong", url, [wrong], pin=pin), row("now-wrong", url, [good], control="ctl-wrong")]
        json.dump(spec, open(reg, "w", encoding="utf-8", newline="\n"))
        code, out, err = ci(base + ["--row", "now-right", "--out", os.path.join(t, "ctl")])
        b = json.load(open(os.path.join(t, "ctl", "board.json"), encoding="utf-8"))
        check("a row with a control: the control runs at its pin, is not counted, and the row passes on the checkout",
              code == 0 and "**pass**: 1 of 1 cells, 38 of 38 cases" in out and "Control row ctl-right" in out and "`%s` pinned for it, ran beside yours: pass." % pin in out
              and [(r["implementation"], bool(r["pinned"]), r["passed"]) for r in b["runs"]] == [("now-right", False, True), ("ctl-right", True, True)], out + err)
        code, out, err = ci(base + ["--row", "now-wrong"])
        check("a row whose control did not pass is not run, and the summary says what went wrong in the control",
              code == 1 and "**not a pass**: 0 of 1 cells" in out and "the control row ctl-wrong" in out and "ran beside yours: **not a pass**." in out
              and "#### ctl-wrong, erc8404-rvr-canonical-json-v0" in out and "Cases not reproduced" in out, out + err)
        code, out, err = ci(base + ["--row", "ctl-wrong"])
        check("a control row that is named itself is what is under test: it runs on the checkout alone",
              code == 1 and "Control row" not in out and "this run is your checkout" in out and "0 of 1 cells, 10 of 38 cases" in out, out + err)

    sys.path.insert(0, HERE)
    import ci_run
    real = ci_run.registry()
    outside = [i for i in real["implementations"] if not i.get("ours")]
    lost = [i["id"] for i in outside if i["id"] not in sum(ci_run.rows_of(real, i["repo"]), [])]
    check("every outside row is found by its repository's address", outside and not lost, str(lost))
    ctl = {i["id"]: i["control"] for i in real["implementations"] if i.get("control")}
    check("each row of the board that names a control brings it along, with its pin", ctl and all(
        ci_run.controls_of(real, [i]) == [c] and any(x["id"] == c and x.get("pin") for x in ci_run.rows_spec(real, [i])["implementations"])
        for i, c in ctl.items()), str(ctl))
    code, out, err = ci(["rows"])
    check("rows lists every row that has a repository of its own", code == 0 and all(i["id"] in out for i in outside), out + err)
    code, out, err = ci(["workflow"])
    uses = "    uses: ogasurfproject-jpg/tsunagi/.github/workflows/tsunagi-conformance.yml@"
    check("workflow prints a file with nothing to fill in, pinned to a full commit", code == 0 and "with:" not in out
          and re.search(re.escape(uses) + r"[0-9a-f]{40}\n$", out) is not None, out + err)
    code, out2, err = ci(["workflow", outside[0]["id"]])
    check("workflow <row> names the row", code == 0 and out2.endswith("    with:\n      row: %s\n" % outside[0]["id"]), out2 + err)
    check("workflow of an unknown row is refused (exit 2)", ci(["workflow", "no-such-row"])[0] == 2)
    readme = open(os.path.join(HERE, "README.md"), encoding="utf-8").read()
    file = "".join("    " + x + "\n" for x in ci_run.workflow_file("<full commit sha>").split("\n") if x and not x.startswith("#"))
    check("the README shows that same file", file in readme, file)
    link = "tools/tsunagi/README.md#run-the-boards-referee-in-your-own-ci"
    check("BOARD.md sends an author there, and the heading is there", link in open(os.path.join(HERE, "run_board.py"), encoding="utf-8").read()
          and "\n## Run the board's referee in your own CI\n" in readme)
    # what each row's own job has on the board, the reusable workflow gives whole rows too
    wfs = [open(os.path.join(ROOT, ".github", "workflows", n), encoding="utf-8").read() for n in ("tsunagi-board.yml", "tsunagi-conformance.yml")]
    job = wfs[0][wfs[0].index("\n  impl:\n"):wfs[0].index("\n  ledger:\n")]
    for tool in ("node", "dotnet", "go"):
        v = re.search(r"%s-version: \"?([0-9.x]+)" % tool, job).group(1)
        check("whole rows get the board's %s, %s" % (tool, v), "%s-version: ${{ inputs.%s-version || '%s' }}" % (tool, tool, v) in wfs[1])
    v = re.search(r"python-version: \"([0-9.]+)\"", job).group(1)
    check("whole rows get the board's Python, %s, and its packages" % v,
          re.search(r"python-version:\n +type: string\n +default: \"%s\"" % re.escape(v), wfs[1]) is not None
          and "--require-hashes --no-deps -r tools/tsunagi/requirements/board.txt" in job
          and "--require-hashes --no-deps -r board/tools/tsunagi/requirements/board.txt" in wfs[1])

    sys.path.insert(0, os.path.join(HERE, "selftest"))
    import outside_rows
    commits = {"implementations": {i: {"commit": c * 40} for i, c in (("some-body-reader", "a"), ("some-body-second", "a"), ("other-thing", "b"))}}
    check("tsunagi-conformance-outside calls each outside repository once without a row, and an all pinned one row by row at its pin",
          [(j["repository"], j["ref"][:1], j["row"]) for j in outside_rows.jobs(spec, commits, "board")]
          == [("Some-Body/Reader", "a", ""), ("other/thing", "b", ""), ("third/one", "2", "third-one")]
          and [(j["ref"], j["row"]) for j in outside_rows.jobs(spec, commits, "head")] == [("", "")] * 3)
    del commits["implementations"]["other-thing"]
    check("a row the board does not have yet is left out until it has",
          [j["repository"] for j in outside_rows.jobs(spec, commits, "board")] == ["Some-Body/Reader", "third/one"])


def main():
    code, out, err = ci(["list"])
    check("list names the corpora a single row can be scored on",
          code == 0 and "erc8404-rvr-canonical-json-v0" in out and "nenrin-interop-v0.2-edge" in out and "musubi-approval-v2" in out
          and "x402-delivered-resource-v0" in out, out + err)
    check("list names the A2A Agent Card groups and the crosswalk",
          all(n in out for n in ("a2a-card-sign-v01/s0-control", "a2a-card-sign-v01/s3-unknown-fields (unknown-retain)",
                                 "a2a-card-sign-v01/s4-dual-name", "vate-nenrin-s3-crosswalk-v0")), out)
    card_and_crosswalk()
    whole_rows()
    new_questions()
    rows_read_twice()
    a_row_asked_to_fail()

    with tempfile.TemporaryDirectory() as t:
        summary, outputs = os.path.join(t, "summary.md"), os.path.join(t, "outputs.txt")
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", ROOT,
                             "--command", "python3 -I tools/tsunagi/adapters/rvr_reader_batch.py {in} {out}",
                             "--out", os.path.join(t, "pass")],
                            env={"GITHUB_STEP_SUMMARY": summary, "GITHUB_OUTPUT": outputs})
        check("this repository's ERC-8404 reader passes, exit 0", code == 0 and "**pass**: 38 of 38" in out, out + err)
        o = dict(line.split("=", 1) for line in open(outputs, encoding="utf-8").read().split())
        check("step outputs are written", o.get("passed") == "true" and o.get("reproduced") == "38" and o.get("of") == "38"
              and len(o.get("board_sha256", "")) == 64, json.dumps(o))
        check("the job summary is written", "### TSUNAGI: erc8404-rvr-canonical-json-v0" in open(summary, encoding="utf-8").read())
        b = json.load(open(os.path.join(t, "pass", "board.json"), encoding="utf-8"))
        check("the run is the board's own: one row, scored by the board",
              len(b["runs"]) == 1 and b["runs"][0]["scored_by"] == "board" and b["runs"][0]["implementation"] == "under-test", json.dumps(b["runs"])[:400])

        wrong = os.path.join(t, "wrong")
        os.makedirs(wrong)
        open(os.path.join(wrong, "reader.py"), "w", encoding="utf-8", newline="\n").write(WRONG_READER)
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", wrong,
                             "--command", "python3 reader.py {in} {out}", "--out", os.path.join(t, "w")])
        check("a reader that refuses everything is not a pass, exit 1", code == 1 and "**not a pass**" in out, out + err)
        check("the cases it missed are listed", "Cases not reproduced" in out and "want sha256:" in out, out)

        open(os.path.join(wrong, "right_exit3.py"), "w", encoding="utf-8", newline="\n").write(RIGHT_BUT_EXIT_3)
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", wrong,
                             "--command", "python3 right_exit3.py {in} {out}", "--out", os.path.join(t, "x")])
        check("right answers from a command that exits 3 are not a pass", code == 1 and "38 of 38" in out and "exited | 3" in out, out + err)

        sub = os.path.join(t, "nested", "pkg")
        os.makedirs(sub)
        open(os.path.join(sub, "reader.py"), "w", encoding="utf-8", newline="\n").write(WRONG_READER)
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", os.path.join(t, "nested"), "--cwd", "pkg",
                             "--command", "python3 reader.py {in} {out}", "--out", os.path.join(t, "n")])
        check("--cwd runs the command inside the checkout", code == 1 and "0 of 38" in out, out + err)

        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", wrong, "--command", "python3 reader.py {in}"])
        check("a command without {out} is refused, exit 2", code == 2 and "{out}" in err, err)
        code, out, err = ci(["--corpus", "no-such-corpus", "--impl-dir", wrong, "--command", "x {in} {out}"])
        check("an unknown corpus is refused, exit 2", code == 2 and "unknown corpus" in err, err)
        code, out, err = ci(["--corpus", "erc8404-rvr-canonical-json-v0", "--impl-dir", os.path.join(t, "absent"), "--command", "x {in} {out}"])
        check("a missing checkout is refused, exit 2", code == 2, err)

        # a receipt checker that reads its files from its own directory, through the board's adapter named with {board}:
        # this repository's reader must pass; one that accepts everything, and one that stops on an exception, must not
        code, out, err = ci(["--corpus", "x402-delivered-resource-v0", "--impl-dir", ROOT, "--cwd", "tools/x402_receipt",
                             "--command", "python3 -I {board}/adapters/receipt_dir_batch.py --checker reader.py {in} {out}",
                             "--out", os.path.join(t, "receipt")])
        check("this repository's receipt reader, run through {board}/adapters/receipt_dir_batch.py, passes 12 of 12",
              code == 0 and "**pass**: 12 of 12" in out, out + err)
        yes = os.path.join(t, "yes")
        os.makedirs(yes)
        open(os.path.join(yes, "check.py"), "w", encoding="utf-8", newline="\n").write("print('ALL PASS')\n")
        code, out, err = ci(["--corpus", "x402-delivered-resource-v0", "--impl-dir", yes,
                             "--command", "python3 -I {board}/adapters/receipt_dir_batch.py {in} {out}", "--out", os.path.join(t, "yes-out")])
        check("a receipt checker that accepts everything is not a pass: only the recorded case reproduces",
              code == 1 and "1 of 12" in out and "want refused, got accepted" in out, out + err)
        open(os.path.join(yes, "check.py"), "w", encoding="utf-8", newline="\n").write("import json\njson.load(open('verdict.json'))['no such key']\n")
        code, out, err = ci(["--corpus", "x402-delivered-resource-v0", "--impl-dir", yes,
                             "--command", "python3 -I {board}/adapters/receipt_dir_batch.py {in} {out}", "--out", os.path.join(t, "crash-out")])
        check("a receipt checker that stops on an exception refuses nothing: every case is an error",
              code == 1 and "0 of 12" in out and "stopped on an exception" in out, out + err)

        # 2026-12-28: the CLL sets of draft -06 (checkpointed-local-log at 41f5850) are corpora a single row can be scored
        # on, and a reader that calls every statement verified is a pass on neither the encodings nor the outcomes
        import re as re_cll
        code, out, err = ci(["list"])
        check("list names the five CLL groups of 41f5850 with their counts, beside the five of ed8cd5e",
              code == 0 and all(re_cll.search(r"(?m)^%s\s+%d cases\s+\(batch_cll_referee\)$" % (re_cll.escape(n_), c_), out)
                                for n_, c_ in (("cll-03-signature-v2", 31), ("cll-checkpoint-conformance-06-v1/ed25519-cose", 14),
                                               ("cll-checkpoint-conformance-06-v1/receipt", 95),
                                               ("cll-checkpoint-conformance-06-v1/outcome", 1017),
                                               ("cll-checkpoint-conformance-06-v1/encoding", 62),
                                               ("cll-checkpoint-conformance-pre03-v1/outcome", 537))), out + err)
        cll = os.path.join(t, "cll")
        os.makedirs(cll)
        open(os.path.join(cll, "all_verified.py"), "w", encoding="utf-8", newline="\n").write(
            "import json, sys\nb = json.load(open(sys.argv[1], encoding='utf-8'))\n"
            "json.dump({c['id']: {'value': 'verified'} for c in b['cases']}, open(sys.argv[2], 'w', encoding='utf-8'))\n")
        code, out, err = ci(["--corpus", "cll-checkpoint-conformance-06-v1/encoding", "--impl-dir", cll,
                             "--command", "python3 -I all_verified.py {in} {out}", "--out", os.path.join(t, "cll-out")])
        check("a CLL reader that calls every encoding verified is not a pass: 24 of 62, the controls",
              code == 1 and "24 of 62" in out and "**not a pass**" in out, out + err)
        code, out, err = ci(["--corpus", "cll-checkpoint-conformance-06-v1/outcome", "--impl-dir", cll,
                             "--command", "python3 -I all_verified.py {in} {out}", "--out", os.path.join(t, "cll-out2")])
        check("the same reader on the 1017 outcomes reproduces only the 206 verified ones",
              code == 1 and "206 of 1017" in out, out + err)

        try:
            import cryptography  # noqa: F401  the NENRIN reference verifier needs it
            have = True
        except ImportError:
            have = False
        if have:
            code, out, err = ci(["--corpus", "nenrin-interop-v0.2-edge", "--impl-dir", ROOT,
                                 "--command", "python3 tools/tsunagi/adapters/py_module_batch.py --nenrin-verify {in} {out}",
                                 "--out", os.path.join(t, "nenrin")])
            check("this repository's Python verifier passes a NENRIN corpus", code == 0 and "**pass**: 36 of 36" in out, out + err)
        else:
            print("skip the NENRIN corpus (cryptography is not installed)")

    # Someone else's CI checks the board out sparsely (the reusable workflow's "board" step). Everything the board reads
    # before it runs a row must lie inside that checkout, or every outside run stops before it starts (2026-12-06: the
    # A2A groups were read up front, and the four conformance jobs of #145's first commit failed on a missing file).
    import glob, re, shutil
    wf = open(os.path.join(ROOT, ".github", "workflows", "tsunagi-conformance.yml"), encoding="utf-8").read()
    step = wf[wf.index("path: board"):]
    pats = []
    for ln in step[step.index("sparse-checkout: |"):].split("\n")[1:]:
        if not ln.strip().startswith("/"):
            break
        pats.append(ln.strip().lstrip("/"))
    # after the split the board step holds tools/tsunagi/ only; fetch_hs.py --set conformance then adds the HORIZON SHIELD
    # corpora at the commit in hs_pin.json, so what the step can read is both lists together
    pin = json.load(open(os.path.join(ROOT, "tools", "tsunagi", "hs_pin.json"), encoding="utf-8"))
    pats = pats + list(pin["sets"]["conformance"])   # a directory ends in "/", as in the sparse list
    with tempfile.TemporaryDirectory(prefix="tsunagi-sparse-") as t:
        for rel in pats:
            if rel.endswith("/"):
                shutil.copytree(os.path.join(ROOT, rel), os.path.join(t, rel), dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("__pycache__", "node_modules"))
            else:
                for f in glob.glob(os.path.join(ROOT, rel)):
                    dst = os.path.join(t, os.path.relpath(f, ROOT))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.copyfile(f, dst)
        code = ("import sys; sys.path.insert(0, %r); import ci_run; rb = ci_run.board_module(); names = ci_run.corpora(rb); "
                "rows, pairs, heads, diff = rb.run_board({'implementations': [], 'pairs': []}, %r); print(len(names))"
                % (os.path.join(t, "tools", "tsunagi"), os.path.join(t, "ext")))
        p = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600, encoding="utf-8")
        check("the board loads every corpus a single row can be scored on from the reusable workflow's sparse checkout alone",
              p.returncode == 0 and re.fullmatch(r"\d+\s*", p.stdout or "") is not None and int(p.stdout) > 0,
              (p.stdout + p.stderr)[-800:])
        # negative control: list reads every A2A group, so the reusable workflow's sparse checkout must hold them; the
        # same checkout without that one line must fail on them (the line is there for a reason, not by chance)
        vec = "workers/a2a-card-sign/interop-matrix/vectors/a2a-card-sign-v01/"
        check("the reusable workflow's checkout and conformance set hold the A2A groups", vec in pats, str(pats))
        shutil.rmtree(os.path.join(t, vec), ignore_errors=True)
        q = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=600, encoding="utf-8")
        check("negative control: without the A2A groups the sparse checkout cannot list the corpora",
              q.returncode != 0 and "a2a-card-sign" in q.stderr, (q.stdout + q.stderr)[-400:])

    print(("%d failed" % len(FAILS) if FAILS else "all passed") + (", %d not run on Windows" % len(NOT_RUN) if NOT_RUN else ""))
    return 1 if FAILS else 77 if NOT_RUN else 0


if __name__ == "__main__":
    sys.exit(main())
