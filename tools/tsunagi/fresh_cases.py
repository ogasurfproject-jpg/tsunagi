#!/usr/bin/env python3
"""Fresh cases for the TSUNAGI board: new cases every night for the corpora whose answers can be made, not only looked up.

The corpora on the board are frozen and public, answers included, so a passing cell says that a program gives the
published answers, and a program written to those answers would pass too. Each night this file makes cases nobody has
seen, in the form of a corpus the program already reads, and the board hands them to the same command in the same job.
The command, the batch's form and the answer's form are the corpus's own; only the cases are new.

Where the cases come from. Each night a job draws 32 random bytes (the seed) and the board writes them down.
Everything here is computed from the seed: the same seed and the same commit of this file give the same cases and the
same answers, byte for byte, on any machine with Python 3 and nothing installed. So anyone can make a night's cases
again, read them, and run any program on them:

    python3 -I tools/tsunagi/fresh_cases.py --board ops/tsunagi/board.json --corpus trace-anchor-inclusion-v1 \\
        --batch in.json --answers answers.json --notes notes.json

Where the answers come from. Each case is built from its answer: a value is made first and then written twice, once
loosely (the input) and once in the corpus's canonical form (the answer); a tree is built and a proof cut from it; a
record is signed. A case that must be refused is such a case changed in one place, and the notes say which place. No
reader, of this project or of anyone else, is asked for an answer, and this file imports none of them.

What the cases are. Only kinds of case that the public corpus holds or the corpus's own written rule names, with new
values, sizes, positions and keys: each maker below names the kinds. A case's name is a number and says nothing about its
answer. The notes, which say what each case is, are not in the batch. Two corpora hold one real purchase signed by keys
this project does not have, so their fresh cases are the recorded files, copies of them with the JSON written anew (other
order, other space, the same values: the same answer), and copies changed at drawn places. The payments also have made ones,
with no verdict. README.md says what such copies do not show.

What a right answer on every fresh case shows: that the program, at that commit, gave the answer on cases that did not
exist before the night (for the two corpora just named: on copies of a public case). This file is public, but without the seed it gives other cases, and the job that runs a program is
handed the cases and never the seed (README.md says what that leaves open). What a wrong answer shows: that the program and
this file read the corpus's rule differently on that case. Which of the two is wrong is for people to say, and this file
can be the one.

Standard library only. Makers never look at a clock, the network, the environment or a random source; two read a pinned file
of this repository (RECORDED).
"""
import argparse
import base64
import hashlib
import json
import lzma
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
ESCAPED = "\"\\/\b\f\n\r\t\x00\x01\x1f\x0b\x7f"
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


def names(d, n):
    """n different member names. Some are digits only, and some differ only past U+FFFF, where the orders by code point and by
    UTF-16 unit part ways."""
    out = []
    while len(out) < n:
        k = d.below(10)
        s = (text(d, 1, 8) if k < 5 else str(d.below(300)) if k < 7 else
             "k" + d.pick(HIGH) if k == 7 else "k" + d.pick(ASTRAL) if k == 8 else d.pick(LETTERS) * d.between(1, 3))
        if s not in out:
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


def value(d, depth, number):
    """A random value: number() makes a number, or None where the corpus's form holds none."""
    k = d.below(10 if depth > 0 else 6)
    if k < 3:
        return text(d)
    if k == 3:
        return d.pick((None, True, False))
    if k < 6:
        return number(d) if number else text(d, 1, 4)
    if k < 8:
        return [value(d, depth - 1, number) for _ in range(d.below(5))]
    return Obj([(n, value(d, depth - 1, number)) for n in names(d, d.below(5))])


def obj(d, depth, number, lo=2, hi=6):
    return Obj([(n, value(d, depth - 1, number)) for n in names(d, d.between(lo, hi))])


def numbered(d, made):
    """[(answer, what goes into the batch, note)] in a drawn order, each under a number that says nothing of its answer."""
    made = d.shuffled(made)
    ids = ["fresh-%03d" % (i + 1) for i in range(len(made))]
    return ids, made


# ---- canonical JSON --------------------------------------------------------------------------------------------------

def canonical_maker(order, ascii_only, number, refuse, accept=24, also=None):
    """also(d, i, v), where there is one, puts something into the i-th object."""
    def make(d):
        made = []
        for i in range(accept):
            v = obj(d, 1 + i % 3, number)
            if also:
                also(d, i, v)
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


def names_an_object_changes(d, i, v):
    """The member names that do not survive a writer which puts the sorted members back into a JavaScript object. Every fourth
    object gets two whole numbers whose order as text is not their order as numbers; the object gives them back as numbers.
    Every fourth gets a member named __proto__, which an assignment does not add, so it is gone."""
    at = _spot(d, v, (Obj,))
    if i % 4 == 0:
        taken = {n for n, _ in at.pairs}
        few = d.pick([x for x in range(2, 10) if str(x) not in taken])
        many = d.pick([x for x in range(10, 10 * few) if str(x) not in taken])
        new = [(str(x), text(d, 0, 3)) for x in d.shuffled([few, many])]
    elif i % 4 == 2:
        new = [("__proto__", obj(d, 1, whole, 1, 2) if d.chance(2, 3) else text(d, 0, 3))]
    else:
        return
    for pair in new:
        at.pairs.insert(d.below(len(at.pairs) + 1), pair)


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


# ---- a pinned approver's signature (musubi-approval-v2) ----------------------------------------------------------------

def utf8_sorted(v):
    """Members by code point, no space, UTF-8: the contract's and the approval's canonical form."""
    return canonical(v, lambda s: s, False).encode("utf-8")


