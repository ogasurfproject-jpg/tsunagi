#!/usr/bin/env python3
"""TSUNAGI re-derivation on your own machine: make one night's board again with Docker (or podman), without GitHub
Actions, an account or a token, and compare its board core with the night's (tools/tsunagi/REDERIVE.md, "Without
GitHub: on your own machine").

  rederive_local.py gather --board-commit C --dir DIR [--jobs N]     needs the network
      Takes this repository at three commits (the night's board, the board's repository_commit, and the commit this
      script is at), names what the night ran from its board alone (rederive.py plan), builds one container image with
      the toolchains the nightly row jobs had (rederive_local.Dockerfile, pinned by digest and sha256) and this
      repository at the night's repository_commit, then for each row: clones it at the commit the night ran and runs
      only its setup steps (pip, npm, go, dotnet), in a container of its own. That container is kept as an image, and
      what each setup step answered is kept in DIR. It also fetches the commits the scoring reads files from. DIR then
      holds everything step 2 needs; manifest.json names each piece by commit, sha256 and image id.
  rederive_local.py run --dir DIR [--jobs N] [--cases own|night|none]   needs no network, and checks that it has none
      For each row, a container from its gathered image with --network none runs the row's commands and writes its
      record (run_board.py --record) to its own output; setup steps are answered from what gather kept, so nothing is
      installed again. Then a container in which no row's code is present scores the board from those records
      (tape_gate.py, run_board.py --replay) and compares its core with the night's (rederive.py verdict). It writes
      DIR/runs/<time>/tsunagi-rederivation.json (hs-tsunagi-rederivation-v1, canonical JSON) and prints
        rederived <night> <core made again> <verdict>
      Run it as many times as you like, with the network cut: everything it reads is in DIR and in the local images.
      Each run also draws a seed of its own, on your machine, and makes fresh cases from it (fresh_cases.py at the night's
      repository_commit): cases that did not exist before your run and that nobody else has seen. The rows are handed the
      cases, not the seed, and the last line says how many answers were right. --cases night hands them the night's own
      cases again instead, and says whether every row answers as it did; --cases none hands them none. A night from before
      the board had fresh cases has none to make.
  rederive_local.py save --dir DIR / load --dir DIR                  keep the images as files in DIR, and load them back

Every row runs in a container with no capability (--cap-drop ALL, no-new-privileges), as an unprivileged user, with no
secret, none of your home directory, limits on memory, processes and time, and the board's own files read only.
The result carries no Sigstore attestation: it is for your own eyes, and the board's "Re-derived by" list never shows it.
The ledger row, OCTA's row and the differential are not run (they are outside the board core), as in tsunagi-rederive.yml.

Inside a container this file is run with one of inside-gather, inside-cases, inside-run, inside-score (never by hand).
Standard library only.
"""
import argparse, ast, base64, gzip, hashlib, importlib.util, json, os, re, secrets, shutil, socket, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.abspath(os.path.join(HERE, "..", ".."))
REPO_URL = "https://github.com/ogasurfproject-jpg/tsunagi.git"
HEX40 = re.compile(r"[0-9a-f]{40}")
HEX64 = re.compile(r"[0-9a-f]{64}")
SAFE_ID = re.compile(r"[A-Za-z0-9._-]{1,120}")
MANIFEST_SCHEMA = "hs-tsunagi-local-gather-v1"
SETUP_SCHEMA = "hs-tsunagi-local-setup-v1"
LOCAL_SCHEMA = "hs-tsunagi-local-run-v1"
DOCKERFILE = os.path.join(HERE, "rederive_local.Dockerfile")
# inside every container
C_MADE = "/opt/tsunagi/made"          # this repository at the night's repository_commit (in the image)
C_SELF = "/opt/tsunagi/rederive_local.py"
C_EXT = "/work/ext"                    # where rows are cloned (in the row's image, after gather)
C_PLAN = "/in/plan"                    # read only
C_FETCH = "/in/fetch"                  # read only
C_SETUP = "/in/setup.json"             # read only
C_RUNS = "/in/runs"                    # read only: the rows' logs and jobs.tsv (the scoring container)
C_NIGHT = "/in/night/board.json"       # read only
C_TOOLS = "/in/tools"                  # read only: this checkout (rederive.py verdict)
C_CASES = "/in/cases.xz"               # read only: this run's fresh cases, without their answers (the rows' containers)
C_SEED = "/in/seed"                    # read only: what they are made from (the container that makes them, and the scoring one)
C_OUT = "/out"                         # the scoring container's only writable mount, and that of the one that makes the cases
USER = "1000:1000"
ROW_LIMITS = ["--memory", "6g", "--memory-swap", "6g", "--pids-limit", "4096", "--cpus", "4"]
ROW_SECONDS = 60 * 60                  # the nightly row job's timeout-minutes
SCORE_SECONDS = 60 * 60
GATHER_MARK = "TSUNAGI_LOCAL_SETUP"
NOT_GATHERED = "not run while gathering: only setup steps run then"
PROBE = ("1.1.1.1", 443)


def say(msg):
    print("rederive_local: " + msg, file=sys.stderr, flush=True)


class Stop(Exception):
    """Something gathered is missing or is not what manifest.json names: nothing more runs."""


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def canonical(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def git(*args, cwd=None, timeout=900):
    p = subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "core.symlinks=false", *args], cwd=cwd,
                       capture_output=True, text=True, timeout=timeout,
                       env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1",
                                 **({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "false"} if os.name == "nt" else {})), encoding="utf-8")   # Windows: Git for Windows has core.autocrlf=true; the bytes fetched must be the committed ones
    if p.returncode != 0:
        raise Stop("git %s: %s" % (" ".join(args[:3]), (p.stderr or p.stdout).strip()[-300:]))
    return p.stdout.strip()


