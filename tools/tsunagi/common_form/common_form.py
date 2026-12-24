#!/usr/bin/env python3
"""Is this A2A 1.0 Agent Card written so that every reading of section 8.4.1 gives the same signed bytes?

    common_form.py CARD.json            exit 0: common form; 1: not, and every reason with its place; 2: unreadable
    common_form.py --guard CARD.json    the same for a card received with signatures, before an SDK's verifier is asked
    common_form.py --bytes CARD.json    the bytes a signature covers, on standard output (common form only)
    common_form.py --write CARD.json    the card written in common form, on standard output, to be signed; every change is
                                        named on standard error. 1: the author has to decide what is named there
    common_form.py --write --drop-undefined CARD.json    the same, without the members A2A 1.0 does not define

Verifiers of signed Agent Cards disagree about a member the specification does not define, about an empty or default
value, and about an absent REQUIRED field: some leave it out of the signed bytes, some keep it, some write it in. A card
in common form gives them nothing to disagree about. It holds only defined members, no empty value, no default value in a
field that cannot show its presence, and every REQUIRED field. For such a card the signed bytes are the RFC 8785 form of
the card itself without `signatures`: no schema, no A2A SDK and no decision about the open reading is needed to compute
them, and every member of the card is covered.

This program changes no file, asks nobody and uses no network. It says nothing about who holds the key, or whether what the
card says is true. Python 3.9 or later, standard library only. common_form.mjs beside it gives the same answers.
"""
import base64
import json
import math
import re
import sys

# The messages an Agent Card is made of, from the specification's a2a.proto (a2aproject/A2A bdd9c9e).
# "!" REQUIRED; "?" optional, so presence can be seen; [T] a list; {T} a map from names to T; Struct any JSON object.
SCHEMA = json.loads("""{
"AgentCard": {"name": "string!", "description": "string!", "supportedInterfaces": "[AgentInterface]!",
  "provider": "AgentProvider", "version": "string!", "documentationUrl": "string?", "capabilities": "AgentCapabilities!",
  "securitySchemes": "{SecurityScheme}", "securityRequirements": "[SecurityRequirement]", "defaultInputModes": "[string]!",
  "defaultOutputModes": "[string]!", "skills": "[AgentSkill]!", "iconUrl": "string?"},
"AgentInterface": {"url": "string!", "protocolBinding": "string!", "tenant": "string", "protocolVersion": "string!"},
"AgentProvider": {"url": "string!", "organization": "string!"},
"AgentCapabilities": {"streaming": "bool?", "pushNotifications": "bool?", "extensions": "[AgentExtension]",
  "extendedAgentCard": "bool?"},
"AgentExtension": {"uri": "string", "description": "string", "required": "bool", "params": "Struct"},
"AgentSkill": {"id": "string!", "name": "string!", "description": "string!", "tags": "[string]!", "examples": "[string]",
  "inputModes": "[string]", "outputModes": "[string]", "securityRequirements": "[SecurityRequirement]"},
"SecurityRequirement": {"schemes": "{StringList}"},
"StringList": {"list": "[string]"},
"SecurityScheme": {"apiKeySecurityScheme": "APIKeySecurityScheme", "httpAuthSecurityScheme": "HTTPAuthSecurityScheme",
  "oauth2SecurityScheme": "OAuth2SecurityScheme", "openIdConnectSecurityScheme": "OpenIdConnectSecurityScheme",
  "mtlsSecurityScheme": "MutualTlsSecurityScheme"},
"APIKeySecurityScheme": {"description": "string", "location": "string!", "name": "string!"},
"HTTPAuthSecurityScheme": {"description": "string", "scheme": "string!", "bearerFormat": "string"},
"OAuth2SecurityScheme": {"description": "string", "flows": "OAuthFlows!", "oauth2MetadataUrl": "string"},
"OpenIdConnectSecurityScheme": {"description": "string", "openIdConnectUrl": "string!"},
"MutualTlsSecurityScheme": {"description": "string"},
"OAuthFlows": {"authorizationCode": "AuthorizationCodeOAuthFlow", "clientCredentials": "ClientCredentialsOAuthFlow",
  "implicit": "ImplicitOAuthFlow", "password": "PasswordOAuthFlow", "deviceCode": "DeviceCodeOAuthFlow"},
"AuthorizationCodeOAuthFlow": {"authorizationUrl": "string!", "tokenUrl": "string!", "refreshUrl": "string",
  "scopes": "{string}!", "pkceRequired": "bool"},
"ClientCredentialsOAuthFlow": {"tokenUrl": "string!", "refreshUrl": "string", "scopes": "{string}!"},
"ImplicitOAuthFlow": {"authorizationUrl": "string", "refreshUrl": "string", "scopes": "{string}"},
"PasswordOAuthFlow": {"tokenUrl": "string", "refreshUrl": "string", "scopes": "{string}"},
"DeviceCodeOAuthFlow": {"deviceAuthorizationUrl": "string!", "tokenUrl": "string!", "refreshUrl": "string",
  "scopes": "{string}!"}
}""")
ONE_OF = ("SecurityScheme", "OAuthFlows")   # exactly one member may be set
MAX_DEPTH = 32                              # objects and lists open at once, the card itself the first
PARSE_DEPTH = 512                           # past this a card is not read at all
MAX_BYTES = 1 << 20
SAFE = (1 << 53) - 1                        # past this a double no longer holds every integer

