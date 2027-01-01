"""The board's adapter for a repeated exercise whose author's program is a verifier that prints its results (parse
"batch_avow_referee").

  avow_batch.py setup <corpus.json> zip|release          in the row's checkout: the release's zip, pinned, unpacked
  avow_batch.py setup <corpus.json> zip|release --from-zip <file> [--release-verify <file>]   the same from files (the offline test)
  avow_batch.py run <corpus.json> <in> <out>             the evaluator over a copy of the pinned folder

setup fetches the zip the corpus names (source.zip: the asset of the author's release) and goes on only if it has the
pinned sha256 and length; adapters/zip_unpack.py unpacks it into .tsunagi-avow/ (no link, no path out of it). The pinned
folder is the one folder that holds the round's manifest.json and expected-results.json with the pinned sha256. With
"zip" the evaluator is the verify.mjs in that folder (the control row). With "release" it is the verify.mjs attached to
the same release tonight (source.release_verify_mjs, the current row), fetched by the release's tag, so the author's
newest release, which is another round, is never read. Anything that cannot be fetched or is not the pinned bytes stops
the setup: such a night is not checked.

run copies the pinned folder to a new directory, lays the row's evaluator over it, runs `node verify.mjs` there as the
author's release says to, and reads what it printed: for each case, its input files against the manifest (section 1),
the signature, correspondence and claim results it computed from the inputs alone (section 2), its own comparison with
expected-results.json (section 3), the commitment it recomputed (section 4) and its last line. The answers go to <out>,
keyed by case (avow_corpus.py has the shape). It decides nothing: the board compares the answers with the corpus.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import http.client
import socket
import urllib.request

PREP = ".tsunagi-avow"
HERE = os.path.dirname(os.path.abspath(__file__))
TIMEOUT = 300
CAP = 16 << 20
OUT_CAP = 4 << 20
SECTION = re.compile(r"^(\d)\.\s")
CHECK = re.compile(r"^\s*(PASS|FAIL)\s+(\S+)")
CASE = re.compile(r"^\s*(\S+)\s+issuer\s")
SIG = re.compile(r"^\s*signature:\s+cryptographic=(\S+)\s+key_status=(\S+)\s+thumbprint=(\S+)\s*$")
CORR = re.compile(r"^\s*artifact_correspondence:\s+(\S+)\s+\[(.*)\]\s*$")
CLAIM = re.compile(r"^\s*(\S+\.\S+):\s+(\S+)\s+\[([^\]]*)\]")
HEX64 = re.compile(r"\b([0-9a-f]{64})\b")


def sha(b):
    return hashlib.sha256(b).hexdigest()


def fetch(url, cap):
    """The body at url, at most cap bytes. A failure of the network is raised as OSError in words the board's
    FETCH_MARKERS know (run_board.py), so such a night counts as a failed fetch and not as the implementation's finding;
    an HTTP error such as 404 stays itself ("HTTP Error 404")."""
    req = urllib.request.Request(url, headers={"User-Agent": "tsunagi-board"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            data = r.read(cap + 1)
    except (socket.timeout, TimeoutError) as e:
        raise OSError("Read timed out (%s)" % e)
    except http.client.HTTPException as e:
        raise OSError("urlopen error: the download stopped early (%s)" % type(e).__name__)
    if len(data) > cap:
        raise ValueError("more than %d bytes" % cap)
    return data


def pinned_folder(root, src):
    """The one directory under root holding the pinned manifest.json and expected-results.json, relative to root."""
    hits = []
    for d, dirs, files in os.walk(root):
        dirs.sort()
        if "manifest.json" in files and "expected-results.json" in files:
            m, e = os.path.join(d, "manifest.json"), os.path.join(d, "expected-results.json")
            if (not os.path.islink(m) and not os.path.islink(e) and sha(open(m, "rb").read()) == src["manifest_sha256"]
                    and sha(open(e, "rb").read()) == src["expected_results_sha256"]):
                hits.append(os.path.relpath(d, root))
    return hits[0] if len(hits) == 1 else None


def setup(corpus, mode, from_zip=None, release_verify=None):
    src = corpus["source"]
    z = src["zip"]
    if mode not in ("zip", "release"):
        sys.exit("the evaluator is zip (the control row) or release (the current row), not %r" % mode)
    try:
        data = open(from_zip, "rb").read() if from_zip else fetch(z["url"], CAP)
    except (OSError, ValueError) as e:
        sys.exit("not checked: the release's zip could not be fetched from %s (%s)" % (z["url"], str(e)[:200]))
    if sha(data) != z["sha256"] or len(data) != z["bytes"]:
        sys.exit("not checked: the release's zip is not the pinned one (sha256 %s, %d bytes)" % (sha(data), len(data)))
    if os.path.lexists(PREP):
        shutil.rmtree(PREP)
    os.makedirs(PREP)
    zpath = os.path.join(PREP, "pinned.zip")
    with open(zpath, "xb") as f:
        f.write(data)
    p = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "zip_unpack.py"), zpath, z["sha256"],
                        os.path.join(PREP, "tree")], capture_output=True, text=True, timeout=600, encoding="utf-8")
    if p.returncode != 0:
        sys.exit("not checked: the pinned zip was not unpacked: %s" % (p.stderr or p.stdout)[-300:].strip())
    folder = pinned_folder(os.path.join(PREP, "tree"), src)
    if folder is None:
        sys.exit("not checked: the pinned zip does not hold one folder with the pinned manifest.json and expected-results.json")
    state = {"folder": folder, "evaluator": mode}
    if mode == "zip":
        ev = os.path.join(PREP, "tree", folder, "verify.mjs")
        if not os.path.isfile(ev) or os.path.islink(ev):
            sys.exit("not checked: the pinned folder holds no verify.mjs")
    else:
        rv = src["release_verify_mjs"]
        try:
            body = open(release_verify, "rb").read() if release_verify else fetch(rv["url"], 1 << 20)
        except (OSError, ValueError) as e:
            sys.exit("not checked: verify.mjs could not be fetched from the release %s (%s)" % (src["release"], str(e)[:200]))
        with open(os.path.join(PREP, "release-verify.mjs"), "xb") as f:
            f.write(body)
    with open(os.path.join(PREP, "state.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(state, f)
    print("pinned zip %s (sha256 %s) unpacked, folder %s; evaluator: %s" % (z["name"], z["sha256"][:16], folder,
          "the zip's verify.mjs" if mode == "zip" else "verify.mjs attached to the release %s tonight" % src["release"]))


def codes(text):
    return [c.strip() for c in text.split(",") if c.strip()]


def read_output(lines, names):
    """{case: answer} from what verify.mjs printed, plus (commitment, last RESULT line)."""
    sec, cur = None, None
    ans = {n: {"inputs": {"matched": 0, "failed": 0}, "signature": {}, "artifact_correspondence": None, "claims": {},
               "own_comparison": {"pass": 0, "fail": 0}} for n in names}
    commitment, result = None, None
    for ln in lines:
        m = SECTION.match(ln)
        if m:
            sec, cur = m.group(1), None
            continue
        if ln.startswith("RESULT:"):
            result = ln.strip()
            continue
        c = CHECK.match(ln)
        if sec == "1" and c:
            case = c.group(2).rstrip(":").split("/")[0]
            if case in ans:
                ans[case]["inputs"]["matched" if c.group(1) == "PASS" else "failed"] += 1
        elif sec == "2":
            m = CASE.match(ln)
            if m:
                cur = m.group(1) if m.group(1) in ans else None
                continue
            if cur is None:
                continue
            a = ans[cur]
            m = SIG.match(ln)
            if m:
                tp = m.group(3)
                a["signature"] = {"cryptographic": m.group(1), "key_status": m.group(2),
                                  "key_thumbprint": None if tp in ("null", "undefined") else tp}
                continue
            m = CORR.match(ln)
            if m:
                a["artifact_correspondence"] = {"outcome": m.group(1), "reason_codes": codes(m.group(2))}
                continue
            m = CLAIM.match(ln)
            if m and m.group(1).startswith(cur + "."):
                a["claims"][m.group(1)] = {"outcome": m.group(2), "reason_codes": codes(m.group(3))}
        elif sec == "3" and c:
            case = re.split(r"[ .]", c.group(2), maxsplit=1)[0]
            if case in ans:
                ans[case]["own_comparison"]["pass" if c.group(1) == "PASS" else "fail"] += 1
        elif sec == "4" and c and c.group(1) == "PASS":
            h = HEX64.search(ln)
            if h:
                commitment = h.group(1)
    return ans, commitment, result


def run(corpus, out_path):
    names = [c["name"] for c in corpus["cases"]]

    def all_error(why):
        with open(out_path, "w", encoding="utf-8", newline="\n") as f:
            json.dump({r: {"error": why} for r in names}, f)
        print(why, file=sys.stderr)
    try:
        with open(os.path.join(PREP, "state.json"), encoding="utf-8") as f:
            state = json.load(f)
        pinned = os.path.join(PREP, "tree", state["folder"])
        if not os.path.isdir(pinned):
            raise OSError
    except (OSError, ValueError, KeyError, TypeError):
        return all_error("not checked: the pinned folder was not prepared (setup did not run)")
    with tempfile.TemporaryDirectory(prefix="tsunagi-avow-") as t:
        work = os.path.join(t, "work")
        shutil.copytree(pinned, work, symlinks=True)
        if state["evaluator"] == "release":
            shutil.copyfile(os.path.join(PREP, "release-verify.mjs"), os.path.join(work, "verify.mjs"))
        ev = os.path.join(work, "verify.mjs")
        if not os.path.isfile(ev) or os.path.islink(ev):
            return all_error("verify.mjs is not in the evaluated folder")
        mine = {"verify.mjs": sha(open(ev, "rb").read()), "from": "the zip" if state["evaluator"] == "zip" else "the release tonight"}
        print("evaluator: verify.mjs %s from %s" % (mine["verify.mjs"], mine["from"]), file=sys.stderr)
        try:
            p = subprocess.run(["node", "verify.mjs"], cwd=work, capture_output=True, timeout=TIMEOUT, text=True, errors="replace", encoding="utf-8")
            code, said = p.returncode, p.stdout[:OUT_CAP]
            if p.returncode != 0:
                print("verify.mjs exited %d: %s" % (p.returncode, (p.stderr or p.stdout)[-600:]), file=sys.stderr)
        except subprocess.TimeoutExpired:
            code, said = 124, ""
        except FileNotFoundError:
            code, said = 127, ""
    ans, commitment, result = read_output(said.splitlines(), names)
    for n in names:
        ans[n].update({"commitment": commitment, "result": result, "evaluator": dict(mine), "exits": {"verify.mjs": code}})
    with open(out_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(ans, f)


def main(argv):
    if argv[:1] == ["setup"] and len(argv) >= 3:
        rest, opts = argv[3:], {}
        while rest[:1] and rest[0] in ("--from-zip", "--release-verify") and len(rest) >= 2:
            opts[rest[0]] = rest[1]
            rest = rest[2:]
        if rest:
            sys.exit(__doc__)
        with open(argv[1], encoding="utf-8") as f:
            setup(json.load(f), argv[2], opts.get("--from-zip"), opts.get("--release-verify"))
        return 0
    if len(argv) == 4 and argv[0] == "run":
        with open(argv[1], encoding="utf-8") as f:
            corpus = json.load(f)
        run(corpus, argv[3])
        return 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
