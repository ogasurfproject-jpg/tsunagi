#!/usr/bin/env python3
"""What common form promises, tried on cards nobody chose, and the two programs against each other. Offline; needs node and
the Python package cryptography. common_form_test.py [how many random cards, 4000 when not given]

  1. A well-typed card is in common form exactly when no reading has a question to answer about it: a mixture that drops or
     keeps, writes in or leaves out, place by place, at random, is asked nothing and gives the same bytes.
  2. A card in common form has the same bytes under the functions of all five SDK versions, and they are the RFC 8785 form
     of the card as it stands, so two different cards never share them.
  3. common_form.py and common_form.mjs give the same reasons in the same order and the same bytes, on those cards and on
     texts broken at random.
  4. A card that --write gives is in common form and says what it did: the card is the one it was given without the members
     it names, and with {"streaming": false} for empty capabilities. It names a member only where the member said nothing,
     or is undefined and that was asked for and is not all the card says of security, and never an entry of a list or a map, a REQUIRED field, one of the schemes
     or flows, or anything inside params. What it leaves to the author is none of what it may leave out itself.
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
    lists = lambda text, done, left: [text, [list(x) for x in done], [list(x) for x in left]]
    return [[list(x) for x in bad], [list(x) for x in guard], None if bad else cf.covered(raw).hex(),
            lists(*cf.written(raw)), lists(*cf.written(raw, drop_undefined=True))]


def node_says(raws):
    program = """import { findings, covered, written, Unreadable } from %s; import { readFileSync } from 'node:fs';
const hex = (b) => Buffer.from(b).toString('hex');
const say = (raw) => { try { const bad = findings(raw); return [bad, findings(raw, true), bad.length ? null : hex(covered(raw)),
  written(raw), written(raw, true)]; }
  catch (e) { if (e instanceof Unreadable) return 'unreadable'; throw e; } };