def make_approvals(d):
    made = []
    nobody = {"result": "approval_self_asserted", "reason": None}

    def no(why):
        return {"result": "approval_unverified", "reason": why}

    def case():
        acts = ["act_" + label(d) for _ in range(3)]
        keys = [Key(d) for _ in range(d.between(1, 3))]
        pins = [{"name": "approver-%s" % label(d), "public_key_ed25519_b64": base64.b64encode(k.public).decode("ascii"),
                 "actions": d.shuffled(acts)[:d.between(1, 2)]} for k in keys]
        c = {"schema": "a2a-contract-v0", "contract_id": d.hex(16), "agreed_at": "2026-%02d-%02dT00:00:00Z" % (d.between(1, 12), d.between(1, 28)),
             "terms": text(d, 3, 20), "bond": d.pick((None, {"amount": d.below(10 ** 6), "unit": label(d, 3, 3)})),
             "grant": {"authorized_actions": acts, "expiry_height": d.between(900000, 990000), "max_hops": d.below(4),
                       "approval_policy": {"allow_unscoped": False, "approvers": pins}},
             "signatures": {"principal": d.hex(8), "contractor": d.hex(8)}}
        n = d.below(len(keys))
        e = {"action": d.pick(pins[n]["actions"]), "by": "approver", "approver": pins[n]["name"],
             "valid_until_height": d.between(900000, 990000), "nonce": d.hex(16), "single_use": d.chance(1, 2)}
        return c, e, keys[n], n

    def sign(c, e, key, named):
        body = hashlib.sha256(b"a2a-contract-v0\n" + utf8_sorted({k: v for k, v in c.items() if k != "signatures"})).hexdigest()
        msg = b"a2a-approval-v2\n" + utf8_sorted({"contract_sha256": body, "action": e["action"], "approver_key": named, "nonce": e["nonce"],
                                                  "valid_until_height": e["valid_until_height"], "single_use": e["single_use"]})
        return dict(e, sig_b64=base64.b64encode(key.sign(msg)).decode("ascii"))

    def pinned(c, n):
        return c["grant"]["approval_policy"]["approvers"][n]["public_key_ed25519_b64"]
    for _ in range(10):
        c, e, k, n = case()
        made.append(({"result": "approved", "reason": None}, (c, sign(c, e, k, pinned(c, n))), "signed by the pinned approver, for an action it may approve"))
    for _ in range(2):
        c, e, k, n = case()
        made.append((no("bad_signature"), (c, sign(c, e, Key(d), pinned(c, n))), "signed by a key the contract does not pin"))
    for _ in range(2):
        c, e, k, n = case()
        made.append((no("bad_signature"), (dict(c, terms=c["terms"] + d.pick(LETTERS)), sign(c, e, k, pinned(c, n))), "an approval signed for other terms"))
    for where in ("valid_until_height", "nonce", "single_use"):
        c, e, k, n = case()
        a = sign(c, e, k, pinned(c, n))
        a[where] = flip(d, a[where]) if where == "nonce" else not a[where] if where == "single_use" else a[where] + 1
        made.append((no("bad_signature"), (c, a), "%s changed after it was signed" % where))
    for _ in range(2):
        c, e, k, n = case()
        e["action"] = "act_" + label(d) + "x"
        made.append((no("action_not_permitted_for_approver"), (c, sign(c, e, k, pinned(c, n))), "an action this approver may not approve"))
    for _ in range(2):
        c, e, k, n = case()
        e["approver"] = "approver-" + label(d) + "x"
        made.append((no("approver_not_pinned"), (c, sign(c, e, k, pinned(c, n))), "an approver the contract does not name"))
    c, e, k, n = case()
    made.append((no("not_an_approver_approval"), (c, e["action"]), "the action's name alone, where an approval is a signed entry"))
    c, e, k, n = case()
    e["nonce"] = d.pick((d.hex(15), d.hex(17), d.hex(16).upper() + "g", "g" * 32))
    made.append((no("malformed"), (c, sign(c, e, k, pinned(c, n))), "a nonce that is not 32 lowercase hex digits"))
    for _ in range(2):
        c, e, k, n = case()
        del c["grant"]["approval_policy"]["approvers"]
        made.append((nobody, (c, None), "a contract that pins no approver, and no approval"))
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "contract": c, "approval": a} for i, (_, (c, a), _) in zip(ids, made)],
            {i: w for i, (_, _, w) in zip(ids, made)})


# ---- what a ledger's intake does with a TRACE record (nenrin-trace-intake-v0) --------------------------------------------

def make_intake(d):
    made = []

    def signed(key=None):
        k = Key(d)
        r = trace_record(d, k)
        r["signature"] = b64u((key or k).sign(jcs(r)))
        return r

    def put(why, r, what, now=None):
        """r is the record as Python values, or already a loose value."""
        v = r if isinstance(r, Obj) else to_loose(r)
        if d.chance(1, 2):   # the wrapped form TRACE's own vectors use
            v = Obj([("name", label(d)), ("record", v)] if d.chance(1, 2) else [("record", v), ("description", text(d))])
        bundle = Obj([("now", Num(str(now), "")), ("vector", v)])
        made.append(({"expect": {"verdict": "refused" if why else "pinnable", "refusals": [why] if why else [], "findings": []}}, loose(d, bundle), what))

    def later(r):
        return r["iat"] + d.below(10 ** 7)

    def with_member(x):
        """A signed record with one member changed for a value no canonical form holds, at a drawn place."""
        r = to_loose(dict(signed(), iat=1700000000 + d.below(10 ** 8)))
        at = _spot(d, r, (Obj,))
        at.pairs.insert(d.below(len(at.pairs) + 1), ("x" + d.hex(3), x))
        return r
    for _ in range(14):
        r = signed()
        put(None, r, "a signed record", later(r))
    for n in ("9007199254740992", "-9007199254740993", "1e20", str(SAFE + 2 + d.below(10 ** 12))):
        put("unsafe_integer", with_member(Num(n, "")), "a whole number past 2^53 - 1", 1900000000)
    for n in (d.between(0xD800, 0xDBFF), d.between(0xDC00, 0xDFFF)):
        put("lone_surrogate", with_member(Raw("\"%s\\u%04x\"" % (d.pick(LETTERS), n))), "half of a surrogate pair in a string", 1900000000)
    for n in ("1e400", "-1e%d" % d.between(309, 999)):
        put("non_finite_number", with_member(Num(n, "")), "a number past what a double holds", 1900000000)
    for _ in range(3):
        r = signed()
        gone = d.pick(("iat", "subject", "model", "runtime", "policy", "data_class", "build_provenance", "appraisal", "cnf"))
        now = later(r)
        del r[gone]
        put("missing_required", r, "no %s member" % gone, now)
    for _ in range(2):
        r = signed()
        r["eat_profile"] = "tag:%s.example,2026:trace-v0.%d" % (label(d), d.below(9))
        put("unsupported_profile", r, "another profile than TRACE v0.2", later(r))
    for _ in range(3):
        r = signed()
        del r["signature"]
        put("no_embedded_signature", r, "no embedded signature", later(r))
    for _ in range(2):
        r = signed()
        put("enveloped_form", {"cmcp_version": "1.0", "trace": r, "signature": d.hex(32)}, "a record inside a gateway's envelope", later(r))
    for _ in range(4):
        r = signed()
        where = d.pick(("data_class", "subject", "transparency"))
        r[where] += d.pick(LETTERS)
        put("signature_invalid", r, "the record's %s changed after it was signed" % where, later(r))
    r = signed(Key(d))
    put("signature_invalid", r, "signed by another key than the record carries", later(r))
    r = signed()
    put("iat_in_future", r, "issued more than 300 seconds after now", r["iat"] - 302 - d.below(10 ** 6))
    r = signed()
    put("iat_in_future", r, "issued 301 seconds after now", r["iat"] - 301)
    r = signed()
    put(None, r, "a signed record, issued 300 seconds after now", r["iat"] - 300)
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)},
            "[" + ",".join('{"name":"%s","bundle":%s}' % (i, t) for i, (_, t, _) in zip(ids, made)) + "]", {i: w for i, (_, _, w) in zip(ids, made)})


