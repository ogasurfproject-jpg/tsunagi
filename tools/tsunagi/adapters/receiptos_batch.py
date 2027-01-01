"""The board's adapter for a repeated exercise whose author's program writes files (parse "batch_receiptos_referee").

  receiptos_batch.py setup <corpus.json>            in the row's checkout: a copy of the pinned folder, checked
  receiptos_batch.py setup <corpus.json> --from-tar <file>   the same from a tar of the folder (the offline test)
  receiptos_batch.py run <corpus.json> <in> <out>   the row's own check.py and audit.mjs over that copy

setup takes the folder named in the corpus (source.folder) at the pinned commit (source.commit) out of the row's own
checkout, fetching that one commit from origin if the checkout does not hold it, into .tsunagi-receiptos/. It refuses a
copy whose evaluators or nine canonical files are not the ones the corpus names: such a night is not checked.

run copies that folder to a new directory, lays the row's own check.py and audit.mjs (the files at source.folder in the
row's checkout: the pinned ones in the control row, the newest in the current row) over it, and runs
`python3 -I -B -S check.py --emit <new folder>` and then `node audit.mjs` there. It reads back, for each run, the sha256
and length of the three files check.py wrote, the check states, outcome, reasonCode and selectorInvoked of the
result.json it wrote, and what audit.mjs printed for the run and at its end. The answers go to <out>, keyed by run
(receiptos_corpus.py has the shape). It decides nothing: the board compares the answers with the corpus.
"""
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

PREP = ".tsunagi-receiptos"
TIMEOUT = 300
CAP = 1 << 20
FILE_NAMES = ("evidence.json", "receipt.json", "result.json")
EVALUATORS = ("check.py", "audit.mjs")
AUDIT_LINE = re.compile(r"^\s*(\S+)\s+([A-Z][A-Z_]*)\s+(\S+)\s*$")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def git(args, timeout=600):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1", **({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "false"} if os.name == "nt" else {}))   # Windows: Git for Windows has core.autocrlf=true; the bytes fetched must be the committed ones
    return subprocess.run(["git"] + args, capture_output=True, timeout=timeout, env=env)


def extract(tar_bytes, folder, dest):
    """Regular files and directories under folder only; anything else in the archive is refused."""
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as t:
        for m in t.getmembers():
            parts = m.name.split("/")
            if m.name.startswith("/") or ".." in parts or parts[0] != folder:
                raise ValueError("the archive holds %r, outside the folder" % m.name[:120])
            target = os.path.join(dest, *parts)
            if m.isdir():
                os.makedirs(target, exist_ok=True)
            elif m.isreg():
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(target, "xb") as f:
                    f.write(t.extractfile(m).read())
            elif m.type != tarfile.XGLTYPE and m.type != tarfile.XHDTYPE:   # pax headers carry no file
                raise ValueError("the folder holds %r, which is not a plain file" % m.name[:120])


def pinned_tar(pin, folder):
    """The folder at the pinned commit, as a tar, from the row's own checkout; the one commit is fetched from origin
    when the checkout does not hold it (the current row's checkout is the newest commit only)."""
    if git(["cat-file", "-e", pin + "^{commit}"]).returncode != 0:
        r = git(["fetch", "-q", "--depth", "1", "--no-tags", "origin", pin])
        if r.returncode != 0:
            sys.stderr.write(r.stderr.decode("utf-8", "replace")[-2000:])
            sys.exit("not checked: the pinned commit %s could not be fetched" % pin)
    r = git(["archive", "--format=tar", pin, "--", folder])
    if r.returncode != 0:
        sys.stderr.write(r.stderr.decode("utf-8", "replace")[-2000:])
        sys.exit("not checked: the folder %s is not at the pinned commit %s" % (folder, pin))
    return r.stdout


def setup(corpus, from_tar=None):
    src = corpus["source"]
    pin, folder = src["commit"], src["folder"]
    if not re.fullmatch(r"[0-9a-f]{40}", pin) or not re.fullmatch(r"[A-Za-z0-9._-]+", folder):
        sys.exit("the corpus names no full commit or no plain folder")
    if from_tar is None:
        data = pinned_tar(pin, folder)
    else:
        with open(from_tar, "rb") as f:
            data = f.read()
    if os.path.lexists(PREP):
        shutil.rmtree(PREP)
    os.makedirs(PREP)
    try:
        extract(data, folder, PREP)
    except (ValueError, tarfile.TarError) as e:
        sys.exit("not checked: %s" % e)
    base = os.path.join(PREP, folder)
    want = [(n, d) for n, d in src["evaluators"].items()]
    for c in corpus["cases"]:
        want += [("records/%s/%s" % (c["name"], f), v["sha256"]) for f, v in c["files"].items()]
    for rel, digest in want:
        p = os.path.join(base, *rel.split("/"))
        if not os.path.isfile(p) or os.path.islink(p) or sha(p) != digest:
            sys.exit("not checked: %s in the pinned folder is not the file the corpus names" % rel)
    print("pinned folder %s at %s copied and checked (%d files)" % (folder, pin, len(want)))