def head_of(path):
    try:
        return git("-C", path, "rev-parse", "HEAD", timeout=60)
    except Stop:
        return None


def take_commit(url, dest, commit):
    """Exactly one commit of a repository, checked out detached; HEAD must be that commit."""
    if not HEX40.fullmatch(commit or ""):
        raise Stop("not a full 40 hex commit: %r" % commit)
    if os.path.isdir(os.path.join(dest, ".git")) and head_of(dest) == commit:
        return
    if os.path.exists(dest):
        shutil.rmtree(dest)
    git("init", "-q", dest)
    git("-C", dest, "fetch", "-q", "--depth", "1", "--no-tags", url, commit)
    git("-C", dest, "checkout", "-q", "--detach", commit)
    if head_of(dest) != commit:
        raise Stop("the fetched commit is not %s" % commit)


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---- inside a container ---------------------------------------------------------------------------------------------
# run_board.py at the night's repository_commit is the night's referee and is never changed: these wrap it from outside,
# by replacing a few of its functions before its main() runs.

def network_reachable():
    """True when this container can open a connection outside, or resolve a name."""
    try:
        socket.create_connection(PROBE, timeout=5).close()
        return True
    except OSError:
        pass
    try:
        socket.getaddrinfo("github.com", 443)
        return True
    except OSError:
        return False


def _fetched(fetch_dir):
    """{(url, commit): path} of what gather fetched for the scoring and the corpora built from authors' repositories."""
    index = os.path.join(fetch_dir, "index.json")
    if not os.path.isfile(index):
        return {}, {}
    idx = json.load(open(index, encoding="utf-8"))
    commits = {(e["url"], e["commit"]): os.path.join(fetch_dir, e["dir"]) for e in idx.get("commits", [])}
    return commits, idx.get("ls_remote", {})


def patch_offline(rb, fetch_dir):
    """What run_board would take from the network, answered from what gather fetched: a commit's files for scoring
    (fetch_commit), the corpora built from an author's repository at a pinned commit (MHW-0, verdict record), and the
    tags of the verdict record repository (read once, by gather)."""
    commits, ls_remote = _fetched(fetch_dir)
    orig_fetch = rb.fetch_commit

    def fetch_commit(repo, dest, commit, timeout=600):
        src = commits.get((repo, commit))
        if src is None:
            return False, "gather did not fetch %s at %s" % (repo, (commit or "")[:12])
        return orig_fetch(("file:///" + src.replace("\\", "/") if os.name == "nt" else "file://" + src), dest, commit, timeout)
    rb.fetch_commit = fetch_commit
    for mod_name, env in (("MHW", "TSUNAGI_MHW_SOURCE"), ("VR", "TSUNAGI_VR_SOURCE")):
        mod = getattr(rb, mod_name, None)
        if mod is None:
            continue
        have = {c: commits[(pin["repo"], c)] for pin in mod.PINS.values() for c in (pin["commit"], pin.get("reveal_commit"))
                if (pin["repo"], c) in commits}
        if len(have) == 1:
            os.environ[env] = next(iter(have.values()))
        elif have:   # one "commit=directory" to a line, which vr_corpus.py reads
            os.environ[env] = "\n".join("%s=%s" % kv for kv in sorted(have.items()))
    vr = getattr(rb, "VR", None)
    if vr is not None:
        orig_note = vr.tag_note

        def tag_note(name, ls_remote_text=None):
            text = ls_remote.get(vr.PINS[name]["repo"])
            if text is None:
                return orig_note(name, None)
            return orig_note(name, text)
        vr.tag_note = tag_note


def test_spec():
    """Only rederive_local_test.py sets this: rows of its own instead of the registry at the night's commit."""
    p = os.environ.get("TSUNAGI_LOCAL_TEST_SPEC")
    return ["--implementations", p] if p else []