# ---- NENRIN provenance bundles: who delegated, who ran, what was agreed first (nenrin-interop-v0.2-edge) -----------------

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
LETTERS64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def did_key(raw):
    """did:key of a raw Ed25519 public key. The payload starts with 0xed, so base58btc writes no leading 1."""
    n, out = int.from_bytes(b"\xed\x01" + raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = B58[r] + out
    return "did:key:z" + out


def moment(ms, d=None):
    """Milliseconds since 1970 as a timestamp; with d, the fraction is left out where it is zero and a draw says so."""
    s, ms = divmod(ms, 1000)
    days, s = divmod(s, 86400)
    y = 1970
    while days >= (366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365):
        days -= 366 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 365
        y += 1
    m = 1
    while days >= _days(y, m):
        days -= _days(y, m)
        m += 1
    return "%04d-%02d-%02dT%02d:%02d:%02d%sZ" % (y, m, days + 1, s // 3600, s // 60 % 60, s % 60,
                                                 "" if ms == 0 and (d is None or d.chance(3, 4)) else ".%03d" % ms)


def _days(y, m):
    return 29 if m == 2 and y % 4 == 0 and (y % 100 or y % 400 == 0) else (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)[m - 1]


# What can be wrong with a bundle, or only unusual, and what a case of it is said to be. One fault at most from each group, so
# that what each adds is known: bundle_answer below adds them up from the rule's own steps (provenance-v0/VERIFIER.md, 3).
DELEGATION = {
    "giver witness": "an observation whose witness is the one the hop comes from",
    "taker witness": "an observation whose witness is the one the hop goes to",
    "observation id": "an observation whose id is not the hash of what it says",
    "changed last": "the last observation changed after it was signed",
    "changed middle": "an observation changed after it was signed, and a later one names it",
    "witness signature": "an observation signed by another key than its witness's",
    "edge signature": "a hop signed by another key than the one it comes from",
    "gap": "a hop number left out",
    "root": "a first hop that names an observation before it",
    "broken": "a later hop that names an observation nobody gave",
    "no observation": "an element of observations that is not an object",
    "two verdicts": "two witnesses of one hop who say different things",
    "none": "no observations",
}
EXECUTION = {
    "grant id": "a grant whose ref is not the hash of what it says",
    "receipt id": "a receipt whose id is not the hash of what it says",
    "window form": "a grant whose first or last instant is there and is no instant",
    "grant changed": "the grant changed after it was signed",
    "receipt changed": "the receipt changed after it was signed",
    "provider signature": "the receipt signed by another key than its provider's",
    "signature form": "the receipt's signature written in another base64 than the standard one",
    "caller signature": "the grant signed by another key than its caller's",
    "other provider": "a receipt by another provider than the grant names",
    "early": "run one millisecond before the grant allows",
    "late": "run one millisecond after the grant allows",
    "no instant": "a time of running that is no instant",
    "other action": "the receipt says another action was run than the grant allows",
    "unbound": "a receipt for another grant",
    "no grant": "a receipt and no grant",
    "no receipt": "a grant and no receipt",
    "nothing run": "no grant and no receipt",
    "two receipts": "two receipts of the named provider for one grant",
    "one receipt twice": "one receipt given twice, its members in another order",
    "second by nobody": "a second receipt, signed by another key than its provider's",
    "no receipt object": "an element of receipts that is not an object",
    "open grant": "a grant that names no provider",
    "own digest": "a grant or a receipt with the digest of its action beside it",
    "other digest": "a grant or a receipt with the digest of another action beside it",
    "digest form": "a grant or a receipt with a digest beside it that the rule cannot read, or under another name",
    "first instant": "run at the first instant the grant allows",
    "last instant": "run at the last instant the grant allows",
}
PREFLIGHT = {
    "intent": "an intent declared first",
    "intent early": "an intent declared before the grant allows",
    "intent late": "an intent declared after the grant allows",
    "intent instant": "an intent declared at a time that is no instant",
    "intent id": "an intent whose id is not the hash of what it says",
    "intent digest": "an intent with another digest beside it than its action's",
    "intent signature": "an intent signed by another key than its provider's",
    "intent changed": "an intent changed after it was signed",
    "intent action": "an intent for another action than the grant allows",
    "intent provider": "an intent of another provider than the grant names",
    "intent unbound": "an intent for another grant",
    "no intent object": "an intent that is not an object",
}
EVIDENCE = {
    "evidence false": "evidence that is present and false, empty or zero",
    "no evidence": "no evidence named",
    "evidence kind": "evidence of a kind the rule does not know",
    "evidence digest": "evidence whose digest is not 64 lowercase hex digits",
    "evidence system": "evidence that does not say which system holds it",
    "evidence form": "evidence that is a list, a string or an empty object",
}
LINKAGE = {
    "other link": "an observation that links another receipt",
    "capital link": "an observation that links the receipt's id in capitals",
    "no link": "no observation links the receipt",
    "capital scheme": "a link whose scheme is in capitals, which is no link",
}
IDENTITY = {
    "no task": "a bundle that does not name its task",
    "other task": "a bundle that names another task than its records",
    "one other task": "one record of another task, signed as it is",
}
SIGNATURES = {
    "unsigned": "a bundle that says signatures are not asked",
    "asked anyway": "a bundle whose require_signatures is not the value false, so they are asked",
}
GROUPS = (DELEGATION, EXECUTION, PREFLIGHT, EVIDENCE, LINKAGE, IDENTITY, SIGNATURES)
SIGNED_BADLY = ("witness signature", "edge signature", "caller signature", "provider signature", "signature form", "second by nobody", "intent signature")


# An action that is none of the ones below is compared as it stands, {} included; these are not an action at all, and equal to
# nothing, each other and themselves included (VERIFIER.md, section 5, missing fields inside a record).
ABSENT = object()
NO_ACTION = (("missing", ABSENT), ("null", None), ("0", 0), ("an empty string", ""), ("false", False))


def differ(a, b):
    """Whether the rule takes two actions for different ones: as canonical bytes, where 1 and true are not the same."""
    return any(x == y for x in (a, b) for _, y in NO_ACTION) or utf8_sorted(a) != utf8_sorted(b)


def make_bundle(d, faults, acts=None, plain=False):
    """(a bundle with these faults, the answer: verdict, refusals, findings). acts: the actions the grant, the receipt and the
    intent name, where they are not the drawn one. plain: two hops with one witness each, a grant to somebody else with both ends of
    its window and no member of its own, as in the corpus that is about actions only (make_actions)."""
    f = set(faults)
    ref, find = set(), set()
    a_, b_, c_, x_ = keys = [Key(d) for _ in range(4)]
    for k in keys:
        k.id = did_key(k.public)
    signed = lambda k, v: base64.b64encode(k.sign(utf8_sorted(v))).decode("ascii")   # noqa: E731
    digest = lambda v: hashlib.sha256(utf8_sorted(v)).hexdigest()                     # noqa: E731
    mixed = lambda v: {k: v[k] for k in d.shuffled(list(v))}                          # noqa: E731
    task = "task_" + label(d)
    action = {"tool": "a2a." + label(d), "target": "/" + label(d), "args_sha256": d.hex(32)}
    if d.chance(1, 2):
        action["args"] = {"n": d.below(10 ** 6), label(d): text(d), "deep": [d.below(9), {"on": d.chance(1, 2), "no": None}]}

    action, ran, asks = acts(action) if acts else (action,) * 3     # what the grant allows, what the receipt says was run, what the intent says will be
    told = lambda k, v: {} if v is ABSENT else {k: mixed(v) if isinstance(v, dict) else v}   # noqa: E731

    def other(v, but=()):
        """The same action with one of its words changed, and not one of `but`."""
        while True:
            k = d.pick(("tool", "target", "args_sha256"))
            w = dict(v, **{k: flip(d, v[k]) if k == "args_sha256" else v[k] + d.pick(LETTERS)})
            if w not in but:
                return w

    def beside(v, how):
        """The digest of an action as a record carries it beside itself: its own, another action's, or one that cannot be read."""
        b = {"type": "canonical_request_digest", "canonicalization": "musubi-canonical-v0", "preimage_profile": "task-execution-bind-v0/action",
             "digest": {"alg": "sha-256", "value": digest(v if how != "other digest" else other(v))}}
        if how == "digest form":
            k = d.pick(("type", "canonicalization", "preimage_profile", "alg", "value", "digest", "all"))
            if k in b and k != "digest":
                b[k] = d.pick((b[k].upper(), "", None, b[k] + "1"))
            elif k == "all":
                return d.pick((None, False, [], [b], b["digest"]["value"], {}))
            else:
                b["digest"] = (d.pick((None, b["digest"]["value"], [b["digest"]], {})) if k == "digest" else
                               dict(b["digest"], alg=d.pick(("SHA-256", "sha256", None))) if k == "alg" else dict(b["digest"], value=b["digest"]["value"].upper()))
        return b
    nb = (1700000000 + d.below(10 ** 8)) * 1000
    na = nb + 3600000
    at = {"early": nb - 1, "late": na + 1, "first instant": nb, "last instant": na}.get(next((x for x in f if x in EXECUTION), ""), nb + d.between(600000, 3500000))
    strict = not f & {"early", "late", "intent early", "intent late"}   # a bound the fault needs is there
    asked = "unsigned" not in f
    not_an_instant = lambda w: d.pick((w[:-1] + "+00:00", w.lower(), w[:5] + "02-30" + w[10:], w[:11] + "24" + w[13:], w[:17] + "60" + w[19:],   # noqa: E731
                                       "0000" + w[4:], w + "\n", w.replace("T", " "), None, 5))
    it = task + "x" if "one other task" in f else task
    other_task = d.pick(["grant", "receipt"] + (["observation"] if "none" not in f else [])) if "one other task" in f else ""
    self_ = not plain and d.chance(1, 8) and "open grant" not in f

    # the grant
    grant = {"schema": "task-execution-bind-v0/grant", "task_id": it if other_task == "grant" else task, **({} if action is ABSENT else {"action": action}),
             "caller_id": (b_ if self_ else a_).id, "provider_id": b_.id, "nonce": d.hex(8), "not_before": moment(nb, d), "not_after": moment(na, d)}
    if "open grant" in f:
        if d.chance(1, 2):
            del grant["provider_id"]
        else:
            grant["provider_id"] = None
    if strict and not plain and d.chance(1, 4):
        grant[d.pick(("not_before", "not_after"))] = None
    if "window form" in f:
        k, t = d.pick((("not_before", nb), ("not_after", na)))
        grant[k] = d.pick((moment(t if k == "not_before" else t + 86400000)[:10], moment(t, d)[:-1] + "+00:00", 0, False, ""))
    if not plain and d.chance(1, 4):
        grant["x" + d.hex(2)] = text(d)
    gref = digest(grant)
    grant = dict(grant, grant_ref=gref, caller_sig=signed(x_ if "caller signature" in f else b_ if self_ else a_, grant))
    if "grant changed" in f:
        grant["nonce"] = flip(d, grant["nonce"])
    if "grant id" in f:
        grant["grant_ref"] = flip(d, gref)
    how = next((x for x in f if x in ("own digest", "other digest", "digest form")), "")
    at_grant = d.chance(1, 2)
    if how and at_grant:
        grant["action_binding"] = beside(action, how)

    # the receipt, and what it says was the outcome
    def evidence():
        e = {"kind": d.pick(("bitcoin_tx", "ledger_record", "document_sha256", "url_sha256")), "ref": d.hex(32), "system": label(d)}
        if "evidence kind" in f:
            e["kind"] = d.pick(("ledger", "Ledger_record", "sha256", ""))
        if "evidence digest" in f:
            e["ref"] = d.pick((e["ref"][1:], e["ref"] + "0", "0x" + e["ref"][2:], "A" + e["ref"][1:]))
        if "evidence system" in f:
            e["system"] = d.pick(("", None, 5))
        if "evidence form" in f:
            return d.pick(([], {}, [e], "sha256:" + e["ref"]))
        return e
    outcome = {"status": "completed", "result_sha256": d.hex(32)}
    if "no evidence" not in f:
        outcome["evidence"] = d.pick((None, False, 0, "")) if "evidence false" in f else evidence()
    done = other(action) if "other action" in f else ran
    runs = c_ if "other provider" in f else b_
    when = moment(at, d)
    if "no instant" in f:
        when = not_an_instant(when)
    receipt = {"schema": "task-execution-bind-v0/receipt", "task_id": it if other_task == "receipt" else task, "grant_ref": d.hex(32) if "unbound" in f else gref,
               **told("executed_action", done), "outcome": outcome, "provider_id": runs.id, "executed_at": when}

    def finished(r, key=None):
        sig = signed(key or runs, r)
        if "signature form" in f and key is None:
            sig = d.pick((sig[:-3] + LETTERS64[LETTERS64.index(sig[-3]) + d.between(1, 15)] + "==", sig.rstrip("="), sig + "\n", sig[:20] + " " + sig[21:], sig.replace("=", "").ljust(len(sig), "A"), sig[:40]))
        return dict(r, receipt_id=digest(r), provider_sig=sig)
    main = finished(receipt, x_ if "provider signature" in f else None)
    rid = main["receipt_id"]
    if "receipt changed" in f:
        main["outcome"] = dict(outcome, status=d.pick(("failed", "partly", "")))
    if "receipt id" in f:
        main["receipt_id"] = flip(d, rid)
    if how and not at_grant:
        main["action_binding"] = beside(done, how)
    more = []
    if f & {"two receipts", "second by nobody"}:
        again = dict(receipt, outcome=dict(outcome, result_sha256=d.hex(32)))
        more.append(finished(again, x_ if "second by nobody" in f else None))
    if "one receipt twice" in f:
        more.append(mixed(main))
    if "no receipt object" in f:
        more.append(d.pick((5, "receipt", None, [], True)))
    has_grant, has_receipt = not f & {"no grant", "nothing run"}, not f & {"no receipt", "nothing run"}

    # step 2
    pair = not f & {"grant changed", "grant id", "receipt changed", "receipt id", "other digest", "digest form", "unbound", "other provider",
                    "no instant", "early", "late", "window form"}
    two = "two receipts" in f or "second by nobody" in f and not asked
    reconciled = (has_grant and has_receipt and not two and not f & {"grant id", "receipt changed", "receipt id", "other provider", "unbound", "open grant"}
                  and not (asked and f & {"provider signature", "signature form"}))
    if has_grant != has_receipt:
        ref.add("execution_incomplete_pair")
    elif not has_grant:
        find.add("no_execution_records")
    else:
        if not pair or differ(action, done):
            ref.add("execution_invalid")
        if pair:
            find |= {"open_grant"} if "open grant" in f else {"self_authorized"} if self_ else set()
        if asked and f & {"grant changed", "caller signature", "receipt changed", "provider signature", "signature form"}:
            ref.add("execution_signature_invalid")
        if two:
            ref.add("execution_equivocation")
        elif not reconciled:
            ref.add("execution_unreconciled")
    if "no receipt object" in f:
        ref.add("execution_invalid")

    # step 3
    intent, plan = None, next((x for x in f if x in PREFLIGHT), "")
    if plan == "no intent object":
        intent = d.pick((5, "intent", True, [1]))
        ref.add("preflight_invalid")
    elif plan:
        by = c_ if plan == "intent provider" else b_
        wants = other(action, (done,)) if plan == "intent action" else asks
        i = {"schema": "task-execution-bind-v0/intent", "task_id": task, "grant_ref": d.hex(32) if plan == "intent unbound" else gref, **told("proposed_action", wants),
             "provider_id": by.id, "declared_at": moment({"intent early": nb - d.between(1, 10 ** 6), "intent late": na + d.between(1, 10 ** 6)}.get(plan, nb + d.between(0, 599000)), d)}
        if plan == "intent instant":
            i["declared_at"] = not_an_instant(i["declared_at"])
        intent = dict(i, intent_id=digest(i), intent_sig=signed(x_ if plan == "intent signature" else by, i))
        if plan == "intent id":
            intent["intent_id"] = flip(d, intent["intent_id"])
        if plan == "intent digest" or plan == "intent" and d.chance(1, 2) and not differ(wants, wants):
            intent["action_binding"] = beside(wants, "own digest" if plan == "intent" else d.pick(("other digest", "digest form")))
        if plan == "intent changed":
            intent["declared_at"] = moment(nb + d.between(600000, 700000), d)
        if not has_grant:
            ref.add("preflight_without_grant")
        else:
            provider_ok = plan != "intent provider" or "open grant" in f
            good = not f & {"grant changed", "grant id", "window form"} and provider_ok and plan not in (
                "intent changed", "intent unbound", "intent early", "intent late", "intent instant", "intent id", "intent digest")
            if not good or differ(action, wants):
                ref.add("preflight_invalid")
            if good:
                find |= {"open_grant"} if "open grant" in f else {"self_authorized"} if self_ else set()
            if asked and plan in ("intent signature", "intent changed"):
                ref.add("preflight_signature_invalid")
            if reconciled and differ(wants, done):
                find.add("declared_executed_divergence")

    # step 4
    if has_receipt:
        if f & {"evidence kind", "evidence digest", "evidence system", "evidence form"}:
            ref.add("evidence_invalid")
        else:
            find.add("no_evidence_bound" if f & {"evidence false", "no evidence"} else "evidence_bound_unchecked")

    # step 1, the delegation, and the links step 5 reads
    hops, seen = [], []
    n = 0 if "none" in f else 2 if plain else d.pick((2, 2, 3)) if f & {"changed middle", "gap", "broken"} else d.pick((1, 1, 2, 3))
    path = [a_, b_, c_, x_]
    links = {"other link": "nenrin-exec://" + d.hex(32), "capital link": "nenrin-exec://" + rid.upper(), "no link": None,
             "capital scheme": "NENRIN-EXEC://" + rid}
    link = next((links[x] for x in f if x in links), "nenrin-exec://" + rid)
    linked = d.below(n) if n else 0
    lone = d.between(1, n - 1) - 1 if "changed middle" in f else n - 1      # the observation a fault changes stands alone at its hop
    before = []
    for s in range(n):
        seq = s + 1 if "gap" in f and s >= 1 else s
        both = "two verdicts" in f and s == linked or (not plain and s != lone and d.chance(1, 4))
        here, word = [], d.pick(("ok", "pass", "done as asked", text(d, 1, 6)))
        for w in range(2 if both else 1):
            wit = Key(d)
            wit.id = did_key(wit.public)
            named = wit
            if f & {"giver witness", "taker witness"} and s == n - 1 and w == 0:
                named = path[s if "giver witness" in f else s + 1]
            prev = d.pick(before) if before else None
            if "root" in f and s == 0 or "broken" in f and s == n - 1:
                prev = d.hex(32)
            o = {"task_id": it if other_task == "observation" and s == 0 else task, "hop": {"seq": seq, "from": path[s].id, "to": path[s + 1].id},
                 "prev_evidence_id": prev, "conduct": {"verdict": word + ("?" if "two verdicts" in f and s == linked and w else ""),
                                                       "detail_ref": link if s == linked and w == 0 else d.pick((None, "https://%s.example/" % label(d), "nenrin://x"))},
                 "witness_id": named.id, "observed_at": moment(at, d)}
            edge = {"task_id": o["task_id"], "hop": o["hop"]}
            last = s == n - 1 and w == 0
            o = dict(o, evidence_id=digest(o), witness_sig=signed(x_ if "witness signature" in f and last else named, o),
                     edge_sig=signed(wit if "edge signature" in f and last else path[s], edge))
            if "changed last" in f and last or "changed middle" in f and s == lone:
                o["observed_at"] = moment(at + d.between(1, 10 ** 6) * 1000, d)
            if "observation id" in f and last:
                o["evidence_id"] = flip(d, o["evidence_id"])
            here.append(o)
        before = [o["evidence_id"] for o in here]
        seen += here
    if f & {"giver witness", "taker witness", "observation id", "changed last", "changed middle", "no observation"} or asked and f & {"witness signature", "edge signature"}:
        ref.add("delegation_observation_invalid")
    if f & {"changed middle", "gap", "root", "broken"}:
        ref.add("delegation_chain_broken")
    if "two verdicts" in f:
        find.add("witness_disagreement")
    if "none" in f:
        find.add("no_delegation_observations")
    elif reconciled:
        if f & {"other link", "capital link"}:
            ref.add("linkage_receipt_mismatch")
        if f & {"no link", "capital scheme"}:
            find.add("no_digest_link")
    seen = seen if plain else d.shuffled(seen)
    if "no observation" in f:
        seen.insert(d.below(len(seen) + 1), d.pick((5, "observation", None, [], True)))

    # step 0, and the bundle
    bundle = {"task_id": task}
    if "no task" in f:
        bundle["task_id"] = d.pick(("", None, 5, []))
        if d.chance(1, 2):
            del bundle["task_id"]
        ref.add("task_id_missing")
    if "other task" in f:
        bundle["task_id"] = task + "y"
    if f & {"unsigned", "asked anyway"}:
        bundle["require_signatures"] = False if "unsigned" in f else d.pick((0, None, "", "false", True))
    records = bool(n) or has_grant or has_receipt or isinstance(intent, dict)
    theirs = {"grant": has_grant, "receipt": has_receipt, "observation": bool(n)}.get(other_task, False)
    if f & {"no task", "other task"} and records or theirs:
        ref.add("task_id_mismatch")
    if seen or d.chance(1, 2):
        bundle["observations"] = seen
    if has_grant:
        bundle["grant"] = mixed(grant)
    if has_receipt:
        if d.chance(1, 4):
            more.insert(0, main)
        else:
            bundle["receipt"] = mixed(main)
        if more:
            bundle["receipts"] = more
    if intent is not None:
        bundle["intent"] = intent
    return mixed(bundle), {"verdict": "refused" if ref else "accepted", "refusals": sorted(ref), "findings": sorted(find)}


# Two faults can give a name that neither of them gives alone. Four names come about this way, by more pairs than these: one pair for
# each name is asked every night, the others when they happen to be drawn.
TOGETHER = (("no grant", "intent"), ("other action", "intent"), ("grant changed", "intent"), ("second by nobody", "unsigned"))


def says(answer):
    """What an answer names that a bundle with nothing wrong does not."""
    return set(answer["refusals"] + answer["findings"]) - {"evidence_bound_unchecked", "self_authorized"}


def each_shows(both, a, b):
    """Whether the answer to two faults in one bundle names what each of them gives alone, and neither says only what the other does."""
    a, b = says(a), says(b)
    return bool(a - b and b - a) and a | b <= says(both)


def make_bundles(d):
    """Three bundles with nothing wrong, two that say whether signatures are asked and have a wrong one, the four pairs of
    TOGETHER, and each fault once: alone, or beside one of another group. Two times of three a pair is tried, and it is kept only
    when its answer names what each of the two gives alone: one fault can take away the place another stands in, and that one
    would not be asked."""
    def one(*faults):
        b, a = make_bundle(d, faults)
        return {"expect": a}, b, "; and ".join(g[x] for x in faults for g in GROUPS if x in g) or "a bundle with nothing wrong in it"
    made = [one() for _ in range(3)] + [one(x, d.pick(SIGNED_BADLY)) for x in SIGNATURES]   # whether signatures are asked shows where one is wrong
    made += [one(*p) for p in TOGETHER]
    left = d.shuffled([(n, x) for n, g in enumerate(GROUPS) for x in g])
    while left:
        n, x = left.pop()
        beside = next((y for y in left if y[0] != n), None) if d.chance(2, 3) else None
        if beside:
            left.remove(beside)
        alone = [one(y) for y in (x, *(beside[1:] if beside else ()))]
        both = one(x, beside[1]) if beside else None
        made += [both] if both and each_shows(both[0]["expect"], *(a["expect"] for a, _, _ in alone)) else alone
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "bundle": b} for i, (_, b, _) in zip(ids, made)],
            {i: w for i, (_, _, w) in zip(ids, made)})


