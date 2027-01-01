#!/usr/bin/env python3
"""Build tools/tsunagi/expected/nosai-kvrm-n3-rule5-draft2-5e3d8de1.json from the pinned packet.

    python3 -I build_corpus.py PACKET > ../tsunagi/expected/nosai-kvrm-n3-rule5-draft2-5e3d8de1.json

PACKET is the directory nosai-kvrm-receiptos-n3-rule5-draft2 of pipavlo82/erc8373-independent-review at commit 5e3d8de.
Every file that is taken from it has to be the one that is listed here, which is what its SHA256SUMS says at that commit.
"""
import hashlib
import json
import os
import sys

COMMIT = "5e3d8de1e859d4ae569e54f4d9efb75c183c2a87"
FOLDER = "nosai-kvrm-receiptos-n3-rule5-draft2"
SUMS = "2e7c239bd3b761e40bd1c67ad99de52c56df8c8a9cfbb88f31df594ac740577b"                       # sha256 of the packet's SHA256SUMS
FILES = ("claim.json", "config.json", "evidence.json", "receipt.json", "registry.json")
DIFFERS = {"C": "nothing", "D": "threshold 0.5, with the digest that belongs to it", "E": "threshold 0.5, with the old digest",
           "F": "only the digest: the one that belongs to 0.5", "G": "one more member, threshold_override 0.5, with the old digest",
           "H": "calibrator.version 1.0.1, with the digest that belongs to it"}


def main(argv):
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2

    def data(name):
        with open(os.path.join(argv[0], *name.split("/")), "rb") as f:
            return f.read()
    sums = data("SHA256SUMS")
    if hashlib.sha256(sums).hexdigest() != SUMS:
        raise SystemExit("this is not the packet at %s" % COMMIT[:7])
    listed = dict(reversed(line.split()) for line in sums.decode("ascii").splitlines())

    def text(name):
        raw = data(name)
        if hashlib.sha256(raw).hexdigest() != listed[name]:
            raise SystemExit("%s is not the file that SHA256SUMS lists" % name)
        return raw.decode("ascii")
    doc = {"schema": "hs-tsunagi-n3-corpus-v0", "corpus": "nosai-kvrm-n3-rule5-draft2-5e3d8de1",
           "source": {"repo": "https://github.com/pipavlo82/erc8373-independent-review", "commit": COMMIT, "folder": FOLDER},
           "licence": "CC0-1.0, except the KVRM fixture material in the files: Copyright (c) 2026 Robert Price, MIT, notice in tools/n3_rule5_draft2/KVRM-MIT.txt",
           "cases": [{"name": c, "differs": DIFFERS[c], "files": {f: text("inputs/%s/%s" % (c, f)) for f in FILES},
                      "want": {"exit": 0, "record": text("expected/%s.json" % c)}} for c in "CDEFGH"]}
    sys.stdout.write(json.dumps(doc, indent=1, ensure_ascii=True) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
