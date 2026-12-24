"""The verdict record corpus on the TSUNAGI board (parse "batch_vr_referee"): the test vectors of
draft-wright-verdict-record, by Sencor AI, S.L. (diggertydog/verdict-record-test-vectors, Revised BSD Licence).

The vectors' author names the set to follow: the newest tag named draft-wright-verdict-record-NN. The row reads the tag
pinned below. The corpus is not kept in this repository: in each run the board takes the author's repository at the
pinned commit (git fetch of that one commit, or the directory TSUNAGI_VR_SOURCE names, a checkout of it), builds the
corpus in memory and uses it only when its sha256 is the one pinned below. Kept here: the pin only (repository, tag,
commit, the corpus's sha256). The corpus holds, for each vector file at the top of the repository (name like
a01-baseline-released.json), the checker's inputs and the expected state, steps and named step.

The batch (@in) is a JSON array [{"name", "vector"}]; each vector holds only the checker's inputs (record_b64,
record_sha256, evidence_items, upper_time_bound, policy, policy_sha256, hold, evidence_fetch), nothing about the answer.
The answer file (@out) is one JSON object keyed by case name; each value is {"state", "steps", "named"} or
{"error": "<why>"}. A case agrees when the state and the named step are the vector's, and the steps are too, except where
the vector gives no steps and does not say that no step runs (the README of the vectors: two readings give the same
state but different steps). A missing case, an error, an answer of another shape and an extra case count against the
implementation.

Known difference, kept on the board and not hidden: c03. Under the -03 vectors it expects a FAIL at step 2. Section 2.1
refuses before any step a record whose evidence sha256 is not lowercase hex; draft-wright-verdict-record-04, Appendix C,
says so and changes that answer. A reader that follows Section 2.1 names Section 2.1 on c03 and does not agree with the
-03 vectors there. The expected answers here are the author's, unchanged.

A newer tag: every run also lists the repository's tags. When one named draft-wright-verdict-record-NN is newer than the
pinned one, the row says so ("newer_tag") and still reads the pinned tag; expected answers are never changed silently.
When the tags cannot be read, the row says that instead ("tag_check").

What a pass shows: that this implementation, at this commit, gives the vectors' state, steps and named step on these
cases, offline once the corpus is built. Not that the draft's rules are right, nor anything about a record the vectors
do not hold.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORPORA = {"verdict-record-03-a867a23": 91}
PINS = {"verdict-record-03-a867a23": {
    "repo": "https://github.com/diggertydog/verdict-record-test-vectors.git",
    "tag": "draft-wright-verdict-record-03",
    "commit": "a867a23bbaf88df942f6c09f7e002b7ddda5814d",
    "corpus_sha256": "64df66e71892f6fba3f0cf1dbd74d4565dd0910a7afab8655d549f71f68bd1ff"}}
SOURCE_ENV = "TSUNAGI_VR_SOURCE"
SCHEMA = "hs-tsunagi-verdict-record-corpus-v1"
TAG_RE = re.compile(r"^draft-wright-verdict-record-(\d{2})$")
FILE_RE = re.compile(r"^[a-z]\d{2}-[a-z0-9-]+\.json$")
INPUTS = ("record_b64", "record_sha256", "evidence_items", "upper_time_bound", "policy", "policy_sha256", "hold",
          "evidence_fetch")
STATES = {"released", "held", "refused", "no verdict"}
STEP_WORDS = {"PASS", "FAIL", "NOT RUN"}
KNOWN = {"verdict-record-03-a867a23": {   # by the vector's id, the part of its name before the first hyphen
    "c03": {"answer": {"state": "refused", "named": "Section 2.1"},   # only this answer is the known difference
            "reason": "known difference: the -03 vectors expect a FAIL at step 2; Section 2.1 refuses a record whose "
                      "evidence sha256 is not lowercase hex before any step, and draft-wright-verdict-record-04 Appendix C "
                      "changes this answer. The expected answer here is the -03 one, unchanged."}}}


def _known(name, case, got):
    """The reason when this answer is the known difference for this case (and not just any other answer), else None."""
    kn = KNOWN.get(name, {}).get(case.split("-", 1)[0])
    if kn and got is not None and all(got.get(k) == v for k, v in kn["answer"].items()):
        return kn["reason"]
    return None


def _git(*args):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", *args], check=True, capture_output=True,
                          text=True, env=env, timeout=300).stdout.strip()


def corpus_bytes(src, name):
    """The corpus built from a checkout of the vectors at the pinned commit (canonical JSON, ASCII)."""
    pin = PINS[name]
    cases = []
    for fn in sorted(os.listdir(src)):
        if not FILE_RE.match(fn):
            continue
        with open(os.path.join(src, fn), "rb") as f:
            v = json.loads(f.read().decode("utf-8"))
        e = v.get("expected")
        if not isinstance(e, dict) or v.get("name") != fn[:-5]:
            raise ValueError("%s is not a vector of the expected form" % fn)
        want = {"state": e.get("state"), "steps": e.get("steps"), "named": e.get("named"),
                "no_step_runs": e.get("no_step_runs") is True}
        cases.append({"name": fn[:-5], "vector": {k: v[k] for k in INPUTS if k in v}, "want": want})
    doc = {"corpus": name, "schema": SCHEMA, "repository": pin["repo"], "tag": pin["tag"], "commit": pin["commit"],
           "licence": "Revised BSD Licence (README.md of the repository, Licence)", "cases": cases}
    return json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def build(name):
    """The corpus's bytes, built now from the author's repository at the pinned commit. ValueError when the source
    cannot be taken or the corpus is not the pinned one."""
    pin = PINS[name]
    with tempfile.TemporaryDirectory() as tmp:
        src = os.environ.get(SOURCE_ENV)
        if not src:
            src = os.path.join(tmp, "src")
            try:
                _git("init", "-q", src)
                _git("-C", src, "fetch", "-q", "--depth", "1", pin["repo"], pin["commit"])
                _git("-C", src, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
                head = _git("-C", src, "rev-parse", "HEAD")
            except (OSError, subprocess.SubprocessError) as e:
                raise ValueError("the author's repository could not be taken at %s: %s" % (pin["commit"][:8],
                                                                                         type(e).__name__))
            if head != pin["commit"]:
                raise ValueError("the fetched commit is %s, not the pinned %s" % (head[:8], pin["commit"][:8]))
        try:
            data = corpus_bytes(src, name)
        except (OSError, ValueError, KeyError, UnicodeDecodeError) as e:
            raise ValueError("the corpus could not be built from the source: %s" % str(e)[:160])
    if hashlib.sha256(data).hexdigest() != pin["corpus_sha256"]:
        raise ValueError("the corpus built from the source does not match its pinned sha256")
    return data


def newer_tag(name, ls_remote=None):
    """(a newer tag's name or None, None) when the repository's tags could be read, else (None, why)."""
    pin = PINS[name]
    try:
        out = ls_remote if ls_remote is not None else _git("ls-remote", "--tags", pin["repo"])
    except (OSError, subprocess.SubprocessError) as e:
        return None, "the repository's tags could not be read: %s" % type(e).__name__
    have = int(TAG_RE.match(pin["tag"]).group(1))
    best = None
    for line in out.splitlines():
        ref = line.split("\t", 1)[-1].strip()
        if ref.endswith("^{}") or not ref.startswith("refs/tags/"):
            continue
        m = TAG_RE.match(ref[len("refs/tags/"):])
        if m and int(m.group(1)) > have and (best is None or int(m.group(1)) > int(TAG_RE.match(best).group(1))):
            best = ref[len("refs/tags/"):]
    return best, None


def tag_note(name, ls_remote=None):
    """What the row says about the tags: {"newer_tag": ...} when a newer draft's tag exists, {"tag_check": ...} when the
    tags could not be read, {} when the pinned tag is the newest."""
    t, why = newer_tag(name, ls_remote)
    if why:
        return {"tag_check": why}
    if t:
        return {"newer_tag": "%s exists; this row still reads %s (%s), whose expected answers are kept unchanged" % (
            t, PINS[name]["tag"], PINS[name]["commit"][:7])}
    return {}


_BUILT = {}


def read_pinned(name):
    if name not in _BUILT:
        _BUILT[name] = json.loads(build(name).decode("ascii"))
    return _BUILT[name]


def _steps_ok(s):
    return s is None or (isinstance(s, dict) and set(s) <= {"1", "2", "3"} and all(isinstance(x, str) and x in STEP_WORDS for x in s.values()))


def load(name):
    """(cases {name: want}, batch [{name, vector}]). The batch carries no answer."""
    C = read_pinned(name)
    if C.get("corpus") != name or C.get("schema") != SCHEMA or C.get("commit") != PINS[name]["commit"]:
        raise ValueError("the pinned file is not the corpus %s" % name)
    cases, batch = {}, []
    for c in C["cases"]:
        if c["name"] in cases:
            raise ValueError("%s names a case twice" % name)
        w = c["want"]
        if w.get("state") not in STATES or not _steps_ok(w.get("steps")) or set(c["vector"]) - set(INPUTS):
            raise ValueError("%s: case %s is malformed" % (name, c["name"]))
        base64.b64decode(c["vector"]["record_b64"], validate=True)
        cases[c["name"]] = w
        batch.append({"name": c["name"], "vector": c["vector"]})
    if len(cases) != CORPORA[name]:
        raise ValueError("%s holds %d cases, not %d" % (name, len(cases), CORPORA[name]))
    return cases, batch


def _answer(a):
    """(answer, None) for a well-formed answer, otherwise (None, what is wrong with it)."""
    if not isinstance(a, dict):
        return None, ("missing" if a is None else "not an answer object")
    if "error" in a:
        return None, "error: " + str(a["error"])[:160]
    if set(a) != {"state", "steps", "named"} or not isinstance(a["state"], str) or not _steps_ok(a["steps"]) \
            or not (a["named"] is None or isinstance(a["named"], str)):
        return None, "not {\"state\", \"steps\", \"named\"}"
    return a, None


def agrees(want, got):
    if got["state"] != want["state"] or got["named"] != want["named"]:
        return False
    if want["steps"] is None and not want["no_step_runs"]:
        return True   # the vectors give no steps where two readings give the same state
    return got["steps"] == want["steps"]


def _word(x):
    if x is None:
        return None
    steps = x.get("steps")
    s = "" if steps is None else " [%s]" % ", ".join("%s %s" % (k, steps[k]) for k in sorted(steps))
    return "%s, %s%s" % (x["state"], x["named"], s)


def score(name, cases, result, total):
    per, n = {}, 0
    ok_out = isinstance(result, dict)
    kd = []
    for k, want in cases.items():
        got, why = _answer(result.get(k) if ok_out else None)
        good = got is not None and agrees(want, got)
        n += good
        why_known = None if good else _known(name, k, got)
        if why_known:
            kd.append(k)
        e = {"ok": good, "result": _word(got), "reason": why_known, "want": _word(want)}
        if got is None:
            e["problem"] = why
        per[k] = e
    out = {"reproduced": n, "of": len(cases), "expected_total": total, "per_vector": per, "scored_by": "board"}
    if kd:
        out["known_differences"] = sorted(kd)
    extra = sorted(set(result) - set(cases))[:20] if ok_out else []
    if extra:
        out["extra_cases"] = extra
    if result is None:
        out["problem"] = "the implementation wrote no readable output file"
    elif not ok_out:
        out["problem"] = "the output file is not a JSON object keyed by case name"
    return out
