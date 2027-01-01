#!/usr/bin/env python3
"""The packages a2a-common-form, built, installed and asked, offline. check.py [--no-git] [--skip-npm]

  1. build.py gives the same wheel twice, and VENDORED.json names the files with their SHA-256 (and the commit, with git).
  2. The wheel holds exactly its files, its RECORD is right, and common_form.py in it is the one in this repository,
     byte for byte. The npm tarball holds exactly its files, and common_form.mjs in it is the one here, byte for byte.
  3. Installed in a new venv (pip, no index) and in a new npm project (no registry), the command a2a-common-form gives the
     same output and exit code as common_form.py and common_form.mjs themselves on every card of action_test.py, and the
     installed files are still the same bytes. findings(), covered() and written() import under the package's names.
"""
import base64
import csv
import email.parser
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
FORM = os.path.dirname(HERE)
WIN = os.name == "nt"
FAILED = []
MODES = ([], ["--guard"], ["--bytes"], ["--write"], ["--write", "--drop-undefined"])


def t(name, ok):
    print(("ok   " if ok else "NG   ") + name)
    if not ok:
        FAILED.append(name)


def load(name, path):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def raw(path):
    with open(path, "rb") as f:
        return f.read()


def run(cmd, cwd=None, inp=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=600, input=inp)
    return r.returncode, r.stdout, r.stderr


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")   # what a tool said may not fit a Windows runner's own
    no_git, skip_npm = "--no-git" in argv, "--skip-npm" in argv
    b = load("build", os.path.join(HERE, "build.py"))
    at = load("action_test", os.path.join(FORM, "action_test.py"))
    work = tempfile.mkdtemp(dir=os.environ.get("TMPDIR") or os.environ.get("RUNNER_TEMP"))
    try:
        check(b, at, work, no_git, skip_npm)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("%d failed" % len(FAILED) if FAILED else "all passed")
    return 1 if FAILED else 0


