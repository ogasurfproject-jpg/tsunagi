"""A reader of draft-wright-verdict-record-04 and -05, for the checks of Section 4. Standard library only.

Sections 2 and 4 are word for word the same in -04 (posted 28 November 2026) and -05 (posted 1 December 2026), so one
reader answers for both. It was written from Sections 1 to 7 of the posted text, from our own reader of -03
(tools/vr03/vr_check_03.py), and from the parts of the vectors' README that say what a case file holds, which modules
a checker holds, and what the test-only formats and rules are. The vectors' reference checker, the modules under held/
other than held/impl/at_least-1.0.0.py, the generators, the reveal and the expected files were not opened.

JSON is read by the parser below, not by a library, so that a number keeps the digits it was written with, a member
name that comes twice is seen, and depth is counted as Section 2.1 counts it.

    python3 -I -B vr_read_05.py CASES.json ANSWERS.json [--impl DIR]

CASES.json is [{"name", "vector"}], a vector being the checker's inputs only; a vector that carries anything about its
answer is refused. --impl names a directory of rule implementations (at_least-1.0.0.py); without it no implementation is
held. READINGS lists every place where the text leaves a choice and what this reader does there."""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys

READINGS = {
    "P1": "An invalid policy gives no verdict before the record's bytes are read. The text does not order the two.",
    "H1": "A digest member (supersedes, evidence[].sha256, body.claim.ref.sha256) that is a string and is not lowercase hex, "
          "two characters per byte, breaks Section 2.1 and is refused before any step, in evidence too. Well-formed hex of "
          "another length than 64 is not a SHA-256 digest: in supersedes and claim.ref it breaks Section 2.2 and 2.3, in "
          "evidence it is a FAIL of step 2.",
    "T1": "The year 0000 exists in a time (RFC 3339 allows it), counted in the Gregorian calendar carried backwards.",
    "E1": "In step 2 a FAIL outranks a NOT RUN, as Section 4.1 says for steps and Section 4.3 says within step 3.",
    "E2": "For each entry the order is: an item not held; a format the policy does not list; a format no rule is held for; "
          "a citation deeper than citation_depth; the item's own upper time bound that names no instant; parsing; a bound "
          "later than the record's; verification. The first that applies is the entry's answer.",
    "E3": "The number of entries not relied on counts an item that does not parse too: step 2 does not rely on it.",
    "E4": "A cited verdict record needs an upper time bound of its own. Without one it is not released, so not relied on.",
    "I1": "A value in check.inputs that is neither a string nor an object names no input, and is a FAIL of step 3.",
    "I2": "Where the evidence array is not as Section 2.2 says, step 2 relies on no item, so an input bound to an entry that "
          "is there is NOT RUN.",
    "I3": "For a rule the checker holds, the names of the inputs and the type of each input that was read are looked at even "
          "when another input is NOT RUN, because a FAIL outranks a NOT RUN within step 3.",
    "N1": "The rule at-least takes a JSON number written as an integer. 3.0 and 3e0 are not.",
    "N2": "The rule at-least-binary64 reads a number too large for binary64 as infinity, as rounding to nearest does.",
    "N3": "The rule at-least-from-bytes parses the item by the strict-JSON rules of Section 2.1; n and m are written as "
          "integers. An input given by a member of body, or with a pointer, is not the input the rule takes: a FAIL.",
    "A2": "The hop format of Appendix A.2, held as parse-only: an item verifies when it is a JSON object by the strict rules. "
          "Held as signature-required: the hop items carry no signature this reader can check, so none verifies.",
}

VR = "verdict-record/1"
EX = "urn:example:verdict-record:"
OPAQUE, NEVER = EX + "format:opaque", EX + "format:never-verifies"
HOP = "https://datatracker.ietf.org/doc/draft-durga-agenttrust-trace-verification/"
AT_LEAST, BINARY64, FROM_BYTES, EQUALS = (EX + "rule:" + n for n in ("at-least", "at-least-binary64", "at-least-from-bytes",
                                                                    "equals"))
