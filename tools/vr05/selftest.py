"""Checks of vr_read_05.py on records made here, offline: python3 -I tools/vr05/selftest.py

Each check states what the text of -05 says and what the reader must answer. No case of the vectors' repository is used."""
import base64
import hashlib
import importlib.util
import json
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("vr_read_05", os.path.join(HERE, "vr_read_05.py"))
vr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vr)
BOUND = "2026-11-01T12:00:00.000000Z"
count, bad = [0], []


def ok(name, got, want):
    count[0] += 1
    if got != want:
        bad.append(name)
        print("FAIL %s: got %r, want %r" % (name, got, want))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dump(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def record(**over):
    r = {"v": "verdict-record/1", "kind": "check-run", "key": "k", "version": 1, "writer": "w.example",
         "body": {"claim": {"text": "c"}, "a": 5, "b": 3}, "evidence": [],
         "check": {"rule": vr.AT_LEAST, "inputs": {"value": "a", "min": "b"}, "result": "pass"}}
    r.update(over)
    return {k: v for k, v in r.items() if v is not Ellipsis}


def ask(r, items=(), policy=None, hold=(), impl=None):
    data = r if isinstance(r, bytes) else dump(r)
    p = {"judgement_kinds": ["model-decision"], "formats": [vr.OPAQUE, vr.NEVER, vr.VR, vr.HOP], "citation_depth": 2}
    p.update(policy or {})
    p = {k: v for k, v in p.items() if v is not Ellipsis}
    its = [dict({"b64": base64.b64encode(b).decode()}, **({"upper_time_bound": t} if t is not None else {})) for b, t in items]
    v = {"record_b64": base64.b64encode(data).decode(), "evidence_items": its, "policy": p, "upper_time_bound": BOUND,
         "hold": list(hold)}
    return vr.read_vector(v, impl)


def named(*a, **k):
    return ask(*a, **k)["named"]


def cite(data, fmt=vr.OPAQUE):
    return {"sha256": sha(data), "format": fmt}


def parsing():
    raw = dump(record())
    ok("a plain record is released", ask(raw)["state"], "released")
    for name, data in (("a byte-order mark", b"\xef\xbb\xbf" + raw), ("a space", raw.replace(b":", b": ", 1)),
                       ("a line feed at the end", raw + b"\n"), ("not UTF-8", raw.replace(b"w.example", b"w\xff")),
                       ("a fraction", raw.replace(b'"a":5', b'"a":5.0')), ("an exponent", raw.replace(b'"a":5', b'"a":5e0')),
                       ("minus zero", raw.replace(b'"a":5', b'"a":-0')), ("a leading zero", raw.replace(b'"a":5', b'"a":05')),
                       ("2^53", raw.replace(b'"a":5', b'"a":9007199254740992')), ("NaN", raw.replace(b'"a":5', b'"a":NaN')),
                       ("5000 digits", raw.replace(b'"a":5', b'"a":' + b"9" * 5000)),
                       ("a member twice", raw.replace(b'"a":5', b'"a":5,"a":5')),
                       ("a member twice, once escaped", raw.replace(b'"a":5', b'"\\u0061":5,"a":5')),
                       ("a lone surrogate", raw.replace(b"w.example", b"\\ud800")),
                       ("a low surrogate first", raw.replace(b"w.example", b"\\udc00\\ud800")),
                       ("an escaped solidus", raw.replace(b"w.example", b"w\\/e")),
                       ("a letter escaped", raw.replace(b"w.example", b"\\u0077")),
                       ("a raw control character", raw.replace(b"w.example", b"w\x01")),
                       ("U+000A as \\u000a", raw.replace(b"w.example", b"\\u000a")),
                       ("upper-case hex in an escape", raw.replace(b"w.example", b"\\u001F")),
                       ("an array", b"[]"), ("nothing", b""), ("members out of order", b'{"v":1,"a":2}')):
        ok("Section 2.1: " + name, named(data), "Section 2.1")
    for name, w in (("U+007F", "\x7f"), ("U+2028", "\u2028"), ("outside the BMP", "\U0001f600"), ("the five short escapes", "\b\t\n\f\r"),
                    ("U+001F", "\x1f"), ("a quotation mark and a reverse solidus", '"\\')):
        ok("a writer with " + name, named(record(writer=w)), "PASS")
    ok("the largest integer", named(record(body={"claim": {"text": "c"}, "a": 2 ** 53 - 1, "b": -(2 ** 53 - 1)})), "PASS")
    ok("a member name outside ASCII, deep", named(record(body={"claim": {"text": "c"}, "a": 5, "b": 3, "x": [{"\u00e9": 1}]})),
       "Section 2.1")

    def deep(n):
        x = 1
        for _ in range(n):
            x = [x]
        return x
    ok("32 levels", named(record(body={"claim": {"text": "c"}, "a": 5, "b": 3, "x": deep(30)})), "PASS")
    ok("33 levels", named(record(body={"claim": {"text": "c"}, "a": 5, "b": 3, "x": deep(31)})), "Section 2.1")
    ok("100000 levels do not stop the reader", named(b"[" * 100000), "Section 2.1")


def members():
    h = "a" * 64
    for name, r, want in (
            ("a member it does not have", record(x=1), "Section 2.2"), ("no key", record(key=...), "Section 2.2"),
            ("an empty key", record(key=""), "Section 2.2"), ("version 0", record(version=0), "Section 2.2"),
            ("version true", record(version=True), "Section 2.2"), ("v 2", record(v="verdict-record/2"), "Section 2.2"),
            ("kind null", record(kind=None), "Section 2.2"), ("any string is a kind", record(kind=""), "PASS"),
            ("version 1 with supersedes null", record(supersedes=None), "PASS"),
            ("version 1 with a digest", record(supersedes=h), "Section 2.2"),
            ("version 2 with null", record(version=2, supersedes=None), "Section 2.2"),
            ("version 2 without it", record(version=2), "Section 2.2"), ("version 2 with a digest", record(version=2, supersedes=h), "PASS"),
            ("supersedes in upper case", record(version=2, supersedes="A" * 64), "Section 2.1"),
            ("a person with a model", record(actor={"type": "person", "id": "i", "model": "m"}), "Section 2.2"),
            ("a person", record(actor={"type": "person", "id": "i"}), "PASS"),
            ("a system without its model", record(actor={"type": "system", "id": "i"}), "Section 2.2"),
            ("a type that is a list", record(actor={"type": [], "id": "i"}), "Section 2.2"),
            ("body a list", record(body=[]), "Section 2.2"), ("no claim", record(body={}), "Section 2.3"),
            ("a claim with both", record(body={"claim": {"text": "c", "ref": cite(b"x")}}), "Section 2.3"),
            ("a claim text that is a number", record(body={"claim": {"text": 1}}), "Section 2.3"),
            ("a claim ref not in evidence", record(body={"claim": {"ref": cite(b"x")}}), "Section 2.3"),
            ("no evidence and a claim ref", record(body={"claim": {"ref": cite(b"x")}}, evidence=...), "Section 2.3"),
            ("2.1 is named before 2.2", record(x=1, act_time="2026-02-30T00:00:00.000000Z"), "Section 2.1"),
            ("2.2 is named before 2.3", record(x=1, body={}), "Section 2.2"),
            ("act_time a number", record(act_time=1), "Section 2.2"), ("act_time", record(act_time="2024-02-29T23:59:59.999999Z"), "PASS"),
            ("act_time with second 60", record(act_time="2016-12-31T23:59:60.000000Z"), "Section 2.1"),
            ("act_time with five digits", record(act_time="2026-01-01T00:00:00.00000Z"), "Section 2.1"),
            ("29 February 1900", record(act_time="1900-02-29T00:00:00.000000Z"), "Section 2.1"),
            ("evidence absent", record(evidence=...), "FAIL at step 2"), ("check absent", record(check=...), "FAIL at step 1"),
            ("an entry with a third member", record(evidence=[dict(cite(b"x"), note="n")]), "FAIL at step 2"),
            ("an entry digest of 62 hex digits", record(evidence=[{"sha256": "a" * 62, "format": "f"}]), "FAIL at step 2"),
            ("an entry digest of 63", record(evidence=[{"sha256": "a" * 63, "format": "f"}]), "Section 2.1"),
            ("an entry digest in upper case", record(evidence=[{"sha256": "A" * 64, "format": "f"}]), "Section 2.1")):
        ok(name, named(r), want)


def steps():
    c = {"rule": vr.AT_LEAST, "inputs": {"value": "a", "min": "b"}, "result": "pass"}
    ok("environment an object", named(record(check=dict(c, environment={}))), "PASS")
    ok("environment a string", ask(record(check=dict(c, environment="x")))["steps"], {"1": "FAIL", "2": "PASS", "3": "PASS"})
    ok("a check member it does not have", ask(record(check=dict(c, note="x")))["steps"], {"1": "FAIL", "2": "PASS", "3": "PASS"})
    ok("no result", ask(record(check={"rule": vr.AT_LEAST}))["steps"], {"1": "FAIL", "2": "PASS", "3": "NOT RUN"})
    ok("a null result is a result", named(record(check=dict(c, result=None))), "FAIL at step 3")
    j = {"rule": "judgement", "result": "yes"}
    ok("judgement for a kind not listed", ask(record(check=j))["steps"], {"1": "FAIL", "2": "PASS", "3": "PASS"})
    ok("judgement for a kind listed", named(record(check=j, kind="model-decision")), "PASS")
    ok("a rule not held", named(record(check=dict(c, rule="urn:x"))), "NOT RUN at step 3")
    ok("a rule not held, and an input that is not there", named(record(check=dict(c, rule="urn:x", inputs={"value": "zz"}))),
       "FAIL at step 3")
    ok("another set of inputs", named(record(check=dict(c, inputs={"value": "a"}))), "FAIL at step 3")
    ok("no inputs", named(record(check={"rule": vr.AT_LEAST, "result": "pass"})), "FAIL at step 3")
    ok("inputs a list", named(record(check=dict(c, inputs=[]))), "FAIL at step 3")
    ok("the wrong result", named(record(check=dict(c, result="fail"))), "FAIL at step 3")
    ok("inputs from evidence only", named(record(), policy={"inputs_from_evidence_only": True}), "NOT RUN at step 3")
    ok("the inputs read from body are named", ask(record())["body_inputs_read"], ["min", "value"])

    x, y = b'{"n":3,"m":{"~/":[7,3.0]},"n2":3.0}', b"not json"
    e = [cite(x), cite(y), cite(b"gone"), cite(x, vr.NEVER), cite(x, "urn:unlisted")]
    held = [(x, None), (y, None)]

    def bind(a, b="b", ev=e[:2], **k):
        return named(record(evidence=ev, check=dict(c, inputs={"value": a, "min": b})), items=held, **k)
    ok("a pointer", bind({"evidence": 0, "pointer": "/n"}), "PASS")
    ok("a pointer with both escapes and an index", bind({"evidence": 0, "pointer": "/m/~0~1/0"}), "PASS")
    ok("3.0 is not written as an integer", bind({"evidence": 0, "pointer": "/n2"}), "FAIL at step 3")
    for p in ("/zz", "/m/~0~1/00", "/m/~0~1/2", "/m/~0~1/-", "/m/~2", "n", "/n/0"):
        ok("a pointer that does not resolve: " + p, bind({"evidence": 0, "pointer": p}), "FAIL at step 3")
    ok("an item that is not JSON", bind({"evidence": 1, "pointer": ""}), "FAIL at step 3")
    ok("no such entry", bind({"evidence": 2}), "FAIL at step 3")
    ok("an index below 0", bind({"evidence": -1}), "FAIL at step 3")
    ok("an index that is text", bind({"evidence": "0"}), "FAIL at step 3")
    ok("a pointer that is null", bind({"evidence": 0, "pointer": None}), "FAIL at step 3")
    ok("a binding with another member", bind({"evidence": 0, "x": 1}), "FAIL at step 3")
    ok("a binding without evidence", bind({"pointer": ""}), "FAIL at step 3")
    ok("an input that is a number", bind(5), "FAIL at step 3")

    def two(ev, **k):
        a = ask(record(evidence=ev), items=held, **k)
        return a["steps"]["2"], a["not_relied_on"]
    ok("two items held", two(e[:2]), ("PASS", 0))
    ok("an item not held", two(e[:3]), ("NOT RUN", 1))
    ok("one that does not verify and one of a format not listed", two(e), ("NOT RUN", 3))
    ok("a format listed that no rule is held for", two([cite(x, "urn:f")], policy={"formats": ["urn:f"]}), ("NOT RUN", 1))
    ok("an input bound to an item not held waits", named(record(evidence=e[:3], check=dict(c, inputs={
        "value": {"evidence": 2, "pointer": "/zz"}, "min": "b"})), items=held), "NOT RUN at step 2")
    ok("a FAIL outranks a NOT RUN in step 3", ask(record(evidence=e[:3], check=dict(c, inputs={
        "value": {"evidence": 2}, "min": "zz"})), items=held)["steps"], {"1": "PASS", "2": "NOT RUN", "3": "FAIL"})
    ok("the check names the first FAIL though step 2 could not run", named(record(evidence=e[:3], check=dict(c, result="fail")),
                                                                         items=held), "FAIL at step 3")


def citations():
    low = dump(record(key="low"))
    broken = dump(record(key="low", x=1))
    mid = dump(record(key="mid", evidence=[cite(low, vr.VR)]))
    top = record(evidence=[cite(mid, vr.VR)])
    early, late = "2026-11-01T11:00:00Z", "2026-11-01T12:00:00.0000001Z"

    def go(r, items, depth=2):
        a = ask(r, items=items, policy={"citation_depth": depth})
        return a["state"], a["steps"]["2"]
    both = [(mid, early), (low, early)]
    ok("two citations deep", go(top, both), ("released", "PASS"))
    ok("depth 1 stops at the second", go(top, both, 1), ("held", "NOT RUN"))
    ok("depth 0 follows none", go(top, both, 0), ("held", "NOT RUN"))
    ok("a cited record without a bound", go(record(evidence=[cite(low, vr.VR)]), [(low, None)]), ("held", "NOT RUN"))
    ok("a cited record that does not parse", go(record(evidence=[cite(broken, vr.VR)]), [(broken, early)]), ("refused", "FAIL"))
    ok("a cited record a step FAILs", go(record(evidence=[cite(dump(record(check=...)), vr.VR)]),
                                         [(dump(record(check=...)), early)]), ("held", "NOT RUN"))
    ok("an item's bound a moment later", go(record(evidence=[cite(b"x")]), [(b"x", late)]), ("held", "NOT RUN"))
    for name, t, want in (("the same instant with an offset", "2026-11-01T21:00:00+09:00", "PASS"),
                          ("later by an offset", "2026-11-01T11:30:00-01:00", "NOT RUN"), ("small t and z", "2026-11-01t12:00:00z", "PASS"),
                          ("a day that does not exist", "2026-02-29T00:00:00Z", "FAIL"), ("no offset", "2026-11-01T11:00:00", "FAIL"),
                          ("a leap second", "2016-12-31T23:59:60Z", "PASS"),
                          ("a leap second in another zone", "2017-01-01T08:59:60+09:00", "PASS"),
                          ("second 60 at another minute", "2016-12-31T23:58:60Z", "FAIL"), ("second 61", "2016-12-31T23:59:61Z", "FAIL"),
                          ("hour 24", "2026-10-31T24:00:00Z", "FAIL"), ("empty", "", "FAIL")):
        ok("an item's bound: " + name, go(record(evidence=[cite(b"x")]), [(b"x", t)])[1], want)
    ok("a leap second is after :59 and before the next day",
       vr.instant("2016-12-31T23:59:59.9Z") < vr.instant("2016-12-31T23:59:60Z") < vr.instant("2017-01-01T00:00:00Z"), True)


def rules():
    big = b'{"n":9007199254740993,"m":9007199254740992,"x":1e400,"y":1E+400,"one":1.0,"l":[1,{"a":2.50}],"k":[1.0,{"a":25e-1}]}'
    held, ev = [(big, None)], [cite(big)]

    def at(p):
        return {"evidence": 0, "pointer": p}

    def go(rule, inputs, result, **k):
        return named(record(evidence=ev, check={"rule": rule, "inputs": inputs, "result": result}), items=held, **k)
    ok("at-least reads the integers written", go(vr.AT_LEAST, {"value": at("/m"), "min": at("/n")}, "fail"), "PASS")
    ok("at-least-binary64 reads them as one value", go(vr.BINARY64, {"value": at("/m"), "min": at("/n")}, "pass"), "PASS")
    ok("binary64, too large", go(vr.BINARY64, {"value": at("/x"), "min": at("/y")}, "pass"), "PASS")
    ok("equals by mathematical value", go(vr.EQUALS, {"a": at("/one"), "b": at("/l/0")}, "equal"), "PASS")
    ok("equals, deep", go(vr.EQUALS, {"a": at("/l"), "b": at("/k")}, "equal"), "PASS")
    ok("equals, far out of a decimal library's range", go(vr.EQUALS, {"a": at("/x"), "b": at("/y")}, "equal"), "PASS")
    ok("equals, two integers a double reads as one", go(vr.EQUALS, {"a": at("/n"), "b": at("/m")}, "different"), "PASS")
    ok("from-bytes", go(vr.FROM_BYTES, {"item": {"evidence": 0}}, "pass"), "PASS")
    ok("from-bytes with a pointer", go(vr.FROM_BYTES, {"item": at("/n")}, "pass"), "FAIL at step 3")
    ok("from-bytes, the digest written in body", named(record(evidence=ev, body={"claim": {"text": "c"}, "d": sha(big)}, check={
        "rule": vr.FROM_BYTES, "inputs": {"item": "d"}, "result": "pass"}), items=held), "FAIL at step 3")
    ok("from-bytes, no integers", named(record(evidence=[cite(b'{"n":1.0,"m":1}')], check={
        "rule": vr.FROM_BYTES, "inputs": {"item": {"evidence": 0}}, "result": "not-comparable"}), items=[(b'{"n":1.0,"m":1}', None)]), "PASS")
    src = b"def at_least(value, minimum):\n    return 'pass' if value >= minimum else 'fail'\n"
    name = vr.AT_LEAST + ";impl=9.9.9;sha256=" + sha(src)
    c = {"rule": name, "inputs": {"value": "a", "min": "b"}, "result": "pass"}
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "at_least-9.9.9.py"), "wb") as f:
            f.write(src)
        got = ask(record(check=c), hold=["impl_at_least.py"], impl=d)
        ok("an implementation that is held runs", (got["named"], got["rule_ran"]), ("PASS", "implementation"))
        c2 = dict(c, rule=name[:-1] + ("0" if name[-1] != "0" else "1"))
        ok("an implementation of another digest is not held", named(record(check=c2), hold=["impl_at_least.py"], impl=d), "NOT RUN at step 3")
    ok("no implementation is held", named(record(check=c), hold=["impl_at_least.py"]), "NOT RUN at step 3")
    ok("a rule run from its text says so", ask(record())["rule_ran"], "specification")
    ok("a hop that is not JSON", named(record(evidence=[cite(b"x", vr.HOP)]), items=[(b"x", None)],
                                       hold=["appendix_a2_hops_parse_only.py"]), "FAIL at step 2")
    ok("a hop format with no module", named(record(evidence=[cite(b"{}", vr.HOP)]), items=[(b"{}", None)]), "NOT RUN at step 2")


