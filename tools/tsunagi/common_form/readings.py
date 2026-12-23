"""How the official SDKs form the signed bytes of an Agent Card, as functions of the card, and every mixture of them.

Written for the tests and the measurement; common_form.py does not need it. Each function takes and gives a plain JSON
value (json.loads) without `signatures`. They follow the sources of a2a-python b0a9bde5 (and pull request 1615 at
b2fb0082), a2a-js e324a1c5, a2a-go 1f826801 and a2a-dotnet de125120.
"""
from common_form import SCHEMA


def _kind(rule):
    return rule.rstrip("!?")


def _empty(v):
    return v is None or (not isinstance(v, (bool, int, float)) and len(v) == 0)


def _each(v, kind, f):
    """f on every message directly inside a value of the type kind."""
    if kind[0] == "[" and isinstance(v, list):
        return [_each(x, kind[1:-1], f) for x in v]
    if kind[0] == "{" and isinstance(v, dict):
        return {k: _each(x, kind[1:-1], f) for k, x in v.items()}
    return f(v, kind) if kind in SCHEMA and isinstance(v, dict) else v


def go(v, kind="AgentCard"):
    """Everything as received."""
    return {k: x for k, x in v.items() if k != "signatures"} if kind == "AgentCard" else v


def dotnet(v, kind="AgentCard"):
    """Rule 1 of section 8.4.1 on the values as received; a member the schema does not define stays."""
    out = {}
    for k, x in go(v, kind).items():
        rule = SCHEMA[kind].get(k)
        if rule is not None:
            plain = rule[-1] not in "!?" and rule not in SCHEMA and rule != "Struct"   # a field that cannot show presence
            if x is None or (plain and (x is False or _empty(x))):
                continue
            x = _each(x, _kind(rule), dotnet)
        out[k] = x
    return out


def _strip(v):
    if isinstance(v, dict):
        return {k: y for k, y in ((k, _strip(x)) for k, x in v.items()) if not _empty(y)}
    if isinstance(v, list):
        return [y for y in map(_strip, v) if not _empty(y)]
    return v


def _through_the_message(v, kind="AgentCard"):
    """What is left after the card has been read into the SDK's message type and written back."""
    out = {}
    for k, x in go(v, kind).items():
        rule = SCHEMA[kind].get(k)
        if rule is not None and not (rule == "bool" and x is False):
            out[k] = _each(x, _kind(rule), _through_the_message)
    return out


def python(v):
    """Through the message type, then every empty value left out. a2a-js does the same."""
    return _strip(_through_the_message(v))


def python_pr_1615(v, kind="AgentCard"):
    """The change proposed in a2aproject/a2a-python#1615: undefined members left out, rule 1 applied, absent REQUIRED
    strings and lists written with their default."""
    out = {}
    for k, x in dotnet(v, kind).items():
        if k in SCHEMA[kind]:
            out[k] = _each(x, _kind(SCHEMA[kind][k]), python_pr_1615)
    for k, rule in SCHEMA[kind].items():
        if rule in ("string!", "[string]!") or (rule[0] == "[" and rule[-1] == "!"):
            out.setdefault(k, "" if rule == "string!" else [])
    return out


SDKS = {"python": python, "js": python, "go": go, "dotnet": dotnet, "python_pr_1615": python_pr_1615}


def mixture(v, decide, kind="AgentCard"):
    """A reading that answers each open question at each place on its own: decide(question) is asked whether an undefined
    member, an empty value or a default stays, and whether an absent REQUIRED field is written in. A card that asks no
    question has the same bytes under every such reading."""
    def data(x):
        if isinstance(x, dict):
            x = {k: data(y) for k, y in x.items()}
            return {k: y for k, y in x.items() if not _empty(y) or decide("empty")}
        if isinstance(x, list):
            return [y for y in map(data, x) if not _empty(y) or decide("empty")]
        return x

    def typed(x, kind):
        if kind in SCHEMA:
            return mixture(x, decide, kind) if isinstance(x, dict) else x
        if kind[0] == "[" and isinstance(x, list):
            return [y for y in (typed(y, kind[1:-1]) for y in x) if not _empty(y) or decide("empty")]
        if kind[0] == "{" and isinstance(x, dict):
            x = {k: typed(y, kind[1:-1]) for k, y in x.items()}
            return {k: y for k, y in x.items() if not _empty(y) or decide("empty")}
        return data(x)

    out = {}
    for k, x in go(v, kind).items():
        rule = SCHEMA[kind].get(k)
        if rule is None:
            if decide("undefined"):
                out[k] = x
            continue
        y = typed(x, _kind(rule))
        if (_empty(y) and not decide("empty")) or (rule == "bool" and y is False and not decide("default")):
            continue
        out[k] = y
    for k, rule in SCHEMA[kind].items():
        if rule[-1] == "!" and k not in v and decide("absent"):
            out[k] = "" if rule == "string!" else [] if rule[0] == "[" else {}
    return out