A2_RULE = EX + "rule:hop-continuity-attenuation:v1"
LIMIT = 2 ** 53 - 1
DEEPEST = 32
ANSWER = ("answer_commitment", "expected", "expected_under_02", "expected_under_03", "decided_by", "depends_on_interpretation",
          "description", "duties", "plan", "section", "credit")


class Broken(Exception):
    """The bytes are not JSON by the strict rules of Section 2.1."""


class Refused(Exception):
    def __init__(self, section, why):
        super().__init__(why)
        self.section = section


# ---- JSON, with each number as it was written ------------------------------------------------------------------------

NUMBER = re.compile(r"(-?)(0|[1-9][0-9]*)(?:\.([0-9]+))?(?:[eE]([+-]?[0-9]+))?")


class Num:
    """A JSON number: the text it was written as, and its exact value as digits * 10**power."""
    __slots__ = ("text", "sign", "digits", "power", "integer")

    def __init__(self, text, m):
        whole, frac, exp = m.group(2), m.group(3) or "", m.group(4)
        self.text, self.integer = text, m.group(3) is None and exp is None
        raw = (whole + frac).lstrip("0")
        short = raw.rstrip("0")
        self.digits = short
        self.power = (int_of(exp) if exp else 0) - len(frac) + (len(raw) - len(short)) if short else 0
        self.sign = -1 if m.group(1) and short else 1 if short else 0

    def key(self):
        return self.sign, self.digits, self.power


def int_of(text):
    """An integer from decimal digits of any length (int() has a limit of 4300 digits in recent versions)."""
    neg, body = text.startswith("-"), text.lstrip("+-")
    n = 0
    for i in range(0, len(body), 4000):
        part = body[i:i + 4000]
        n = n * 10 ** len(part) + int(part)
    return -n if neg else n


