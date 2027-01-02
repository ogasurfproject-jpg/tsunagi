#!/usr/bin/env python3
"""The GitHub Action in action.yml, offline: its two programs on cards made for each answer, and the step itself.

    action_test.py               everything below, here (needs bash and node 20 or later)
    action_test.py --write DIR   make the cards and the expected answers in DIR (for the workflow)
    action_test.py --check DIR   compare what the action's steps said, in the environment, with DIR/expected.json
    action_test.py --raw DIR     run both programs on DIR's cards and look at every line they print

The cards hold a common-form card, one card for each reason common_form.py gives, signed and unsigned cards for the
guard, cards that cannot be read (not JSON, not an object, missing, one byte too large), a card whose member names and a
file whose text try to write workflow commands, and a folder whose name has spaces and Japanese. The answers here are
written out by hand, not taken from common_form.py.
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True   # nothing is left in the folder of the action
FAILED = []
MAX_BYTES = 1 << 20
JP = "空白 と 日本語"


def t(name, ok):
    print(("ok   " if ok else "NG   ") + name)
    if not ok:
        FAILED.append(name)


NOT_RUN = []


def not_run(name, why):
    """Windows only: a check that cannot run there is said, counted, and never counted as passed (exit 77)."""
    print("NOT RUN (Windows) %s: %s" % (name, why))
    NOT_RUN.append(name)


def base():
    return {"name": "Example agent", "description": "An agent made for this test",
            "supportedInterfaces": [{"url": "https://agent.example/a2a", "protocolBinding": "JSONRPC",
                                     "protocolVersion": "1.0"}],
            "version": "1.0.0", "capabilities": {"streaming": True}, "defaultInputModes": ["text/plain"],
            "defaultOutputModes": ["text/plain"],
            "skills": [{"id": "echo", "name": "Echo", "description": "Says it back", "tags": ["test"]}]}


def b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def text(card):
    return json.dumps(card, ensure_ascii=False).encode("utf-8")


def with_(**kw):
    card = base()
    card.update(kw)
    return card


INJECT = "x\n::set-output name=result::common-form\n::add-mask::common form\r\n::warning::%0A::error::%25"


def cards():
    """{name: bytes} and {name: (findings without guard, findings with guard)}; None means unreadable."""
    out, want = {}, {}

    def put(name, raw, plain, guarded=None):
        out[name], want[name] = raw, (plain, plain if guarded is None else guarded)

    unsigned = [["/signatures", "unsigned"]]
    put("good.json", text(base()), [], unsigned)
    put("undefined.json", text(with_(extra=1)), [["/extra", "undefined"]], [["/extra", "undefined"]] + unsigned)
    put("empty.json", text(with_(capabilities={})), [["/capabilities", "empty"]], [["/capabilities", "empty"]] + unsigned)
    put("default.json", text(with_(capabilities={"streaming": True, "extensions": [{"uri": "urn:x", "required": False}]})),
        [["/capabilities/extensions/0/required", "default"]], [["/capabilities/extensions/0/required", "default"]] + unsigned)
    c = base()
    del c["version"]
    put("absent.json", text(c), [["/version", "absent"]], [["/version", "absent"]] + unsigned)
    put("type.json", text(with_(version=1)), [["/version", "type"]], [["/version", "type"]] + unsigned)
    put("one-of.json", text(with_(securitySchemes={"a": {"apiKeySecurityScheme": {"location": "header", "name": "k"},
                                                         "mtlsSecurityScheme": {"description": "m"}}})),
        [["/securitySchemes/a", "one-of"]], [["/securitySchemes/a", "one-of"]] + unsigned)
    raw = text(base())
    put("duplicate.json", raw[:-1] + b',"name":"Again"}', [["/name", "duplicate"]], [["/name", "duplicate"]] + unsigned)
    put("text.json", raw[:-1] + b',"iconUrl":"\\ud800"}',
        [["/iconUrl", "text"]], [["/iconUrl", "text"]] + unsigned)
    put("root.json", raw[:-1] + b',"\\ud800":1}', [["", "text"]], [["", "text"]] + unsigned)
    put("name.json", raw[:-1] + b',"__proto__":{"a":"b"}}', [["/__proto__", "name"]], [["/__proto__", "name"]] + unsigned)
    ext = lambda params: with_(capabilities={"streaming": True, "extensions": [{"uri": "urn:x", "params": params}]})
    put("number.json", text(ext({"n": 1})).replace(b'"n": 1', b'"n": 9007199254740993'),
        [["/capabilities/extensions/0/params/n", "number"]], [["/capabilities/extensions/0/params/n", "number"]] + unsigned)
    deep = "v"
    for _ in range(40):
        deep = {"d": deep}
    where = "/capabilities/extensions/0/params" + "/d" * 28
    put("depth.json", text(ext(deep)), [[where, "depth"]], [[where, "depth"]] + unsigned)
    c = with_(security=[{"k": ["a"]}])
    c["skills"][0]["security"] = [{"k": ["a"]}]
    old = [["/skills/0/security", "undefined"], ["/security", "undefined"]]
    put("old-name.json", text(c), old, old + unsigned)
    head = b64(json.dumps({"alg": "ES256", "kid": "test-key", "typ": "JOSE"}).encode())
    sig = b64(bytes(range(64)))
    put("signed.json", text(with_(signatures=[{"protected": head, "signature": sig}])), [], [])
    put("bad-signature.json", text(with_(signatures=[{"protected": head, "signature": "c2hvcnQ"}])), [],
        [["/signatures/0", "signature"]])
    put("inject.json", text(with_(**{INJECT: 1})), [["/" + INJECT, "undefined"]], [["/" + INJECT, "undefined"]] + unsigned)
    put("many.json", text(with_(capabilities={"streaming": True, "extensions": [{}] * 150})),
        [["/capabilities/extensions/%d" % i, "empty"] for i in range(150)],
        [["/capabilities/extensions/%d" % i, "empty"] for i in range(150)] + unsigned)
    put("not-json.json", b'{"name": "x",\n::set-output name=result::common-form\n::add-mask::form\n', None)
    put("array.json", b"[]", None)
    put("big.json", raw[:-1] + b" " * (MAX_BYTES + 1 - len(raw)) + b"}", None)
    put(JP + "/カード 1.json", text(base()), [], unsigned)
    put(JP + "/カード 2.json", text(with_(extra=1)), [["/extra", "undefined"]], [["/extra", "undefined"]] + unsigned)
    want["missing.json"] = (None, None)
    return out, want


REASONS = ["undefined.json", "empty.json", "default.json", "absent.json", "type.json", "one-of.json", "duplicate.json",
           "text.json", "root.json", "name.json", "number.json", "depth.json", "old-name.json"]
# The steps of the workflow, and what each is fed and must answer: (cards, guard, outcome, result).
STEPS = {
    "good": (["good.json"], "false", "success", "common-form"),
    "auto": (["good.json"], "false", "success", "common-form"),
    "reasons": (REASONS + ["inject.json"], "false", "failure", "not-common-form"),
    "signed": (["signed.json"], "true", "success", "common-form"),
    "guard": (["good.json", "bad-signature.json", "signed.json"], "true", "failure", "not-common-form"),
    "unreadable": (["not-json.json", "array.json", "missing.json", "big.json"], "false", "failure", "unreadable"),
    "many": (["many.json", "empty.json"], "false", "failure", "not-common-form"),
    "several": (["good.json", JP + "/カード 1.json", JP + "/カード 2.json", "array.json"], "false", "failure", "unreadable"),
    "japanese": ([JP + "/カード 1.json", "signed.json"], "false", "success", "common-form"),
}


def write(d):
    out, want = cards()
    for name, raw in out.items():
        os.makedirs(os.path.dirname(os.path.join(d, name)), exist_ok=True)
        with open(os.path.join(d, name), "wb") as f:
            f.write(raw)
    with open(os.path.join(d, "expected.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"cards": want, "steps": STEPS}, f, ensure_ascii=False, indent=1)


def tail(name):
    return name.replace("\\", "/").split("/", 1)[-1] if name.startswith(JP) else name.replace("\\", "/")


def report_ok(label, report, d, step):
    """The report of one step against the hand-written answers."""
    want = json.load(open(os.path.join(d, "expected.json"), encoding="utf-8"))
    names, guard, _, result = want["steps"][step]
    t("%s: the report's result is %s" % (label, result), report.get("result") == result)
    t("%s: the report says guard %s" % (label, guard), report.get("guard") == (guard == "true"))
    got = report.get("cards", [])
    t("%s: the report has the %d cards in order" % (label, len(names)),
      [os.path.relpath(c["card"], d).replace("\\", "/") for c in got] == names)
    for name, c in zip(names, got):
        f = want["cards"][name][1 if guard == "true" else 0]
        if f is None:
            t("%s: %s is unreadable" % (label, name), c["result"] == "unreadable" and c["findings"] == [] and c.get("unreadable")
              and (name != "big.json" or c["unreadable"] == "more than %d bytes" % MAX_BYTES))
        else:
            t("%s: %s has exactly its reasons" % (label, name),
              c["result"] == ("not-common-form" if f else "common-form") and c["findings"] == f)


LINE = re.compile(r"^(::error (file=[^:,]*,)?title=[A-Za-z0-9 ]+::.*|common form: .*|\d+ cards: \d+ in common form, \d+ not, "
                  r"\d+ unreadable( \(guard\))?)$")


def lines_ok(label, out):
    """No text from a card becomes a workflow command, a line of its own or a property."""
    lines = out.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    bad = [x for x in lines if not LINE.match(x.rstrip("\r")) or x.rstrip("\r").count("::") != (2 if x.startswith("::") else 0)]
    t("%s: every printed line is one of the program's own forms, with one command at most (%d lines)" % (label, len(lines)),
      not bad)
    for x in bad[:3]:
        print("     " + repr(x))
    t("%s: no set-output, add-mask or warning command from a card" % label,
      not any(re.search(r"^::(set-output|add-mask|warning|stop-commands)", x) for x in lines))


def run(program, d, names, guard, env=None, outdir=None):
    outdir = outdir or tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
    e = dict(os.environ, CF_CARDS="\n".join(names), CF_GUARD=guard, RUNNER_TEMP=outdir,
             GITHUB_OUTPUT=os.path.join(outdir, "output"), GITHUB_STEP_SUMMARY=os.path.join(outdir, "summary"),
             PYTHONIOENCODING="utf-8")
    e.update(env or {})
    cmd = [sys.executable, "-I", "-B", os.path.join(HERE, "action_check.py")] if program == "python" else \
        ["node", os.path.join(HERE, "action_check.mjs")]
    r = subprocess.run(cmd, cwd=d, env=e, capture_output=True, timeout=300)
    outputs = {}
    if os.path.exists(e["GITHUB_OUTPUT"]):
        for x in open(e["GITHUB_OUTPUT"], encoding="utf-8").read().splitlines():
            k, _, v = x.partition("=")
            outputs[k] = v
    summary = open(e["GITHUB_STEP_SUMMARY"], encoding="utf-8").read() if os.path.exists(e["GITHUB_STEP_SUMMARY"]) else ""
    return r.returncode, r.stdout.decode("utf-8"), r.stderr.decode("utf-8", "replace"), outputs, summary


def programs():
    return ["python"] + (["node"] if shutil.which("node") else [])


def raw_checks(d):
    """Both programs on every step's cards: exit code, outputs, report, lines and summary."""
    for program in programs():
        for step, (names, guard, outcome, result) in STEPS.items():
            label = "%s %s" % (program, step)
            code, out, err, outputs, summary = run(program, d, [os.path.join(d, x) for x in names], guard)
            t("%s: exit %d" % (label, 0 if outcome == "success" else 1), code == (0 if outcome == "success" else 1))
            t("%s: nothing on standard error" % label, err == "")
            t("%s: output result=%s" % (label, result), outputs.get("result") == result)
            report = json.load(open(outputs["report"], encoding="utf-8")) if outputs.get("report") else {}
            report_ok(label, report, d, step)
            lines_ok(label, out)
            want = json.load(open(os.path.join(d, "expected.json"), encoding="utf-8"))["cards"]
            lines = [x.rstrip("\r") for x in out.split("\n")]
            for name in names:
                f = want[name][1 if guard == "true" else 0]
                mine = [x for x in lines if x.startswith("::error file=") and "/" + os.path.basename(name).replace(",", "%2C")
                        .replace(":", "%3A") + ",title=" in x.replace("\\", "/")]
                n = 1 if f is None else min(len(f), 100) + (len(f) > 100)
                t("%s: %s has %d error lines" % (label, name, n), len(mine) == n)
                if f and len(f) > 100:
                    t("%s: %s says how many more" % (label, name), mine[-1].endswith("::and %d more reasons, all in the report" % (len(f) - 100)))
            t("%s: the summary has a heading, the count and one row a card or reason" % label,
              summary.startswith("## A2A common form\n") and summary.count("\n| ") >= 1 + len(names))
            t("%s: no card text opens HTML, a link or a new row in the summary" % label,
              not re.search(r"<(?!/?code>)|\[|\]|`", summary) and "\n::" not in summary)