SAY = {
    "undefined": "A2A 1.0 does not define this member here",
    "empty": "an empty value: leave the member out, or give it a value",
    "default": "false is what the field means when it is absent: leave the member out",
    "absent": "a REQUIRED field is absent",
    "type": "not the type the specification gives this field",
    "one-of": "exactly one member may be set here",
    "duplicate": "the same name twice in one object",
    "text": "text that is not valid Unicode",
    "name": "a name that not every JSON reader keeps as an ordinary member",
    "number": "a whole number past 2^53 - 1, or not finite: JSON readers do not agree on it",
    "depth": "nested more than %d deep" % MAX_DEPTH,
    "size": "more than %d bytes once written, and no card larger than that is read" % MAX_BYTES,
    "signature": "a signature entry is {protected, signature}, and its protected header holds alg ES256, kid and typ, "
                 "and neither crit nor b64",
    "unsigned": "the card carries no signature",
    "signatures": "they cover other bytes: sign the card again",
}
# Members of A2A 0.3 that 1.0 defines under another name, and that no REQUIRED field stands in for: written() keeps one
# until the card says the same in the new place.
MOVED = {("AgentCard", "security"): "securityRequirements", ("AgentSkill", "security"): "securityRequirements",
         ("AgentCard", "supportsAuthenticatedExtendedCard"): "capabilities.extendedAgentCard"}
LEFT_OUT, WRITTEN = "left out", 'written as {"streaming": false}'   # what written() does to a member


class Unreadable(ValueError):
    """Not one JSON object in UTF-8."""


class _Pairs(list):
    """An object as its members in the order written, so a name written twice is seen."""


def _no_constant(name):
    raise Unreadable("%s is not JSON" % name)


def read(raw):
    """The card's bytes as nested _Pairs, lists and scalars. Raises Unreadable."""
    if len(raw) > MAX_BYTES:
        raise Unreadable("more than %d bytes" % MAX_BYTES)
    try:
        card = json.loads(raw.decode("utf-8"), object_pairs_hook=_Pairs, parse_int=float, parse_constant=_no_constant)
    except (UnicodeDecodeError, RecursionError, ValueError) as e:
        raise Unreadable(str(e) or type(e).__name__)
    if not isinstance(card, _Pairs):
        raise Unreadable("the card is not a JSON object")
    level, open_now = 1, [card]
    while open_now:   # the JavaScript reader stops at the same depth
        if level > PARSE_DEPTH:
            raise Unreadable("nested more than %d deep" % PARSE_DEPTH)
        inner = [x[1] if isinstance(v, _Pairs) else x for v in open_now for x in v]
        level, open_now = level + 1, [x for x in inner if isinstance(x, list)]
    return card