class Reader:
    def __init__(self, data):
        if data[:3] == b"\xef\xbb\xbf":
            raise Broken("a byte-order mark")
        try:
            self.t = data.decode("utf-8")
        except UnicodeDecodeError:
            raise Broken("not UTF-8")
        self.i, self.n = 0, len(self.t)

    def space(self):
        while self.i < self.n and self.t[self.i] in " \t\n\r":
            self.i += 1

    def need(self, ch):
        if self.i >= self.n or self.t[self.i] != ch:
            raise Broken("expected %r at %d" % (ch, self.i))
        self.i += 1

    def whole(self):
        v = self.value(1)
        self.space()
        if self.i != self.n:
            raise Broken("more after the value")
        return v

    def value(self, level):
        self.space()
        if self.i >= self.n:
            raise Broken("the value ends early")
        c = self.t[self.i]
        if c in "{[" and level > DEEPEST:
            raise Broken("nested deeper than 32 levels")
        if c == "{":
            return self.members(level)
        if c == "[":
            return self.items(level)
        if c == '"':
            return self.string()
        for word, v in (("true", True), ("false", False), ("null", None)):
            if self.t.startswith(word, self.i):
                self.i += len(word)
                return v
        m = NUMBER.match(self.t, self.i)
        if not m:
            raise Broken("no JSON value at %d" % self.i)
        self.i = m.end()
        return Num(m.group(0), m)

    def members(self, level):
        self.need("{")
        out = {}
        self.space()
        if self.i < self.n and self.t[self.i] == "}":
            self.i += 1
            return out
        while True:
            self.space()
            name = self.string()
            if name in out:
                raise Broken("the member %r comes twice" % name[:40])
            self.space()
            self.need(":")
            out[name] = self.value(level + 1)
            self.space()
            if self.i < self.n and self.t[self.i] == ",":
                self.i += 1
                continue
            self.need("}")
            return out

    def items(self, level):
        self.need("[")
        out = []
        self.space()
        if self.i < self.n and self.t[self.i] == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value(level + 1))
            self.space()
            if self.i < self.n and self.t[self.i] == ",":
                self.i += 1
                continue
            self.need("]")
            return out

    def string(self):
        self.need('"')
        out = []
        while True:
            if self.i >= self.n:
                raise Broken("a string that does not end")
            c = self.t[self.i]
            self.i += 1
            if c == '"':
                return "".join(out)
            if c < " ":
                raise Broken("a control character in a string")
            if c != "\\":
                out.append(c)
                continue
            e = self.t[self.i:self.i + 1]
            self.i += 1
            if e in ('"', "\\", "/"):
                out.append(e)
            elif e and e in "bfnrt":
                out.append({"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}[e])
            elif e == "u":
                u = self.unit()
                if 0xDC00 <= u <= 0xDFFF:
                    raise Broken("a lone surrogate")
                if 0xD800 <= u <= 0xDBFF:
                    if self.t[self.i:self.i + 2] != "\\u":
                        raise Broken("a lone surrogate")
                    self.i += 2
                    low = self.unit()
                    if not 0xDC00 <= low <= 0xDFFF:
                        raise Broken("a lone surrogate")
                    u = 0x10000 + ((u - 0xD800) << 10) + (low - 0xDC00)
                out.append(chr(u))
            else:
                raise Broken("an escape JSON does not have")

    def unit(self):
        h = self.t[self.i:self.i + 4]
        if not re.fullmatch(r"[0-9A-Fa-f]{4}", h):
            raise Broken("an escape that is not four hex digits")
        self.i += 4
        return int(h, 16)


def strict(data):
    """Section 2.1's strict-JSON and nesting rules, and no more."""
    return Reader(data).whole()


SHORT = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


def quoted(s):
    return '"' + "".join(SHORT.get(c) or ("\\u%04x" % ord(c) if c < " " else c) for c in s) + '"'


def canonical(v):
    """The canonical text of Section 2.1. Numbers are checked before this is called."""
    if v is None or v is True or v is False:
        return {None: "null", True: "true", False: "false"}[v]
    if isinstance(v, Num):
        return "0" if v.sign == 0 else v.text
    if isinstance(v, str):
        return quoted(v)
    if isinstance(v, list):
        return "[" + ",".join(canonical(x) for x in v) + "]"
    return "{" + ",".join(quoted(k) + ":" + canonical(v[k]) for k in sorted(v, key=lambda k: k.encode("utf-16-be"))) + "}"


def equal(a, b):
    """Two JSON values are equal (Section 4.3)."""
    if isinstance(a, Num) and isinstance(b, Num):
        return a.key() == b.key()
    if type(a) is not type(b):
        return False
    if isinstance(a, list):
        return len(a) == len(b) and all(equal(x, y) for x, y in zip(a, b))
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(equal(a[k], b[k]) for k in a)
    return a == b


# ---- times -----------------------------------------------------------------------------------------------------------

def days(y, m, d):
    """The number of the day in the Gregorian calendar, or None when there is no such day."""
    leap = y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)
    length = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if not 1 <= m <= 12 or not 1 <= d <= length[m - 1]:
        return None
    before = y * 365 + (y + 3) // 4 - (y + 99) // 100 + (y + 399) // 400
    return before + sum(length[:m - 1]) + d - 1


OWN_TIME = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})T([0-9]{2}):([0-9]{2}):([0-9]{2})\.([0-9]{6})Z")
RFC3339 = re.compile(r"([0-9]{4})-([0-9]{2})-([0-9]{2})[Tt]([0-9]{2}):([0-9]{2}):([0-9]{2})(?:\.([0-9]+))?"
                     r"(?:[Zz]|([+-])([0-9]{2}):([0-9]{2}))")