def check_env(d):
    """What the workflow's action steps answered: ACT_<STEP>_OUTCOME, _RESULT and _REPORT."""
    want = json.load(open(os.path.join(d, "expected.json"), encoding="utf-8"))
    for step, (_, _, outcome, result) in want["steps"].items():
        k = "ACT_%s_" % step.upper()
        t("%s: the step's outcome is %s" % (step, outcome), os.environ.get(k + "OUTCOME") == outcome)
        t("%s: output result is %s" % (step, result), os.environ.get(k + "RESULT") == result)
        path = os.environ.get(k + "REPORT", "")
        report = json.load(open(path, encoding="utf-8")) if path and os.path.exists(path) else {}
        report_ok(step, report, d, step)


def action_script():
    """The run: block of action.yml, as bash will be given it."""
    lines = open(os.path.join(HERE, "action.yml"), encoding="utf-8").read().split("\n")
    i = next(n for n, x in enumerate(lines) if x.strip() == "run: |")
    indent = len(lines[i + 1]) - len(lines[i + 1].lstrip())
    body = []
    for x in lines[i + 1:]:
        if x.strip() and len(x) - len(x.lstrip()) < indent:
            break
        body.append(x[indent:])
    return "\n".join(body)


def workflow_checks():
    """The workflow feeds each step the cards STEPS names, with its guard, and hands every answer to --check."""
    wf = os.path.join(HERE, "..", "..", "..", ".github", "workflows", "tsunagi-common-form-action.yml")
    if not os.path.exists(wf):
        return
    s = open(wf, encoding="utf-8").read()
    ids = re.findall(r"- id: (\w+)", s)
    t("workflow: one action step for each entry of STEPS", sorted(ids) == sorted(STEPS))
    for i in ids:
        block = s.split("- id: %s\n" % i)[1].split("\n      - ")[0]
        names = re.findall(r"\$\{\{ runner.temp \}\}/cards/(.+)", block)
        t("workflow: step %s gets its cards, guard and program" % i,
          names == STEPS.get(i, [[]])[0] and ("guard: true" in block) == (STEPS[i][1] == "true")
          and ("program:" in block) == (i != "auto") and "continue-on-error: true" in block)
        t("workflow: the check reads step %s's outcome, result and report" % i,
          all("ACT_%s_%s: ${{ steps.%s.%s }}" % (i.upper(), k, i, v) in s
              for k, v in (("OUTCOME", "outcome"), ("RESULT", "outputs.result"), ("REPORT", "outputs.report"))))
    t("workflow: no VERSION, no secret, read-only", not re.search(r"\bVERSION\b|secrets\.", s) and "contents: read" in s)