def policies():
    for name, p in (("no formats", {"formats": ...}), ("depth -1", {"citation_depth": -1}), ("depth true", {"citation_depth": True}),
                    ("kinds a string", {"judgement_kinds": "x"}), ("evidence only 1", {"inputs_from_evidence_only": 1})):
        a = ask(b"not a record", policy=p)
        ok("an invalid policy: " + name, (a["state"], a["steps"], a["named"]), ("no verdict", None, None))
    ok("a policy member the text does not define is named", ask(record(), policy={"max_depth": 0})["policy_members_not_used"], ["max_depth"])
    v = {"record_b64": "", "evidence_items": [], "policy": {}, "upper_time_bound": BOUND, "answer_commitment": {}}
    try:
        vr.read_vector(v)
        ok("a vector with its answer is not read", True, False)
    except ValueError:
        ok("a vector with its answer is not read", True, True)


def against_json(rounds, seed):
    """The parser here and Python's own on the same random texts: what each accepts, and the value."""
    rng = random.Random(seed)
    pieces = ['{', '}', '[', ']', ',', ':', '"a"', '"b"', '"\\u0061"', '"\\ud83d\\ude00"', '"\\n"', '"\\x"', '1', '-1', '0', '01', '1.5', '1e3',
              '-', '.', 'true', 'false', 'null', 'nul', ' ', '\n', '\t', '\x01', '""', '"', '\\']

    def value(depth):
        k = rng.random()
        if depth and k < 0.3:
            return "[" + ",".join(value(depth - 1) for _ in range(rng.randrange(3))) + "]"
        if depth and k < 0.6:
            return "{" + ",".join('"%s":%s' % (n, value(depth - 1)) for n in rng.sample("abcd", rng.randrange(3))) + "}"
        return rng.choice(['1', '-7', '2.50', '1e2', '"x"', '"\\u00e9"', 'true', 'false', 'null', '""'])

    def twice(pairs):
        if len({k for k, _ in pairs}) != len(pairs):
            raise ValueError("twice")
        return dict(pairs)

    def plain(x):
        if isinstance(x, vr.Num):
            return int(x.text) if x.integer else float(x.text)
        if isinstance(x, list):
            return [plain(y) for y in x]
        if isinstance(x, dict):
            return {k: plain(y) for k, y in x.items()}
        return x

    def no(c):
        raise ValueError(c)
    differ = 0
    for i in range(rounds):
        t = value(4)
        if i % 2:
            at = rng.randrange(len(t) + 1)
            t = t[:at] + rng.choice(pieces) + t[at + rng.randrange(3):]
        try:
            a = ("value", json.loads(t, object_pairs_hook=twice, parse_constant=no))
        except ValueError:
            a = ("no",)
        try:
            b = ("value", plain(vr.strict(t.encode("utf-8"))))
        except vr.Broken:
            b = ("no",)
        if a != b or repr(a) != repr(b):
            differ += 1
            if differ < 4:
                print("the two parsers differ on %r: json %r, here %r" % (t, a, b))
    ok("%d random texts, the two parsers" % rounds, differ, 0)


for part in (parsing, members, steps, citations, rules, policies):
    part()
against_json(20000, 5)
print("vr05: %d checks, %s" % (count[0], "%d FAILED" % len(bad) if bad else "ALL PASS"))
sys.exit(1 if bad else 0)