def own_time(s):
    """Whether s is a time as Section 2.1 writes one."""
    m = OWN_TIME.fullmatch(s)
    if not m:
        return False
    y, mo, d, h, mi, se = (int(x) for x in m.groups()[:6])
    return days(y, mo, d) is not None and h <= 23 and mi <= 59 and se <= 59


def instant(s):
    """The instant an RFC 3339 date-time names, as (minute, second, fraction) in UTC, or None when it names none."""
    m = RFC3339.fullmatch(s) if isinstance(s, str) else None
    if not m:
        return None
    y, mo, d, h, mi, se = (int(x) for x in m.groups()[:6])
    day = days(y, mo, d)
    if day is None or h > 23 or mi > 59 or se > 60:
        return None
    minute = day * 1440 + h * 60 + mi
    if m.group(8):
        oh, om = int(m.group(9)), int(m.group(10))
        if oh > 23 or om > 59:
            return None
        minute -= (oh * 60 + om) * (1 if m.group(8) == "+" else -1)
    if se == 60 and minute % 1440 != 1439:
        return None
    return minute, se, (m.group(7) or "").rstrip("0")


# ---- the record: Sections 2.1, 2.2 and 2.3 ----------------------------------------------------------------------------

def bad_hex(s):
    return isinstance(s, str) and re.fullmatch(r"(?:[0-9a-f]{2})*", s) is None


def digest(s):
    return isinstance(s, str) and re.fullmatch(r"[0-9a-f]{64}", s) is not None


def filled(s):
    return isinstance(s, str) and s != ""


def entry(e):
    """An entry of evidence as Section 2.2 says."""
    return isinstance(e, dict) and e.keys() == {"sha256", "format"} and digest(e["sha256"]) and filled(e["format"])


def own_form(v, top=True):
    """What Section 2.1 asks of a record beyond strict JSON: integers in range, and ASCII member names."""
    if isinstance(v, Num):
        if not v.integer:
            raise Refused("2.1", "a number written with a fraction or an exponent")
        if len(v.digits) > 20 or abs(int_of(v.text)) > LIMIT:
            raise Refused("2.1", "an integer outside -(2^53 - 1) to 2^53 - 1")
    elif isinstance(v, list):
        for x in v:
            own_form(x)
    elif isinstance(v, dict):
        for k, x in v.items():
            if any(c > "\x7f" for c in k):
                raise Refused("2.1", "a member name outside ASCII")
            own_form(x)


