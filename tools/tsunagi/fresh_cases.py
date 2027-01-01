#!/usr/bin/env python3
"""Fresh cases for the TSUNAGI board: new cases every night for the corpora whose answers can be made, not only looked up.

The corpora on the board are frozen and public, answers included, so a passing cell says that a program gives the
published answers, and a program written to those answers would pass too. Each night this file makes cases nobody has
seen, in the form of a corpus the program already reads, and the board hands them to the same command in the same job.
The command, the batch's form and the answer's form are the corpus's own; only the cases are new.

Where the cases come from. The plan job of the night draws 32 random bytes (the seed) and the board writes them down.
Everything here is computed from the seed: the same seed and the same commit of this file give the same cases and the
same answers, byte for byte, on any machine with Python 3 and nothing installed. So anyone can make a night's cases
again, read them, and run any program on them:

    python3 -I tools/tsunagi/fresh_cases.py --board ops/tsunagi/board.json --corpus trace-anchor-inclusion-v1 \\
        --batch in.json --answers answers.json --notes notes.json

Where the answers come from. Each case is built from its answer: a value is made first and then written twice, once
loosely (the input) and once in the corpus's canonical form (the answer); a tree is built and a proof cut from it; a
record is signed. A case that must be refused is such a case changed in one place, and the notes say which place. No
reader, of this project or of anyone else, is asked for an answer, and this file imports none of them.

What the cases are. Only the kinds of case the public corpus already holds, with new values, sizes, positions and keys:
each maker below names the kinds. A case's name is a number and says nothing about its answer. The notes, which say what
each case is, are not in the batch.

What a right answer on every fresh case shows: that the program, at that commit, gave the answer on cases that did not
exist before the night. It does not show that it was given honestly on purpose: the makers are public, and a program
that ran this file could copy the answers, in its own public source. What a wrong answer shows: that the program and
this file read the corpus's rule differently on that case. Which of the two is wrong is for people to say, and this file
can be the one.

Standard library only. Makers never look at a clock, the network, the environment or a random source.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sys

SCHEMA = "hs-tsunagi-fresh-v1"
SEED = re.compile(r"[0-9a-f]{64}")
SAFE = 9007199254740991


# ---- drawing from the seed -------------------------------------------------------------------------------------------

class Draw:
    """A stream of bytes computed from the seed and a label: block i is SHA-256(key || i as 8 bytes), where key is
    SHA-256("hs-tsunagi-fresh-v1" || 0x00 || the seed's 32 bytes || the label)."""

    def __init__(self, seed, label):
        if not isinstance(seed, str) or not SEED.fullmatch(seed):
            raise ValueError("the seed is 64 lowercase hex digits")
        self.key = hashlib.sha256(SCHEMA.encode() + b"\x00" + bytes.fromhex(seed) + label.encode("utf-8")).digest()
        self.block, self.buf = 0, b""

    def bytes(self, n):
        while len(self.buf) < n:
            self.buf += hashlib.sha256(self.key + self.block.to_bytes(8, "big")).digest()
            self.block += 1
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def below(self, n):
        """A whole number from 0 to n - 1, each as likely as another (values past the last whole multiple of n are drawn again)."""
        if n < 1:
            raise ValueError("nothing to draw from")
        top = (1 << 64) - (1 << 64) % n
        while True:
            v = int.from_bytes(self.bytes(8), "big")
            if v < top:
                return v % n

    def between(self, lo, hi):
        return lo + self.below(hi - lo + 1)

    def pick(self, seq):
        return seq[self.below(len(seq))]

    def chance(self, k, n):
        return self.below(n) < k

    def shuffled(self, seq):
        out = list(seq)
        for i in range(len(out) - 1, 0, -1):
            j = self.below(i + 1)
            out[i], out[j] = out[j], out[i]
        return out

    def hex(self, n):
        return self.bytes(n).hex()


# ---- JSON values, their loose and canonical forms --------------------------------------------------------------------
# A value is None, True, False, a string, Num, a list, or Obj (a list of name and value pairs, so that a name can appear
# twice where a case needs it). Raw is text written as it is, where a case needs text that is not JSON.

class Num:
    def __init__(self, text, canonical):
        self.text, self.canonical = text, canonical   # as the input writes it, as the canonical form writes it


class Obj:
    def __init__(self, pairs):
        self.pairs = list(pairs)


class Raw:
    def __init__(self, text):
        self.text = text


LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
PLAIN = LETTERS + "0123456789 -_.:/,;+*=@#$%&()!?'~^|<>[]{}"
ESCAPED = "\"\\/\b\f\n\r\t\x00\x01\x1f\x0b"
LATIN = "\u00e9\u00df\u00f1\u0153\u0416\u03a9\u05d0\u0627"
WIDE = "\u898b\u7a4d\u66f8\u58c1\u5de5\u4e8b\u30ea\u3042\uac00\u2028\u2029\u20ac"
HIGH = "\ue000\uf8ff\ufb33\uff5e\uffe5\uff61\ufffd"                       # above the surrogates, below U+10000
ASTRAL = "\U00010000\U0001f600\U0001f527\U00020bb7\U0001d11e\U0010fffd"     # above U+FFFF: two code units in UTF-16
SHORT = {"\"": "\\\"", "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def text(d, lo=0, hi=12):
    """A string over the alphabets above, most of it plain."""
    out = []
    for _ in range(d.between(lo, hi)):
        k = d.below(20)
        out.append(d.pick(PLAIN if k < 11 else ESCAPED if k < 13 else LATIN if k < 15 else WIDE if k < 17 else HIGH if k < 18 else ASTRAL))
    return "".join(out)


def names(d, n, digits=True):
    """n different member names. Some are digits only (not where digits is False), and some differ only past U+FFFF, where
    the orders by code point and by UTF-16 unit part ways."""
    out = []
    while len(out) < n:
        k = d.below(10)
        s = (text(d, 1, 8) if k < 5 else str(d.below(300)) if k < 7 else
             "k" + d.pick(HIGH) if k == 7 else "k" + d.pick(ASTRAL) if k == 8 else d.pick(LETTERS) * d.between(1, 3))
        if s not in out and (digits or not s.isdigit()):
            out.append(s)
    return out


def units(u):
    """A UTF-16 code unit as an escape, in either case of hex."""
    return lambda d: "\\u" + (("%04x" if d.chance(1, 2) else "%04X") % u)


def loose_char(d, ch):
    c = ord(ch)
    if c < 0x20 or ch in "\"\\":
        if ch in SHORT and d.chance(3, 4):
            return SHORT[ch]
        return units(c)(d)
    if ch == "/" and d.chance(1, 3):
        return "\\/"
    if d.chance(1, 6 if c < 0x7f else 3):
        if c > 0xFFFF:
            v = c - 0x10000
            return units(0xD800 + (v >> 10))(d) + units(0xDC00 + (v & 0x3FF))(d)
        return units(c)(d)
    return ch


def loose_string(d, s):
    return "\"" + "".join(loose_char(d, ch) for ch in s) + "\""


def gap(d):
    return "" if d.chance(3, 5) else "".join(d.pick(" \t\n\r") if d.chance(1, 4) else " " for _ in range(d.between(1, 2)))


def loose(d, v):
    """v as a JSON text someone could have sent: space between the tokens, characters escaped or not."""
    if v is None or v is True or v is False:
        return {None: "null", True: "true", False: "false"}[v]
    if isinstance(v, str):
        return loose_string(d, v)
    if isinstance(v, (Num, Raw)):
        return v.text
    if isinstance(v, list):
        return "[" + ",".join(gap(d) + loose(d, x) + gap(d) for x in v) + ("" if v else gap(d)) + "]"
    return ("{" + ",".join(gap(d) + (k.text if isinstance(k, Raw) else loose_string(d, k)) + gap(d) + ":" + gap(d) + loose(d, x) + gap(d)
                           for k, x in v.pairs) + ("" if v.pairs else gap(d)) + "}")


def by_unit(s):
    return s.encode("utf-16-be")


def canonical_string(s, ascii_only):
    out = []
    for ch in s:
        c = ord(ch)
        if ch in SHORT:
            out.append(SHORT[ch])
        elif c < 0x20 or (ascii_only and 0x7e < c <= 0xFFFF):
            out.append("\\u%04x" % c)
        elif ascii_only and c > 0xFFFF:
            v = c - 0x10000
            out.append("\\u%04x\\u%04x" % (0xD800 + (v >> 10), 0xDC00 + (v & 0x3FF)))
        else:
            out.append(ch)
    return "\"" + "".join(out) + "\""


def canonical(v, order, ascii_only):
    """v in a canonical form: no space, members ordered by `order`, strings as canonical_string writes them."""
    if v is None or v is True or v is False:
        return {None: "null", True: "true", False: "false"}[v]
    if isinstance(v, str):
        return canonical_string(v, ascii_only)
    if isinstance(v, Num):
        return v.canonical
    if isinstance(v, int):
        return str(v)
    if isinstance(v, list):
        return "[" + ",".join(canonical(x, order, ascii_only) for x in v) + "]"
    pairs = v.pairs if isinstance(v, Obj) else list(v.items())
    return ("{" + ",".join(canonical_string(k, ascii_only) + ":" + canonical(x, order, ascii_only)
                           for k, x in sorted(pairs, key=lambda p: order(p[0]))) + "}")


def whole(d):
    """A whole number a double holds, written as JSON lets it be written: 7, 7.0, 7.00 or, when it ends in zeros, 7e3."""
    k = d.below(6)
    n = (0 if k == 0 else d.between(1, 9) if k == 1 else d.between(10, 99999) if k < 4 else d.between(SAFE - 1000, SAFE) if k == 4
         else d.between(1, SAFE))
    sign = "-" if n and d.chance(1, 4) else ""
    form = d.below(5)
    if form == 0 and n:
        z = len(str(n)) - len(str(n).rstrip("0"))
        e = d.between(1, 3)
        if z == 0 and n < 10 ** 12:
            return Num("%s%de%d" % (sign, n, e), "%s%d" % (sign, n * 10 ** e))
    if form <= 2 and n < 10 ** 15:
        return Num("%s%d.%s" % (sign, n, "0" * d.between(1, 2)), "%s%d" % (sign, n))
    return Num("%s%d" % (sign, n), "%s%d" % (sign, n))


def eighths(d):
    """A number with a short exact fraction (an odd count of eighths): one decimal text, the same in every rule here."""
    n = 2 * d.below(40000) + 1
    frac = {1: "125", 3: "375", 5: "625", 7: "875"}[n % 8]
    sign = "-" if d.chance(1, 4) else ""
    t = "%s%d.%s" % (sign, n // 8, frac)
    return Num(t + "0" * d.below(3), t)


def value(d, depth, number, digits=True):
    """A random value: number() makes a number, or None where the corpus's form holds none."""
    k = d.below(10 if depth > 0 else 6)
    if k < 3:
        return text(d)
    if k == 3:
        return d.pick((None, True, False))
    if k < 6:
        return number(d) if number else text(d, 1, 4)
    if k < 8:
        return [value(d, depth - 1, number, digits) for _ in range(d.below(5))]
    return Obj([(n, value(d, depth - 1, number, digits)) for n in names(d, d.below(5), digits)])


def obj(d, depth, number, lo=2, hi=6, digits=True):
    return Obj([(n, value(d, depth - 1, number, digits)) for n in names(d, d.between(lo, hi), digits)])


def numbered(d, made):
    """[(answer, what goes into the batch, note)] in a drawn order, each under a number that says nothing of its answer."""
    made = d.shuffled(made)
    ids = ["fresh-%03d" % (i + 1) for i in range(len(made))]
    return ids, made


# ---- canonical JSON --------------------------------------------------------------------------------------------------

def canonical_maker(order, ascii_only, number, refuse, accept=24, digits=True):
    def make(d):
        made = []
        for i in range(accept):
            v = obj(d, 1 + i % 3, number, digits=digits)
            made.append(({"canonical_hex": canonical(v, order, ascii_only).encode("utf-8").hex()}, loose(d, v),
                         "a made object, %d levels at most, written loosely" % (2 + i % 3)))
        for what, fault in refuse:
            made.append(({"rejected": True}, fault(d), what))
        ids, made = numbered(d, made)
        return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "input": x} for i, (_, x, _) in zip(ids, made)],
                {i: w for i, (_, _, w) in zip(ids, made)})
    return make