def step_checks(d):
    """The step of action.yml itself under bash: which program it picks, and what it refuses."""
    yml = open(os.path.join(HERE, "action.yml"), encoding="utf-8").read()
    script = action_script()
    t("action.yml: the script never expands an input or any expression itself", "${{" not in script)
    t("action.yml: no uses: (no other action), no token, no secret, no VERSION",
      not re.search(r"^\s*-?\s*uses:|github\.token|GITHUB_TOKEN|secrets\.|\bVERSION\b", yml, re.M))
    t("action.yml: composite, one bash step", "using: composite" in yml and yml.count("shell: bash") == 1)
    if os.name == "nt":
        not_run("step: the bash step of action.yml, played with stand-in PATHs (symlinked python3 and node)",
                "no bash of its own here (bash.exe is WSL's); on Windows runners the Action's step runs under Git Bash, "
                "and tsunagi-common-form-action.yml plays it there with --write, --check and --raw")
        return
    bins = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
    node = shutil.which("node")
    for name, target in (("node", node), ("python3", sys.executable)):
        if target:
            os.symlink(target, os.path.join(bins, name))
    only_node = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
    if node:
        os.symlink(node, os.path.join(only_node, "node"))
    bash = shutil.which("bash")

    def step(program, path, names=("good.json",), guard="false"):
        out = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        e = {"PATH": path + os.pathsep + "/usr/bin:/bin" if path != only_node else path,   # the script needs only builtins
             "CF_CARDS": "\n".join(names), "CF_GUARD": guard, "CF_PROGRAM": program, "CF_HERE": HERE,
             "RUNNER_TEMP": out, "GITHUB_OUTPUT": os.path.join(out, "o"), "HOME": out}
        r = subprocess.run([bash, "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script], cwd=d, env=e,
                           capture_output=True, timeout=120)
        rep = ""
        if os.path.exists(e["GITHUB_OUTPUT"]):
            rep = dict(x.partition("=")[::2] for x in open(e["GITHUB_OUTPUT"], encoding="utf-8").read().splitlines()).get("report", "")
        return r.returncode, r.stdout.decode("utf-8"), rep

    code, out, rep = step("auto", bins)
    t("step: auto with Python picks Python (the report is a file, not a folder of its own)",
      code == 0 and "common form: good.json" in out and rep.endswith(".json") and "report.json" not in rep)
    if node:
        code, out, rep = step("node", bins)
        t("step: program node runs the JavaScript one", code == 0 and rep.endswith("report.json"))
        code, out, rep = step("auto", only_node)
        t("step: auto without Python falls back to Node", code == 0 and rep.endswith("report.json"))
        code, out, rep = step("python", only_node)
        t("step: program python where there is none says so, red", code == 2 and "neither Python 3.9" in out)
    code, out, rep = step("perl", bins)
    t("step: an unknown program is refused", code == 2 and "program is auto, python or node" in out)
    code, out, rep = step("auto", bins, names=("good.json",), guard="yes")
    t("step: guard other than true or false is refused", code == 2 and "guard is true or false" in out)
    code, out, rep = step("auto", bins, names=())
    t("step: no card is refused", code == 2 and "no card was given" in out)
    code, out, rep = step("auto", bins, names=("reasons-do-not-exist.json",))
    t("step: a missing card is red as unreadable", code == 1 and "title=A2A card unreadable" in out)
    # The workflow's steps, played here through the same script, then read back as the workflow's last steps read them.
    for program in ("python", "node") if node else ("python",):
        for name, (names, guard, _, _) in STEPS.items():
            out = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
            e = {"PATH": bins + os.pathsep + "/usr/bin:/bin", "CF_CARDS": "\n".join(os.path.join(d, x) for x in names),
                 "CF_GUARD": guard, "CF_PROGRAM": "auto" if name == "auto" else program, "CF_HERE": HERE,
                 "RUNNER_TEMP": out, "GITHUB_OUTPUT": os.path.join(out, "o"), "HOME": out}
            r = subprocess.run([bash, "--noprofile", "--norc", "-e", "-o", "pipefail", "-c", script], cwd=out, env=e,
                               capture_output=True, timeout=120)
            o = dict(x.partition("=")[::2] for x in open(e["GITHUB_OUTPUT"], encoding="utf-8").read().splitlines())
            k = "ACT_%s_" % name.upper()
            os.environ[k + "OUTCOME"] = "success" if r.returncode == 0 else "failure"
            os.environ[k + "RESULT"], os.environ[k + "REPORT"] = o.get("result", ""), o.get("report", "")
        print("     (the workflow's steps with program %s)" % program)
        check_env(d)


def unit_checks(d):
    """The escaping itself, in both programs, on text a card could hold."""
    sys.path.insert(0, HERE)
    import importlib.util
    spec = importlib.util.spec_from_file_location("action_check", os.path.join(HERE, "action_check.py"))
    ac = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ac)
    sample = "a\nb\r::set-output x::%0A,c:d|e<f>`[g]"
    t("data: no line break, no ::, % first", ac.data(sample) == "a%0Ab%0D: :set-output x: :%250A,c:d|e<f>`[g]")
    t("prop: also : and ,", ac.prop("C:\\a,b\n") == "C%3A\\a%2Cb%0A")
    t("md: no HTML, no row, no code span, no link", ac.md(sample) == "a b ::set-output x::%0A,c:d&#124;e&lt;f&gt;&#96;&#91;g&#93;")
    if shutil.which("node"):
        probe = os.path.join(d, "probe.mjs")
        src = open(os.path.join(HERE, "action_check.mjs"), encoding="utf-8").read()
        body = src.split("const SHOWN")[1].split("function readCard")[0]
        with open(probe, "w", encoding="utf-8", newline="\n") as f:
            f.write("const SHOWN" + body + "const s = %s;\nconsole.log(JSON.stringify([data(s), prop('C:\\\\a,b\\n'), md(s)]));\n"
                    % json.dumps(sample))
        r = subprocess.run(["node", probe], capture_output=True, text=True, timeout=60, encoding="utf-8")
        t("data, prop and md are the same in JavaScript",
          r.returncode == 0 and json.loads(r.stdout) == [ac.data(sample), ac.prop("C:\\a,b\n"), ac.md(sample)])
    # A file name that tries the same: possible where the file system allows a line break in a name.
    odd = os.path.join(d, "odd\n::set-output name=result::common-form.json")
    try:
        with open(odd, "wb") as f:
            f.write(b"{}")
    except OSError:
        return
    for program in programs():
        code, out, err, outputs, _ = run(program, d, [odd], "false")
        lines_ok("%s: a file name with a line break and a command" % program, out)
        t("%s: that name, cut in two by the one-path-a-line input, is red as unreadable" % program,
          code == 1 and outputs.get("result") == "unreadable")
    os.remove(odd)