def record_of(data):
    """The parsed record, or Refused by the first of Sections 2.1, 2.2 and 2.3 that it breaks."""
    try:
        r = strict(data)
    except Broken as e:
        raise Refused("2.1", str(e))
    if not isinstance(r, dict):
        raise Refused("2.1", "the record is not a JSON object")
    own_form(r)
    if canonical(r).encode("utf-8") != data:
        raise Refused("2.1", "not in canonical form")
    body = r.get("body")
    claim = body.get("claim") if isinstance(body, dict) else None
    ref = claim.get("ref") if isinstance(claim, dict) else None
    if isinstance(r.get("act_time"), str) and not own_time(r["act_time"]):
        raise Refused("2.1", "act_time is not in the form of a time")
    places = [("supersedes", r.get("supersedes")), ("body.claim.ref.sha256", ref.get("sha256") if isinstance(ref, dict) else None)]
    if isinstance(r.get("evidence"), list):
        places += [("evidence.sha256", e.get("sha256")) for e in r["evidence"] if isinstance(e, dict)]
    for where, s in places:
        if bad_hex(s):
            raise Refused("2.1", "%s is not lowercase hex" % where)  # H1

    def two(ok, why):
        if not ok:
            raise Refused("2.2", why)
    two(r.keys() <= {"v", "kind", "key", "version", "supersedes", "writer", "actor", "act_time", "evidence", "check", "body"},
        "a member the record does not have")
    two(r.keys() >= {"v", "kind", "key", "version", "writer", "body"}, "a member that must be present is absent")
    two(r["v"] == VR if isinstance(r["v"], str) else False, "v")
    two(isinstance(r["kind"], str), "kind is not a string")
    two(filled(r["key"]), "key is not a non-empty string")
    two(isinstance(r["version"], Num) and r["version"].sign > 0, "version is not an integer of 1 or more")
    if r["version"].text == "1":
        two(r.get("supersedes") is None, "supersedes for version 1 is not null")
    else:
        two(digest(r.get("supersedes")), "supersedes is not the digest of the previous version")
    two(filled(r["writer"]), "writer is not a non-empty string")
    if "actor" in r:
        a = r["actor"]
        kind = a.get("type") if isinstance(a, dict) else None
        names = {"person": {"type", "id"}, "system": {"type", "id", "model", "model_version"}}.get(
            kind if isinstance(kind, str) else None)
        two(names is not None and a.keys() == names and all(isinstance(x, str) for x in a.values()), "actor")
    two(isinstance(r.get("act_time", ""), str), "act_time is not a string")
    two(isinstance(body, dict), "body is not an object")

    def three(ok, why):
        if not ok:
            raise Refused("2.3", why)
    three(isinstance(claim, dict) and len(claim) == 1, "body.claim is not an object with exactly one member")
    if "text" in claim:
        three(isinstance(claim["text"], str), "body.claim.text is not a string")
    else:
        three("ref" in claim and entry(ref), "body.claim.ref is not an evidence entry")
        three(isinstance(r.get("evidence"), list) and any(equal(ref, e) for e in r["evidence"]), "body.claim.ref is not in evidence")
    return r


# ---- the policy: Section 4.5 -----------------------------------------------------------------------------------------

def policy_of(p):
    """(whether the policy is valid, the members it has that the document does not define)."""
    def strings(x):
        return isinstance(x, list) and all(isinstance(s, str) for s in x)
    if not isinstance(p, dict) or not strings(p.get("judgement_kinds")) or not strings(p.get("formats")):
        return False, None
    d = p.get("citation_depth")
    if type(d) is not int or d < 0 or not isinstance(p.get("inputs_from_evidence_only", False), bool):
        return False, None
    return True, sorted(p.keys() - {"judgement_kinds", "formats", "citation_depth", "inputs_from_evidence_only"})


# ---- the steps: Section 4.3 ------------------------------------------------------------------------------------------

def pointed(doc, pointer):
    """The value at a JSON Pointer (RFC 6901); KeyError when it does not resolve."""
    if pointer == "":
        return doc
    if pointer[0] != "/" or re.search(r"~(?![01])", pointer):
        raise KeyError(pointer)
    for token in pointer[1:].split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        if isinstance(doc, dict):
            doc = doc[token]
        elif isinstance(doc, list) and re.fullmatch(r"0|[1-9][0-9]*", token) and len(token) < 10 and int(token) < len(doc):
            doc = doc[int(token)]
        else:
            raise KeyError(pointer)
    return doc


def integer(x):
    return isinstance(x, Num) and x.integer


