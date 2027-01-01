#!/usr/bin/env python3
"""TSUNAGI adapter for this project's reader of the CLL signed checkpoint under draft -06 (parse "batch_cll_referee"):
the programs of tools/cll_signed_checkpoint_reader/v06, on the board's CLL corpora of checkpointed-local-log at 41f5850
(cll_corpus.py: cll-03-signature-v2 and the four groups of cll-checkpoint-conformance-06-v1).

    python3 -I -B hs_cll_reader_06_batch.py IN OUT

It loads the programs by path, after checking that each one is the bytes whose sha256 v06/SHA256SUMS names (the pins
below; mmr06.py is the MMR arithmetic the others load), and calls them the way their own main does on each case of the
batch: sig03_check.verify for the signature set, ed_check.verify with the strict rule of -06 ("Ed25519 verification") for
the COSE Ed25519 group (over the Sig_structure of its protected header and payload, with the kid as the key, as ed_check's
main does), rc_check.verify_receipt with the outer tag not counted as a level and the RFC 9162 leaf rule for the receipts,
and oc_check.outcome for the outcomes and for the encodings (with the key list the case gives, null for every encoding
case). It writes {"<case>": {"value": ...}} per case, or {"error": "..."} when a program raises something other than its
own refusal. It decides nothing: the board's referee (cll_corpus.py) compares.

The reader of draft -03 (the four programs beside v06/, on the corpora of ed8cd5e) has its own adapter,
hs_cll_reader_batch.py, unchanged. Both need cryptography (with ML-DSA) and dilithium-py, at the same pinned versions in
the same virtual environment, tsunagi-hs-cll-venv in the system's temporary directory; this adapter runs itself again with
that environment's Python when it is started with another.
"""
import base64
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
READER = os.path.abspath(os.path.join(HERE, "..", "..", "cll_signed_checkpoint_reader", "v06"))
# (sha256, file): the hash first, so that no line reads as a name followed by a secret
PINNED = (
    ("fcb30449728ff51aa2229603bdef90bf33eadcf2ce294ab6fa3bec5e90c431fa", "sig03_check.py"),
    ("22ac98daff36893323f560c0a7518b9cc91fa58c3ee1cccf82ac85a332bce2c6", "ed_check.py"),
    ("c421e67af8166355b594270b54839adc092dfe3dfd1dcd243bbfda123f632b31", "rc_check.py"),
    ("c48d859b2f6ba1230b49aaf9de286d9435907295f3a1f20136d8e33925c08bb5", "oc_check.py"),
    ("03e5835b8f2b8da6b77398461f56f798a9640bb5e2be4ff4e48478aa81400e81", "mmr06.py"),
)
VENV = os.path.join(tempfile.gettempdir(), "tsunagi-hs-cll-venv")
SIG03 = "cll-03-signature-v2"
C06 = "cll-checkpoint-conformance-06-v1"


def load(name):
    for sha, f in PINNED:
        raw = open(os.path.join(READER, f), "rb").read()
        if hashlib.sha256(raw).hexdigest() != sha:
            raise SystemExit("tools/cll_signed_checkpoint_reader/v06/%s is not the pinned bytes (%s)" % (f, sha[:16]))
    spec = importlib.util.spec_from_file_location(name, os.path.join(READER, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(src, dst):
    batch = json.load(open(src, encoding="utf-8"))
    corpus = batch["corpus"]
    out = {}
    if corpus == SIG03:
        s3 = load("sig03_check")
        for c in batch["cases"]:
            try:
                out[c["id"]] = {"value": s3.verify(c, batch["payloads"])[0]}
            except Exception as e:
                out[c["id"]] = {"error": "%s: %s" % (type(e).__name__, e)}
    elif corpus == C06 + "/ed25519-cose":
        ed = load("ed_check")
        for c in batch["cases"]:
            try:
                top, _ = ed.dec(bytes.fromhex(c["cose_hex"]))
                prot_b, _, payload, sig = top[2]
                prot, _ = ed.dec(prot_b)
                out[c["id"]] = {"value": ed.verify(prot[4], ed.tbs(prot_b, payload), sig, True)}
            except Exception as e:
                out[c["id"]] = {"error": "%s: %s" % (type(e).__name__, e)}
    elif corpus == C06 + "/receipt":
        rc = load("rc_check")
        rc.TAGLEVEL = 0
        auth, eh = bytes.fromhex(batch["authority_public_key_hex"]), bytes.fromhex(batch["entry_hash_hex"])
        for c in batch["cases"]:
            try:
                ok = rc.verify_receipt(base64.b64decode(c["receipt_b64"]), auth, eh, c["tree_size"], c["leaf_index"], "rfc9162")
            except rc.Bad:
                ok = False
            except Exception as e:
                out[c["id"]] = {"error": "%s: %s" % (type(e).__name__, e)}
                continue
            out[c["id"]] = {"value": ok}
    elif corpus in (C06 + "/outcome", C06 + "/encoding"):
        oc = load("oc_check")
        for c in batch["cases"]:
            try:
                out[c["id"]] = {"value": oc.outcome(bytes.fromhex(c["statement_hex"]), c["keys"])[0]}
            except Exception as e:
                out[c["id"]] = {"error": "%s: %s" % (type(e).__name__, e)}
    else:
        raise SystemExit("not a CLL corpus of draft -06: %r" % corpus)
    json.dump(out, open(dst, "w", encoding="utf-8", newline="\n"), indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    if os.path.realpath(sys.prefix) != os.path.realpath(VENV):
        py = os.path.join(VENV, *(("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")))
        if not os.path.exists(py):
            raise SystemExit("no virtual environment at %s: the row's setup makes it" % VENV)
        if os.name == "nt":   # Windows: execv returns to the caller at once, before the new process has written anything
            sys.exit(subprocess.call([py, "-I", "-B", os.path.abspath(__file__)] + sys.argv[1:]))
        os.execv(py, [py, "-I", "-B", os.path.abspath(__file__)] + sys.argv[1:])
    sys.exit(main(sys.argv[1], sys.argv[2]))
