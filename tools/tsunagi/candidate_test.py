#!/usr/bin/env python3
"""Offline checks of candidate.py: the inputs it takes, the registry it cuts, how it reads a measure from the tape and the
board run, the readings a set of answers fits, the comparisons, that a commit that could not be measured is never a
pass, and the workflow that runs it (tsunagi-candidate.yml). One check runs run_board.py itself, with a stand-in in place
of the SDK's code (no network, nothing of an SDK runs). Needs the corpora fetch_hs.py puts in the checkout."""
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import candidate as C  # noqa: E402
import run_board as RB  # noqa: E402

FAILED = []


def t(name, ok):
    print(("ok   " if ok else "FAIL ") + name)
    if not ok:
        FAILED.append(name)


SPEC = json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8"))
CASES = C.corpus()
P1, P2 = "1" * 40, "2" * 40


def declared(sdk):
    """{group: the reading the board declares for this SDK}."""
    s = C.row_spec(SPEC, sdk, P1)
    return {r["corpus"].split("/", 1)[1]: r["readings"][0] for r in s["implementations"][0]["runs"]}


def answers_under(sdk):
    """{card id: the answer the corpus gives under the reading the board declares for this SDK}."""
    d = declared(sdk)
    return {cid: RB.a2a_card_want(c, d[g]) for g in C.GROUPS for cid, c in CASES[g].items()}


def report_for(group, ans, drop=(), error=(), twice=(), extra=()):
    res = []
    for cid in sorted(CASES[group]):
        if cid in drop:
            continue
        r = {"id": cid}
        if cid in error:
            r["error"] = "verify: ValueError: made up"
        else:
            r["admitted"] = ans[cid] == "admitted"
        res.append(r)
        if cid in twice:
            res.append(dict(r))
    res += [{"id": x, "admitted": True} for x in extra]
    return {"implementation": "stand-in", "group": group, "results": res, "called": {"card": "a2a.types.AgentCard"}}


def fake(spec, ans, not_run=(), clone_error=None, commit=None, **kw):
    """The tape and board one measure would leave, made up from answers."""
    impl = spec["implementations"][0]
    pin = commit or impl["pin"]
    tape = {"head": {"commit": None if clone_error else pin, "clone_error": clone_error}, "steps": {}}
    board = {"implementations": {impl["id"]: {"commit": None if clone_error else pin, "clone_error": clone_error}}, "runs": []}
    for ri, run in enumerate(impl["runs"]):
        g = run["corpus"].split("/", 1)[1]
        row = {"implementation": impl["id"], "corpus": run["corpus"]}
        if clone_error or g in not_run:
            row.update({"status": "not_run", "reason": clone_error or "setup failed: made up"})
        else:
            row.update({"status": "ran", "exit": 0})
            tape["steps"]["cmd|%d|%s" % (ri, run["corpus"])] = [0, "log line\n" + json.dumps(report_for(g, ans, **kw)), "", 1.0]
        board["runs"].append(row)
    return tape, board


# The inputs.
t("inputs: a known SDK and a full lowercase 40-hex commit", C.check_inputs("python", "b" * 40) is None)
for sdk, c in (("rust", "b" * 40), ("python", "B" * 40), ("python", "b" * 39), ("python", "b" * 41), ("go", "b" * 39 + ";"),
               ("js", "main"), ("dotnet", "$(id)" + "b" * 35), ("python", None), ("Python", "b" * 40)):
    t("inputs: refused %r %r" % (sdk, c), C.check_inputs(sdk, c) is not None)

