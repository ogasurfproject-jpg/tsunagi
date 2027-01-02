#!/usr/bin/env python3
"""The manifest of a TSUNAGI release: what a tag of this repository fixes, in a form anyone can regenerate.

    python3 -I tools/tsunagi/fetch_hs.py
    python3 -I tools/tsunagi/release_manifest.py write releases/vX.Y.Z.json
    python3 -I tools/tsunagi/release_manifest.py check releases/vX.Y.Z.json
    python3 -I tools/tsunagi/release_manifest.py compare releases/vA.json releases/vB.json

A manifest names every corpus a single row can be scored on, with its referee, its number of cases and the sha256 of its
cases as the board loads them, and the sha256 of the files a pinned user depends on: the workflows, the registry of
implementations and the pin of the HORIZON SHIELD files. It holds no time and no commit of its own, so the same checkout
always writes the same bytes. The tag of a release points at the commit that adds its manifest; `check`, run in a checkout
of that tag after fetch_hs.py, says whether the bytes still match.

`compare` lists what changed between two releases. A corpus that keeps its name keeps its cases: if the cases of a named
corpus differ between two releases, `compare` exits 1, because GOVERNANCE.md asks that such a change get the agreement of
the authors scored on it, and RELEASING.md asks that it come under a new corpus name instead.
"""

import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCHEMA = "tsunagi-release-manifest-v1"
FILES = [
    ".github/workflows/tsunagi-adequacy.yml",
    ".github/workflows/tsunagi-board.yml",
    ".github/workflows/tsunagi-conformance-outside.yml",
    ".github/workflows/tsunagi-conformance.yml",
    ".github/workflows/tsunagi-preview.yml",
    "tools/tsunagi/hs_pin.json",
    "tools/tsunagi/implementations.json",
    "tools/tsunagi/requirements/adequacy.txt",
    "tools/tsunagi/requirements/board.txt",
    "tools/tsunagi/requirements/checker.txt",
    "tools/tsunagi/requirements/kvrm.txt",
]


def _default(o):
    if isinstance(o, (bytes, bytearray)):
        return {"$bytes": bytes(o).hex()}
    if isinstance(o, (set, frozenset)):
        return sorted(o)
    raise TypeError("cannot fix a value of type %s in a manifest" % type(o).__name__)


def digest(value):
    """sha256 of the value as sorted, compact JSON; bytes as {"$bytes": hex}, sets as sorted lists."""
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), default=_default)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def file_sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _loaders(rb):
    """(name, referee, load) for every corpus a single row can be scored on, in the order ci_run.py lists them."""
    out = []
    for name in rb.A2A_CARD_CORPORA:
        out.append((name, "a2a_card_readings", lambda n=name: rb.load_a2a_card_corpus(n)[0]))
    for name in rb.CROSSWALK_CORPORA:
        out.append((name, "crosswalk_findings", lambda n=name: rb.load_crosswalk_expected(n)[0]["cases"]))
    for name in rb.REFEREE.CORPORA:
        out.append((name, "batch_referee", lambda n=name: rb.REFEREE.load_corpus(n, rb.NENRIN)[0]))
    for name in rb.CANONICAL_CORPORA:
        out.append((name, "batch_canonical_referee", lambda n=name: rb.load_canonical_corpus(n)[0]))
    for name in rb.APPROVAL_CORPORA:
        out.append((name, "batch_approval_referee", lambda n=name: rb.load_approval_corpus(n)[0]))
    for label, mod in (("batch_receipt_referee", rb.RECEIPT), ("batch_lostack_referee", rb.LOSTACK),
                       ("batch_payment_referee", rb.PAYMENT), ("batch_v4lab_referee", rb.V4LAB),
                       ("batch_trace_referee", rb.TRACE), ("batch_cll_referee", rb.CLL),
                       ("batch_receiptos_referee", rb.RECEIPTOS), ("batch_avow_referee", rb.AVOW),
                       ("batch_kvrm_reference_referee", rb.KVRMREF), ("batch_ai_catalog_referee", rb.AICATALOG),
                       ("batch_n3_referee", rb.N3)):
        for name in mod.CORPORA:
            out.append((name, label, lambda n=name, m=mod: m.load(n)[0]))
    return out