def _well_formed(s):
    return not any(0xD800 <= ord(c) <= 0xDFFF for c in s)


def _at(path, name):
    return path + "/" + str(name).replace("~", "~0").replace("/", "~1")


def _members(v, path, out):
    """The members of an object as a dict, after its names are checked."""
    seen = {}
    for name, x in v:
        if not _well_formed(name):
            out.append((path, "text"))
            continue
        if name in seen:
            out.append((_at(path, name), "duplicate"))
        elif name in ("", "__proto__"):
            out.append((_at(path, name), "name"))
        seen[name] = x
    return seen


def _data(v, path, depth, out):
    """A value whose members are the author's own (extension params)."""
    if v is None or v == "" or (isinstance(v, list) and not v):   # _Pairs is a list
        out.append((path, "empty"))
    elif isinstance(v, str):
        if not _well_formed(v):
            out.append((path, "text"))
    elif isinstance(v, float):
        if math.isinf(v) or (v == math.floor(v) and abs(v) > SAFE):
            out.append((path, "number"))
    elif isinstance(v, list):
        if depth > MAX_DEPTH:
            out.append((path, "depth"))
            return
        items = _members(v, path, out).items() if isinstance(v, _Pairs) else enumerate(v)
        for k, x in items:
            _data(x, _at(path, k), depth + 1, out)


def _typed(v, kind, path, depth, out):
    """A value of the type kind, as SCHEMA writes types (without ! or ?)."""
    if v is None or v == "" or (isinstance(v, list) and not v):
        out.append((path, "empty"))
    elif kind == "string":
        if not isinstance(v, str):
            out.append((path, "type"))
        elif not _well_formed(v):
            out.append((path, "text"))
    elif kind == "bool":
        if not isinstance(v, bool):
            out.append((path, "type"))
    elif isinstance(v, _Pairs) != (kind[0] != "[") or not isinstance(v, list):
        out.append((path, "type"))
    elif depth > MAX_DEPTH:
        out.append((path, "depth"))
    elif kind == "Struct":
        _data(v, path, depth, out)
    elif kind[0] == "[":
        for i, x in enumerate(v):
            _typed(x, kind[1:-1], _at(path, i), depth + 1, out)
    elif kind[0] == "{":
        for name, x in _members(v, path, out).items():
            _typed(x, kind[1:-1], _at(path, name), depth + 1, out)
    else:
        _message(v, kind, path, depth, out)


def _message(v, kind, path, depth, out, skip=()):
    fields, seen = SCHEMA[kind], _members(v, path, out)
    for name, x in seen.items():
        if name in skip:
            continue
        rule = fields.get(name)
        if rule is None:
            if name not in ("", "__proto__"):
                out.append((_at(path, name), "undefined"))
            continue
        if rule == "bool" and x is False:
            out.append((_at(path, name), "default"))
            continue
        _typed(x, rule.rstrip("!?"), _at(path, name), depth + 1, out)
    for name, rule in fields.items():
        if rule.endswith("!") and name not in seen:
            out.append((_at(path, name), "absent"))
    if kind in ONE_OF and len(seen) != 1:
        out.append((path, "one-of"))


def _protected_ok(text):
    """The protected header four SDKs read the same way."""
    if not isinstance(text, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", text) or len(text) % 4 == 1:
        return False
    try:
        head = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)).decode("utf-8"), object_pairs_hook=_Pairs)
    except (ValueError, RecursionError):
        return False
    if not isinstance(head, _Pairs):
        return False
    h = dict(head)
    return (len(h) == len(head) and h.get("alg") == "ES256" and not {"crit", "b64"} & set(h)
            and all(isinstance(h.get(k), str) and h[k] for k in ("kid", "typ"))
            and isinstance(h.get("jku", ""), str))


