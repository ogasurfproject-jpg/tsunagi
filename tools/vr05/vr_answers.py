"""Answer the cases of the verdict record test vectors with vr_read_05.py, and write the answers in the form their author
publishes commitments in ("vectors-answer-commitment/1", tools/answer_seal.py of the vectors' repository).

    python3 -I -B vr_answers.py make OUT.json [--source CHECKOUT]
    python3 -I -B vr_answers.py check [--source CHECKOUT]      answers_61c4828.json is what the reader answers, byte for byte

Without --source the vectors' repository is fetched from github.com at the commit below. Only the checker's inputs reach the
reader: a member that says anything about an answer, or describes the case, is left out, and a member this file does not
know stops it. From answer_commitment it takes the list of fields and nothing else. The one held implementation
(held/impl/at_least-1.0.0.py, 442 bytes) runs as a process of its own; nothing else of that repository runs."""
import glob
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "https://github.com/diggertydog/verdict-record-test-vectors.git"
COMMIT = "61c4828c7bb01fb58f8dbf0e609ee8732ffc96df"
ANSWERS = os.path.join(HERE, "answers_61c4828.json")
SETS = ("[a-h][0-9][0-9]-*.json", "proposals/p[0-9][0-9]-*.json", "blind/z[0-9][0-9][0-9].json",
        "contributions/ws-numeric-boundary-05/vectors/ws-num-*.json")
INPUTS = {"record_b64", "record_sha256", "evidence_items", "upper_time_bound", "policy", "policy_sha256", "hold"}
LEFT_OUT = {"name", "section", "description", "decided_by", "depends_on_interpretation", "duties", "credit", "answer_commitment",
            "open_question", "proposal", "proposed", "status", "evidence_fetch"}
FIELDS = ["state", "named", "steps"]


def reader():
    spec = importlib.util.spec_from_file_location("vr_read_05", os.path.join(HERE, "vr_read_05.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def fetch(into):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", **({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "false"} if os.name == "nt" else {}))   # Windows: Git for Windows has core.autocrlf=true; the bytes fetched must be the committed ones
    for cmd in (["git", "init", "-q", into], ["git", "-C", into, "fetch", "-q", "--depth", "1", REPO, COMMIT],
                ["git", "-C", into, "-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD"]):
        subprocess.run(cmd, check=True, timeout=300, env=env)
    return into


def answers(source):
    """The answers file as bytes."""
    r, out, files = reader(), {}, []
    for pattern in SETS:
        files += sorted(glob.glob(os.path.join(source, *pattern.split("/"))))
    for f in files:
        with open(f, encoding="utf-8") as g:
            v = json.load(g)
        if v.keys() - INPUTS - LEFT_OUT:
            sys.exit("%s: a member this file does not know: %s" % (f, sorted(v.keys() - INPUTS - LEFT_OUT)))
        got = r.read_vector({k: v[k] for k in v if k in INPUTS}, os.path.join(source, "held", "impl"))
        fields = (v.get("answer_commitment") or {}).get("fields") or FIELDS
        out[v["name"]] = {k: got[k] for k in fields}
    doc = {"v": "vectors-answer-commitment/1", "checker": "vr_read_05.py (ogasurfproject-jpg/tsunagi, tools/vr05)",
           "vectors": COMMIT, "answers": out, "not_run": {}}
    return (json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")


def main(argv):
    source = None
    if "--source" in argv:
        i = argv.index("--source")
        source, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    if argv[1:2] not in (["make"], ["check"]) or len(argv) != (3 if argv[1] == "make" else 2):
        sys.exit(__doc__.split("\n\n")[1])
    with tempfile.TemporaryDirectory() as tmp:
        data = answers(source or fetch(os.path.join(tmp, "vectors")))
    n = len(json.loads(data)["answers"])
    if argv[1] == "make":
        with open(argv[2], "wb") as f:
            f.write(data)
        print("%d answers written" % n)
        return 0
    with open(ANSWERS, "rb") as f:
        same = f.read() == data
    print("%s: %d answers at %s" % ("the same bytes" if same else "DIFFERS from answers_61c4828.json", n, COMMIT[:7]))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
