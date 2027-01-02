"""Reader for order-record-holder-v0 (SPEC.md beside this file): what is known about a signed record that somebody else keeps.

    python3 reader.py CASE.json                 one case, prints its answer
    python3 reader.py --batch IN.json OUT.json   a TSUNAGI batch: IN is [{"name", "case"}], OUT is {name: answer}

Needs the `cryptography` package for Ed25519.
"""
import base64
import hashlib
import json
import re
import sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

REPLIES = ("returned", "not_found", "no_answer")


def hexed(v, digits):
    return isinstance(v, str) and re.fullmatch("[0-9a-f]{%d}" % digits, v) is not None


def unpack(v):
    """The bytes a holder returned, or None when the text is not standard Base64 with its padding."""
    if not isinstance(v, str) or not re.fullmatch(r"[A-Za-z0-9+/]*={0,2}", v) or len(v) % 4:
        return None
    raw = base64.b64decode(v)
    return raw if base64.b64encode(raw).decode() == v else None   # unused bits set: the same bytes in another spelling


def signed(key_hex, raw, sig_hex):
    if raw is None or not hexed(sig_hex, 128):
        return False
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key_hex)).verify(bytes.fromhex(sig_hex), raw)
        return True
    except (InvalidSignature, ValueError):
        return False


def read(case):
    key, named, replies = case["signer"]["ed25519_public_hex"], case["named_sha256"], case["replies"]
    if not hexed(key, 64) or not (named is None or hexed(named, 64)) or not isinstance(replies, list):
        raise ValueError("not a case")
    if any(not isinstance(r, dict) or r.get("reply") not in REPLIES for r in replies):
        raise ValueError("no such reply")
    copies, proper = set(), set()
    for r in replies:
        if r["reply"] != "returned":
            continue
        raw = unpack(r.get("bytes_base64"))
        if not signed(key, raw, r.get("sig_hex")):
            copies.add("invalid")
        elif named is not None and hashlib.sha256(raw).hexdigest() != named:
            copies.add("other")
        else:
            copies.add("valid")
            proper.add(raw)
    if len(proper) > 1:   # only when nobody wrote the digest down: two signed records, and no way to tell which one counts
        copies = {"other"}
    copy = next((c for c in ("valid", "other", "invalid") if c in copies), "none")
    said = {r["reply"] for r in replies}
    holder = next((h for h in REPLIES if h in said), "no_answer")
    shown = copy == "valid"
    return {"holder": holder, "copy": copy, "record": "shown" if shown else "unknown", "next": "use_it" if shown else "ask_again"}


def batch(src, dst):
    with open(src, encoding="utf-8") as f:
        cases = json.load(f)
    out = {}
    for c in cases:
        try:
            out[c["name"]] = read(c["case"])
        except Exception as e:  # one unreadable case must not stop the others
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:120])}
    with open(dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--batch":
        batch(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        with open(sys.argv[1], encoding="utf-8") as f:
            print(json.dumps(read(json.load(f))))
    else:
        sys.exit(__doc__.strip())