def _signatures(v, out):
    if v is None or not isinstance(v, list) or isinstance(v, _Pairs) or not v:
        out.append(("/signatures", "unsigned"))
        return
    for i, s in enumerate(v):
        d = dict(s) if isinstance(s, _Pairs) else {}
        if (len(d) != 2 or len(s) != 2 or not _protected_ok(d.get("protected")) or not isinstance(d.get("signature"), str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{86}", d["signature"])):
            out.append(("/signatures/%d" % i, "signature"))


def findings(raw, guard=False):
    """[(JSON Pointer, reason)] in the order met; empty means common form. guard also reads the signature entries.
    Raises Unreadable."""
    card, out = read(raw), []
    _message(card, "AgentCard", "", 1, out, skip=("signatures",))
    if guard:
        _signatures(dict(card).get("signatures"), out)
    return out


def _number(x):
    """ECMAScript's Number::toString, as RFC 8785 asks, for the finite numbers findings() lets through."""
    if x == 0:
        return "0"
    if x < 0:
        return "-" + _number(-x)
    if x == math.floor(x):
        return str(int(x))
    mantissa, _, exponent = repr(x).partition("e")
    whole, _, part = mantissa.partition(".")
    point = len(whole) + int(exponent or 0)
    digits = (whole + part).lstrip("0")
    point -= len(whole + part) - len(digits)
    digits = digits.rstrip("0")
    if point > 0:
        return digits[:point] + "." + digits[point:]
    if point > -6:
        return "0." + "0" * -point + digits
    return digits[0] + ("." + digits[1:] if digits[1:] else "") + "e" + str(point - 1)


def jcs(v):
    """RFC 8785, as text."""
    if isinstance(v, _Pairs):
        members = sorted(dict(v).items(), key=lambda m: m[0].encode("utf-16-be", "surrogatepass"))
        return "{" + ",".join(jcs(k) + ":" + jcs(x) for k, x in members) + "}"
    if isinstance(v, list):
        return "[" + ",".join(map(jcs, v)) + "]"
    if isinstance(v, float):
        return _number(v)
    return json.dumps(v, ensure_ascii=False)


def covered(raw):
    """The bytes a signature over this card covers. Raises ValueError when the card is not in common form: then there is
    no single answer."""
    bad = findings(raw)
    if bad:
        raise ValueError("not in common form: %s %s" % bad[0])
    return jcs(_Pairs(m for m in read(raw) if m[0] != "signatures")).encode("utf-8")


def _nothing(v):
    return v is None or v == "" or (isinstance(v, list) and not v)


def _only_there(v, kind, name, x):
    """The card says x under this 0.3 name, and nothing in the place 1.0 has for it."""
    if (kind, name) not in MOVED or x is False or _nothing(x):
        return False
    for part in MOVED[kind, name].split("."):
        v = dict(v).get(part) if isinstance(v, _Pairs) else None
    return _nothing(v)


def _plain(v, kind, path, drop, done):
    """v, a value of the type kind, without what says nothing. No entry of a list or a map is taken out."""
    if kind in SCHEMA:
        return _plain_message(v, kind, path, drop, done) if isinstance(v, _Pairs) else v
    if not isinstance(v, list) or kind[0] not in "[{" or isinstance(v, _Pairs) != (kind[0] == "{"):
        return v
    out = type(v)()
    for k, x in v if kind[0] == "{" else enumerate(v):
        own = []
        y = _plain(x, kind[1:-1], _at(path, k), drop, own)
        if _nothing(y):   # it would be an empty entry: it stays as it was, and findings() names it
            y, own = x, []
        out.append((k, y) if kind[0] == "{" else y)
        done.extend(own)
    return out


def _plain_message(v, kind, path, drop, done):
    out = _Pairs()
    for name, x in v:
        rule, here = SCHEMA[kind].get(name), _at(path, name)
        if kind == "AgentCard" and name == "signatures":
            done.append((here, "signatures", LEFT_OUT))
            continue
        if rule is None:
            if drop and name not in ("", "__proto__") and not _only_there(v, kind, name, x):
                done.append((here, "undefined", LEFT_OUT))
            else:
                out.append((name, x))
            continue
        if rule == "bool" and x is False:
            done.append((here, "default", LEFT_OUT))
            continue
        own = []
        y = _plain(x, rule.rstrip("!?"), here, drop, own)
        if _nothing(y):
            if name == "capabilities" and isinstance(y, _Pairs):   # REQUIRED, and this says the same to a client
                y = _Pairs([("streaming", False)])
                own.append((here, "empty", WRITTEN))
            elif rule[-1] == "!" or kind in ONE_OF:                # its absence would be an error, or another meaning
                y, own = x, []
            else:
                done.extend(own + [(here, "empty", LEFT_OUT)])
                continue
        out.append((name, y))
        done.extend(own)
    return out


def _pretty(v, pad="\n"):
    """Two spaces a level; with pad "" all on one line."""
    inner, colon = (pad + "  ", ": ") if pad else ("", ":")
    if isinstance(v, _Pairs) and v:
        return "{" + ",".join(inner + jcs(k) + colon + _pretty(x, inner) for k, x in v) + pad + "}"
    if isinstance(v, list) and v:
        return "[" + ",".join(inner + _pretty(x, inner) for x in v) + pad + "]"
    return jcs(v)


def written(raw, drop_undefined=False):
    """(the card written in common form, as text ending in a line feed, or None; [(JSON Pointer, reason, what was done)];
    [(JSON Pointer, reason)] that only the author can settle: with any, there is no text). Raises Unreadable.

    Its members keep their order. What is left out says nothing under A2A 1.0: null, an empty value, or false where absence
    means false, each in a field that may be absent. Nothing is taken out of a list or a map, or out of an extension's
    params, so every skill, interface, scheme and requirement of the card is still there. An empty `capabilities` becomes
    {"streaming": false}. Members A2A 1.0 does not define go only when drop_undefined is set: 0.3 clients may read them. A
    0.3 member that 1.0 defines under another name (MOVED) goes only when the card carries the new one. The text has two
    spaces a level, or is on one line where it would otherwise be larger than any card this program reads."""
    done = []
    card = _plain_message(read(raw), "AgentCard", "", drop_undefined, done)
    left = []
    _message(card, "AgentCard", "", 1, left)
    if left:
        return None, done, left
    for pad in ("\n", ""):
        text = _pretty(card, pad) + "\n"
        if len(text.encode("utf-8")) <= MAX_BYTES:
            return text, done, left
    return None, done, [("", "size")]


def because(path, why):
    """What a reason means at this place."""
    kind = "AgentSkill" if re.match(r"/skills/[0-9]+/", path) else "AgentCard"
    to = MOVED.get((kind, re.sub(r"^/(skills/[0-9]+/)?", "", path))) if why == "undefined" else None
    return SAY[why] + (": in 1.0 it is " + to if to else "")


def _write(raw, drop):
    text, done, left = written(raw, drop)
    say = lambda path, why, more: print("%s\t%s\t%s" % (json.dumps(path or "/"), why, more), file=sys.stderr)
    for path, why in left:
        say(path, why, because(path, why))
    if left and not drop and not written(raw, True)[2]:
        print("--write --drop-undefined leaves these out; a client of A2A 0.3 may read them", file=sys.stderr)
    if text is None:
        return 1
    for path, why, what in done:
        say(path, why, what + ("; " + SAY[why] if why == "signatures" else ""))
    sys.stdout.buffer.write(text.encode("utf-8"))
    return 0


def main(argv):
    mode = argv[0] if argv and argv[0] in ("--guard", "--bytes", "--write") else None
    args = argv[1:] if mode else argv
    drop = mode == "--write" and args[:1] == ["--drop-undefined"]
    args = args[1:] if drop else args
    if len(args) != 1 or args[0].startswith("--"):
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        with open(args[0], "rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if mode == "--write":
            return _write(raw, drop)
        bad = findings(raw, guard=mode == "--guard")
    except (OSError, Unreadable) as e:
        print("unreadable: %s" % e, file=sys.stderr)
        return 2
    for path, why in bad:
        print("%s\t%s\t%s" % (json.dumps(path or "/"), why, because(path, why)), file=sys.stderr if mode == "--bytes" else sys.stdout)
    if bad:
        return 1
    if mode == "--bytes":
        sys.stdout.buffer.write(covered(raw))
    else:
        print("common form")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