def _spot(d, v, kinds):
    """A container of one of `kinds` somewhere in v, chosen by the draw."""
    found = []

    def walk(x):
        if isinstance(x, kinds):
            found.append(x)
        for y in (x if isinstance(x, list) else [p[1] for p in x.pairs] if isinstance(x, Obj) else []):
            walk(y)
    walk(v)
    return d.pick(found)


def _base(d):
    """An object that holds an object and an array, so that every fault below has a place to go."""
    return Obj(obj(d, 2, None, 1, 3).pairs + [("m" + d.pick(LATIN), obj(d, 1, None, 1, 3)), ("n" + d.pick(WIDE), [text(d, 1, 4)])])


def _put(d, v, x):
    """x put into v: as an element of an array, or as a member under a new name."""
    at = _spot(d, v, (list, Obj))
    if isinstance(at, list):
        at.insert(d.below(len(at) + 1), x)
    else:
        at.pairs.insert(d.below(len(at.pairs) + 1), ("x" + d.hex(3), x))
    return v


def fault_number(d):
    return loose(d, _put(d, _base(d), Num(whole(d).text, "")))


def fault_duplicate(after_decoding):
    def make(d):
        v = _base(d)
        at = _spot(d, v, (Obj,))
        k = d.pick(LETTERS) + text(d, 0, 3) + d.hex(2)
        once = Raw(canonical_string(k, False))
        again = Raw("\"\\u%04x%s" % (ord(k[0]), once.text[2:])) if after_decoding else once
        for name in d.shuffled((once, again)):
            at.pairs.insert(d.below(len(at.pairs) + 1), (name, text(d, 0, 3)))
        return loose(d, v)
    return make