# The registry, cut to one row.
for sdk, (iid, repo) in C.SDKS.items():
    s = C.row_spec(SPEC, sdk, P1)
    impl = s["implementations"][0]
    t("row %s: one row, its own, pinned, the six groups one reading each, %d cards" % (sdk, C.CARDS),
      len(s["implementations"]) == 1 and impl["id"] == iid and impl["repo"] == repo and impl["pin"] == P1
      and sorted(r["corpus"].split("/", 1)[1] for r in impl["runs"]) == sorted(C.GROUPS)
      and all(r["parse"] == "a2a_card_readings" for r in impl["runs"])
      and sum(r["total"] for r in impl["runs"]) == C.CARDS == sum(len(CASES[g]) for g in C.GROUPS)
      and "pairs" not in s and "differential" not in s)
t("row: the registry is not changed", json.load(open(os.path.join(HERE, "implementations.json"), encoding="utf-8")) == SPEC)
bad = copy.deepcopy(SPEC)
[i for i in bad["implementations"] if i["id"] == "a2aproject-a2a-go"][0]["repo"] = "https://github.com/someone/a2a-go.git"
try:
    C.row_spec(bad, "go", P1)
    t("row: a row that points elsewhere is refused", False)
except ValueError:
    t("row: a row that points elsewhere is refused", True)

# Reading one measure.
s = C.row_spec(SPEC, "python", P1)
py = answers_under("python")
m = C.answers_from(*fake(s, py), s)
t("measure: every card answered, no problem, the commit and what was called kept",
  m["problems"] == [] and m["cards"] == py and len(m["cards"]) == C.CARDS and m["commit"] == P1 and m["called"] == {"card": "a2a.types.AgentCard"})
one = sorted(CASES["s2-absent-required"])[3]
for what, kw, word in (("a card missing", {"drop": [one]}, "not in the report"), ("a card with an error", {"error": [one]}, "no verdict"),
                       ("a card answered twice", {"twice": [one]}, "answered twice"), ("a card not in the group", {"extra": ["S9-001"]}, "not in the group")):
    m = C.answers_from(*fake(s, py, **kw), s)
    t("measure: %s is a problem" % what, any(word in p for p in m["problems"]) and (what == "a card not in the group" or m["cards"][one] is None))
m = C.answers_from(*fake(s, py, not_run=["s5-rule1-seven-inputs"]), s)
t("measure: a group not run is a problem and its cards have no answer",
  any("not run" in p for p in m["problems"]) and all(m["cards"][c] is None for c in CASES["s5-rule1-seven-inputs"]))
m = C.answers_from(*fake(s, py, clone_error="fatal: remote error: upload-pack: not our ref"), s)
t("measure: a commit that could not be fetched is a problem, no card answered",
  any("could not be fetched" in p for p in m["problems"]) and all(v is None for v in m["cards"].values()) and len(m["cards"]) == C.CARDS)
m = C.answers_from(*fake(s, py, commit=P2), s)
t("measure: a run of another commit is a problem", any("ran commit" in p for p in m["problems"]))
m = C.answers_from(None, None, s)
t("measure: no tape and no board is a problem on every group", sum("not run" in p for p in m["problems"]) == 6)
tape, board = fake(s, py)
k = [x for x in tape["steps"] if "s1-default" in x][0]
tape["steps"][k][1] = "Traceback (most recent call last):\nImportError: cannot import name 'AgentCard'"
m = C.answers_from(tape, board, s)
t("measure: a run that printed no report is a problem", any("no report" in p for p in m["problems"]))

# The readings a set of answers fits: the board's declared reading always fits the answers it predicts.
for sdk in C.SDKS:
    r = C.readings(CASES, answers_under(sdk))
    d = declared(sdk)
    t("readings %s: each group's declared reading fits (%s)" % (sdk, ", ".join("%s=%s" % (g, d[g]) for g in C.GROUPS)),
      all(d[g] in r[g] for g in C.GROUPS) and "*" in r["s0-control"])