def build(rb=None, root=ROOT):
    """The manifest of this checkout, as a dict."""
    if rb is None:
        sys.path.insert(0, HERE)
        import ci_run
        rb = ci_run.board_module()
    corpora = {}
    for name, referee, load in _loaders(rb):
        cases = load()
        corpora[name] = {"referee": referee, "cases": len(cases), "cases_sha256": digest(cases)}
    for name, count in rb.MHW.CORPORA.items():
        # built from the author's repository at the pinned commit only during a run; the pin fixes it
        corpora[name] = {"referee": "batch_mhw_referee", "cases": count, "cases_sha256": None,
                         "fixed_by": "the commit in the corpus name, built during the run"}
    for name, count in rb.VR.CORPORA.items():
        corpora[name] = {"referee": "batch_vr_referee", "cases": count, "cases_sha256": None,
                         "fixed_by": "the commit in the corpus name, built during the run"}
    files = {p: file_sha256(os.path.join(root, p)) for p in FILES if os.path.exists(os.path.join(root, p))}
    with open(os.path.join(root, "tools/tsunagi/hs_pin.json"), encoding="utf-8") as f:
        pin = json.load(f)
    return {
        "schema": SCHEMA,
        "what": "What this tag of ogasurfproject-jpg/tsunagi fixes. Regenerate it in a checkout of the tag after "
                "tools/tsunagi/fetch_hs.py with tools/tsunagi/release_manifest.py check.",
        "horizon_shield_pin": {"repo": pin["repo"], "commit": pin["commit"]},
        "files": files,
        "corpora": dict(sorted(corpora.items())),
        "corpus_count": len(corpora),
    }


def dump(manifest):
    return json.dumps(manifest, indent=1, sort_keys=False, ensure_ascii=False) + "\n"


def compare(old, new):
    """(added, removed, changed) corpus names; changed = same name, different cases."""
    a, b = old["corpora"], new["corpora"]
    added = sorted(set(b) - set(a))
    removed = sorted(set(a) - set(b))
    changed = sorted(n for n in set(a) & set(b)
                     if (a[n]["cases"], a[n]["cases_sha256"]) != (b[n]["cases"], b[n]["cases_sha256"]))
    return added, removed, changed


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    if len(a) == 2 and a[0] == "write":
        text = dump(build())
        os.makedirs(os.path.dirname(os.path.abspath(a[1])), exist_ok=True)
        with open(a[1], "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print("wrote %s (%d corpora, sha256 %s)" % (a[1], json.loads(text)["corpus_count"],
                                                     hashlib.sha256(text.encode("utf-8")).hexdigest()))
        return 0
    if len(a) == 2 and a[0] == "check":
        with open(a[1], encoding="utf-8") as f:
            kept = f.read()
        now = dump(build())
        if now == kept:
            print("%s matches this checkout byte for byte" % a[1])
            return 0
        added, removed, changed = compare(json.loads(kept), json.loads(now))
        print("%s does not match this checkout. Corpora added %s, removed %s, changed %s; files or pin may differ too."
              % (a[1], added or "none", removed or "none", changed or "none"), file=sys.stderr)
        return 1
    if len(a) == 3 and a[0] == "compare":
        with open(a[1], encoding="utf-8") as f:
            old = json.load(f)
        with open(a[2], encoding="utf-8") as f:
            new = json.load(f)
        added, removed, changed = compare(old, new)
        print("added: %s" % (", ".join(added) or "none"))
        print("removed: %s" % (", ".join(removed) or "none"))
        print("changed under the same name: %s" % (", ".join(changed) or "none"))
        return 1 if changed else 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