class Case:
    """What the checker holds for one record: items by digest, the policy, the held modules, implementations."""

    def __init__(self, items, policy, hold, impl):
        self.items, self.policy, self.hold, self.impl = items, policy, hold, impl

    # rules held: (the names the rule takes, the type of each, run(values) -> result, what runs)
    def rule(self, name):
        spec = "specification"
        if name == AT_LEAST:
            return {"value": integer, "min": integer}, \
                lambda v: "pass" if int_of(v["value"].text) >= int_of(v["min"].text) else "fail", spec
        if name == BINARY64:
            number = lambda x: isinstance(x, Num)
            return {"value": number, "min": number}, \
                lambda v: "pass" if float(v["value"].text) >= float(v["min"].text) else "fail", spec
        if name == FROM_BYTES:
            return {"item": digest}, self.from_bytes, spec
        if name == EQUALS:
            return {"a": lambda x: True, "b": lambda x: True}, lambda v: "equal" if equal(v["a"], v["b"]) else "different", spec
        if name == A2_RULE and "appendix_a2_rule.py" in self.hold:
            scopes = lambda x: isinstance(x, list) and all(isinstance(s, str) for s in x)
            text = lambda x: isinstance(x, str)
            return {"parent_hash": text, "parent_digest": text, "parent_scopes": scopes, "child_scopes": scopes}, \
                lambda v: ("attenuated_and_linked" if v["parent_hash"] == v["parent_digest"]
                           and set(v["child_scopes"]) <= set(v["parent_scopes"]) else "not_attenuated_or_not_linked"), spec
        m = re.fullmatch(re.escape(AT_LEAST) + r";impl=([0-9.]+);sha256=([0-9a-f]{64})", name)
        if m and self.impl and "impl_at_least.py" in self.hold:
            path = os.path.join(self.impl, "at_least-%s.py" % m.group(1))
            if os.path.isfile(path) and hashlib.sha256(open(path, "rb").read()).hexdigest() == m.group(2):
                return {"value": integer, "min": integer}, lambda v: implementation(path, v), "implementation"
        return None

    def from_bytes(self, v):
        try:
            doc = strict(self.items[v["item"]][0])
        except Broken:
            doc = None
        if not isinstance(doc, dict) or not integer(doc.get("n")) or not integer(doc.get("m")):
            return "not-comparable"
        return "pass" if int_of(doc["n"].text) >= int_of(doc["m"].text) else "fail"

    def step1(self, r):
        c = r.get("check")
        if not isinstance(c, dict):
            return "FAIL", "check is not present as an object"
        if not {"rule", "result"} <= c.keys() or not filled(c["rule"]):
            return "FAIL", "check does not name a rule and give a result"
        if not c.keys() <= {"rule", "inputs", "result", "environment"}:
            return "FAIL", "check has a member it does not have"
        if "environment" in c and not isinstance(c["environment"], dict):
            return "FAIL", "check.environment is not an object"
        if c["rule"] == "judgement" and r["kind"] not in self.policy["judgement_kinds"]:
            return "FAIL", "judgement is not allowed for the kind %r" % r["kind"][:40]
        return "PASS", ""

    def look(self, e, bound, depth):
        """One entry of evidence: (PASS, FAIL or NOT RUN, why). E2 is the order."""
        held = self.items.get(e["sha256"])
        if held is None:
            return "NOT RUN", "no item with that digest is held"
        data, own = held
        if e["format"] not in self.policy["formats"]:
            return "NOT RUN", "the policy does not list its format"
        hop = {"appendix_a2_hops_parse_only.py", "appendix_a2_hops_signature_required.py"} & self.hold
        if e["format"] not in (OPAQUE, NEVER, VR) and not (e["format"] == HOP and hop):
            return "NOT RUN", "no rules are held for its format"
        if e["format"] == VR and depth + 1 > self.policy["citation_depth"]:
            return "NOT RUN", "a citation deeper than the policy follows"
        at = None
        if own is not None:
            at = instant(own)
            if at is None:
                return "FAIL", "its upper time bound names no instant, so it does not parse"
        if e["format"] == HOP:
            try:
                if not isinstance(strict(data), dict):
                    raise Broken("not an object")
            except Broken as x:
                return "FAIL", "it does not parse by its format (%s)" % x
        sub = None
        if e["format"] == VR:
            sub = self.check(data, own, depth + 1)
            if sub["steps"] is None and sub["state"] == "refused":
                return "FAIL", "the cited record does not parse (%s)" % sub["named"]
        if at is not None and (bound is None or at > instant(bound)):
            return "NOT RUN", "its upper time bound is later than the record's"
        if e["format"] == NEVER:
            return "NOT RUN", "it does not verify by its format"
        if e["format"] == HOP and "appendix_a2_hops_signature_required.py" in hop:
            return "NOT RUN", "it carries no signature that verifies"
        if sub is not None and (own is None or sub["state"] != "released"):
            return "NOT RUN", "the cited record's own state is %s" % sub["state"]
        return "PASS", ""

    def step2(self, r, bound, depth):
        """(the step, why, the indexes relied on, how many entries are not)."""
        ev = r.get("evidence")
        if not isinstance(ev, list) or not all(entry(e) for e in ev):
            return "FAIL", "evidence is not an array of entries as in Section 2.2", set(), 0
        seen = [self.look(e, bound, depth) for e in ev]
        relied = {i for i, (s, _) in enumerate(seen) if s == "PASS"}
        why = "; ".join("entry %d: %s" % (i, w) for i, (s, w) in enumerate(seen) if s != "PASS")
        states = [s for s, _ in seen]
        return "FAIL" if "FAIL" in states else "NOT RUN" if "NOT RUN" in states else "PASS", why, relied, len(ev) - len(relied)

    def read_input(self, r, given, relied):
        """One input of the rule: ("value", v, "body" or "evidence"), ("FAIL", why) or ("NOT RUN", why)."""
        ev = r.get("evidence")
        if isinstance(given, str):
            if given not in r["body"]:
                return "FAIL", "body has no member %r" % given[:40]
            if self.policy.get("inputs_from_evidence_only", False):
                return "NOT RUN", "the policy reads inputs from evidence only"
            return "value", r["body"][given], "body"
        if not isinstance(given, dict):
            return "FAIL", "neither a member of body nor a binding"  # I1
        if "evidence" not in given or not given.keys() <= {"evidence", "pointer"}:
            return "FAIL", "a binding without evidence, or with another member"
        if not isinstance(given["evidence"], Num) or not isinstance(given.get("pointer", ""), str):
            return "FAIL", "an index or a pointer of the wrong JSON type"
        i = int_of(given["evidence"].text)
        if not isinstance(ev, list) or not 0 <= i < len(ev):
            return "FAIL", "no such evidence entry"
        if i not in relied:
            return "NOT RUN", "step 2 does not rely on entry %d" % i
        data = self.items[ev[i]["sha256"]][0]
        if "pointer" not in given:
            return "value", hashlib.sha256(data).hexdigest(), "evidence"
        try:
            return "value", pointed(strict(data), given["pointer"]), "evidence"
        except Broken as e:
            return "FAIL", "the item is not JSON by Section 2.1 (%s)" % e
        except KeyError:
            return "FAIL", "the pointer does not resolve"

    def step3(self, r, relied):
        """(the step, why, the inputs read from body, what ran)."""
        c = r.get("check")
        if isinstance(c, dict) and c.get("rule") == "judgement":
            return "PASS", "", [], None
        if not isinstance(c, dict) or not filled(c.get("rule")) or "result" not in c:
            return "NOT RUN", "check does not name a rule and give a result", [], None
        given = c.get("inputs", {})
        if not isinstance(given, dict):
            return "FAIL", "check.inputs is not an object", [], None
        fails, waits, values, from_body = [], [], {}, []
        for name in sorted(given):
            got = self.read_input(r, given[name], relied)
            if got[0] == "value":
                values[name] = got[1]
                if got[2] == "body":
                    from_body.append(name)
            else:
                (fails if got[0] == "FAIL" else waits).append("input %s: %s" % (name, got[1]))
        rule = self.rule(c["rule"])
        if rule:
            types, run, ran = rule
            if given.keys() != types.keys():
                fails.append("not the inputs the rule takes")
            fails += ["input %s: not of the type the rule states" % n for n in sorted(values) if n in types and not types[n](values[n])]
            if c["rule"] == FROM_BYTES and "item" in given and not (isinstance(given["item"], dict) and "pointer" not in given["item"]):
                fails.append("input item: not bound to an item with no pointer")  # N3
        if fails:
            return "FAIL", "; ".join(fails), from_body, None
        if waits:
            return "NOT RUN", "; ".join(waits), from_body, None
        if not rule:
            return "NOT RUN", "the specification of the rule is not held", from_body, None
        if not equal(run(values), c["result"]):
            return "FAIL", "the re-run gives another result", from_body, ran
        return "PASS", "", from_body, ran

    def check(self, data, bound, depth=0):
        """Section 4 on one record: its state, its steps and what the check names."""
        try:
            r = record_of(data)
        except Refused as e:
            return {"state": "refused", "steps": None, "named": "Section " + e.section, "why": {"record": str(e)},
                    "body_inputs_read": [], "not_relied_on": 0, "rule_ran": None}
        s1, w1 = self.step1(r)
        s2, w2, relied, away = self.step2(r, bound, depth)
        s3, w3, from_body, ran = self.step3(r, relied)
        steps = [s1, s2, s3]
        named = "PASS"
        for word in ("NOT RUN", "FAIL"):
            if word in steps:
                named = "%s at step %d" % (word, steps.index(word) + 1)
        state = "refused" if "FAIL" in steps else "held" if "NOT RUN" in steps else "released"
        return {"state": state, "steps": {"1": s1, "2": s2, "3": s3}, "named": named,
                "why": {k: w for k, w in (("1", w1), ("2", w2), ("3", w3)) if w},
                "body_inputs_read": from_body, "not_relied_on": away, "rule_ran": ran}


