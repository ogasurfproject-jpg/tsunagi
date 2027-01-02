"""The board's adapter for a repeated exercise run by the author's own reference runner (parse
"batch_kvrm_reference_referee").

  kvrm_reference.py setup <corpus.json>                      in the row's checkout: the pinned fixture, and the pinned
                                                             packages the author's code imports
  kvrm_reference.py setup <corpus.json> --from-tar <file> --site-from <dir>
                                                             the fixture from a tar of the folder and the packages from
                                                             a directory, instead of git and PyPI (the offline test)
  kvrm_reference.py run <corpus.json> <in> <out>             the row's own code and runner over a copy of the fixture

setup takes the folder named in the corpus (source.folder) at the pinned commit (source.commit) out of the row's own
checkout, fetching that one commit from origin if the checkout does not hold it, into .tsunagi-kvrm/fixture. It refuses
a copy whose files are not the ones the corpus names (sha256 and length): such a night is not checked. Then it installs
the packages in requirements/kvrm.txt beside this adapter (the versions of the author's requirements-lock.txt, every
file pinned by sha256, wheels only, no dependency resolution) into .tsunagi-kvrm/site. A package that cannot be
installed is not checked either, and a failure of the network or of PyPI says so (run_board.py, FETCH_MARKERS).

run builds a directory laid out as the repository is: the row's own kvrm-core/src and kvrm-ai/src (the pinned ones in
the control row, the newest in the current row), and in source.folder the pinned inputs with the row's own
run_kvrm_reference.py beside them. It runs `python3 -B -s run_kvrm_reference.py --write-expected` there, with only
.tsunagi-kvrm/site on PYTHONPATH (the runner puts the code directories on its path itself), and reads back the
expected_kvrm_results.json the runner wrote; that file is not in the copy before the run, and a run written twice is an
error. For each run it hands back the
status, each check's name and whether it passed, not_run (absent is empty), the four columns, the receipt's sha256, the
registry digest and file, whether a runtime was supplied, the receipt id and the runner's exit code, keyed by run
(kvrm_reference_corpus.py has the shape). It decides nothing: the board compares the answers with the corpus.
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

PREP = ".tsunagi-kvrm"
TIMEOUT = 600
GIT_TIMEOUT = 240
PIP_TIMEOUT = 360   # with the two git steps, inside the board's 900 seconds for a setup
CAP = 1 << 20
WRITES = "expected_kvrm_results.json"
REQUIREMENTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "requirements", "kvrm.txt")
RUN_ID = re.compile(r"^run_([0-9]{2})_")


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def git(args, timeout=GIT_TIMEOUT):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_LFS_SKIP_SMUDGE="1", **({"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "false"} if os.name == "nt" else {}))   # Windows: Git for Windows has core.autocrlf=true; the bytes fetched must be the committed ones
    return subprocess.run(["git"] + args, capture_output=True, timeout=timeout, env=env)


def plain_folder(folder):
    parts = folder.split("/")
    return all(re.fullmatch(r"[A-Za-z0-9._-]+", p) and p not in (".", "..") for p in parts)


def extract(tar_bytes, folder, dest):
    """Regular files and directories under folder only; anything else in the archive is refused."""
    top = folder.split("/")
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as t:
        for m in t.getmembers():
            parts = m.name.rstrip("/").split("/")
            if m.name.startswith("/") or ".." in parts:
                raise ValueError("the archive holds %r, outside the folder" % m.name[:120])
            if m.isdir() and parts == top[:len(parts)]:   # the folders on the way down
                continue
            if parts[:len(top)] != top or len(parts) == len(top):
                if m.type in (tarfile.XGLTYPE, tarfile.XHDTYPE):
                    continue
                raise ValueError("the archive holds %r, outside the folder" % m.name[:120])
            target = os.path.join(dest, *parts[len(top):])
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


def install(site, python=None, requirements=REQUIREMENTS):
    """The pinned packages into site; exits (not checked) when pip fails, with pip's own words on stderr."""
    if not os.path.isfile(requirements):
        sys.exit("not checked: %s is missing" % requirements)
    argv = [python or sys.executable, "-I", "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
            "--require-hashes", "--only-binary=:all:", "--no-deps", "--no-compile", "--target", site, "-r", requirements]
    try:
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=PIP_TIMEOUT, encoding="utf-8")
    except subprocess.TimeoutExpired:
        sys.exit("not checked: installing the pinned packages ran past %d seconds (Read timed out)" % PIP_TIMEOUT)
    if p.returncode != 0:
        sys.stderr.write((p.stdout or "")[-3000:] + (p.stderr or "")[-6000:])
        sys.exit("not checked: the pinned packages (requirements/kvrm.txt) could not be installed (pip exit %d)" % p.returncode)


def setup(corpus, from_tar=None, site_from=None):
    src = corpus["source"]
    pin, folder = src["commit"], src["folder"]
    if not re.fullmatch(r"[0-9a-f]{40}", pin) or not plain_folder(folder):
        sys.exit("the corpus names no full commit or no plain folder")
    if from_tar is None:
        data = pinned_tar(pin, folder)
    else:
        with open(from_tar, "rb") as f:
            data = f.read()
    if os.path.lexists(PREP):
        shutil.rmtree(PREP)
    fixture = os.path.join(PREP, "fixture")
    os.makedirs(fixture)
    try:
        extract(data, folder, fixture)
    except (ValueError, tarfile.TarError, OSError) as e:
        sys.exit("not checked: %s" % e)
    for name, want in src["files"].items():
        p = os.path.join(fixture, name)
        if (not os.path.isfile(p) or os.path.islink(p) or os.path.getsize(p) != want["bytes"]
                or sha(p) != want["sha256"]):
            sys.exit("not checked: %s in the pinned folder is not the file the corpus names" % name)
    site = os.path.abspath(os.path.join(PREP, "site"))
    if site_from is None:
        install(site)
    else:
        shutil.copytree(site_from, site, symlinks=True)
    print("pinned folder %s at %s copied and checked (%d files); pinned packages installed" % (folder, pin[:12], len(src["files"])))


