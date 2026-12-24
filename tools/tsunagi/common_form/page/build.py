#!/usr/bin/env python3
"""The page index.html beside this file: common_form.mjs of this checkout, byte for byte, and the few lines that show what it
answers, in one file that asks the network for nothing.

    build.py            write index.html
    build.py --check    exit 1 unless index.html is exactly what this checkout builds

Standard library only. The policy in the page names the script and the style by their sha256, so a browser runs these and
no other, and default-src 'none' leaves no way to send anything anywhere."""
import base64
import hashlib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def text(*name):
    with open(os.path.join(HERE, *name), encoding="utf-8", newline="") as f:
        return f.read()


def pin(s):
    return "'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")


def build(policy=True):
    program, page, style = text("..", "common_form.mjs"), text("page.js"), text("style.css")
    for name, s in (("common_form.mjs", program), ("page.js", page)):
        if "</script" in s.lower() or "<!--" in s or "\r" in s:
            raise SystemExit("%s holds a text that ends or changes a script element" % name)
    head = "default-src 'none'; script-src %s; style-src %s; base-uri 'none'; form-action 'none'" % (pin(program + page), pin("\n" + style))
    parts = {"POLICY": '<meta http-equiv="Content-Security-Policy" content="%s">' % head if policy else "",
             "STYLE": style, "PROGRAM_SHA": hashlib.sha256(program.encode("utf-8")).hexdigest(), "PROGRAM": program, "PAGE": page}
    out = []
    for i, part in enumerate(text("template.html").split("@@")):
        out.append(parts.pop(part) if i % 2 else part)
    if parts:
        raise SystemExit("the template does not use %s" % ", ".join(parts))
    return "".join(out)


def main(argv):
    path = os.path.join(HERE, "index.html")
    if argv == ["--check"]:
        same = os.path.exists(path) and text("index.html") == build()
        print("index.html is what this checkout builds" if same else "index.html is not what this checkout builds: run build.py")
        return 0 if same else 1
    if argv:
        print(__doc__)
        return 2
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(build())
    print("index.html, %d bytes" % os.path.getsize(path))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