def make_actions(d):
    """What nenrin-interop-v0.2-action-presence freezes, in new bundles that have nothing else wrong: two records that name the same
    thing that is no action do not agree by that, and {} is an action like any other. Each of the five things that are no action
    stands on both sides of each of the rule's comparisons at least once a night, and on one side of each. The rest of a bundle has the
    form the frozen ones have, its one receipt under `receipt` included: a program that reads this corpus is asked about actions."""
    cases = [("a bundle with nothing wrong in it", (), None), ("a bundle with nothing wrong in it, an intent declared first", ("intent",), None),
             ("the receipt says another action was run than the grant allows", ("other action",), None),
             ("an intent for another action than the grant allows", ("intent action",), None)]
    for word, v in NO_ACTION:
        cases.append(("the action of the grant and of the receipt is %s" % word, (), lambda a, v=v: (v, v, a)))
        cases.append(("the action of the intent and of the receipt is %s, the grant's is an action" % word, ("intent",), lambda a, v=v: (a, v, v)))
        cases.append(("the action of the grant and of the intent is %s, the receipt's is an action" % word, ("intent",), lambda a, v=v: (v, a, v)))
    for who, at in (("grant", 0), ("receipt", 1), ("intent", 2)):
        word, v = d.pick(NO_ACTION)
        cases.append(("only the action of the %s is %s" % (who, word), ("intent",) if at == 2 or d.chance(1, 2) else (),
                      lambda a, v=v, at=at: tuple(v if i == at else a for i in range(3))))
    (w1, v1), (w2, v2) = d.shuffled(NO_ACTION)[:2]
    cases.append(("the action of the grant is %s, the receipt's is %s" % (w1, w2), (), lambda a: (v1, v2, a)))
    cases.append(("the action of the grant and of the receipt is an empty object", (), lambda a: ({}, {}, a)))
    cases.append(("the action of the grant, of the receipt and of the intent is an empty object", ("intent",), lambda a: ({},) * 3))
    cases.append(("the action of the grant is an empty object, the receipt's is not", (), lambda a: ({}, a, a)))
    made = []
    for what, faults, acts in cases:
        b, a = make_bundle(d, faults, acts, plain=True)
        made.append(({"expect": a}, {"receipt" if k == "receipts" else k: v[0] if k == "receipts" else v for k, v in b.items()}, what))
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "bundle": b} for i, (_, b, _) in zip(ids, made)],
            {i: w for i, (_, _, w) in zip(ids, made)})