a = answers_under("python")
a[sorted(CASES["s1-default-valued"])[0]] = None
t("readings: a group with a card unanswered fits no reading", C.readings(CASES, a)["s1-default-valued"] == [])
a = answers_under("dotnet")
x = sorted(CASES["s1-default-valued"])[0]
a[x] = "refused" if a[x] == "admitted" else "admitted"
t("readings: one card flipped and the declared reading no longer fits", "rule-1-as-written" not in C.readings(CASES, a)["s1-default-valued"])

# The comparisons, on answers made from the declared readings.
four = {"cards": [{"group": g, "id": cid, "answers": {s_: answers_under(s_)[cid] for s_ in C.SDKS}}
                  for g in C.GROUPS for cid in sorted(CASES[g])]}
main = {"cards": answers_under("python")}
cand = {"cards": dict(answers_under("python"))}
s2 = sorted(CASES["s2-absent-required"])
for cid in s2:
    cand["cards"][cid] = answers_under("dotnet")[cid]
want = [cid for cid in s2 if answers_under("python")[cid] != answers_under("dotnet")[cid]]
cm = C.compare("python", cand, main, four, CASES)
t("compare: changed from main is the s2 cards where python and dotnet differ (%d)" % len(want),
  len(want) > 0 and cm["changed_from_main"] == {"count": len(want), "ids": want} and cm["by_group"]["s2-absent-required"]["changed_from_main"] == len(want))
t("compare: the other three are js, go and dotnet, and dotnet no longer differs on s2",
  sorted(cm["differs_from"]) == ["dotnet", "go", "js"] and cm["by_group"]["s2-absent-required"]["differs_from_dotnet"] == 0)
t("compare: 63 cards in group order, each with the commit, main and the other three",
  len(cm["cards"]) == C.CARDS and [x["id"] for x in cm["cards"]][:1] == [sorted(CASES["s0-control"])[0]]
  and all(set(x) == {"group", "id", "commit", "main", "js", "go", "dotnet"} for x in cm["cards"]))
t("compare: the readings the commit fits on s2 are dotnet's, main's are python's",
  "rule-1-served-scope" in cm["readings"]["s2-absent-required"]["commit"] and "prune-empty" in cm["readings"]["s2-absent-required"]["main"])
t("compare: main as measured agrees with main as recorded", cm["main_differs_from_recorded"] == [])
cm2 = C.compare("dotnet", {"cards": answers_under("dotnet")}, {"cards": answers_under("dotnet")}, four, CASES)
t("compare: for dotnet the others are python, js and go", sorted(cm2["differs_from"]) == ["go", "js", "python"] and cm2["changed_from_main"]["count"] == 0)

# The pinned answers of the four SDKs.
try:
    C.parse_others(b'{"cards": []}')
    t("four_sdks.json: bytes that are not the pinned file are refused", False)
except RuntimeError:
    t("four_sdks.json: bytes that are not the pinned file are refused", True)
t("four_sdks.json: pinned to one commit of horizon-shield and a sha256",
  C.OTHERS["repo"] == "https://github.com/ogasurfproject-jpg/horizon-shield.git" and re.fullmatch(r"[0-9a-f]{40}", C.OTHERS["commit"])
  and re.fullmatch(r"[0-9a-f]{64}", C.OTHERS["sha256"]))


# Both measures together, with stand-ins for the network and the SDK.
def stand_run(ans_by_name, broken=None):
    def run(spec, work, name):
        if broken == name:
            return fake(spec, ans_by_name[name], not_run=list(C.GROUPS))
        if broken == name + "-empty":
            tape, board = fake(spec, ans_by_name[name])
            for k in tape["steps"]:
                tape["steps"][k][1] = json.dumps({"results": []})
            return tape, board
        return fake(spec, ans_by_name[name])
    return run


W = tempfile.mkdtemp(prefix="tsunagi-candidate-test-")
ok_run = stand_run({"commit": cand["cards"], "main": main["cards"]})
code, res = C.measure("python", P1, W, run=ok_run, head=lambda repo: P2, others=lambda w: four, work=W)
t("both measured: exit 0, measured, main resolved once, the comparison made",
  code == 0 and res["measured"] and res["main_commit"] == P2 and res["commit"] == P1 and res["compare"]["changed_from_main"]["count"] == len(want))