def fault_surrogate(kind):
    def make(d):
        hi, lo = "\\u%04x" % d.between(0xD800, 0xDBFF), "\\u%04x" % d.between(0xDC00, 0xDFFF)
        body = {"high": hi, "low": lo, "high-then-letter": hi + d.pick(LETTERS)}[kind]
        return loose(d, _put(d, _base(d), Raw("\"" + d.pick(LETTERS) + body + "\"")))
    return make


def fault_syntax(kind):
    def make(d):
        v = _base(d)
        if kind == "unclosed":
            return loose(d, v).rstrip()[:-1]
        if kind == "unquoted-name":
            at = _spot(d, v, (Obj,))
            at.pairs.insert(d.below(len(at.pairs) + 1), (Raw(d.pick(LETTERS) + d.hex(2)), True))
            return loose(d, v)
        return loose(d, _put(d, v, Raw(d.pick(("[\"%s\",]", "{\"%s\":true,}")) % d.hex(2))))
    return make


RVR_REFUSED = ([("a number in a form that holds none", fault_number)] * 4
               + [("a member name twice in one object", fault_duplicate(False))] * 3
               + [("a member name twice in one object once its escapes are read", fault_duplicate(True))] * 3
               + [("a high surrogate with no low one after it", fault_surrogate("high"))] * 2
               + [("a low surrogate with no high one before it", fault_surrogate("low"))] * 2
               + [("a high surrogate with a letter after it", fault_surrogate("high-then-letter"))] * 2
               + [("a comma after the last item", fault_syntax("trailing-comma"))] * 2
               + [("a member name without quotes", fault_syntax("unquoted-name"))] * 2
               + [("the closing bracket is missing", fault_syntax("unclosed"))] * 2)


def whole_or_eighths(d):
    return eighths(d) if d.chance(1, 4) else whole(d)


# ---- Ed25519 signing (RFC 8032 section 5.1.6), for records and checkpoints --------------------------------------------

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
BY = 4 * pow(5, P - 2, P) % P
BX = 15112221349535400772501151409588531511454012693041857206046113283949847762202


def ed_add(a, b):
    """Two points in affine coordinates on -x^2 + y^2 = 1 + d x^2 y^2, kept as (X, Y, Z, T)."""
    e = (a[1] - a[0]) * (b[1] - b[0]) % P
    f = (a[1] + a[0]) * (b[1] + b[0]) % P
    g = 2 * a[3] * b[3] * D % P
    h = 2 * a[2] * b[2] % P
    w, x, y, z = f - e, h - g, h + g, f + e
    return w * x % P, y * z % P, x * y % P, w * z % P


def ed_base(k):
    out, at = (0, 1, 1, 0), (BX, BY, 1, BX * BY % P)
    while k:
        if k & 1:
            out = ed_add(out, at)
        at = ed_add(at, at)
        k >>= 1
    zi = pow(out[2], P - 2, P)
    x, y = out[0] * zi % P, out[1] * zi % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


class Key:
    """An Ed25519 key made from 32 drawn bytes."""

    def __init__(self, d):
        h = hashlib.sha512(d.bytes(32)).digest()
        self.a = (int.from_bytes(h[:32], "little") & ((1 << 254) - 8)) | (1 << 254)
        self.prefix = h[32:]
        self.public = ed_base(self.a)

    def sign(self, message):
        r = int.from_bytes(hashlib.sha512(self.prefix + message).digest(), "little") % L
        rp = ed_base(r)
        k = int.from_bytes(hashlib.sha512(rp + self.public + message).digest(), "little") % L
        return rp + ((r + k * self.a) % L).to_bytes(32, "little")


def b64u(raw):
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def jcs(v):
    return canonical(v, by_unit, False).encode("utf-8")


def sha(*parts):
    return hashlib.sha256(b"".join(parts)).digest()


def flip(d, h):
    """A hex digest with one digit changed."""
    at = d.below(len(h))
    return h[:at] + d.pick([c for c in "0123456789abcdef" if c != h[at]]) + h[at + 1:]


def plain_text(d, lo=3, hi=12):
    return "".join(d.pick(LETTERS + "0123456789-._ ") for _ in range(d.between(lo, hi)))