def check(b, at, work, no_git, skip_npm):
    py_src, js_src = raw(os.path.join(FORM, "common_form.py")), raw(os.path.join(FORM, "common_form.mjs"))
    flag = ["--no-git"] if no_git else []
    for k in ("one", "two"):
        code, out, err = run([sys.executable, "-I", "-B", os.path.join(HERE, "build.py"), "--out", os.path.join(work, k)] + flag)
        t("build %s: exit 0" % k, code == 0)
        if code:
            print(err.decode("utf-8", "replace"))
            return
    whl = "a2a_common_form-%s-py3-none-any.whl" % b.VERSION
    w1, w2 = raw(os.path.join(work, "one", whl)), raw(os.path.join(work, "two", whl))
    t("the same wheel twice, byte for byte", w1 == w2)
    t("every entry of the wheel stored with the fixed time, uncompressed",
      all(i.date_time == (1980, 1, 1, 0, 0, 0) and i.compress_type == zipfile.ZIP_STORED
          for i in zipfile.ZipFile(io.BytesIO(w1)).infolist()))
    code, _, err = run([sys.executable, "-I", "-B", os.path.join(HERE, "build.py"), "--out", os.path.join(work, "one")] + flag)
    t("build refuses a folder that is not empty", code == 2 and b"not empty" in err)

    # The wheel.
    info = "a2a_common_form-%s.dist-info" % b.VERSION
    z = zipfile.ZipFile(io.BytesIO(w1))
    names = z.namelist()
    t("the wheel holds exactly its files", names == ["common_form.py", "_a2a_common_form_main.py", info + "/METADATA",
                                                     info + "/WHEEL", info + "/entry_points.txt", info + "/top_level.txt",
                                                     info + "/LICENSE", info + "/VENDORED.json", info + "/RECORD"])
    t("common_form.py in the wheel is this repository's, byte for byte", z.read("common_form.py") == py_src)
    rows = list(csv.reader(io.StringIO(z.read(info + "/RECORD").decode())))
    good = all(r[0] == info + "/RECORD" or (r[1] == "sha256=" + base64.urlsafe_b64encode(hashlib.sha256(z.read(r[0])).digest())
                                             .rstrip(b"=").decode() and r[2] == str(len(z.read(r[0]))))
               for r in rows)
    t("RECORD names every file with its hash and size", good and sorted(r[0] for r in rows) == sorted(names))
    meta = email.parser.Parser().parsestr(z.read(info + "/METADATA").decode("utf-8"))
    t("METADATA: name, version, Python 3.9, MIT", meta["Name"] == "a2a-common-form" and meta["Version"] == b.VERSION
      and meta["Requires-Python"] == ">=3.9" and meta["License"] == "MIT")
    t("METADATA: the summary first says it is not part of the A2A project",
      meta["Summary"].startswith("An independent tool, not part of the A2A project"))
    t("METADATA: the long description is the package README",
      meta.get_payload() == raw(os.path.join(HERE, "README.md")).decode("utf-8"))
    t("the entry point is the command a2a-common-form",
      z.read(info + "/entry_points.txt") == b"[console_scripts]\na2a-common-form = _a2a_common_form_main:main\n")
    v = json.loads(z.read(info + "/VENDORED.json"))
    t("VENDORED.json: every file copied with its SHA-256",
      v["files"] == {p: hashlib.sha256(raw(os.path.join(b.ROOT, p))).hexdigest() for p in b.COPIED})
    if no_git:
        t("VENDORED.json names no commit without git", v["commit"] is None)
    else:
        head = subprocess.run(["git", "-C", b.ROOT, "rev-parse", "HEAD"], capture_output=True, text=True, encoding="utf-8").stdout.strip()
        t("VENDORED.json names the commit checked out", v["commit"] == head and len(head) == 40)

    # Installed, and asked about every card.
    cards = os.path.join(work, "cards")
    at.write(cards)
    names = [n for n in json.load(open(os.path.join(cards, "expected.json"), encoding="utf-8"))["cards"] if n != "missing.json"]
    names.append("missing.json")
    venv = os.path.join(work, "venv")
    code, _, err = run([sys.executable, "-m", "venv", venv])
    t("a new venv", code == 0)
    vpy = os.path.join(venv, "Scripts" if WIN else "bin", "python.exe" if WIN else "python")
    code, _, err = run([vpy, "-m", "pip", "install", "--no-index", "--no-deps", "--disable-pip-version-check", "-q",
                        os.path.join(work, "one", whl)])
    t("pip installs the wheel without an index", code == 0)
    if code:
        print(err.decode("utf-8", "replace"))
        return
    cmd = os.path.join(venv, "Scripts" if WIN else "bin", "a2a-common-form" + (".exe" if WIN else ""))
    same = []
    for n in names:
        for mode in MODES:
            p = os.path.join(cards, n)
            a = run([cmd] + mode + [p])
            o = run([sys.executable, "-I", "-B", os.path.join(FORM, "common_form.py")] + mode + [p])
            same.append(a == o)
    t("a2a-common-form (pip) answers as common_form.py on %d cards, five ways each" % len(names), all(same) and same)
    code, out, _ = run([vpy, "-I", "-c", "import common_form, sys; sys.stdout.write(common_form.__file__)"])
    t("the installed common_form.py is this repository's, byte for byte", code == 0 and raw(out.decode()) == py_src)
    probe = ("import common_form; r=open(%r,'rb').read(); print(common_form.findings(r)==[], len(common_form.covered(r)) > 0, "
             "common_form.findings(open(%r,'rb').read()), common_form.written(open(%r,'rb').read())[1])") % (
                 os.path.join(cards, "good.json"), os.path.join(cards, "empty.json"), os.path.join(cards, "empty.json"))
    code, out, _ = run([vpy, "-I", "-c", probe])
    t("findings(), covered() and written() import as common_form", code == 0 and out.decode().strip() == (
        "True True [('/capabilities', 'empty')] [('/capabilities', 'empty', 'written as {\"streaming\": false}')]"))
    if skip_npm:
        return

    # The npm tarball.
    npm = shutil.which("npm")
    t("npm is here", bool(npm))
    if not npm:
        return
    packed = os.path.join(work, "packed")
    os.makedirs(packed)
    code, out, err = run([npm, "pack", "--pack-destination", packed, "--silent"], cwd=os.path.join(work, "one", "npm"))
    tgz = os.path.join(packed, "a2a-common-form-%s.tgz" % b.VERSION)
    t("npm pack makes the tarball", code == 0 and os.path.exists(tgz))
    if not os.path.exists(tgz):
        print(err.decode("utf-8", "replace"))
        return
    with tarfile.open(tgz) as tf:
        members = sorted(m.name for m in tf.getmembers())
        mjs = tf.extractfile("package/common_form.mjs").read()
        pkg = json.loads(tf.extractfile("package/package.json").read())
    t("the tarball holds exactly its files", members == ["package/" + x for x in sorted(
        ["LICENSE", "README.md", "VENDORED.json", "cli.mjs", "common_form.mjs", "package.json"])])
    t("common_form.mjs in the tarball is this repository's, byte for byte", mjs == js_src)
    t("package.json: name, version, Node 20, MIT, the command, the repository folder for provenance",
      pkg["name"] == "a2a-common-form" and pkg["version"] == b.VERSION and pkg["engines"] == {"node": ">=20"}
      and pkg["license"] == "MIT" and pkg["bin"] == {"a2a-common-form": "cli.mjs"}
      and pkg["repository"] == {"type": "git", "url": "git+https://github.com/ogasurfproject-jpg/tsunagi.git",
                                "directory": "tools/tsunagi/common_form"})
    t("package.json: the description first says it is not part of the A2A project",
      pkg["description"].startswith("An independent tool, not part of the A2A project"))
    proj = os.path.join(work, "proj")
    os.makedirs(proj)
    with open(os.path.join(proj, "package.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write('{"name": "probe", "version": "0.0.0", "private": true}\n')
    code, _, err = run([npm, "install", "--offline", "--no-audit", "--no-fund", "--ignore-scripts", "--silent", tgz], cwd=proj)
    t("npm installs the tarball without the registry", code == 0)
    if code:
        print(err.decode("utf-8", "replace"))
        return
    node = shutil.which("node")
    # npm's shim for the command: a link to cli.mjs here, a .cmd file on Windows, which cmd.exe would have to quote; there
    # the installed cli.mjs is run by node directly.
    bin_ = [node, os.path.join(proj, "node_modules", "a2a-common-form", "cli.mjs")] if WIN else \
        [os.path.join(proj, "node_modules", ".bin", "a2a-common-form")]
    same = []
    for n in names:
        for mode in MODES:
            p = os.path.join(cards, n)
            a = run(bin_ + mode + [p])
            o = run([node, os.path.join(FORM, "common_form.mjs")] + mode + [p])
            same.append(a == o)
    t("a2a-common-form (npm) answers as common_form.mjs on %d cards, five ways each" % len(names), all(same) and same)
    t("the installed common_form.mjs is this repository's, byte for byte",
      raw(os.path.join(proj, "node_modules", "a2a-common-form", "common_form.mjs")) == js_src)
    probe = ("import { findings, covered, written } from 'a2a-common-form'; import { readFileSync } from 'node:fs';"
             "const r = (p) => new Uint8Array(readFileSync(p));"
             "console.log(JSON.stringify([findings(r(%s)), covered(r(%s)).length > 0, findings(r(%s)), written(r(%s))[1]]));"
             % (json.dumps(os.path.join(cards, "good.json")), json.dumps(os.path.join(cards, "good.json")),
                json.dumps(os.path.join(cards, "empty.json")), json.dumps(os.path.join(cards, "empty.json"))))
    code, out, _ = run([node, "--input-type=module", "-e", probe], cwd=proj)
    t("findings(), covered() and written() import as a2a-common-form", code == 0 and json.loads(out) == [
        [], True, [["/capabilities", "empty"]], [["/capabilities", "empty", 'written as {"streaming": false}']]])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