for (const line of readFileSync(0, 'utf8').split('\\n')) if (line) console.log(JSON.stringify(say(new Uint8Array(Buffer.from(line.slice(1), 'base64')))));
""" % json.dumps("file://" + os.path.join(HERE, "common_form.mjs") if os.name != "nt" else
                 __import__("pathlib").Path(HERE, "common_form.mjs").as_uri())   # Windows: file:///D:/...
    r = subprocess.run(["node", "--input-type=module", "-e", program], input="\n".join("." + base64.b64encode(x).decode() for x in raws),
                       capture_output=True, text=True, timeout=600, encoding="utf-8")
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
        v[d.one(("vendorNote", "x-y", "Name", "priority", "security", "supportsAuthenticatedExtendedCard"))] = mk.data(d)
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


def where(card):
    """{JSON Pointer: (what holds it, its type, its value)} for every place under the card. What holds it is a message, or
    "entry" for one of a list or a map, or "data" inside params."""
    out = {}

    def walk(v, kind, path):
        if kind in cf.SCHEMA and isinstance(v, dict):
            inner = [(k, kind, cf.SCHEMA[kind].get(k, "undefined"), x) for k, x in v.items()]
        elif kind[0] in "[{" and isinstance(v, (dict, list)):
            inner = [(k, "entry", kind[1:-1], x) for k, x in (v.items() if isinstance(v, dict) else enumerate(v))]
        elif kind in ("Struct", "data") and isinstance(v, (dict, list)):
            inner = [(k, "data", "data", x) for k, x in (v.items() if isinstance(v, dict) else enumerate(v))]
        else:
            return
        for k, holder, rule, x in inner:
            at = path + "/" + str(k).replace("~", "~0").replace("/", "~1")
            out[at] = (holder, rule, x)
            if rule != "undefined":
                walk(x, rule.rstrip("!?"), at)

    walk(card, "AgentCard", "")
    return out


def only_there(card, path):
    """An A2A 0.3 member that says something A2A 1.0 has another place for, and the card says nothing there."""
    parts = path.split("/")[1:]
    if parts[-1] == "security" and (len(parts) == 1 or len(parts) == 3 and parts[0] == "skills"):
        holder = card if len(parts) == 1 else card["skills"][int(parts[1])]
        old, new = holder["security"], holder.get("securityRequirements")
    elif parts == ["supportsAuthenticatedExtendedCard"]:
        old, new = card[parts[0]], (card.get("capabilities") or {}).get("extendedAgentCard")
    else:
        return False
    return old is not False and not readings._empty(old) and readings._empty(new)   # 0 is no answer either, and it is not ours to drop


def without(card, places):
    """The card with the members at these JSON Pointers taken out; empty capabilities only change their value."""
    card = copy.deepcopy(card)
    for path in sorted(places, key=lambda p: -p.count("/")):
        v, names = card, [n.replace("~1", "/").replace("~0", "~") for n in path.split("/")[1:]]
        for n in names[:-1]:
            v = v[int(n)] if isinstance(v, list) else v[n]
        if places[path] == cf.WRITTEN:
            v[names[-1]] = {"streaming": False}
        else:
            del v[names[-1]]
    return card


def writes_wrongly(card, raw, drop):
    """What is wrong with what written() says of a well-typed card, or None. The rules are written out here a second time."""
    text, done, left = cf.written(raw, drop)
    places, new = where(card), {p: what for p, _, what in done}
    bare = without(card, {p: w for p, w in new.items() if w != cf.WRITTEN})
    for path, why, what in done:
        holder, rule, x = places[path]
        if why == "signatures":
            if path != "/signatures":
                return "signatures at " + path
            continue
        if holder in ("entry", "data") or (why != "undefined" and path != "/capabilities" and (holder in cf.ONE_OF or rule[-1] == "!")):
            return "%s may not go" % path
        said_nothing = {"undefined": drop and rule == "undefined" and not only_there(card, path), "default": rule == "bool" and x is False,
                        "empty": readings._empty(without({"v": x}, {"/v" + p[len(path):]: w for p, w in new.items() if p.startswith(path + "/")})["v"])}
        if not said_nothing[why] or (what == cf.WRITTEN) != (path == "/capabilities"):
            return "%s %s %s" % (path, why, what)
    after = where(bare)

    def hollow(v, rule):   # nothing would be left of it
        kind = rule.rstrip("!?")
        if kind in cf.SCHEMA and isinstance(v, dict):
            return all((drop if k not in cf.SCHEMA[kind] else cf.SCHEMA[kind][k] == "bool" and x is False or hollow(x, cf.SCHEMA[kind][k]))
                       for k, x in v.items()) and kind not in cf.ONE_OF
        return readings._empty(v)

    def stays(path):       # its place has to keep something, or the place that holds it has to and would keep nothing
        holder, rule, _ = after[path]
        up = path.rsplit("/", 1)[0]
        return holder in ("entry", "data") or holder in cf.ONE_OF or rule[-1] == "!" or (
            up != "" and hollow(after[up][2], after[up][1]) and stays(up))
    for path, why in left:
        if (why in ("undefined", "default", "empty") and (why != "undefined" or drop) and not stays(path) and not only_there(card, path)):
            return "%s %s was left to the author" % (path, why)
    if (text is None) != bool(left):
        return "a card with something left, or none without"
    if cf.findings(mk.text(without(card, new)).encode()) != left:
        return "what is left is not what the check says of the card without the members it names"
    if text is not None:
        if json.loads(text) != without(card, new) or cf.findings(text.encode()):
            return "not the card it says, or not in common form"
        if cf.written(text.encode(), drop) != (text, [], []):
            return "a second time it changes something"
    return None


def writing():
    """What --write does, said by hand: (name, card, leave undefined members out, what it names, what is left to the
    author: with any, there is no card)."""
    def with_(f):
        c = mk.minimal()
        f(c)
        return mk.text(c).encode()
    flows = lambda f: (lambda c: c.update(securitySchemes={"o": {"oauth2SecurityScheme": {"flows": f}}}))
    out, was = cf.LEFT_OUT, cf.WRITTEN
    ext = lambda e: (lambda c: c.update(capabilities={"extensions": [e]}))
    need = lambda r: (lambda c: c.update(securityRequirements=[r]))
    return [
        ("a card in common form stays as it is", with_(lambda c: None), False, [], []),
        ("empty capabilities say that nothing streams", with_(lambda c: c.update(capabilities={})), False, [["/capabilities", "empty", was]], []),
        ("capabilities with an empty list too", with_(lambda c: c.update(capabilities={"extensions": []})), False,
         [["/capabilities/extensions", "empty", out], ["/capabilities", "empty", was]], []),
        ("capabilities null is an absent REQUIRED field", with_(lambda c: c.update(capabilities=None)), False, [], [["/capabilities", "empty"]]),
        ("null and empty values go", with_(lambda c: c.update(provider=None, iconUrl="", securitySchemes={}, securityRequirements=[])), False,
         [["/provider", "empty", out], ["/iconUrl", "empty", out], ["/securitySchemes", "empty", out], ["/securityRequirements", "empty", out]], []),
        ("false goes where absence means false", with_(ext({"uri": "u", "required": False, "params": {}})), False,
         [["/capabilities/extensions/0/required", "default", out], ["/capabilities/extensions/0/params", "empty", out]], []),
        ("an extension that would be empty stays", with_(ext({"required": False})), False, [], [["/capabilities/extensions/0/required", "default"]]),
        ("params are the author's", with_(ext({"uri": "u", "params": {"a": None}})), False, [], [["/capabilities/extensions/0/params/a", "empty"]]),
        ("a REQUIRED empty value is the author's", with_(lambda c: c.update(description="")), False, [], [["/description", "empty"]]),
        ("an empty string in a list stays", with_(lambda c: c["skills"][0].update(tags=["a", ""])), False, [], [["/skills/0/tags/1", "empty"]]),
        ("a requirement without scopes stays", with_(need({"schemes": {"k": {"list": []}}})), False, [],
         [["/securityRequirements/0/schemes/k/list", "empty"]]),
        ("an empty requirement stays", with_(need({"schemes": {}})), True, [], [["/securityRequirements/0/schemes", "empty"]]),
        ("mutual TLS without a description stays", with_(lambda c: c.update(securitySchemes={"m": {"mtlsSecurityScheme": {}}})), True, [],
         [["/securitySchemes/m/mtlsSecurityScheme", "empty"]]),
        ("mutual TLS with an empty description stays as it is", with_(lambda c: c.update(securitySchemes={"m": {"mtlsSecurityScheme": {"description": ""}}})), True, [],
         [["/securitySchemes/m/mtlsSecurityScheme/description", "empty"]]),
        ("of two flows the empty one stays", with_(flows({"implicit": {}, "clientCredentials": {"tokenUrl": "t", "scopes": {"a": "b"}}})), True, [],
         [["/securitySchemes/o/oauth2SecurityScheme/flows/implicit", "empty"], ["/securitySchemes/o/oauth2SecurityScheme/flows", "one-of"]]),
        ("pkceRequired false goes, empty scopes stay", with_(flows({"authorizationCode": {"authorizationUrl": "a", "tokenUrl": "t", "scopes": {}, "pkceRequired": False}})),
         False, [["/securitySchemes/o/oauth2SecurityScheme/flows/authorizationCode/pkceRequired", "default", out]],
         [["/securitySchemes/o/oauth2SecurityScheme/flows/authorizationCode/scopes", "empty"]]),
        ("an undefined member is the author's", with_(lambda c: c.update(url="u")), False, [], [["/url", "undefined"]]),
        ("an undefined member goes when asked", with_(lambda c: c.update(url="u", capabilities={"stateTransitionHistory": False})), True,
         [["/capabilities/stateTransitionHistory", "undefined", out], ["/capabilities", "empty", was], ["/url", "undefined", out]], []),
        ("security under its 0.3 name is the author's, and 0 where a boolean was", with_(
            lambda c: c.update(url="u", security=[{"k": ["a"]}], supportsAuthenticatedExtendedCard=0)), True,
         [["/url", "undefined", out]], [["/security", "undefined"], ["/supportsAuthenticatedExtendedCard", "undefined"]]),
        ("and beside an empty new one", with_(lambda c: c.update(security=[{"k": []}], securityRequirements=[])), True,
         [["/securityRequirements", "empty", out]], [["/security", "undefined"]]),
        ("and in a skill", with_(lambda c: c["skills"][0].update(security=[{"k": []}])), True, [], [["/skills/0/security", "undefined"]]),
        ("security under both names: the old one goes", with_(lambda c: c.update(security=[{"k": ["a"]}], securityRequirements=[{"schemes": {"k": {"list": ["a"]}}}])),
         True, [["/security", "undefined", out]], []),
        ("security that is empty goes", with_(lambda c: c.update(security=[])), True, [["/security", "undefined", out]], []),
        ("an extended card under its 0.3 name is the author's", with_(lambda c: c.update(supportsAuthenticatedExtendedCard=True)), True, [],
         [["/supportsAuthenticatedExtendedCard", "undefined"]]),
        ("under both names, or false, the old one goes", with_(lambda c: (c["capabilities"].update(extendedAgentCard=True), c["skills"][0].update(
            supportsAuthenticatedExtendedCard=True), c.update(supportsAuthenticatedExtendedCard=True))), True,
         [["/skills/0/supportsAuthenticatedExtendedCard", "undefined", out], ["/supportsAuthenticatedExtendedCard", "undefined", out]], []),
        ("the old signatures go", with_(lambda c: c.update(signatures=[{"protected": "a", "signature": "b"}], iconUrl="")), False,
         [["/signatures", "signatures", out], ["/iconUrl", "empty", out]], []),
        ("a name written twice is the author's", mk.text(mk.minimal()).replace('"name":', '"name":"x","name":', 1).encode(), True, [], [["/name", "duplicate"]]),
    ]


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

    cases = writing()
    for (name, raw, drop, want, left), js in zip(cases, node_says([x[1] for x in cases])):
        got = python_says(raw)
        text, done, rest = got[4 if drop else 3]
        t("both programs, written: " + name, got == js and done == want and rest == left and (text is None if left else json.loads(text) == without(
            json.loads(raw), {p: w for p, _, w in want})))
    big = mk.minimal()
    big["capabilities"] = {"extensions": [{"uri": "u", "params": {"n": 12, "m": -0.5, "s": "\u2028\u00e9\n", "e": 1e-7}}]}
    t("written: members in their order, two spaces a level, numbers and text as RFC 8785 writes them, one line feed at the end",
      cf.written(mk.text(dict(big, iconUrl="")).encode())[0] == json.dumps(big, indent=2, ensure_ascii=False)
      .replace("1e-07", "1e-7") + "\n")
    # A card close to the 1 MiB that is read: with two spaces a level it would be larger than that, so it is on one line.
    long = mk.minimal()
    long["skills"] = [dict(long["skills"][0], id="s%d" % i, description="d" * 170, examples=[]) for i in range(4200)]
    raw = json.dumps(long, ensure_ascii=False, separators=(",", ":")).encode()
    for skill in long["skills"]:
        del skill["examples"]
    want = json.dumps(long, ensure_ascii=False, separators=(",", ":")) + "\n"
    numbers = mk.minimal()
    numbers["capabilities"] = {"extensions": [{"uri": "u", "params": {"n": "N"}}]}
    numbers = mk.text(numbers).encode().replace(b'"N"', b"[" + b",".join([b"1e15"] * 200000) + b"]")
    both = node_says([raw, numbers])
    text = cf.written(raw)[0]
    t("both programs, written: a card of nearly 1 MiB is on one line, and can be read again (%d bytes)" % len(raw),
      cf.MAX_BYTES - 60000 < len(raw) <= cf.MAX_BYTES and len(json.dumps(long, indent=2)) > cf.MAX_BYTES and text == want and cf.findings(text.encode()) == []
      and json.loads(cf.covered(text.encode())) == long and python_says(raw) == both[0])
    t("both programs, written: a card that would be too large on one line too is not written",
      cf.findings(numbers)[:1] == [] and cf.written(numbers) == (None, [], [("", "size")]) and python_says(numbers) == both[1])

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
    wrote, off = {False: 0, True: 0}, []
    for i in range(count):
        card = mk.typed(draw, "AgentCard", 20 + 10 * (i % 7))
        for _ in range(draw.below(3)):
            raise_a_question(draw, card)
        raw = mk.text(card).encode()
        texts.append(raw)
        for drop in wrote:
            off += [x for x in [writes_wrongly(card, raw, drop)] if x]
            wrote[drop] += cf.written(raw, drop)[0] is not None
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

    for x in off[:3]:
        print("     ", x)
    t("written: in common form, only the members it names are gone, each said nothing, and what is left is the author's (%d of %d "
      "cards; %d without their undefined members)" % (wrote[False], count, wrote[True]), not off and in_form < wrote[False] < wrote[True])

    broken = [break_text(draw, texts[draw.below(len(texts))]) for _ in range(count)]
    for name, raws in (("the random cards", texts), ("the same cards broken at random", broken)):
        js = node_says(raws)
        py = [python_says(r) for r in raws]
        differ = [i for i in range(len(raws)) if py[i] != js[i]]
        for i in differ[:3]:
            print("     ", raws[i][:300], py[i], js[i])
        t("both programs say the same, reasons, order, bytes and written cards: %s (%d, %d unreadable, %d in common form)"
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