# ---- x402: payments read from a chain's answers, and one delivered resource ----------------------------------------------

HERE = os.path.dirname(os.path.abspath(__file__))
AUTHORIZATION_USED = "0x98de503528ee59b575ef0c0a2576a82497bfc029a5685b209e9ec333479b10a5"   # AuthorizationUsed(address,bytes32)
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"             # Transfer(address,address,uint256)
APPROVAL = "0x8c5be1e5ebec7d5bd14f71427d1e84f3dd0314c0f7b2291e5b200ac8c7c3b925"             # Approval(address,address,uint256)
RECORDED = {"check-payment-v1.json": "ff9519b6f3a44e46e7b3e2c8e043dbab6d76217763fb8fc0cc8f58e39a0334d4",
            "x402-delivered-resource-v1.json": "414743034dd68bc152f41c696859189cb4573b5dfb5c37876d05fc53bfb671b4"}


def recorded(name):
    """A corpus file with the recorded purchase, pinned here as the board pins it."""
    raw = open(os.path.join(HERE, "expected", name), "rb").read()
    if hashlib.sha256(raw).hexdigest() != RECORDED[name]:
        raise ValueError("expected/%s is not the file these cases are made from" % name)
    return json.loads(raw.decode("utf-8"))


def relaid(d, t):
    """A JSON text written anew with the same values: the members of every object in a drawn order, other space, characters
    beyond ASCII escaped or not. Who reads the JSON finds the same; who compares bytes does not."""
    def turned(v):
        if isinstance(v, dict):
            return {k: turned(v[k]) for k in d.shuffled(list(v))}
        return [turned(x) for x in v] if isinstance(v, list) else v
    k = d.below(5)
    return json.dumps(turned(json.loads(t)), ensure_ascii=d.chance(1, 2), indent=None if k > 2 else k + 1,
                      separators=(",", ":") if k == 4 else None) + "\n" * d.below(2)