def read_json(path):
    try:
        if os.path.islink(path) or os.path.getsize(path) > CAP:
            return None
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return None


def answer(r, receipt_id, code):
    """One run of the runner's file, as the board reads it."""
    rep = r.get("kvrm_ai_report") if isinstance(r.get("kvrm_ai_report"), dict) else {}
    inp = r.get("inputs") if isinstance(r.get("inputs"), dict) else {}
    checks = rep.get("checks")
    if isinstance(checks, list):
        checks = [[c.get("check"), c.get("passed")] if isinstance(c, dict) else c for c in checks]
    not_run = rep.get("not_run", [])
    return {"run_id": r.get("run_id"), "status": rep.get("status"), "checks": checks, "not_run": not_run,
            "four_column_checks": r.get("four_column_checks"), "receipt_sha256": inp.get("receipt_sha256"),
            "registry_recomputed_digest": inp.get("registry_recomputed_digest"), "registry_file": inp.get("registry_file"),
            "runtime_supplied": inp.get("runtime_supplied"), "receipt_id": receipt_id, "exit": code}


def run(corpus, in_path, out_path):
    src = corpus["source"]
    folder = src["folder"]
    try:
        with open(in_path, encoding="utf-8") as f:
            names = [b["name"] for b in json.load(f)]
    except (OSError, ValueError, KeyError, TypeError):
        names = ["01", "02", "03"]

    def all_error(why):
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({n: {"error": why} for n in names}, f)
        print(why, file=sys.stderr)
    fixture, site = os.path.join(PREP, "fixture"), os.path.abspath(os.path.join(PREP, "site"))
    if not os.path.isdir(fixture) or not os.path.isdir(site):
        return all_error("not checked: the pinned fixture was not prepared (setup did not run)")
    runner = os.path.join(folder, src["runner"])
    mine = {}
    for rel in src["code"]:
        if not os.path.isdir(rel) or os.path.islink(rel):
            return all_error("%s is not a directory in this commit" % rel)
    if not os.path.isfile(runner) or os.path.islink(runner):
        return all_error("%s is not at %s in this commit" % (src["runner"], runner))
    mine[src["runner"]] = sha(runner)
    receipt_py = os.path.join("kvrm-ai", "src", "kvrm_ai", "receipt.py")
    if os.path.isfile(receipt_py) and not os.path.islink(receipt_py):
        mine["kvrm_ai/receipt.py"] = sha(receipt_py)
    print("code of this commit: " + ", ".join("%s %s" % (k, v[:12]) for k, v in mine.items()), file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="tsunagi-kvrm-") as t:
        here = os.path.join(t, folder)
        try:
            for rel in src["code"]:
                shutil.copytree(rel, os.path.join(t, rel), symlinks=True)
            os.makedirs(here)
            for name in src["inputs"]:
                shutil.copyfile(os.path.join(fixture, name), os.path.join(here, name))
            shutil.copyfile(runner, os.path.join(here, src["runner"]))
        except (OSError, shutil.Error) as e:
            return all_error("the copy could not be made: %s" % str(e)[:200])
        if os.path.lexists(os.path.join(here, WRITES)):
            return all_error("the copy holds %s before the run" % WRITES)
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        env.update({"PYTHONPATH": site, "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        try:
            p = subprocess.run([sys.executable, "-B", "-s", src["runner"], "--write-expected"], cwd=here, env=env,
                               capture_output=True, timeout=TIMEOUT, text=True, errors="replace", encoding="utf-8")
            code, said = p.returncode, (p.stderr or "") + (p.stdout or "")
        except subprocess.TimeoutExpired:
            code, said = 124, "ran past %d seconds" % TIMEOUT
        if code != 0:
            print("%s exited %d: %s" % (src["runner"], code, said[-1500:]), file=sys.stderr)
        doc = read_json(os.path.join(here, WRITES))
    if not isinstance(doc, dict) or not isinstance(doc.get("runs"), list):
        return all_error("the runner wrote no readable %s (exit %d): %s" % (WRITES, code, said.strip()[-300:]))
    by, twice = {}, set()
    for r in doc["runs"]:
        m = RUN_ID.match(r.get("run_id") or "") if isinstance(r, dict) and isinstance(r.get("run_id"), str) else None
        if m and m.group(1) in by:
            twice.add(m.group(1))
        elif m:
            by[m.group(1)] = r
    answers = {}
    for n in names:
        r = by.get(n)
        answers[n] = ({"error": "the runner wrote run %s more than once" % n} if n in twice
                      else dict(answer(r, doc.get("receipt_id"), code), code=dict(mine)) if r else {"error": "the runner wrote no run %s" % n})
    for n in sorted(set(by) - set(names))[:20]:
        answers[n] = answer(by[n], doc.get("receipt_id"), code)
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(answers, f)


def main(argv):
    if argv[:1] == ["setup"] and (len(argv) == 2 or (len(argv) == 6 and argv[2] == "--from-tar" and argv[4] == "--site-from")):
        with open(argv[1], encoding="utf-8") as f:
            setup(json.load(f), *(argv[3::2] if len(argv) == 6 else ()))
        return 0
    if len(argv) == 4 and argv[0] == "run":
        with open(argv[1], encoding="utf-8") as f:
            corpus = json.load(f)
        run(corpus, argv[2], argv[3])
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