def implementation(path, v):
    """Run a held implementation of at-least on the two inputs, as another process, and read its result."""
    code = ("import importlib.util,sys\n"
            "s=importlib.util.spec_from_file_location('held',sys.argv[1]);m=importlib.util.module_from_spec(s)\n"
            "s.loader.exec_module(m);sys.stdout.write(str(m.at_least(int(sys.argv[2]),int(sys.argv[3]))))\n")
    r = subprocess.run([sys.executable, "-I", "-B", "-c", code, path, v["value"].text, v["min"].text], capture_output=True,
                       timeout=30)
    if r.returncode:
        raise RuntimeError("the held implementation did not run: " + r.stderr.decode("utf-8", "replace")[-200:])
    return r.stdout.decode("utf-8")


def read_vector(v, impl=None):
    if any(k in v for k in ANSWER):
        raise ValueError("a vector carries something about its answer")
    data = base64.b64decode(v["record_b64"], validate=True)
    items = {}
    for it in v["evidence_items"]:
        b = base64.b64decode(it["b64"], validate=True)
        items[hashlib.sha256(b).hexdigest()] = (b, it.get("upper_time_bound"))
    ok, unknown = policy_of(v["policy"])
    if not ok:  # P1
        return {"state": "no verdict", "steps": None, "named": None, "why": {"policy": "invalid (Section 4.5)"},
                "body_inputs_read": [], "not_relied_on": 0, "rule_ran": None, "policy_members_not_used": None}
    out = Case(items, v["policy"], set(v.get("hold") or []), impl).check(data, v["upper_time_bound"])
    out["policy_members_not_used"] = unknown
    return out


def main(argv):
    impl = None
    if "--impl" in argv:
        i = argv.index("--impl")
        impl, argv = argv[i + 1], argv[:i] + argv[i + 2:]
    if len(argv) != 3:
        sys.exit(__doc__.split("\n\n")[2].strip())
    out = {}
    for c in json.load(open(argv[1], encoding="utf-8")):
        try:
            out[c["name"]] = read_vector(c["vector"], impl)
        except Exception as e:  # one case's failure is that case's answer
            out[c["name"]] = {"error": "%s: %s" % (type(e).__name__, str(e)[:200])}
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, sort_keys=True, ensure_ascii=False, indent=1)
        f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