def label(d, lo=3, hi=10):
    return "".join(d.pick("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(d.between(lo, hi)))


def meta(d, depth=2):
    """A random JSON value as Python values: strings, whole numbers, true, false, null, arrays and objects."""
    k = d.below(8 if depth > 0 else 5)
    if k < 2:
        return text(d)
    if k == 2:
        return d.pick((None, True, False))
    if k < 5:
        return d.pick((0, d.below(100), -d.below(100), d.below(SAFE), SAFE, -SAFE))
    if k == 5:
        return [meta(d, depth - 1) for _ in range(d.below(4))]
    return {n: meta(d, depth - 1) for n in names(d, d.below(5))}


# ---- TRACE: anchors, records, policies --------------------------------------------------------------------------------

def merkle(leaves):
    """RFC 9162 section 2.1.1: the root of a list of leaf hashes (not empty)."""
    if len(leaves) == 1:
        return leaves[0]
    k = 1
    while k * 2 < len(leaves):
        k *= 2
    return sha(b"\x01", merkle(leaves[:k]), merkle(leaves[k:]))


def path(i, leaves):
    """RFC 9162 section 2.1.3.1: the audit path of leaf i, nearest sibling first."""
    if len(leaves) == 1:
        return []
    k = 1
    while k * 2 < len(leaves):
        k *= 2
    return path(i, leaves[:k]) + [merkle(leaves[k:])] if i < k else path(i - k, leaves[k:]) + [merkle(leaves[:k])]


def claim_ascii(c):
    """Registry Anchor Format v1 section 1: members by code point, every character past ASCII escaped."""
    return canonical(c, lambda s: s, True).encode("ascii")


def anchor_claim(d):
    c = {"transparency": "https://log.example.org/batches/" + label(d), "subject": "agent-" + text(d, 0, 6),
         "iat": d.between(1, 2 ** 31), "signature": "fixture-signature-" + d.hex(4)}
    if d.chance(1, 2):
        c["metadata"] = {n: meta(d, 1) for n in names(d, d.between(1, 4))}
    return c


def batch_of(d, n, claim, lead=b"\x00", form=claim_ascii):
    """n leaves with the claim at a drawn place: (index, leaf hashes). The others are hashes of drawn bytes."""
    i = d.below(n)
    leaves = [d.bytes(32) for _ in range(n)]
    leaves[i] = sha(lead, form(claim))
    return i, leaves


def size_of(d, lo=1):
    return d.pick([n for n in (1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 13, 16, 17, 21, 31, 32, 33, 50, 64, 65, 100) if n >= lo])


def changed_claim(d, c):
    """The claim with one of its values changed."""
    c = dict(c)
    k = d.pick(("subject", "signature", "iat"))
    c[k] = c[k] + 1 if k == "iat" else c[k] + d.pick(LETTERS)
    return c, k


def anchor_receipt(i, leaves, p=None, prefix="sha256:"):
    return {"leaf_index": i, "leaf_count": len(leaves), "audit_path": [prefix + x.hex() for x in (path(i, leaves) if p is None else p)],
            "merkle_root": prefix + merkle(leaves).hex()}


def make_anchor(d):
    made = []

    def good(lo=1):
        c = anchor_claim(d)
        i, leaves = batch_of(d, size_of(d, lo), c)
        return c, i, leaves
    for _ in range(20):
        c, i, leaves = good()
        made.append(("pass", (c, anchor_receipt(i, leaves)), "leaf %d of %d, with its own path" % (i, len(leaves))))
    for _ in range(3):
        c, i, leaves = good()
        bad, k = changed_claim(d, c)
        made.append(("fail", (bad, anchor_receipt(i, leaves)), "the claim's %s changed after it was anchored" % k))
    for _ in range(2):
        c, i, leaves = good()
        r = anchor_receipt(i, leaves)
        r["merkle_root"] = "sha256:" + flip(d, r["merkle_root"][7:])
        made.append(("fail", (c, r), "one digit of the root changed"))
    for _ in range(3):
        c, i, leaves = good(4)
        r = anchor_receipt(i, leaves)
        r["leaf_index"] = d.pick([j for j in range(len(leaves)) if j != i])
        made.append(("fail", (c, r), "the path of leaf %d under the index %d" % (i, r["leaf_index"])))
    for _ in range(2):
        c, i, leaves = good(8)
        r = anchor_receipt(i, leaves)
        r["audit_path"][0], r["audit_path"][-1] = r["audit_path"][-1], r["audit_path"][0]
        made.append(("fail", (c, r), "the path's first and last hash in each other's place")
                    if len(r["audit_path"]) > 1 else ("pass", (c, r), "a path of one hash"))
    for _ in range(2):
        c, i, leaves = good(2)
        r = anchor_receipt(i, leaves)
        r["audit_path"] = r["audit_path"][:-1]
        made.append(("fail", (c, r), "the path's last hash left out"))
    for _ in range(2):
        c, i, leaves = good()
        r = anchor_receipt(i, leaves)
        r["audit_path"] = r["audit_path"] + ["sha256:" + d.hex(32)]
        made.append(("fail", (c, r), "one hash more at the path's end"))
    c, i, leaves = good()
    r = anchor_receipt(i, leaves)
    r["leaf_index"] = len(leaves) + d.below(4)
    made.append(("fail", (c, r), "an index that is not below the count"))
    c, i, leaves = good()
    r = anchor_receipt(i, leaves)
    r["leaf_index"] = -1 - d.below(4)
    made.append(("fail", (c, r), "an index below zero"))
    c, i, leaves = good(2)
    r = anchor_receipt(i, leaves)
    r["audit_path"][0] = d.pick((r["audit_path"][0][7:], r["audit_path"][0][:-1], r["audit_path"][0][:-1] + "g"))
    made.append(("fail", (c, r), "a hash of the path that is not sha256: and 64 hex digits"))
    c = anchor_claim(d)
    i, leaves = batch_of(d, size_of(d), c, lead=b"")
    made.append(("fail", (c, anchor_receipt(i, leaves)), "a leaf hashed without its 0x00 byte"))
    c = dict(anchor_claim(d), subject="agent-" + d.pick(LATIN) + text(d, 1, 4))
    i, leaves = batch_of(d, size_of(d), c, form=lambda x: canonical(x, lambda s: s, False).encode("utf-8"))
    made.append(("fail", (c, anchor_receipt(i, leaves)), "a leaf over UTF-8 text where the format escapes"))
    c = dict(anchor_claim(d), metadata={"k" + d.pick(HIGH): 1, "k" + d.pick(ASTRAL): 2})
    i, leaves = batch_of(d, size_of(d), c, form=lambda x: canonical(x, by_unit, True).encode("ascii"))
    made.append(("fail", (c, anchor_receipt(i, leaves)), "a leaf whose members are ordered by UTF-16 unit"))
    ids, made = numbered(d, made)
    vectors = []
    for n, (_, (c, r), _) in zip(ids, made):
        # the registry entry that agrees with the receipt, as TRACE's own test builds it
        vectors.append({"id": n, "claim": c, "receipt": r, "entry": {
            "ts": "2026-10-15T00:00:00Z", "merkle_root": r["merkle_root"], "leaf_count": r["leaf_count"],
            "producer": "anchor-vectors/1.0.0", "batch_id": "anchor-vectors"}})
    return ({n: a for n, (a, _, _) in zip(ids, made)}, {"vectors": vectors}, {n: w for n, (_, _, w) in zip(ids, made)})


def trace_record(d, key):
    r = {"eat_profile": "tag:agentrust-io.com,2026:trace-v0.2", "iat": d.between(1700000000, 1800000000),
         "subject": "spiffe://%s.example/agent/%s" % (label(d), label(d)),
         "model": {"provider": label(d), "model_id": label(d) + "-" + str(d.below(100)), "version": text(d, 1, 8)},
         "runtime": {"platform": "software-only", "measurement": "sha256:" + d.hex(32)},
         "policy": {"bundle_hash": "sha256:" + d.hex(32), "enforcement_mode": "enforce"},
         "data_class": text(d, 1, 8), "build_provenance": {"slsa_level": d.below(4), "digest": "sha256:" + d.hex(32)},
         "appraisal": {"status": "affirming", "verifier": "https://%s.example/v1" % label(d)},
         "transparency": "https://%s.example/entries/%d" % (label(d), d.below(10 ** 6)),
         "cnf": {"jwk": {"kty": "OKP", "crv": "Ed25519", "x": b64u(key.public)}}}
    for n in names(d, d.below(4)):
        r["cnf"]["jwk"]["z" + n] = text(d, 0, 6)
    if d.chance(1, 2):
        r["cnf"]["jwk"]["zmeta"] = {n: text(d, 0, 6) for n in names(d, d.between(1, 4))}
    return r


def python_dumps(v, separators, ascii_only):
    """What json.dumps(v, sort_keys=True) writes with these options: the serializers TRACE's vectors name as not RFC 8785."""
    return json.dumps(v, sort_keys=True, separators=separators, ensure_ascii=ascii_only).encode("utf-8")


def make_records(d):
    made = []
    for _ in range(14):
        k = Key(d)
        r = trace_record(d, k)
        r["signature"] = b64u(k.sign(jcs(r)))
        made.append(("pass", r, "a record signed over its RFC 8785 bytes"))
    for _ in range(4):
        k = Key(d)
        r = trace_record(d, k)
        r["signature"] = b64u(k.sign(jcs(r)))
        where = d.pick(("data_class", "subject", "transparency"))
        r[where] += d.pick(LETTERS)
        made.append(("fail", r, "the record's %s changed after it was signed" % where))
    k = Key(d)
    r = trace_record(d, k)
    r["signature"] = b64u(Key(d).sign(jcs(r)))
    made.append(("fail", r, "signed by another key than the record carries"))
    for what, form in (("sort_keys with spaces", lambda x: python_dumps(x, None, True)),
                       ("sort_keys, compact, escaped", lambda x: python_dumps(x, (",", ":"), True)),
                       ("sort_keys, compact, UTF-8, where the order differs", lambda x: python_dumps(x, (",", ":"), False))):
        k = Key(d)
        r = trace_record(d, k)
        r["data_class"] = d.pick(LATIN) + text(d, 1, 4)
        r["cnf"]["jwk"].update({"zk" + d.pick(HIGH): "a", "zk" + d.pick(ASTRAL): "b"})
        r["signature"] = b64u(k.sign(form(r)))
        made.append(("fail", r, "signed over json.dumps bytes (%s), not RFC 8785" % what))
    ids, made = numbered(d, made)
    return ({n: a for n, (a, _, _) in zip(ids, made)}, {"vectors": [{"id": n, "record": r} for n, (_, r, _) in zip(ids, made)]},
            {n: w for n, (_, _, w) in zip(ids, made)})


def make_policies(d):
    base = "https://%s.example.org/bundles/" % label(d)
    bundles, routes = {}, {}
    for i in range(6):
        name = "%s-%d.json" % (label(d), i)
        raw = (json.dumps({"policy_id": plain_text(d), "version": "%d.%d.0" % (d.below(9), d.below(9)), "note": text(d, 0, 20),
                           "rules": [{"claim": label(d), "minimum": d.below(9)} for _ in range(d.below(4))]},
                          ensure_ascii=d.chance(1, 2), indent=d.pick((None, 1, 2))) + "\n").encode("utf-8")
        bundles[name], routes[base + name] = raw, "policies/" + name
    gone, away = base + label(d) + "-gone.json", base + label(d) + "-away.json"
    routes[gone] = "policies/" + label(d) + "-not-here.json"
    names_ = sorted(bundles)

    def digest(raw, alg):
        return alg + ":" + hashlib.new(alg, raw).hexdigest()

    def rec(uri, bundle_hash):
        r = trace_record(d, Key(d))
        r["policy"] = {"bundle_hash": bundle_hash, "enforcement_mode": "enforce"}
        if uri is not None:
            r["policy"]["policy_uri"] = uri
        return r
    made = []
    for alg in ("sha256", "sha256", "sha256", "sha384", "sha384"):
        n = d.pick(names_)
        made.append(("pass", rec(base + n, digest(bundles[n], alg)), None, "the cited bundle has the declared %s" % alg))
    for alg in ("sha256", "sha384"):
        n = d.pick(names_)
        m = d.pick([x for x in names_ if x != n])
        made.append(("fail", rec(base + n, digest(bundles[m], alg)), None, "the declared %s is another bundle's" % alg))
    for _ in range(2):
        n = d.pick(names_)
        raw = bytearray(bundles[n])
        raw[d.below(len(raw))] ^= 1
        made.append(("fail", rec(base + n, digest(bytes(raw), "sha256")), None, "the declared digest is of the bundle with one byte changed"))
    made.append(("skip", rec(None, "sha256:" + d.hex(32)), None, "no policy_uri is cited"))
    n = d.pick(names_)
    made.append(("unverified", rec(away, digest(bundles[n], "sha256")), None, "the cited URI is not in the manifest"))
    made.append(("unverified", rec(gone, digest(bundles[n], "sha256")), None, "the manifest names a file that is not there"))
    made.append(("fail", rec("bundles/" + n, digest(bundles[n], "sha256")), None, "the cited URI has no scheme"))
    made.append(("fail", rec(base + "a " + n, digest(bundles[n], "sha256")), None, "the cited URI holds a space"))
    for _ in range(2):
        n = d.pick(names_)
        made.append(("pass", rec(base + n, digest(bundles[n], "sha256")), digest(bundles[n], "sha256"), "the verifier expects this policy"))
    n = d.pick(names_)
    m = d.pick([x for x in names_ if x != n])
    made.append(("fail", rec(base + n, digest(bundles[n], "sha256")), digest(bundles[m], "sha256"), "the verifier expects another policy"))
    ids, made = numbered(d, made)
    files = {"policies/" + n: base64.b64encode(raw).decode("ascii") for n, raw in bundles.items()}
    files["resolutions.json"] = base64.b64encode((json.dumps(routes, sort_keys=True, indent=2) + "\n").encode("ascii")).decode("ascii")
    return ({i: a for i, (a, _, _, _) in zip(ids, made)},
            {"policy_dir": files, "vectors": [{"id": i, "record": r, "expected_policy_hash": x} for i, (_, r, x, _) in zip(ids, made)]},
            {i: w for i, (_, _, _, w) in zip(ids, made)})


# ---- the TRACE registry's five operations -----------------------------------------------------------------------------

def registry(op, made, d):
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)},
            {"cases": [{"id": i, "operation": op, "input": x} for i, (_, x, _) in zip(ids, made)]},
            {i: w for i, (_, _, w) in zip(ids, made)})


