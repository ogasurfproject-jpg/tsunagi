#!/usr/bin/env python3
"""What common form promises, tried on cards nobody chose, and the two programs against each other. Offline; needs node and
the Python package cryptography. common_form_test.py [how many random cards, 4000 when not given]

  1. A well-typed card is in common form exactly when no reading has a question to answer about it: a mixture that drops or
     keeps, writes in or leaves out, place by place, at random, is asked nothing and gives the same bytes.
  2. A card in common form has the same bytes under the functions of all five SDK versions, and they are the RFC 8785 form
     of the card as it stands, so two different cards never share them.
  3. common_form.py and common_form.mjs give the same reasons in the same order and the same bytes, on those cards and on
     texts broken at random.
And how measure.py reads a report, on made-up ones: no SDK runs here.
"""
import base64
import copy
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common_form as cf      # noqa: E402
import make_cards as mk       # noqa: E402
import measure                # noqa: E402
import readings               # noqa: E402

FAILED = []


def t(name, ok):
    print(("ok   " if ok else "NG   ") + name)
    if not ok:
        FAILED.append(name)


def python_says(raw):
    try:
        bad, guard = cf.findings(raw), cf.findings(raw, guard=True)
    except cf.Unreadable:
        return "unreadable"
    return [[list(x) for x in bad], [list(x) for x in guard], None if bad else cf.covered(raw).hex()]