md = C.summary(res)
t("summary: says measured, the counts, a row per group and per card",
  md.startswith("measured python 111111111111 on 63 cards, with main 222222222222") and ("changed from main: %d (" % len(want)) in md
  and md.count("\n| s") >= 6 and md.count("\n| S") == C.CARDS and "could not measure" not in md)
for broken, what in (("commit", "the commit not run"), ("main", "main not run"), ("commit-empty", "the commit answered no card"),
                     ("main-empty", "main answered no card")):
    code, res = C.measure("python", P1, W, run=stand_run({"commit": cand["cards"], "main": main["cards"]}, broken),
                          head=lambda repo: P2, others=lambda w: four, work=W)
    t("could not measure: %s is exit 1, no comparison, the summary says so" % what,
      code == 1 and not res["measured"] and "compare" not in res and C.summary(res).startswith("**could not measure**"))


def no_head(repo):
    raise RuntimeError("the head of %s could not be resolved" % repo)


code, res = C.measure("python", P1, W, run=ok_run, head=no_head, others=lambda w: four, work=W)
t("could not measure: main's head not resolved is exit 1", code == 1 and not res["measured"] and "could not be resolved" in res["problems"][0])


def bad_others(w):
    return C.parse_others(b"{}")


code, res = C.measure("python", P1, W, run=ok_run, head=lambda repo: P2, others=bad_others, work=W)
t("could not measure: four_sdks.json not the pinned one is exit 1", code == 1 and "pinned" in res["problems"][0])

# main(): the inputs are checked before anything is fetched.
saved = C.measure
C.measure = lambda *a, **k: (_ for _ in ()).throw(AssertionError("measured"))
buf = io.StringIO()
with redirect_stdout(buf):
    r1 = C.main(["--sdk", "python", "--commit", "b" * 39, "--out", W])
    r2 = C.main(["--check-inputs", "--sdk", "go", "--commit", "b" * 40])
    r3 = C.main(["--sdk", "rust", "--commit", "b" * 40, "--out", W])
C.measure = saved
t("main: bad inputs exit 2 with could not measure, good ones checked without measuring",
  (r1, r2, r3) == (2, 0, 2) and buf.getvalue().count("could not measure") == 2)

# The workflow checks the inputs before fetch_hs.py has run, so candidate.py alone, with none of the board's files beside
# it, must answer (2026-12-23: the first run stopped here, because the import of run_board.py reads fetched files).
alone = os.path.join(W, "alone")
os.makedirs(alone)
shutil.copy(os.path.join(HERE, "candidate.py"), alone)
runs = [subprocess.run([sys.executable, "-I", os.path.join(alone, "candidate.py"), "--check-inputs", "--sdk", s, "--commit", c],
                       capture_output=True, text=True, timeout=60, encoding="utf-8") for s, c in (("python", "b" * 40), ("python", "b" * 39), ("rust", "b" * 40))]
t("the inputs are checked with nothing fetched: candidate.py on its own answers 0, 2, 2",
  [r.returncode for r in runs] == [0, 2, 2] and runs[0].stdout == "inputs: python %s\n" % ("b" * 40) and not runs[0].stderr)

# run_board.py itself, with a stand-in for the SDK: the tape and board candidate.py reads are the ones it writes.
standin = os.path.join(W, "standin.py")
with open(standin, "w", encoding="utf-8", newline="\n") as f:
    f.write("import json, os, sys\nans = json.load(open(sys.argv[1]))\ng = sys.argv[2]\n"
            "res = [{'id': n[:-5], 'admitted': ans[n[:-5]] == 'admitted'} for n in sorted(os.listdir(g)) if n.endswith('.json')]\n"
            "print(json.dumps({'implementation': 'stand-in', 'results': res, 'called': {'card': 'stand-in'}}))\n")
