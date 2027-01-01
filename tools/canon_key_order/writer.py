#!/usr/bin/env python3
"""canon-key-order-v0: this project's Python writer of the member order of RFC 8785 (JCS), section 3.2.3.

    python3 -I writer.py --batch IN OUT      the board's batch: [{"name", "input"}] in, {"<name>": {"canonical_hex"}} out
    python3 -I writer.py TEXT                one JSON text in, its canonical bytes as hex out

Written from RFC 8785 alone (sections 3.2.2 and 3.2.3), standard library only. Each object is written member by member,
its names sorted by their UTF-16 code units compared as unsigned integers, at every level; an array keeps its order. A
string is written as ECMAScript's JSON.stringify writes it (RFC 8785 3.2.2.2). Only the numbers this corpus uses are
written: integers of magnitude below 2^53, as decimal digits (RFC 8785 3.2.2.3 for such a value). Any other number, and a
string that is not valid Unicode, is refused rather than guessed. The member names are never put into a new mapping and
handed to a serializer, which is the mistake the corpus is about (a JavaScript object lists the names that are array
indices first, in number order; Python's sort_keys and Go's encoding/json sort by code point).
"""
import json
import sys

SHORT = {0x22: '\\"', 0x5C: "\\\\", 0x08: "\\b", 0x0C: "\\f", 0x0A: "\\n", 0x0D: "\\r", 0x09: "\\t"}


class Refused(ValueError):
    pass


def utf16_key(name):
    """The name as its UTF-16 code units; bytes of UTF-16BE compare as the code units do."""
    return name.encode("utf-16-be", "surrogatepass")


def string(s):
    out = ['"']
    for ch in s:
        c = ord(ch)
        if 0xD800 <= c <= 0xDFFF:
            raise Refused("a string that is not valid Unicode (a lone surrogate)")
        if c in SHORT:
            out.append(SHORT[c])
        elif c < 0x20:
            out.append("\\u%04x" % c)
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def value(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        if abs(v) >= 2 ** 53:
            raise Refused("an integer this writer does not write (magnitude 2^53 or more)")
        return str(v)
    if isinstance(v, float):
        raise Refused("a number with a fraction or an exponent, which this corpus does not use")
    if isinstance(v, str):
        return string(v)
    if isinstance(v, list):
        return "[" + ",".join(value(x) for x in v) + "]"
    if isinstance(v, dict):
        names = sorted(v, key=utf16_key)
        return "{" + ",".join(string(k) + ":" + value(v[k]) for k in names) + "}"
    raise Refused("not a JSON value: %r" % type(v).__name__)


def _pairs(pairs):
    seen = {}
    for k, x in pairs:
        if k in seen:
            raise Refused("a member name used twice in one object")
        seen[k] = x
    return seen


def _no_constant(t):
    raise Refused("the non-finite constant %s" % t)


def canonical(text):
    """The canonical UTF-8 bytes of one JSON text."""
    v = json.loads(text, object_pairs_hook=_pairs, parse_constant=_no_constant)
    return value(v).encode("utf-8")


def batch(src, dst):
    cases = json.load(open(src, encoding="utf-8"))
    out = {}
    for c in cases:
        try:
            out[c["name"]] = {"canonical_hex": canonical(c["input"]).hex()}
        except Refused as e:
            out[c["name"]] = {"rejected": True, "why": str(e)}
        except Exception as e:
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, e)}
    json.dump(out, open(dst, "w", encoding="utf-8", newline="\n"), indent=1, sort_keys=True)
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "--batch":
        sys.exit(batch(a[1], a[2]))
    if len(a) == 1:
        print(canonical(a[0]).hex())
        sys.exit(0)
    raise SystemExit(__doc__)