def to_loose(v):
    """Python values as the writer above takes them."""
    if isinstance(v, dict):
        return Obj([(k, to_loose(x)) for k, x in v.items()])
    if isinstance(v, list):
        return [to_loose(x) for x in v]
    return Num(str(v), str(v)) if isinstance(v, int) and not isinstance(v, bool) else v


def registry_claim(d):
    c = {"producer": "%s/%d.0.0" % (label(d), d.below(9)), "record_id": plain_text(d), "text": text(d, 0, 12), "signature": "test-" + d.hex(8)}
    for n in names(d, d.below(3)):
        c["x" + n] = meta(d, 1)
    return c


def make_batch_inclusion(d):
    made = []

    def case(how, lo=1):
        c = registry_claim(d)
        raw = loose(d, to_loose(c)).encode("utf-8") if how == "as-transmitted" else None
        i, leaves = batch_of(d, size_of(d, lo), c, form=(lambda x: raw) if raw is not None else claim_ascii)
        x = {"claim": c, "leaf_index": i, "leaf_count": len(leaves), "audit_path": [h.hex() for h in path(i, leaves)],
             "root": merkle(leaves).hex(), "canonicalization_id": how}
        if raw is not None:
            x["raw_hex"] = raw.hex()
        return x
    for how, n in (("sorted-key", 10), ("as-transmitted", 8)):
        for _ in range(n):
            x = case(how)
            made.append((True, x, "leaf %d of %d, %s" % (x["leaf_index"], x["leaf_count"], how)))
    for how in ("sorted-key", "as-transmitted"):
        x = case(how)
        made.append((False, dict(x, root=flip(d, x["root"])), "one digit of the root changed, " + how))
        x = case(how, 2)
        p = list(x["audit_path"])
        at = d.below(len(p))
        p[at] = flip(d, p[at])
        made.append((False, dict(x, audit_path=p), "one digit of a path hash changed, " + how))
        x = case(how, 4)
        made.append((False, dict(x, leaf_index=d.pick([j for j in range(x["leaf_count"]) if j != x["leaf_index"]])), "another leaf's index, " + how))
        x = case(how)
        made.append((False, dict(x, audit_path=x["audit_path"] + [d.hex(32)]), "one hash more at the path's end, " + how))
        x = case(how)
        made.append((False, dict(x, leaf_index=x["leaf_count"]), "an index that is not below the count, " + how))
    for _ in range(2):   # other bytes for the same claim: the leaf is over the bytes that were sent
        x = case("as-transmitted")
        raw = bytes.fromhex(x["raw_hex"])
        made.append((False, dict(x, raw_hex=(b" " + raw).hex()), "the same claim sent in other bytes than the leaf is over"))
    return registry("batch_inclusion", made, d)