ansf = os.path.join(W, "answers.json")
json.dump(answers_under("go"), open(ansf, "w", encoding="utf-8", newline="\n"))
s = C.row_spec(SPEC, "go", P1)
for r in s["implementations"][0]["runs"]:
    r.pop("setup", None)
    r["cmd"] = [sys.executable, "-I", standin, ansf, [x for x in r["cmd"] if "/vectors/a2a-card-sign-v01/s" in x][0]]
    r["cwd"] = "@impl"
local = os.path.join(W, "checkout")
os.makedirs(local, exist_ok=True)
tape, board = C.run_board(s, W, "real", extra=["--local", "a2aproject-a2a-go=" + local])
m = C.answers_from(tape, board, s)
t("run_board.py: the tape and board it writes are read, every card answered, the only problem the stand-in's commit (%s)"
  % (m["problems"][:2],), m["cards"] == answers_under("go") and len(m["problems"]) == 1 and "ran commit" in m["problems"][0]
  and m["called"] == {"card": "stand-in"})
t("run_board.py: the board run with the stand-in scored all six groups as the board does",
  sum(1 for r in board["runs"] if r.get("passed")) == 6 and len(board["runs"]) == 6)

# The adapter writes what it called.
sys.path.insert(0, os.path.join(HERE, "adapters"))
import a2a_sdk_card as AD  # noqa: E402


class _Sig:
    class SignatureVerificationError(Exception):
        pass

    @staticmethod
    def create_signature_verifier(provide, algs):
        return lambda card: None

    @staticmethod
    def _canonicalize_agent_card(card):
        return "{}"


g = os.path.join(RB.A2A_CARD_DIR, "s0-control")
r1 = AD.report(g, [], lambda d, c: d, dict, _Sig, None, called={"card": "x"})
r2 = AD.report(g, [], lambda d, c: d, dict, _Sig, None)
t("adapter: the report says what was called when told, and nothing new otherwise",
  r1.get("called") == {"card": "x"} and "called" not in r2 and len(r1["results"]) == 5)

# The workflow.
wf = open(os.path.join(RB.ROOT, ".github", "workflows", "tsunagi-candidate.yml"), encoding="utf-8").read()
runs = "\n".join(re.findall(r"run: \|?\n?((?:.*\n)+?)(?=\s+- (?:name|uses):|\Z)", wf))
t("workflow: started by hand only, with sdk (the four) and commit", re.search(r"^on:\n  workflow_dispatch:\n", wf, re.M) is not None
  and "pull_request" not in wf.split("\npermissions:")[0] and "schedule" not in wf.split("\npermissions:")[0]
  and re.search(r"options: \[python, js, go, dotnet\]", wf) is not None)
t("workflow: a read-only token, no secret, no write", re.search(r"^permissions:\n  contents: read\n", wf, re.M) is not None
  and "secrets." not in wf and "write" not in re.sub(r"#.*", "", wf) and "persist-credentials: false" in wf)
t("workflow: the inputs reach a shell only through env", "${{ inputs." not in runs and wf.count("${{ inputs.sdk }}") == 2
  and wf.count("${{ inputs.commit }}") == 2)
t("workflow: the inputs are checked before anything is fetched",
  wf.index("--check-inputs") < wf.index("fetch_hs.py") < wf.index("--out"))
t("workflow: every action pinned by sha", all(re.fullmatch(r"[0-9a-f]{40}", u.split("@")[1]) for u in re.findall(r"uses: (\S+)", wf)))
t("workflow: no cache restored", "cache: false" in wf and "package-manager-cache: false" in wf)

shutil.rmtree(W, ignore_errors=True)
print("%d failed: %s" % (len(FAILED), "; ".join(FAILED)) if FAILED else "ALL PASS")
sys.exit(1 if FAILED else 0)
