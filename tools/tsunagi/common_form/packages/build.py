#!/usr/bin/env python3
"""Build the packages a2a-common-form for PyPI and npm from the two check files beside this folder, byte for byte.

    python3 build.py --out DIR              DIR/a2a_common_form-VERSION-py3-none-any.whl and DIR/npm/ (for npm pack)
    python3 build.py --out DIR --no-git     the same from the files as they are, without asking git (VENDORED.json
                                            then names no commit); for trying the build, never for a release

common_form.py and common_form.mjs are copied, not kept a second time: there is one copy of each, in
tools/tsunagi/common_form/, and the packages carry it unchanged. With git, the build stops when either file, or anything
else it copies, differs from the commit checked out, so the commit in VENDORED.json is the source of every byte. The wheel
is written here with the standard library, its entries stored uncompressed in a fixed order with a fixed time, so the
same commit gives the same bytes on any machine. Nothing is fetched and nothing is run but git.
"""
import base64
import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile

NAME = "a2a-common-form"
VERSION = "0.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))
FORM = os.path.dirname(HERE)
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(FORM)))
REPOSITORY = "https://github.com/ogasurfproject-jpg/tsunagi"
FOLDER = "tools/tsunagi/common_form"
SUMMARY = ("An independent tool, not part of the A2A project or its SDKs: is an A2A 1.0 Agent Card written so that "
           "every reading of section 8.4.1 signs the same bytes?")
# What is copied, as paths in the repository.
CHECK_PY, CHECK_JS = FOLDER + "/common_form.py", FOLDER + "/common_form.mjs"
COPIED = [CHECK_PY, CHECK_JS, FOLDER + "/packages/README.md", FOLDER + "/packages/_a2a_common_form_main.py",
          FOLDER + "/packages/cli.mjs", "LICENSE"]
WHEEL_TIME = (1980, 1, 1, 0, 0, 0)


def read(path):
    with open(os.path.join(ROOT, path), "rb") as f:
        return f.read()


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def committed(paths):
    """The commit checked out, after every path is found the same as in it. Raises SystemExit."""
    def git(*args):
        return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, check=True).stdout
    try:
        commit = git("rev-parse", "HEAD").decode().strip()
        for p in paths:
            if git("show", "HEAD:" + p) != read(p):
                raise SystemExit("refuse: %s is not the committed file" % p)
    except (OSError, subprocess.CalledProcessError) as e:
        raise SystemExit("refuse: git could not say which commit this is (%s); --no-git only for trying" % e)
    return commit


def vendored(commit):
    return (json.dumps({"package": NAME, "version": VERSION, "source": REPOSITORY, "commit": commit,
                        "files": {p: sha256(read(p)) for p in COPIED}}, indent=1, sort_keys=True) + "\n").encode()


def metadata():
    readme = read(FOLDER + "/packages/README.md").decode("utf-8")
    head = ["Metadata-Version: 2.1", "Name: " + NAME, "Version: " + VERSION, "Summary: " + SUMMARY,
            "Home-page: %s/tree/main/%s" % (REPOSITORY, FOLDER), "License: MIT",
            "Project-URL: Source, %s/tree/main/%s" % (REPOSITORY, FOLDER),
            "Project-URL: Issues, %s/issues" % REPOSITORY, "Requires-Python: >=3.9",
            "Classifier: License :: OSI Approved :: MIT License", "Classifier: Programming Language :: Python :: 3",
            "Classifier: Operating System :: OS Independent", "Description-Content-Type: text/markdown"]
    return ("\n".join(head) + "\n\n" + readme).encode("utf-8")


def wheel(out, commit):
    """The wheel, written entry by entry: the same input gives the same bytes."""
    info = "a2a_common_form-%s.dist-info" % VERSION
    files = [
        ("common_form.py", read(CHECK_PY)),
        ("_a2a_common_form_main.py", read(FOLDER + "/packages/_a2a_common_form_main.py")),
        (info + "/METADATA", metadata()),
        (info + "/WHEEL", b"Wheel-Version: 1.0\nGenerator: tsunagi common_form packages/build.py\n"
                          b"Root-Is-Purelib: true\nTag: py3-none-any\n"),
        (info + "/entry_points.txt", b"[console_scripts]\na2a-common-form = _a2a_common_form_main:main\n"),
        (info + "/top_level.txt", b"_a2a_common_form_main\ncommon_form\n"),
        (info + "/LICENSE", read("LICENSE")),
        (info + "/VENDORED.json", vendored(commit)),
    ]
    record = "".join("%s,sha256=%s,%d\n" % (n, base64.urlsafe_b64encode(hashlib.sha256(b).digest()).rstrip(b"=").decode(),
                                            len(b)) for n, b in files) + info + "/RECORD,,\n"
    files.append((info + "/RECORD", record.encode()))
    path = os.path.join(out, "a2a_common_form-%s-py3-none-any.whl" % VERSION)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:   # stored: no zlib whose output could vary
        for n, b in files:
            zi = zipfile.ZipInfo(n, WHEEL_TIME)
            zi.external_attr = 0o644 << 16
            zi.compress_type = zipfile.ZIP_STORED
            z.writestr(zi, b)
    with open(path, "wb") as f:
        f.write(buf.getvalue())
    return path


def npm(out, commit):
    """The folder npm pack makes the tarball from."""
    d = os.path.join(out, "npm")
    os.makedirs(d)
    package = {
        "name": NAME, "version": VERSION, "description": SUMMARY, "license": "MIT", "type": "module",
        "main": "./common_form.mjs", "exports": "./common_form.mjs", "bin": {NAME: "cli.mjs"},
        "files": ["common_form.mjs", "cli.mjs", "VENDORED.json"], "engines": {"node": ">=20"},
        "repository": {"type": "git", "url": "git+%s.git" % REPOSITORY, "directory": FOLDER},
        "homepage": "%s/tree/main/%s#readme" % (REPOSITORY, FOLDER), "bugs": REPOSITORY + "/issues",
        "keywords": ["a2a", "agent-card", "rfc8785", "jcs", "signature"], "sideEffects": False,
    }
    for name, b in (("package.json", (json.dumps(package, indent=2) + "\n").encode()), ("common_form.mjs", read(CHECK_JS)),
                    ("cli.mjs", read(FOLDER + "/packages/cli.mjs")), ("README.md", read(FOLDER + "/packages/README.md")),
                    ("LICENSE", read("LICENSE")), ("VENDORED.json", vendored(commit))):
        with open(os.path.join(d, name), "wb") as f:
            f.write(b)
    return d


def main(argv):
    args = list(argv)
    no_git = "--no-git" in args
    if no_git:
        args.remove("--no-git")
    if len(args) != 2 or args[0] != "--out":
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    out = args[1]
    if os.path.exists(out) and os.listdir(out):
        print("refuse: %s is not empty" % out, file=sys.stderr)
        return 2
    os.makedirs(out, exist_ok=True)
    commit = None if no_git else committed(COPIED)
    w = wheel(out, commit)
    d = npm(out, commit)
    print("%s %s from %s" % (NAME, VERSION, commit or "the files as they are (no commit named)"))
    print("  %s  %s" % (sha256(open(w, "rb").read()), os.path.basename(w)))
    print("  npm/ for npm pack: %s" % ", ".join(sorted(os.listdir(d))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