def jwk_entry(pid, key):
    return {"producer_id": pid, "key_type": "Ed25519", "public_key_jwk": {"kty": "OKP", "crv": "Ed25519", "x": b64u(key.public)}}


def make_producer_signature(d):
    made = []

    def case():
        k, other = Key(d), Key(d)
        c = registry_claim(d)
        del c["signature"]
        c["signature"] = b64u(k.sign(jcs({n: v for n, v in c.items() if n != "signature"})))
        oid = c["producer"] + "x"
        keys = [jwk_entry(c["producer"], k)]
        if d.chance(1, 2):
            keys.insert(d.below(2), jwk_entry(oid, other))
        return c, keys, k, other
    for _ in range(12):
        c, keys, _, _ = case()
        made.append((True, {"claim": c, "producer_id": c["producer"], "registered_keys": keys}, "signed by the producer's registered key"))
    for _ in range(4):
        c, keys, _, _ = case()
        bad = dict(c)
        where = d.pick(("record_id", "text"))
        bad[where] = bad[where] + d.pick(LETTERS)
        made.append((False, {"claim": bad, "producer_id": c["producer"], "registered_keys": keys}, "the claim's %s changed after it was signed" % where))
    for _ in range(2):
        c, keys, _, _ = case()
        made.append((False, {"claim": c, "producer_id": label(d) + "/9.9.9", "registered_keys": keys}, "a producer nobody registered is selected"))
    for _ in range(2):   # the claim names one producer, another is selected, and the selected one's key did sign it
        k = Key(d)
        c = registry_claim(d)
        del c["signature"]
        c["signature"] = b64u(k.sign(jcs(c)))
        pid = label(d) + "/1.0.0"
        made.append((False, {"claim": c, "producer_id": pid, "registered_keys": [jwk_entry(pid, k)]},
                     "signed by the selected producer's key, and the claim names another producer"))
    for _ in range(2):
        c, keys, _, other = case()
        c = dict(c, signature=b64u(other.sign(jcs({n: v for n, v in c.items() if n != "signature"}))))
        made.append((False, {"claim": c, "producer_id": c["producer"], "registered_keys": keys}, "signed by another key than the producer's"))
    return registry("producer_signature", made, d)