def node_says(raws):
    program = """import { findings, covered, Unreadable } from %s; import { readFileSync } from 'node:fs';
const hex = (b) => Buffer.from(b).toString('hex');
const say = (raw) => { try { const bad = findings(raw); return [bad, findings(raw, true), bad.length ? null : hex(covered(raw))]; }
  catch (e) { if (e instanceof Unreadable) return 'unreadable'; throw e; } };
for (const line of readFileSync(0, 'utf8').split('\\n')) if (line) console.log(JSON.stringify(say(new Uint8Array(Buffer.from(line.slice(1), 'base64')))));
""" % json.dumps("file://" + os.path.join(HERE, "common_form.mjs"))
    r = subprocess.run(["node", "--input-type=module", "-e", program], input="\n".join("." + base64.b64encode(x).decode() for x in raws),
                       capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise SystemExit(r.stderr)
    return [json.loads(x) for x in r.stdout.split("\n") if x]


def spots(v, kind, out):
    """Every object and list of a card with the type it has there."""
    if not isinstance(v, (dict, list)):
        return
    if kind in cf.SCHEMA:
        out.append((v, kind))
        for k, x in v.items():
            if k in cf.SCHEMA[kind]:
                spots(x, cf.SCHEMA[kind][k].rstrip("!?"), out)
    elif kind == "Struct" or kind == "data":
        out.append((v, "data"))
        for x in v.values() if isinstance(v, dict) else v:
            spots(x, "data", out)
    elif kind[0] in "[{":
        for x in v.values() if isinstance(v, dict) else v:
            spots(x, kind[1:-1], out)


def raise_a_question(d, card):
    """Put one thing in that readings differ on, keeping every type right."""
    found = []
    spots(card, "AgentCard", found)
    v, kind = d.one(found)
    if kind == "data":
        nothing = d.one(("", None, [], {}))
        v.append(nothing) if isinstance(v, list) else v.update({d.one(mk.NAMES): copy.copy(nothing)})
        return
    fields = cf.SCHEMA[kind]
    choice = d.below(4)
    if choice == 0:
        v[d.one(("vendorNote", "x-y", "Name", "priority"))] = mk.data(d)
        return
    if choice == 1 and any(r[-1] == "!" and k in v for k, r in fields.items()):
        del v[d.one([k for k, r in fields.items() if r[-1] == "!" and k in v])]
        return
    names = sorted(k for k in fields if kind not in cf.ONE_OF or k in v)
    if not names:
        return
    k = d.one(names)
    rule = fields[k].rstrip("!?")
    v[k] = None if choice == 2 else {"string": "", "bool": False}.get(rule, [] if rule[0] == "[" else {})


def break_text(d, raw):
    b = bytearray(raw)
    for _ in range(1 + d.below(3)):
        i = d.below(len(b))
        k = d.below(5)
        if k == 0:
            del b[i:i + 1 + d.below(3)]
        elif k == 1:
            b[i] = d.below(256)
        elif k == 2:
            j = d.below(len(b))
            b[i:i] = b[j:j + d.below(40)]
        else:
            b[i:i] = d.one((b'"a":1,', b"1e400", b"\\ud800", b"\\u0000", b"-0", b"1.0", b"01", b"[[", b"]]", b"{}", b"null", b" ", b"\xef\xbb\xbf",
                            b"9007199254740993", b"\\/", b'"__proto__":1,', b'"":2,', b"\xe2\x80", b"NaN", b"true", b","))
    return bytes(b)


def small():
    """One card per reason, and what each program must say of it."""
    def with_(f):
        c = mk.minimal()
        f(c)
        return mk.text(c).encode()
    raw = mk.text(mk.minimal())
    ext = lambda e: (lambda c: c.update(capabilities={"extensions": [e]}))
    return [
        ("the smallest card is in common form", raw.encode(), []),
        ("an undefined member", with_(lambda c: c.update(url="https://example.com")), [["/url", "undefined"]]),
        ("an empty string", with_(lambda c: c.update(iconUrl="")), [["/iconUrl", "empty"]]),
        ("null", with_(lambda c: c.update(provider=None)), [["/provider", "empty"]]),
        ("capabilities {} asks a question", with_(lambda c: c.update(capabilities={})), [["/capabilities", "empty"]]),
        ("an empty list inside params", with_(ext({"params": {"a": [1, {"b/c": []}]}})), [["/capabilities/extensions/0/params/a/1/b~1c", "empty"]]),
        ("false where absence means false", with_(ext({"uri": "u", "required": False})), [["/capabilities/extensions/0/required", "default"]]),
        ("false where presence can be seen", with_(lambda c: c.update(capabilities={"pushNotifications": False})), []),
        ("false and 0 inside params", with_(ext({"params": {"a": False, "b": 0}})), []),
        ("an absent REQUIRED field", with_(lambda c: c["skills"][0].pop("tags")), [["/skills/0/tags", "absent"]]),
        ("a number where a string belongs", with_(lambda c: c.update(version=1)), [["/version", "type"]]),
        ("an object where a list belongs", with_(lambda c: c.update(skills={"a": 1})), [["/skills", "type"]]),
        ("two schemes in one", with_(lambda c: c.update(securitySchemes={"s": {"mtlsSecurityScheme": {"description": "d"}, "httpAuthSecurityScheme": {"scheme": "b"}}})),
         [["/securitySchemes/s", "one-of"]]),
        ("a requirement without scopes", with_(lambda c: c.update(securityRequirements=[{"schemes": {"key": {"list": []}}}])),
         [["/securityRequirements/0/schemes/key/list", "empty"]]),
        ("the same name twice", raw.replace('"name":', '"name":"x","name":', 1).encode(), [["/name", "duplicate"]]),
        ("half a surrogate pair", raw.replace("One card", "\\ud83d", 1).encode(), [["/description", "text"]]),
        ("a whole number past 2^53 - 1", with_(ext({"params": {"n": 1 << 53}})), [["/capabilities/extensions/0/params/n", "number"]]),
        ("1e400", with_(ext({"params": {"n": "N"}})).replace(b'"N"', b"1e400"), [["/capabilities/extensions/0/params/n", "number"]]),
        ("33 open at once", with_(ext({"params": {"d": json.loads("[" * 28 + "1" + "]" * 28)}})), [["/capabilities/extensions/0/params/d" + "/0" * 27, "depth"]]),
        ("a list is not a card", b"[]", None), ("not UTF-8", b'{"name":"\xff"}', None), ("NaN", b'{"name":NaN}', None),
        ("a byte order mark", b"\xef\xbb\xbf" + raw.encode(), None), ("more after the card", raw.encode() + b"{}", None),
        ("600 open at once", b'{"a":' + b"[" * 600 + b"]" * 600 + b"}", None),
    ]


def main(count):
    cases = small()
    for (name, raw, want), js in zip(cases, node_says([raw for _, raw, _ in cases])):
        got = python_says(raw)
        t("both programs: " + name, got == js and (got == "unreadable" if want is None else got[0] == want))

    cards = mk.build()
    c01 = json.loads(cards["C01-signed"][0])
    head = lambda h: base64.urlsafe_b64encode(mk.text(h).encode()).rstrip(b"=").decode()
    entry = c01["signatures"][0]
    signatures = [("a signed card passes the guard", [entry], True), ("no signature", [], False), ("an unprotected header", [dict(entry, header={"x": 1})], False),
                  ("another algorithm", [dict(entry, protected=head(dict(mk.HEADER, alg="none")))], False),
                  ("no typ", [dict(entry, protected=head({"alg": "ES256", "kid": "k"}))], False),
                  ("crit", [dict(entry, protected=head(dict(mk.HEADER, crit=["b64"])))], False),
                  ("b64", [dict(entry, protected=head(dict(mk.HEADER, b64=False)))], False),
                  ("padding", [dict(entry, protected=entry["protected"] + "=")], False), ("a short signature", [dict(entry, signature="AA")], False),
                  ("one good entry and one bad one", [entry, {}], False)]
    raws = [mk.text(dict(c01, signatures=s)).encode() for _, s, _ in signatures]
    for (name, _, want), raw, js in zip(signatures, raws, node_says(raws)):
        got = python_says(raw)
        t("both programs, the guard: " + name, got == js and (got[1] == []) == want and got[0] == [])

    draw, texts = mk.Draw("common_form_test"), []
    wrong = {"exactly": 0, "one": 0, "asked": 0, "seen": 0}
    in_form = two = 0
    for i in range(count):
        card = mk.typed(draw, "AgentCard", 20 + 10 * (i % 7))
        for _ in range(draw.below(3)):
            raise_a_question(draw, card)
        raw = mk.text(card).encode()
        texts.append(raw)
        asked = []
        plain = mk.canonical(card)
        mixed = [mk.canonical(readings.mixture(card, lambda q: asked.append(q) or draw.chance(50))) for _ in range(4)]
        sdks = {readings.signed_bytes(f, card, mk.canonical) for f in readings.SDKS.values()}
        ok = not [w for w in cf.findings(raw) if w[1] != "one-of"]
        in_form += ok
        wrong["exactly"] += ok != (not asked)
        if ok:
            wrong["one"] += not (set(mixed) == sdks == {plain} and (cf.findings(raw) or cf.covered(raw) == plain))
        else:
            two += len(sdks) > 1
            wrong["seen"] += len(sdks) == 1 and {q for q in asked} - {"absent"} != set()
    t("common form exactly when no reading has a question to answer (%d cards, %d in common form)" % (count, in_form), wrong["exactly"] == 0 and in_form > count / 5)
    t("in common form: every mixture and all five SDK functions give the card's own RFC 8785 bytes", wrong["one"] == 0)
    t("not in common form: the five SDK functions already differ, unless all that is open is an absent field (%d differ)" % two, wrong["seen"] == 0)

    broken = [break_text(draw, texts[draw.below(len(texts))]) for _ in range(count)]
    for name, raws in (("the random cards", texts), ("the same cards broken at random", broken)):
        js = node_says(raws)
        py = [python_says(r) for r in raws]
        differ = [i for i in range(len(raws)) if py[i] != js[i]]
        for i in differ[:3]:
            print("     ", raws[i][:300], py[i], js[i])
        t("both programs say the same, reasons, order and bytes: %s (%d, %d unreadable, %d in common form)"
          % (name, len(raws), py.count("unreadable"), sum(x != "unreadable" and x[0] == [] for x in py)), len(js) == len(raws) and not differ)

    # every card the guard passes has one answer under all five functions, and it is yes only where nothing changed
    predicted = mk.predict(cards)
    passed = {n: a for n, a in predicted.items() if a["guard"]}
    t("the %d cards of the measurement the guard passes: one expected answer from all five, yes exactly for the unchanged ones" % len(passed),
      all({a[s] for s in readings.SDKS} == {"-inside-" not in n} for n, a in passed.items()))
    t("the measurement holds changed cards that some SDKs are expected to admit, and the guard refuses every one",
      sum(any(a[s] for s in readings.SDKS) and not a["guard"] for n, a in predicted.items() if "-outside-" in n) > 100)
    t("prediction.json is what make_cards.py gives", mk.main(["--check"]) == 0)

    with open(mk.PREDICTION, encoding="utf-8") as f:
        prediction = json.load(f)
    column = lambda v: prediction["columns"].index(v)
    said = lambda v: {"results": [{"id": n, "admitted": x[column(v)] == "y"} for n, x in prediction["answers"].items()]}
    t("measure.py: a report that answers as expected has nothing off, for each version",
      all(measure.compare(v, said(v), prediction)[1] == [] for v in measure.VERSIONS))
    one = lambda **change: [dict(said("go")["results"][0], **change)] + said("go")["results"][1:]
    t("measure.py: another answer, an error, no answer, two answers and a stranger are each named",
      all(len(measure.compare("go", {"results": r}, prediction)[1]) == 1 for r in
          (one(admitted=False), one(error="x"), one(admitted=None), said("go")["results"][1:], said("go")["results"] + one()[:1], said("go")["results"] + [{"id": "Z", "admitted": True}])))
    t("measure.py: no report at all is no answer to every card", len(measure.compare("js", {}, prediction)[1]) == len(prediction["answers"]))
    plans = {v: measure.plan(v, "/cards") for v in measure.VERSIONS}
    t("measure.py: the board's own rows, their setup and adapters, on these cards",
      all(p[0].startswith("https://github.com/a2aproject/a2a-") and p[2] and "/cards" in p[3] for p in plans.values())
      and plans["python"][3][-1] == "resolver" and len({p[1] for p in plans.values()}) == 5)
    print("%s (%d failed)" % ("FAILED" if FAILED else "ALL PASS", len(FAILED)))
    return bool(FAILED)


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 4000))