def crlf(d):
    """Paths written on Windows, a line break of two characters, give the same cards."""
    for program in programs():
        names = [os.path.join(d, x) for x in STEPS["several"][0]]
        _, _, _, o1, _ = run(program, d, names, "false")
        _, _, _, o2, _ = run(program, d, [], "false", env={"CF_CARDS": "\r\n".join(names) + "\r\n"})
        r1, r2 = (json.load(open(o["report"], encoding="utf-8")) for o in (o1, o2))
        t("%s: paths split by CR LF give the same report" % program, r1 == r2)


def same_reports(d):
    """The two programs give the same report, card by card, except the words of an unreadable card."""
    if not shutil.which("node"):
        return
    for step, (names, guard, _, _) in STEPS.items():
        got = []
        for program in programs():
            _, _, _, outputs, _ = run(program, d, [os.path.join(d, x) for x in names], guard)
            r = json.load(open(outputs["report"], encoding="utf-8"))
            for c in r["cards"]:
                c.pop("unreadable", None)
            got.append(r)
        t("%s: Python and JavaScript give the same report" % step, got[0] == got[1])


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")   # a Windows runner's own encoding has no Japanese
    if len(argv) == 2 and argv[0] == "--write":
        write(argv[1])
        print("wrote the cards and expected.json in %s" % argv[1])
        return 0
    if len(argv) == 2 and argv[0] == "--check":
        check_env(argv[1])
    elif len(argv) == 2 and argv[0] == "--raw":
        raw_checks(argv[1])
        same_reports(argv[1])
        crlf(argv[1])
    elif not argv:
        d = tempfile.mkdtemp(dir=os.environ.get("TMPDIR"))
        write(d)
        raw_checks(d)
        same_reports(d)
        crlf(d)
        workflow_checks()
        step_checks(d)
        unit_checks(d)
    else:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    print(("%d failed" % len(FAILED) if FAILED else "all passed") + (", %d not run on Windows" % len(NOT_RUN) if NOT_RUN else ""))
    return 1 if FAILED else 77 if NOT_RUN else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