class Range:
    """A Merkle mountain range as the registry's checkpoints use it, built one leaf at a time. nodes[i] is the value at
    array index i; the value above two nodes is SHA-256(its index + 1 as 8 bytes || left || right)."""

    def __init__(self, bodies):
        self.nodes, self.up, self.leaf_at, self.sizes, self.tops_at = [], {}, [], [0], [[]]
        tops = []   # (height, index), left to right
        for body in bodies:
            self.leaf_at.append(len(self.nodes))
            self.nodes.append(sha(b"\x00", body))
            tops.append((0, len(self.nodes) - 1))
            while len(tops) > 1 and tops[-1][0] == tops[-2][0]:
                (h, right), (_, left) = tops.pop(), tops.pop()
                at = len(self.nodes)
                self.nodes.append(sha((at + 1).to_bytes(8, "big"), self.nodes[left], self.nodes[right]))
                self.up[left], self.up[right] = (at, right), (at, left)
                tops.append((h + 1, at))
            self.sizes.append(len(self.nodes))
            self.tops_at.append([i for _, i in tops])

    def climb(self, i, size):
        """(siblings, index reached) from node i up to its peak in the range of `size` nodes."""
        out = []
        while i in self.up and self.up[i][0] < size:
            i, sibling = self.up[i]
            out.append(self.nodes[sibling].hex())
        return out, i

    def root(self, n):
        """The peaks after n leaves, bagged from the right: the last two become SHA-256(right || left) until one is left."""
        vals = [self.nodes[i] for i in self.tops_at[n]]
        while len(vals) > 1:
            right, left = vals.pop(), vals.pop()
            vals.append(sha(right, left))
        return vals[0].hex()

    def peaks(self, n):
        return [self.nodes[i].hex() for i in self.tops_at[n]]


def leaf_total(d):
    return d.pick((1, 2, 3, 4, 5, 7, 8, 9, 12, 15, 16, 17, 23, 31, 32, 40, 63, 64, 70, 100))


def make_mmr_inclusion(d):
    bodies = [d.bytes(32) for _ in range(100)]
    m = Range(bodies)
    made = []

    def case(lo=1):
        n = leaf_total(d)
        while n < lo:
            n = leaf_total(d)
        e = d.below(n)
        w, top = m.climb(m.leaf_at[e], m.sizes[n])
        at = m.tops_at[n].index(top)
        ps = m.peaks(n)
        return n, e, {"root": m.root(n), "size": m.sizes[n], "leaf_index": e, "body_digest": bodies[e].hex(), "proof": {
            "v": 1, "kind": "inclusion", "size": m.sizes[n], "leaf_index": e, "witness": w, "peaks_left": ps[:at], "peaks_right": ps[at + 1:]}}
    for _ in range(18):
        n, e, x = case()
        made.append((True, x, "leaf %d of %d" % (e, n)))
    for _ in range(3):
        n, e, x = case(2)
        other = d.pick([j for j in range(n) if j != e])
        made.append((False, dict(x, body_digest=bodies[other].hex()), "another leaf's digest under this proof"))
    for _ in range(3):
        n, e, x = case(2)
        made.append((False, dict(x, leaf_index=d.pick([j for j in range(n) if j != e])), "another leaf index asked than the proof is for"))
    for _ in range(3):
        n, e, x = case()
        made.append((False, dict(x, root=flip(d, x["root"])), "one digit of the root changed"))
    for _ in range(3):
        n, e, x = case(3)
        p = json.loads(json.dumps(x["proof"]))
        k = d.pick([k for k in ("witness", "peaks_left", "peaks_right") if p[k]])
        at = d.below(len(p[k]))
        p[k][at] = flip(d, p[k][at])
        made.append((False, dict(x, proof=p), "one digit of a hash in %s changed" % k))
    for _ in range(2):
        n, e, x = case(4)
        while not x["proof"]["witness"]:
            n, e, x = case(4)
        p = dict(x["proof"], witness=x["proof"]["witness"][:-1])
        made.append((False, dict(x, proof=p), "the path's last hash left out"))
    return registry("mmr_inclusion", made, d)


def make_mmr_consistency(d):
    m = Range([d.bytes(32) for _ in range(100)])
    made = []

    def case(need=None):
        while True:
            a = leaf_total(d)
            b = leaf_total(d)
            if a >= b:
                continue
            ways = []
            for i in m.tops_at[a]:
                ways.append(m.climb(i, m.sizes[b])[0])
            if need and not any(ways):
                continue
            return a, b, {"old_root": m.root(a), "old_size": m.sizes[a], "new_root": m.root(b), "new_size": m.sizes[b], "proof": {
                "v": 1, "kind": "consistency", "size_a": m.sizes[a], "size_b": m.sizes[b], "old_peaks": m.peaks(a), "witness": ways,
                "new_peaks": m.peaks(b)}}
    for _ in range(14):
        a, b, x = case()
        made.append((True, x, "from %d leaves to %d" % (a, b)))
    for what in ("old_root", "new_root", "old_root", "new_root"):
        a, b, x = case()
        made.append((False, dict(x, **{what: flip(d, x[what])}), "one digit of %s changed" % what))
    for k in ("old_peaks", "new_peaks"):
        a, b, x = case()
        p = json.loads(json.dumps(x["proof"]))
        at = d.below(len(p[k]))
        p[k][at] = flip(d, p[k][at])
        made.append((False, dict(x, proof=p), "one digit of a hash in %s changed" % k))
    for _ in range(3):
        a, b, x = case(need=True)
        p = json.loads(json.dumps(x["proof"]))
        way = d.pick([w for w in p["witness"] if w])
        at = d.below(len(way))
        way[at] = flip(d, way[at])
        made.append((False, dict(x, proof=p), "one digit of a path hash changed"))
    for _ in range(2):
        a, b, x = case(need=True)
        p = json.loads(json.dumps(x["proof"]))
        d.pick([w for w in p["witness"] if w]).pop()
        made.append((False, dict(x, proof=p), "a path one hash short"))
    return registry("mmr_consistency", made, d)