def another(d, t):
    """t with one of its letters or digits changed for another of its kind."""
    at = d.pick([i for i, c in enumerate(t) if c.isascii() and c.isalnum()])
    kind = next(k for k in ("0123456789", LETTERS[:26], LETTERS[26:]) if t[at] in k)
    return t[:at] + d.pick([c for c in kind if c != t[at]]) + t[at + 1:]


def event_changed(d, e):
    """A signed event with one digit changed: in its id, its signature, its key, or a digest inside its content."""
    where = d.pick(("id", "sig", "pubkey", "content", "content"))
    e = dict(e)
    if where == "content":
        m = d.pick(list(re.finditer(r"[0-9a-f]{64}", e["content"])))
        e["content"] = e["content"][:m.start()] + flip(d, m.group(0)) + e["content"][m.end():]
    else:
        e[where] = flip(d, e[where])
    return e, "one digit of the event's %s changed" % ("content" if where == "content" else where)


def make_payments(d):
    made = []

    def word(a):
        return "0x" + "0" * 24 + a

    def chain(logs=None, status="0x1", leave_out=None):
        token, payer, payee, amount = d.hex(20), d.hex(20), d.hex(20), d.between(1, 10 ** 12)
        tx, block, at = "0x" + d.hex(32), hex(d.between(10 ** 6, 10 ** 8)), {"blockHash": "0x" + d.hex(32)}
        auth = {"address": "0x" + token, "topics": [AUTHORIZATION_USED, word(payer), "0x" + d.hex(32)], "data": "0x"}
        moved = {"address": "0x" + token, "topics": [TRANSFER, word(payer), word(payee)], "data": "0x%064x" % amount}
        kept = [auth, moved] if logs is None else logs(auth, moved, word)
        for _ in range(d.below(4)):   # what else a transaction's logs hold: other tokens, other payers, approvals
            kept.append(d.pick(({"address": "0x" + d.hex(20), "topics": [TRANSFER, word(payer), word(d.hex(20))], "data": "0x%064x" % d.between(1, 999)},
                                {"address": "0x" + token, "topics": [TRANSFER, word(d.hex(20)), word(payee)], "data": "0x%064x" % d.between(1, 999)},
                                {"address": "0x" + token, "topics": [APPROVAL, word(payer), word(d.hex(20))], "data": "0x%064x" % d.between(1, 999)})))
        kept = [dict(x, logIndex=hex(i), transactionHash=tx, blockNumber=block, **at) for i, x in enumerate(d.shuffled(kept))]
        rpc = {"eth_chainId []": "0x2105",
               'eth_getTransactionReceipt ["%s"]' % tx: dict({"transactionHash": tx, "status": status, "blockNumber": block, "logs": kept,
                                                             "from": "0x" + d.hex(20), "to": "0x" + token}, **at),
               'eth_getBlockByNumber ["%s",false]' % block: {"hash": at["blockHash"], "number": block, "timestamp": hex(d.between(1700000000, 1900000000))}}
        if leave_out:
            rpc = {k: v for k, v in rpc.items() if not k.startswith(leave_out)}
        return {"tx.txt": tx + "\n", "rpc.json": json.dumps(rpc, indent=1, sort_keys=True) + "\n"}
    for _ in range(8):
        made.append((("VERIFIED", "NOT REVIEWED"), chain(), "a made payment that settled, with no verdict"))
    other = {"address": "0x" + d.hex(20)}
    for logs, what in ((lambda a, m, w: [a, m, dict(a, topics=a["topics"][:2] + ["0x" + d.hex(32)])], "two authorizations used in one transaction"),
                       (lambda a, m, w: [a, m, dict(m, topics=m["topics"][:2] + [w(d.hex(20))])], "two transfers from the payer on the token"),
                       (lambda a, m, w: [m], "no authorization used"), (lambda a, m, w: [a], "no transfer from the payer"),
                       (lambda a, m, w: [a, dict(m, **other)], "the transfer is on another token"),
                       (lambda a, m, w: [a, dict(m, topics=[m["topics"][0], w(d.hex(20)), m["topics"][2]])], "the transfer is from another payer")):
        made.append((("INVALID", None), chain(logs), what))
    made.append((("INVALID", None), chain(status="0x0"), "the transaction failed"))
    for k in ("eth_getTransactionReceipt", "eth_getBlockByNumber", "eth_chainId"):
        made.append((("UNVERIFIABLE", None), chain(leave_out=k), "the recorded answers hold no " + k))
    real = {c["name"]: c["files"] for c in recorded("check-payment-v1.json")["cases"]}
    whole_, scoped = real["accept-onesource-reviewed-with-args"], ("VERIFIED", "VERIFIED")
    made.append((scoped, dict(whole_), "the recorded payment, its verdict and its bound args"))
    for _ in range(4):
        made.append((scoped, dict(whole_), "the recorded payment, its verdict and its bound args, the JSON files written anew"))
    made.append((("VERIFIED", "UNSCOPED"), {k: v for k, v in whole_.items() if k != "args.json"}, "the recorded payment and its verdict, without the bound args"))
    made.append((("VERIFIED", "NOT REVIEWED"), {k: v for k, v in whole_.items() if k in ("tx.txt", "rpc.json")}, "the recorded payment, without its verdict"))
    for _ in range(6):
        f, what = dict(whole_), None
        v = json.loads(f["verdict.json"])
        k = next((k for k in ("proof_event", "event") if isinstance(v.get(k), dict)), None)
        if k:
            v[k], what = event_changed(d, v[k])
        else:
            v, what = event_changed(d, v)
        f["verdict.json"] = json.dumps(v, indent=1, ensure_ascii=False) + "\n"
        made.append((("VERIFIED", "INVALID"), f, "the recorded payment; its verdict has " + what))
    for _ in range(4):
        a = json.loads(whole_["args.json"])
        k = d.pick(sorted(k for k, v in a.items() if isinstance(v, str)))
        a[k] = another(d, a[k])
        made.append((("VERIFIED", "INVALID"), dict(whole_, **{"args.json": json.dumps(a, indent=1, ensure_ascii=False) + "\n"}),
                     "the recorded payment; one character of its bound %s changed" % k))
    f = dict(whole_, **chain())
    made.append((("VERIFIED", "INVALID"), f, "a made payment with the recorded payment's verdict and bound args"))
    made = [(a, f if w == "the recorded payment, its verdict and its bound args" else
             {n: relaid(d, t) if n.endswith(".json") else t for n, t in f.items()}, w) for a, f, w in made]
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "files": f} for i, (_, f, _) in zip(ids, made)], {i: w for i, (_, _, w) in zip(ids, made)})