def inside_gather(a):
    """Clone the row at the night's commit and run its setup steps, nothing else; print what each step answered."""
    rb = load_module(os.path.join(C_MADE, "tools", "tsunagi", "run_board.py"), "run_board")
    answers = {}
    dummy = {"cmd": [1, "", NOT_GATHERED, 0.0], "crosswalk": [1, "", NOT_GATHERED, 0.0, None],
             "batch": [1, None, 0.0, NOT_GATHERED], "diff": [1, None, 0.0, NOT_GATHERED]}

    def outside(iid, key, fn):
        kind = key.split("|", 1)[0]
        if kind == "setup":
            val = list(fn())
            answers[key] = val
            return val
        return list(dummy[kind])
    rb.outside = outside
    out = tempfile.mkdtemp(prefix="gather-")
    sys.argv = ["run_board.py", "--only", a.id, "--heads", os.path.join(C_PLAN, "heads.json"), "--no-ledger-vlc",
                "--no-differential", "--no-octa-vlc", "--ext-dir", C_EXT, "--out", out] + test_spec()
    rb.main()
    board = json.load(open(os.path.join(out, "board.json"), encoding="utf-8"))
    info = (board.get("implementations") or {}).get(a.id) or {}
    rec = {"schema": SETUP_SCHEMA, "implementation": a.id, "repository_commit": head_of(C_MADE),
           "head": {"commit": info.get("commit"), "clone_error": info.get("clone_error")}, "steps": answers}
    raw = (json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    b64 = base64.b64encode(gzip.compress(raw, 9, mtime=0)).decode("ascii")
    print("%s %s %s %s" % (GATHER_MARK, a.id, hashlib.sha256(raw).hexdigest(), b64), flush=True)
    return 0


def inside_cases(a):
    """Make this run's fresh cases from the seed, with the night's own fresh_cases.py; write the cases alone. No row's code is
    in this container, and no row's container is given the seed."""
    fresh = load_module(os.path.join(C_MADE, "tools", "tsunagi", "fresh_cases.py"), "fresh_cases")
    seed = open(C_SEED, encoding="ascii").read().strip()
    made = {corpus: fresh.make(corpus, seed)[:2] for corpus in fresh.CORPORA}
    with open(os.path.join(C_OUT, "cases.xz"), "wb") as f:
        f.write(fresh.batch_bytes({corpus: batch for corpus, (_, batch) in made.items()}))
    print("TSUNAGI_LOCAL_CASES %d %d" % (sum(len(answers) for answers, _ in made.values()), len(made)), flush=True)
    return 0


def inside_run(a):
    """Run the row's commands with no network, setup steps answered from gather, and print its record (the tape)."""
    if network_reachable():
        print("TSUNAGI_LOCAL_NETWORK reachable", flush=True)
        say("this container can reach the network: the run stage must have none (docker run --network none)")
        return 3
    print("TSUNAGI_LOCAL_NETWORK none", flush=True)
    setup = json.load(open(C_SETUP, encoding="utf-8"))
    if setup.get("schema") != SETUP_SCHEMA or setup.get("implementation") != a.id:
        say("the gathered setup record is not this row's")
        return 3
    heads = json.load(open(os.path.join(C_PLAN, "heads.json"), encoding="utf-8"))
    want = heads.get(a.id)
    if isinstance(want, str) and not setup["head"].get("clone_error"):
        have = head_of(os.path.join(C_EXT, a.id))
        if have != want:
            say("the gathered clone of %s is at %s, not %s, the commit the night ran" % (a.id, have, want))
            return 3
    rb = load_module(os.path.join(C_MADE, "tools", "tsunagi", "run_board.py"), "run_board")
    patch_offline(rb, C_FETCH)
    orig_outside, orig_clone = rb.outside, rb.clone
    missing = []

    def outside(iid, key, fn):
        if key.split("|", 1)[0] == "setup" and rb.TAPE_MODE == "record":
            if key not in setup["steps"]:
                missing.append(key)
                raise SystemExit(4)
            val = list(setup["steps"][key])
            rb.RECORDING["steps"][key] = val
            return val
        return orig_outside(iid, key, fn)

    def clone(repo, dest, pin=None, what="pinned commit"):
        if os.path.isdir(os.path.join(dest, ".git")) and (not pin or head_of(dest) == pin):
            return True, ""
        if os.path.basename(dest) == a.id and setup["head"].get("clone_error"):
            return False, setup["head"]["clone_error"]
        return False, "gather did not keep a clone of %s at %s" % (repo, (pin or "its head")[:12])
    rb.outside, rb.clone = outside, clone
    out = tempfile.mkdtemp(prefix="run-")
    sys.argv = ["run_board.py", "--record", os.path.join(out, "tape.json"), "--only", a.id,
                "--heads", os.path.join(C_PLAN, "heads.json"), "--no-ledger-vlc", "--no-differential", "--no-octa-vlc",
                "--ext-dir", C_EXT, "--out", os.path.join(out, "board")] + (["--fresh-batches", C_CASES] if a.cases else []) + test_spec()
    try:
        rb.main()
    except SystemExit:
        if missing:
            print("TSUNAGI_LOCAL_MISSING %s %s" % (a.id, missing[0]), flush=True)
            return 4
        raise
    return 0


def inside_score(a):
    """No row's code is in this container. Gate the records, score the board from them, compare with the night."""
    if network_reachable():
        print("TSUNAGI_LOCAL_NETWORK reachable", flush=True)
        return 3
    print("TSUNAGI_LOCAL_NETWORK none", flush=True)
    work = tempfile.mkdtemp(prefix="score-")
    tsu = os.path.join(C_MADE, "tools", "tsunagi")
    subprocess.run([sys.executable, os.path.join(tsu, "tape_gate.py"), "--ids", os.path.join(C_PLAN, "ids.json"),
                    "--jobs", os.path.join(C_RUNS, "jobs.tsv"), "--logs", os.path.join(C_RUNS, "logs"),
                    "--out", os.path.join(work, "tapes"), "--min-share", "0.5"], check=True)
    rb = load_module(os.path.join(tsu, "run_board.py"), "run_board")
    patch_offline(rb, C_FETCH)
    out = os.path.join(C_OUT, "board-out")
    sys.argv = ["run_board.py", "--replay", os.path.join(work, "tapes"), "--heads", os.path.join(C_PLAN, "heads.json"),
                "--no-ledger-vlc", "--no-differential", "--ext-dir", os.path.join(work, "ext"), "--out", out] \
        + (["--fresh-seed", open(C_SEED, encoding="ascii").read().strip()] if a.cases else []) + test_spec()
    rb.main()
    sys.stdout.flush()
    p = subprocess.run([sys.executable, "-I", os.path.join(C_TOOLS, "tools", "tsunagi", "rederive.py"), "verdict",
                        "--board", C_NIGHT, "--rederived", os.path.join(out, "board.json"),
                        "--board-commit", a.board_commit, "--tools-commit", a.tools_commit,
                        "--result", os.path.join(C_OUT, "tsunagi-rederivation.json"),
                        "--out", os.path.join(C_OUT, "rederivation.pretty.json"), "--summary", os.path.join(C_OUT, "summary.md")])
    return p.returncode


# ---- on your machine ------------------------------------------------------------------------------------------------

class Engine:
    def __init__(self, name):
        self.name = name

    def __call__(self, *args, timeout=None, capture=True, stdout=None):
        argv = [self.name, *args]
        if stdout is not None:
            return subprocess.run(argv, stdout=stdout, stderr=subprocess.STDOUT, timeout=timeout)
        return subprocess.run(argv, capture_output=capture, text=True, timeout=timeout, encoding="utf-8")

    def ok(self, *args, timeout=None):
        p = self(*args, timeout=timeout)
        if p.returncode != 0:
            raise Stop("%s %s: %s" % (self.name, " ".join(args[:2]), (p.stderr or p.stdout).strip()[-400:]))
        return p.stdout.strip()

    def image_id(self, ref):
        p = self("image", "inspect", "--format", "{{.Id}}", ref)
        return p.stdout.strip() if p.returncode == 0 else None


def tools_commit(allow_dirty):
    c = head_of(TOOLS)
    if not c or not HEX40.fullmatch(c):
        raise Stop("this script must run from a git checkout of ogasurfproject-jpg/tsunagi")
    dirty = git("-C", TOOLS, "status", "--porcelain", "--untracked-files=no")
    if dirty and not allow_dirty:
        raise Stop("this checkout has changes that are not committed; the result names the commit it ran at")
    return c


def row_tag(night12, iid):
    return "tsunagi-local:%s-row-%s" % (night12, hashlib.sha256(iid.encode()).hexdigest()[:16])


def safe_args(user=USER):
    return ["--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", user, "--init"]


# Only the run stage's row containers are told they are offline. uv decides whether to rebuild an editable project from
# pyproject.toml's ctime, which every file of an image started again has new; it then asks the package index (when its
# copy is older than ten minutes) for the build tools, unless UV_OFFLINE says there is no network to ask.
ROW_ENV = ["-e", "UV_OFFLINE=1"]


def gather_argv(name, image, iid, plan):
    """The gather container of one row (network on, setup steps only)."""
    return ["run", "--name", name, *safe_args(), *ROW_LIMITS, "-v", "%s:%s:ro" % (plan, C_PLAN),
            image, "python3", "-I", C_SELF, "inside-gather", "--id", iid]


def cases_argv(image, seed, out):
    """The container that makes this run's fresh cases (no network, no row's code): it reads the seed and writes the cases."""
    return ["run", "--rm", "--network", "none", *safe_args(), "--memory", "2g", "--pids-limit", "256",
            "-v", "%s:%s:ro" % (seed, C_SEED), "-v", "%s:%s" % (out, C_OUT), image, "python3", "-I", C_SELF, "inside-cases"]


def run_argv(image, iid, plan, fetch, setup, cases=None):
    """The run container of one row (no network, setup answered from gather). cases: the file of this run's fresh cases, which
    holds neither their answers nor the seed."""
    return ["run", "--rm", "--network", "none", *safe_args(), *ROW_LIMITS, *ROW_ENV,
            "-v", "%s:%s:ro" % (plan, C_PLAN), "-v", "%s:%s:ro" % (fetch, C_FETCH), "-v", "%s:%s:ro" % (setup, C_SETUP),
            *(["-v", "%s:%s:ro" % (cases, C_CASES)] if cases else []),
            image, "python3", "-I", C_SELF, "inside-run", "--id", iid, *(["--cases"] if cases else [])]


def seed_for(which, board, made):
    """(the seed of this run's fresh cases, or None; why there is none). own: drawn here. night: the one the board names."""
    tsu = os.path.join(made, "tools", "tsunagi")
    if which == "none":
        return None, "not asked for"
    if not os.path.isfile(os.path.join(tsu, "fresh_cases.py")) or '"--fresh-batches"' not in open(os.path.join(tsu, "run_board.py"), encoding="utf-8").read():
        return None, "the board did not have them yet that night"
    if which == "own":
        return secrets.token_hex(32), None
    s = board
    for name in ("differential", "fresh", "seed"):
        s = s.get(name) if isinstance(s, dict) else None
    return (s, None) if isinstance(s, str) and HEX64.fullmatch(s) else (None, "the night's board names no seed")


def read_gather_line(log_path, iid):
    """The one setup record that the row's own gather container printed, checked by its sha256."""
    found = set()
    for line in open(log_path, encoding="utf-8", errors="replace").read().splitlines():
        parts = line.split(" ")
        if len(parts) == 4 and parts[0] == GATHER_MARK and parts[1] == iid:
            found.add((parts[2], parts[3]))
    if len(found) != 1:
        raise Stop("%s: its gather container printed %s setup record" % (iid, "no" if not found else "more than one"))
    sha, b64 = found.pop()
    raw = gzip.decompress(base64.b64decode(b64, validate=True))
    if hashlib.sha256(raw).hexdigest() != sha:
        raise Stop("%s: its setup record does not match the sha256 it printed" % iid)
    return raw


def corpus_pins(path):
    """(repo, commit) of each PINS entry of a corpus module, and of the commit that holds its reveal where it names one, read as
    data (ast), never imported."""
    if not os.path.isfile(path):
        return []
    for node in ast.parse(open(path, encoding="utf-8").read()).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "PINS" for t in node.targets):
            pins = ast.literal_eval(node.value)
            return [(p["repo"], p[k]) for p in pins.values() for k in ("commit", "reveal_commit") if HEX40.fullmatch(p.get(k) or "")]
    return []