def find_key(obj, key, depth=0):
    """The first value of key in obj, looking at most three objects down."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        if depth < 3:
            for v in obj.values():
                got = find_key(v, key, depth + 1)
                if got is not None:
                    return got
    return None


def states(checks):
    """{check name: state} from either {name: state}, {name: {state}} or [{name, state}]."""
    out = {}
    items = checks.items() if isinstance(checks, dict) else (
        [(c.get("name") or c.get("check") or c.get("id"), c) for c in checks if isinstance(c, dict)] if isinstance(checks, list) else [])
    for k, v in items:
        if isinstance(v, dict):
            v = v.get("state") or v.get("status") or v.get("result")
        if isinstance(k, str) and isinstance(v, str):
            out[k] = v
    return out


def read_json(path):
    try:
        if os.path.islink(path) or os.path.getsize(path) > CAP:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def emitted(emit, run, name):
    for p in (os.path.join(emit, "records", run, name), os.path.join(emit, run, name)):
        if os.path.isfile(p) and not os.path.islink(p):
            return p
    return None


def run(corpus, out_path):
    folder = corpus["source"]["folder"]
    runs = [c["name"] for c in corpus["cases"]]
    pinned = os.path.join(PREP, folder)

    def all_error(why):
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({r: {"error": why} for r in runs}, f)
        print(why, file=sys.stderr)
    if not os.path.isdir(pinned):
        return all_error("not checked: the pinned folder was not prepared (setup did not run)")
    mine = {}
    for e in EVALUATORS:
        p = os.path.join(folder, e)
        if not os.path.isfile(p) or os.path.islink(p):
            return all_error("%s is not at %s/%s in this commit" % (e, folder, e))
        mine[e] = sha(p)
    print("evaluators of this commit: " + ", ".join("%s %s" % kv for kv in mine.items()), file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="tsunagi-receiptos-") as t:
        work, emit = os.path.join(t, "work"), os.path.join(t, "emit")
        shutil.copytree(pinned, work, symlinks=True)
        for e in EVALUATORS:
            shutil.copyfile(os.path.join(folder, e), os.path.join(work, e))
        exits, said = {}, {}
        for e, argv in (("check.py", [sys.executable, "-I", "-B", "-S", "check.py", "--emit", emit]),
                        ("audit.mjs", ["node", "audit.mjs"])):
            try:
                p = subprocess.run(argv, cwd=work, capture_output=True, timeout=TIMEOUT, text=True, errors="replace", encoding="utf-8")
                exits[e], said[e] = p.returncode, p.stdout
                if p.returncode != 0:
                    print("%s exited %d: %s" % (e, p.returncode, (p.stderr or p.stdout)[-600:]), file=sys.stderr)
            except subprocess.TimeoutExpired:
                exits[e], said[e] = 124, ""
            except FileNotFoundError:
                exits[e], said[e] = 127, ""
        lines = said["audit.mjs"].splitlines()
        per_run = {}
        for ln in lines:
            m = AUDIT_LINE.match(ln)
            if m:
                k = re.search(r"(\d+)$", m.group(1))
                if k:
                    per_run.setdefault(k.group(1).zfill(2), (m.group(2), m.group(3)))
        summary = next((ln.strip() for ln in reversed(lines) if "canonical files" in ln), None)
        answers = {}
        for r in runs:
            files = {}
            for f in FILE_NAMES:
                p = emitted(emit, r, f)
                if p and os.path.getsize(p) <= CAP:
                    files[f] = {"sha256": sha(p), "bytes": os.path.getsize(p)}
            res = read_json(emitted(emit, r, "result.json") or os.devnull) or {}
            rec = read_json(emitted(emit, r, "receipt.json") or os.devnull) or {}
            digest = find_key(rec, "resultDigest")
            a = per_run.get(r)
            answers[r] = {"files": files, "checks": states(find_key(res, "checks")),
                          "outcome": find_key(res, "outcome"), "reasonCode": find_key(res, "reasonCode"),
                          "selectorInvoked": find_key(res, "selectorInvoked"),
                          "audit": {"outcome": a[0] if a else None,
                                    "result_digest_matches": (a[1] == digest) if a and isinstance(digest, str) else None},
                          "audit_summary": summary, "evaluator": dict(mine), "exits": dict(exits)}
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(answers, f)


def main(argv):
    if argv[:1] == ["setup"] and (len(argv) == 2 or (len(argv) == 4 and argv[2] == "--from-tar")):
        with open(argv[1], encoding="utf-8") as f:
            setup(json.load(f), argv[3] if len(argv) == 4 else None)
        return 0
    if len(argv) == 4 and argv[0] == "run":
        with open(argv[1], encoding="utf-8") as f:
            corpus = json.load(f)
        run(corpus, argv[3])
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