def make_delivered(d):
    base = dict(recorded("x402-delivered-resource-v1.json")["files"])

    def dump(v):
        return json.dumps(v, indent=1, ensure_ascii=False) + "\n"
    made = [(True, {}, "the recorded files")]
    for i in range(7):   # the same purchase, as another writer of JSON would have written it; delivered_body.json is hashed byte for byte
        f = {}
        for n, k in (("terms.json", ("resource", "description")), ("verdict.json", ("_source",)), ("receipt.json", ("_source",))) if i > 2 else ():
            v = json.loads(base[n])
            at = v[k[0]] if len(k) == 2 else v
            at[k[-1]] = text(d, 4, 40)
            f[n] = dump(v)
        made.append((True, f, "the recorded files, the JSON written anew" + (", with other words in the members no rule reads" if f else "")))
    for _ in range(3):
        made.append((False, {"delivered_body.json": another(d, base["delivered_body.json"])}, "one character of the delivered body changed"))
    for _ in range(3):
        t = json.loads(base["terms.json"])
        k = d.pick(sorted(k for k, v in t["accepted"].items() if isinstance(v, str)))
        t["accepted"][k] = another(d, t["accepted"][k])
        made.append((False, {"terms.json": dump(t)}, "one character of the offer's %s changed" % k))
    for _ in range(4):
        v = json.loads(base["verdict.json"])
        v["proof_event"], what = event_changed(d, v["proof_event"])
        made.append((False, {"verdict.json": dump(v)}, "the verdict: " + what))
    for _ in range(4):
        v = json.loads(base["receipt.json"])
        v["response"]["event"], what = event_changed(d, v["response"]["event"])
        made.append((False, {"receipt.json": dump(v)}, "the receipt: " + what))
    for _ in range(3):
        v = json.loads(base["verdict.json"])
        a = v["action_binding"]["args"]
        k = d.pick(sorted(k for k, x in a.items() if isinstance(x, str)))
        a[k] = another(d, a[k])
        made.append((False, {"verdict.json": dump(v)}, "one character of the bound %s changed" % k))
    for where in ("nonce", "signature", "signature"):
        t = json.loads(base["trace.json"])
        step = next(x for x in t if x["step"] == "authorization_signed")
        at = step if where == "signature" else step["authorization"]
        at[where] = "0x" + flip(d, at[where][2:])
        made.append((False, {"trace.json": dump(t)}, "one digit of the payer's %s changed" % where))
    made = [(a, f if w == "the recorded files" else
             {n: f.get(n, t) if n == "delivered_body.json" else relaid(d, f.get(n, t)) for n, t in base.items()}, w) for a, f, w in made]
    ids, made = numbered(d, made)
    return ({i: a for i, (a, _, _) in zip(ids, made)}, [{"name": i, "files": dict(base, **f)} for i, (_, f, _) in zip(ids, made)],
            {i: w for i, (_, _, w) in zip(ids, made)})