def make_checkpoint_signature(d):
    made = []

    def case():
        k = Key(d)
        m = Range([d.bytes(32) for _ in range(d.between(1, 20))])
        n = len(m.leaf_at)
        p = d.below(n)
        c = {"v": 1, "kind": "mmr_checkpoint", "log_id": "%s/v%d" % (label(d), d.between(1, 9)), "mmr_size": m.sizes[n], "root": m.root(n),
             "prev_size": m.sizes[p], "prev_root": m.root(p) if p else "", "key_id": k.public.hex(),
             "timestamp": "20%02d-%02d-%02dT%02d:%02d:%02dZ" % (d.between(26, 35), d.between(1, 12), d.between(1, 28), d.below(24), d.below(60), d.below(60))}
        # the key signs the ASCII hex of the SHA-256 of the compact, sorted JSON of the members above
        c["signature"] = k.sign(hashlib.sha256(claim_ascii(c)).hexdigest().encode("ascii")).hex()
        return c, k
    for _ in range(12):
        c, k = case()
        made.append((True, {"checkpoint": c, "trusted_key_id": c["key_id"]}, "signed by the trusted key"))
    for what in ("root", "log_id", "timestamp", "mmr_size"):
        c, k = case()
        bad = dict(c)
        bad[what] = (flip(d, c[what]) if what == "root" else c[what] + "x" if what == "log_id" else c[what] + 1 if what == "mmr_size"
                     else c[what][:17] + "%02dZ" % ((int(c[what][17:19]) + 1) % 60))
        made.append((False, {"checkpoint": bad, "trusted_key_id": c["key_id"]}, "the checkpoint's %s changed after it was signed" % what))
    for _ in range(3):
        c, k = case()
        made.append((False, {"checkpoint": c, "trusted_key_id": Key(d).public.hex()}, "signed by a key that is not the trusted one"))
    for _ in range(2):
        c, k = case()
        made.append((False, {"checkpoint": dict(c, signature=Key(d).sign(hashlib.sha256(claim_ascii({n: v for n, v in c.items() if n != "signature"}))
                                                                         .hexdigest().encode("ascii")).hex()), "trusted_key_id": c["key_id"]},
                     "the trusted key is named, and another key signed"))
    return registry("checkpoint_signature", made, d)


# ---- the corpora that get fresh cases ---------------------------------------------------------------------------------
# corpus name: (the parse its rows are registered with, its maker, the members the corpus's own batch carries beside the cases)

MADE_BY = {"repo": "ogasurfproject-jpg/tsunagi", "made_by": "tools/tsunagi/fresh_cases.py"}
REGISTRY = "trace-registry-verifier-v1/"
CORPORA = {
    "a2a-task-evidence-canon-v0/rfc8785": ("batch_canonical_referee", canonical_maker(by_unit, False, whole_or_eighths, ()), None),
    "a2a-task-evidence-canon-v0/codepoint-ascii-integer":
        ("batch_canonical_referee", canonical_maker(lambda s: s, True, whole, (), digits=False), None),
    "erc8404-rvr-canonical-json-v0": ("batch_canonical_referee", canonical_maker(lambda s: s, False, None, RVR_REFUSED), None),
    "trace-anchor-inclusion-v1": ("batch_trace_referee", make_anchor, "tsunagi-trace-anchor-batch-v1"),
    "trace-canonicalization-v1": ("batch_trace_referee", make_records, "tsunagi-trace-canonicalization-batch-v1"),
    "trace-policy-resolution-v1": ("batch_trace_referee", make_policies, "tsunagi-trace-policy-batch-v1"),
    REGISTRY + "batch_inclusion": ("batch_trace_referee", make_batch_inclusion, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "producer_signature": ("batch_trace_referee", make_producer_signature, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "mmr_inclusion": ("batch_trace_referee", make_mmr_inclusion, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "mmr_consistency": ("batch_trace_referee", make_mmr_consistency, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "checkpoint_signature": ("batch_trace_referee", make_checkpoint_signature, "tsunagi-trace-registry-batch-v1"),
}


def make(corpus, seed):
    """(answers {case: the answer, in the form the corpus's own loader gives}, batch (what a program is handed), notes
    {case: what the case is})."""
    if corpus not in CORPORA:
        raise ValueError("no fresh cases are made for %r" % corpus)
    parse, maker, schema = CORPORA[corpus]
    answers, batch, notes = maker(Draw(seed, corpus))
    if schema is not None:
        batch = dict({"schema": schema, "corpus": corpus, "source": MADE_BY}, **batch)
    return answers, batch, notes


def digest(answers, batch):
    """The sha256 that names a night's cases: over the batch and the answers, as JSON with sorted keys and no spaces."""
    return hashlib.sha256(json.dumps({"answers": answers, "batch": batch}, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def seed_of(board_path):
    board = json.load(open(board_path, encoding="utf-8"))
    d = board.get("differential") if isinstance(board, dict) else None
    f = d.get("fresh") if isinstance(d, dict) else None
    s = f.get("seed") if isinstance(f, dict) else None
    if not isinstance(s, str) or not SEED.fullmatch(s):
        raise SystemExit("this board names no seed of fresh cases")
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--seed", help="64 lowercase hex digits")
    src.add_argument("--board", metavar="FILE", help="a board.json: the seed is the one it names")
    src.add_argument("--list", action="store_true", help="name the corpora that get fresh cases")
    ap.add_argument("--corpus", help="one of --list; without it, print the sha256 of every corpus's cases under this seed")
    ap.add_argument("--batch", metavar="FILE", help="write what a program is handed (its @in)")
    ap.add_argument("--answers", metavar="FILE", help="write the answers, by case")
    ap.add_argument("--notes", metavar="FILE", help="write what each case is, by case")
    a = ap.parse_args(argv)
    if a.list:
        print("\n".join(CORPORA))
        return 0
    seed = a.seed if a.seed is not None else seed_of(a.board)
    if not SEED.fullmatch(seed):
        ap.error("--seed: 64 lowercase hex digits")
    for corpus in ([a.corpus] if a.corpus else CORPORA):
        if corpus not in CORPORA:
            ap.error("--corpus: one of %s" % ", ".join(CORPORA))
        answers, batch, notes = make(corpus, seed)
        print("%s %d cases %s" % (corpus, len(answers), digest(answers, batch)))
        if a.corpus:
            for p, x in ((a.batch, batch), (a.answers, answers), (a.notes, notes)):
                if p:
                    with open(p, "w", encoding="utf-8") as f:
                        json.dump(x, f, ensure_ascii=False, indent=1)
                        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