def scoring_fetches(made, plan_heads):
    """(url, commit) of every repository the scoring or a corpus loader reads files from, at the commit the night ran."""
    spec = json.load(open(os.path.join(made, "tools", "tsunagi", "implementations.json"), encoding="utf-8"))
    want = []
    for impl in spec["implementations"]:
        if impl.get("repo") and any(r.get("upstream") or r.get("records") for r in impl["runs"]):
            c = impl.get("pin") or plan_heads.get(impl["id"])
            if isinstance(c, str) and HEX40.fullmatch(c):
                want.append((impl["repo"], c))
    pins, tags = [], []
    for name, path in (("MHW", "mhw_corpus.py"), ("VR", "vr_corpus.py")):
        for repo, commit in corpus_pins(os.path.join(made, "tools", "tsunagi", path)):
            pins.append((repo, commit))
            if name == "VR":
                tags.append(repo)
    return sorted(set(want + pins)), sorted(set(tags))


def cmd_gather(a, eng):
    t0 = time.time()
    tc = tools_commit(a.allow_dirty)
    d = os.path.abspath(a.dir)
    src = os.path.join(d, "src")
    os.makedirs(src, exist_ok=True)
    url = a.repo_url
    if not HEX40.fullmatch(a.board_commit):
        raise Stop("--board-commit is a full 40 hex commit")
    say("this repository at the night's board commit %s" % a.board_commit[:12])
    take_commit(url, os.path.join(src, "night"), a.board_commit)
    night_board = os.path.join(src, "night", "ops", "tsunagi", "board.json")
    board = json.load(open(night_board, encoding="utf-8"))
    rc = board.get("repository_commit")
    if board.get("schema") != "hs-tsunagi-board-v1" or not HEX40.fullmatch(rc or ""):
        raise Stop("the board at that commit is not a board this script can make again")
    say("at the board's repository_commit %s" % rc[:12])
    made = os.path.join(src, "made")
    take_commit(url, made, rc)
    rederive = load_module(os.path.join(TOOLS, "tools", "tsunagi", "rederive.py"), "tsunagi_rederive")
    ids, heads = rederive.plan(board, json.load(open(os.path.join(made, "tools", "tsunagi", "implementations.json"), encoding="utf-8")))
    plan = os.path.join(d, "plan")
    os.makedirs(plan, exist_ok=True)
    for name, obj in (("ids.json", ids), ("heads.json", heads)):
        with open(os.path.join(plan, name), "w", encoding="utf-8", newline="\n") as f:
            json.dump(obj, f, sort_keys=True)
    night12 = a.board_commit[:12]
    say("plan: night %s, %d rows, %d with a commit" % (rederive.night(board), len(ids), sum(1 for x in heads.values() if isinstance(x, str))))

    # the image: toolchains as the nightly row jobs had them, this repository at the night's commit, the HORIZON SHIELD
    # files at the night's hs_pin.json, and requirements/board.txt with hashes. No row's code is in it.
    ctx = os.path.join(d, "ctx")
    if os.path.exists(ctx):
        shutil.rmtree(ctx)
    os.makedirs(ctx)
    shutil.copytree(made, os.path.join(ctx, "made"), symlinks=True)
    shutil.copy2(__file__, os.path.join(ctx, "rederive_local.py"))
    made_tag = "tsunagi-local:%s-made" % night12
    say("building the image %s (toolchains, this repository at %s)" % (made_tag, rc[:12]))
    iidfile = os.path.join(d, "made.iid")
    p = eng("build", "--pull=false", "-f", DOCKERFILE, "-t", made_tag, "--platform", "linux/amd64", "--iidfile", iidfile, ctx,
            capture=False)
    if p.returncode != 0:
        raise Stop("the image could not be built")
    # every image is named by its id (content addressed) from here on; a tag is only a label for people
    made_id = open(iidfile, encoding="ascii").read().strip()
    if not re.fullmatch(r"(sha256:)?[0-9a-f]{64}", made_id) or eng.image_id(made_id) != made_id:
        raise Stop("the built image has no id the engine knows")

    fetch = os.path.join(d, "fetch")
    os.makedirs(fetch, exist_ok=True)
    wants, tag_repos = scoring_fetches(made, heads)
    entries = []
    for repo, commit in wants:
        sub = hashlib.sha256(("%s@%s" % (repo, commit)).encode()).hexdigest()[:16]
        say("for the scoring: %s at %s" % (repo, commit[:12]))
        try:
            take_commit(repo, os.path.join(fetch, sub), commit)
            entries.append({"url": repo, "commit": commit, "dir": sub})
        except Stop as e:
            say("could not fetch %s at %s: %s (the rows that read it will say so)" % (repo, commit[:12], e))
    ls_remote = {}
    for repo in tag_repos:
        try:
            ls_remote[repo] = git("ls-remote", "--tags", repo, timeout=120)
        except Stop as e:
            say("could not read the tags of %s: %s" % (repo, e))
    with open(os.path.join(fetch, "index.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"commits": entries, "ls_remote": ls_remote}, f, sort_keys=True, indent=1)
    os.chmod(fetch, 0o755)

    logs = os.path.join(d, "gather", "logs")
    setups = os.path.join(d, "gather", "setup")
    images = os.path.join(d, "gather", "image")
    for p_ in (logs, setups, images):
        os.makedirs(p_, exist_ok=True)

    def kept_image(iid):
        ip = os.path.join(images, iid + ".id")
        i = open(ip, encoding="ascii").read().strip() if os.path.isfile(ip) else None
        return i if i and eng.image_id(i) == i else None
    rows = {}

    def one(iid):
        tag = row_tag(night12, iid)
        sp = os.path.join(setups, iid + ".json")
        if os.path.isfile(sp) and kept_image(iid):
            return iid, None
        name = "tsunagi-gather-%s-%d" % (hashlib.sha256(iid.encode()).hexdigest()[:12], os.getpid())
        eng("rm", "-f", name)
        lp = os.path.join(logs, iid + ".txt")
        s0 = time.time()
        with open(lp, "wb") as f:
            p = eng(*gather_argv(name, made_id, iid, plan), stdout=f, timeout=ROW_SECONDS)
        try:
            raw = read_gather_line(lp, iid)
        except Stop as e:
            eng("rm", "-f", name)
            return iid, "%s (exit %s; its log: %s)" % (e, p.returncode, lp)
        new = eng.ok("commit", name, tag).splitlines()[-1].strip()
        eng("rm", "-f", name)
        if not re.fullmatch(r"(sha256:)?[0-9a-f]{64}", new) or eng.image_id(new) != new:
            return iid, "the engine gave no id for the kept container (%r)" % new[:80]
        with open(os.path.join(images, iid + ".id"), "w", encoding="ascii", newline="\n") as f:
            f.write(new + "\n")
        with open(sp, "wb") as f:
            f.write(raw)
        return iid, round(time.time() - s0, 1)
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        for iid, r in ex.map(one, ids):
            if isinstance(r, str):
                raise Stop("gathering %s failed: %s" % (iid, r))
            say("gathered %s%s" % (iid, "" if r is None else " (%ss)" % r))
    for iid in ids:
        sp = os.path.join(setups, iid + ".json")
        rows[iid] = {"image": kept_image(iid), "tag": row_tag(night12, iid),
                     "setup_sha256": sha256_file(sp), "commit": json.load(open(sp, encoding="utf-8"))["head"].get("commit")}
    man = {"schema": MANIFEST_SCHEMA, "board_commit": a.board_commit, "repository_commit": rc, "tools_commit": tc,
           "night": rederive.night(board), "board_sha256": board.get("board_sha256"),
           "board_core_sha256": board.get("board_core_sha256"), "night_board_file_sha256": sha256_file(night_board),
           "made_image": made_id, "made_tag": made_tag, "plan": {"ids": ids, "heads": heads}, "rows": rows,
           "fetch": {"commits": entries, "ls_remote_sha256": {k: hashlib.sha256(v.encode()).hexdigest() for k, v in ls_remote.items()}},
           "gather_seconds": round(time.time() - t0, 1), "engine": eng.name}
    with open(os.path.join(d, "manifest.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    say("gathered %d rows in %.0f s; manifest.json sha256 %s" % (len(ids), time.time() - t0, sha256_file(os.path.join(d, "manifest.json"))))
    return 0


def check_gathered(d, eng, tc):
    """Everything run needs, as manifest.json names it. Raises Stop naming the first piece that is missing or not it."""
    mp = os.path.join(d, "manifest.json")
    if not os.path.isfile(mp):
        raise Stop("missing: manifest.json (run gather first)")
    man = json.load(open(mp, encoding="utf-8"))
    if man.get("schema") != MANIFEST_SCHEMA:
        raise Stop("manifest.json is not %s" % MANIFEST_SCHEMA)
    if man.get("tools_commit") != tc:
        raise Stop("gathered with this script at %s, but it is now at %s: gather again, or check out that commit"
                   % (str(man.get("tools_commit"))[:12], tc[:12]))
    night_board = os.path.join(d, "src", "night", "ops", "tsunagi", "board.json")
    if not os.path.isfile(night_board):
        raise Stop("missing: src/night/ops/tsunagi/board.json")
    if head_of(os.path.join(d, "src", "night")) != man["board_commit"]:
        raise Stop("src/night is not at the board commit manifest.json names")
    if sha256_file(night_board) != man.get("night_board_file_sha256"):
        raise Stop("src/night/ops/tsunagi/board.json is not the night's board")
    made = os.path.join(d, "src", "made")
    if head_of(made) != man["repository_commit"]:
        raise Stop("src/made is not at the repository_commit manifest.json names")
    board = json.load(open(night_board, encoding="utf-8"))
    if board.get("repository_commit") != man["repository_commit"]:
        raise Stop("the night's board names another repository_commit than manifest.json")
    rederive = load_module(os.path.join(TOOLS, "tools", "tsunagi", "rederive.py"), "tsunagi_rederive")
    ids, heads = rederive.plan(board, json.load(open(os.path.join(made, "tools", "tsunagi", "implementations.json"), encoding="utf-8")))
    if ids != man["plan"]["ids"] or heads != man["plan"]["heads"]:
        raise Stop("the plan made again from the night's board is not the one manifest.json names")
    for name, obj in (("ids.json", ids), ("heads.json", heads)):
        p = os.path.join(d, "plan", name)
        if not os.path.isfile(p) or json.load(open(p, encoding="utf-8")) != obj:
            raise Stop("plan/%s is missing or is not the plan" % name)
    if eng.image_id(man["made_image"]) != man["made_image"]:
        raise Stop("missing: the image %s (%s); load it (rederive_local.py load) or gather again"
                   % (man["made_tag"], str(man["made_image"])[:19]))
    for iid in ids:
        r = man["rows"].get(iid)
        if not r:
            raise Stop("missing: %s in manifest.json" % iid)
        sp = os.path.join(d, "gather", "setup", iid + ".json")
        if not os.path.isfile(sp):
            raise Stop("missing: the setup record of %s (gather/setup/%s.json)" % (iid, iid))
        if sha256_file(sp) != r["setup_sha256"]:
            raise Stop("the setup record of %s is not the one manifest.json names" % iid)
        rec = json.load(open(sp, encoding="utf-8"))
        want = heads.get(iid)
        if isinstance(want, str) and rec["head"].get("commit") != want and not rec["head"].get("clone_error"):
            raise Stop("%s was gathered at %s, not %s, the commit the night ran" % (iid, str(rec["head"].get("commit"))[:12], want[:12]))
        if r.get("commit") != rec["head"].get("commit"):
            raise Stop("%s: manifest.json names commit %s, its setup record %s" % (iid, str(r.get("commit"))[:12], str(rec["head"].get("commit"))[:12]))
        if eng.image_id(r["image"]) != r["image"]:
            raise Stop("missing: the image of %s (%s); load it or gather again" % (iid, r["tag"]))
    fetch = os.path.join(d, "fetch")
    idx = json.load(open(os.path.join(fetch, "index.json"), encoding="utf-8")) if os.path.isfile(os.path.join(fetch, "index.json")) else None
    if idx is None or idx.get("commits") != man["fetch"]["commits"]:
        raise Stop("missing: fetch/index.json, or it is not what manifest.json names")
    for e in idx["commits"]:
        if head_of(os.path.join(fetch, e["dir"])) != e["commit"]:
            raise Stop("missing: %s at %s in fetch/" % (e["url"], e["commit"][:12]))
    for repo, sha in man["fetch"]["ls_remote_sha256"].items():
        if hashlib.sha256(idx.get("ls_remote", {}).get(repo, "").encode()).hexdigest() != sha:
            raise Stop("the tags kept for %s are not the ones manifest.json names" % repo)
    return man, ids


def cmd_run(a, eng):
    t0 = time.time()
    tc = tools_commit(a.allow_dirty)
    d = os.path.abspath(a.dir)
    man, ids = check_gathered(d, eng, tc)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    rd = os.path.join(d, "runs", stamp)
    logs = os.path.join(rd, "logs")
    os.makedirs(logs)
    plan, fetch = os.path.join(d, "plan"), os.path.join(d, "fetch")
    # the run stage has no network: shown from inside a container like the ones the rows run in
    probe = eng("run", "--rm", "--network", "none", *safe_args(), man["made_image"], "python3", "-I", "-c",
                "import socket, sys\ntry:\n socket.create_connection(%r, timeout=5); sys.exit(0)\nexcept OSError as e:\n print(type(e).__name__, e); sys.exit(1)" % (PROBE,),
                timeout=120)
    if probe.returncode != 1:
        raise Stop("a container with --network none could open a connection outside: this machine's engine does not cut the network")
    say("network from a row's container: none (%s)" % probe.stdout.strip()[:80])
    board = json.load(open(os.path.join(d, "src", "night", "ops", "tsunagi", "board.json"), encoding="utf-8"))
    seed, why = seed_for(a.cases, board, os.path.join(d, "src", "made"))
    cases = seed_file = None
    if seed:
        cd = os.path.join(rd, "cases")
        os.makedirs(os.path.join(cd, "out"))
        os.chmod(os.path.join(cd, "out"), 0o777)
        seed_file = os.path.join(cd, "seed")
        with open(seed_file, "w", encoding="ascii") as f:
            f.write(seed + "\n")
        p = eng(*cases_argv(man["made_image"], seed_file, os.path.join(cd, "out")), timeout=1800)
        m = re.findall(r"^TSUNAGI_LOCAL_CASES (\d+) (\d+)$", p.stdout, re.M)
        if p.returncode != 0 or len(m) != 1:
            raise Stop("the fresh cases could not be made: %s (--cases none runs without them)" % (p.stderr or p.stdout).strip()[-400:])
        cases = os.path.join(cd, "out", "cases.xz")
        say("fresh cases: %s for %s corpora, from %s" % (*m[0], "a seed drawn here" if a.cases == "own" else "the night's seed"))
    else:
        say("no fresh cases in this run: %s" % why)
    seconds = {}

    def one(n_iid):
        n, iid = n_iid
        r = man["rows"][iid]
        lp = os.path.join(logs, "%d.txt" % n)
        s0 = time.time()
        with open(lp, "wb") as f:
            p = eng(*run_argv(r["image"], iid, plan, fetch, os.path.join(d, "gather", "setup", iid + ".json"), cases),
                    stdout=f, timeout=ROW_SECONDS)
        seconds[iid] = round(time.time() - s0, 1)
        return n, iid, p.returncode
    jobs = []
    with ThreadPoolExecutor(max_workers=max(1, a.jobs)) as ex:
        for n, iid, code in ex.map(one, list(enumerate(ids, 1))):
            text = open(os.path.join(logs, "%d.txt" % n), encoding="utf-8", errors="replace").read()
            if "TSUNAGI_LOCAL_MISSING " in text:
                raise Stop("missing: a setup answer %s needs was not gathered (%s)" % (iid, os.path.join(logs, "%d.txt" % n)))
            if code == 3:
                raise Stop("%s: its container refused to run (%s)" % (iid, os.path.join(logs, "%d.txt" % n)))
            jobs.append("%d\timpl (%s)\tcompleted\t%s" % (n, iid, "success" if code == 0 else "failure"))
            say("ran %s (exit %s, %ss)" % (iid, code, seconds[iid]))
    os.makedirs(os.path.join(rd, "out"))
    os.chmod(os.path.join(rd, "out"), 0o777)
    with open(os.path.join(rd, "jobs.tsv"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(jobs) + "\n")
    shutil.copy2(os.path.join(d, "src", "night", "ops", "tsunagi", "board.json"), os.path.join(rd, "night-board.json"))
    s0 = time.time()
    with open(os.path.join(rd, "score.txt"), "wb") as f:
        p = eng("run", "--rm", "--network", "none", *safe_args(), *ROW_LIMITS,
                "-v", "%s:%s:ro" % (plan, C_PLAN), "-v", "%s:%s:ro" % (fetch, C_FETCH),
                "-v", "%s:/in/runs/logs:ro" % logs, "-v", "%s:/in/runs/jobs.tsv:ro" % os.path.join(rd, "jobs.tsv"),
                "-v", "%s:/in/night/board.json:ro" % os.path.join(rd, "night-board.json"), "-v", "%s:/in/tools:ro" % TOOLS,
                "-v", "%s:/out" % os.path.join(rd, "out"), *(["-v", "%s:%s:ro" % (seed_file, C_SEED)] if seed else []),
                man["made_image"], "python3", "-I", C_SELF, "inside-score",
                "--board-commit", man["board_commit"], "--tools-commit", tc, *(["--cases"] if seed else []), stdout=f, timeout=SCORE_SECONDS)
    score_text = open(os.path.join(rd, "score.txt"), encoding="utf-8", errors="replace").read()
    m = re.findall(r"^TSUNAGI_REDERIVED (\S+) ([0-9a-f]{64}) ([0-9a-f]{64}) (\S+)$", score_text, re.M)
    if p.returncode != 0 or len(m) != 1:
        raise Stop("the board could not be scored (%s)" % os.path.join(rd, "score.txt"))
    night, _, core, verdict = m[0]
    result = os.path.join(rd, "out", "tsunagi-rederivation.json")
    shutil.copy2(result, os.path.join(rd, "tsunagi-rederivation.json"))
    local = {"schema": LOCAL_SCHEMA, "manifest_sha256": sha256_file(os.path.join(d, "manifest.json")),
             "result_sha256": sha256_file(result), "network": "none", "probe": probe.stdout.strip()[:200],
             "row_seconds": seconds, "score_seconds": round(time.time() - s0, 1), "run_seconds": round(time.time() - t0, 1),
             "engine": eng.name, "attested": False, "cases": a.cases if seed else None}
    with open(os.path.join(rd, "local.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(local, indent=1, sort_keys=True) + "\n")
    print("result sha256 %s" % local["result_sha256"])
    print("rederived %s %s %s" % (night, core, verdict), flush=True)
    if seed:
        f = json.load(open(result, encoding="utf-8")).get("fresh")
        if not f or f["seed"] != seed:
            raise Stop("the result holds no answers to this run's fresh cases (%s)" % os.path.join(rd, "score.txt"))
        print("%s cases: %d, answers: %d, right: %d%s" % ("your own" if a.cases == "own" else "the night's", f["cases"], f["answers"], f["right"],
              "" if "as_the_night" not in f else ", as that night" if f["as_the_night"] else ", not as that night"), flush=True)
    return 0


def cmd_save(a, eng):
    d = os.path.abspath(a.dir)
    man = json.load(open(os.path.join(d, "manifest.json"), encoding="utf-8"))
    out = os.path.join(d, "images")
    os.makedirs(out, exist_ok=True)
    refs = [man["made_image"]] + [r["image"] for r in man["rows"].values()]
    eng.ok("save", "-o", os.path.join(out, "images.tar"), *refs, timeout=7200)
    say("saved %d images to %s" % (len(refs), os.path.join(out, "images.tar")))
    return 0


def cmd_load(a, eng):
    p = os.path.join(os.path.abspath(a.dir), "images", "images.tar")
    if not os.path.isfile(p):
        raise Stop("missing: images/images.tar")
    eng.ok("load", "-i", p, timeout=7200)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("gather")
    g.add_argument("--board-commit", required=True)
    r = sub.add_parser("run")
    r.add_argument("--cases", choices=["own", "night", "none"], default="own",
                   help="fresh cases for the rows: from a seed drawn here (own), from the night's seed (night), or none")
    for p in (g, r, sub.add_parser("save"), sub.add_parser("load")):
        p.add_argument("--dir", required=True)
        p.add_argument("--engine", default=os.environ.get("TSUNAGI_ENGINE", "docker"), choices=["docker", "podman"])
        p.add_argument("--jobs", type=int, default=2)
        p.add_argument("--allow-dirty", action="store_true", help=argparse.SUPPRESS)
        p.add_argument("--repo-url", default=REPO_URL, help=argparse.SUPPRESS)
    sub.add_parser("inside-gather").add_argument("--id", required=True)
    r = sub.add_parser("inside-run")
    r.add_argument("--id", required=True)
    r.add_argument("--cases", action="store_true")
    sub.add_parser("inside-cases")
    s = sub.add_parser("inside-score")
    s.add_argument("--board-commit", required=True)
    s.add_argument("--tools-commit", required=True)
    s.add_argument("--cases", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd.startswith("inside-"):
        if hasattr(a, "id") and not SAFE_ID.fullmatch(a.id):
            ap.error("not an implementation id")
        return {"inside-gather": inside_gather, "inside-cases": inside_cases, "inside-run": inside_run, "inside-score": inside_score}[a.cmd](a)
    eng = Engine(a.engine)
    try:
        return {"gather": cmd_gather, "run": cmd_run, "save": cmd_save, "load": cmd_load}[a.cmd](a, eng)
    except Stop as e:
        print("stopped: %s" % e, flush=True)
        return 2


if __name__ == "__main__":
    sys.exit(main())