# ---- the corpora that get fresh cases ---------------------------------------------------------------------------------
# corpus name: (the parse its rows are registered with, its maker, the members the corpus's own batch carries beside the cases)

MADE_BY = {"repo": "ogasurfproject-jpg/tsunagi", "made_by": "tools/tsunagi/fresh_cases.py"}
REGISTRY = "trace-registry-verifier-v1/"
CORPORA = {
    "a2a-task-evidence-canon-v0/rfc8785": ("batch_canonical_referee", canonical_maker(by_unit, False, whole_or_eighths, ()), None),
    "a2a-task-evidence-canon-v0/codepoint-ascii-integer":
        ("batch_canonical_referee", canonical_maker(lambda s: s, True, whole, (), also=names_an_object_changes), None),
    "erc8404-rvr-canonical-json-v0": ("batch_canonical_referee", canonical_maker(lambda s: s, False, None, RVR_REFUSED), None),
    "trace-anchor-inclusion-v1": ("batch_trace_referee", make_anchor, "tsunagi-trace-anchor-batch-v1"),
    "trace-canonicalization-v1": ("batch_trace_referee", make_records, "tsunagi-trace-canonicalization-batch-v1"),
    "trace-policy-resolution-v1": ("batch_trace_referee", make_policies, "tsunagi-trace-policy-batch-v1"),
    REGISTRY + "batch_inclusion": ("batch_trace_referee", make_batch_inclusion, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "producer_signature": ("batch_trace_referee", make_producer_signature, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "mmr_inclusion": ("batch_trace_referee", make_mmr_inclusion, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "mmr_consistency": ("batch_trace_referee", make_mmr_consistency, "tsunagi-trace-registry-batch-v1"),
    REGISTRY + "checkpoint_signature": ("batch_trace_referee", make_checkpoint_signature, "tsunagi-trace-registry-batch-v1"),
    "nenrin-trace-intake-v0": ("batch_referee", make_intake, None),
    "nenrin-interop-v0.2-edge": ("batch_referee", make_bundles, None),
    "nenrin-interop-v0.2-action-presence": ("batch_referee", make_actions, None),
    "musubi-approval-v2": ("batch_approval_referee", make_approvals, None),
    "check-payment-v1": ("batch_payment_referee", make_payments, None),
    "x402-delivered-resource-v1": ("batch_receipt_referee", make_delivered, None),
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


def batch_bytes(batches):
    """The night's batches, by corpus, as one file (xz): what the jobs that run programs are handed. No answer, no note, no seed."""
    return lzma.compress(json.dumps(batches, ensure_ascii=True, separators=(",", ":")).encode("ascii"), format=lzma.FORMAT_XZ,
                         filters=[{"id": lzma.FILTER_LZMA2, "preset": 9, "lc": 4, "lp": 0, "pb": 0}])   # text, so no alignment: 2% smaller


def read_batches(raw, limit=64 << 20):
    """batch_bytes() read back: the batches by corpus, for the corpora this file knows. ValueError for anything else."""
    try:
        d = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
        text = d.decompress(raw, limit)
        if not d.eof or d.unused_data:
            raise ValueError("not one whole xz stream")
        out = json.loads(text.decode("ascii"))
    except lzma.LZMAError as e:
        raise ValueError("not xz: %s" % e)
    if not isinstance(out, dict) or not set(out) <= set(CORPORA) or not all(isinstance(b, (str, list, dict)) for b in out.values()):
        raise ValueError("not batches by corpus")
    return out


def batch_sha256(batch):
    """The sha256 that names one batch in the record of the job that read it."""
    return hashlib.sha256(json.dumps(batch, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()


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
                        f.write(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False, indent=1))
                        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
