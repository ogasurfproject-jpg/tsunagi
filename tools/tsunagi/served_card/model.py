#!/usr/bin/env python3
"""What each official A2A server is expected to serve, and what each official client is expected to answer, written
down before any SDK is asked (prediction.json).

    model.py --check        compute the prediction and compare it with prediction.json (exit 0: the same)
    model.py --write        write prediction.json
    model.py --show         print every card as the model expects it to be served

Each function below follows the source of one SDK at the commit served.py names, and is only as good as that reading:
what a server signs (its own canonical form of the card it was given), what it writes on GET
/.well-known/agent-card.json (with and without the header A2A-Version: 1.0), and how each client forms the bytes it
checks (common_form/readings.py, and for a2a-python the mapping of the 0.3 fields its card resolver does first). A
client admits a card when the bytes it forms are the bytes that were signed. The measurement (served.py, in GitHub
Actions only) asks the SDKs themselves, and a cell where the two differ is shown, not corrected.
"""
import argparse
import base64
import copy
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "common_form"))
import common_form as cf     # noqa: E402
import readings              # noqa: E402

PREDICTION = os.path.join(HERE, "prediction.json")
CARDS = os.path.join(HERE, "cards.json")

# The SDK versions that serve the cards. Stage 1: the commits the board and common_form measured. Stage 2: the open
# changes that touch what a server writes (a2aproject/a2a-python#1711, a2aproject/a2a-js#857 and #866).
ISSUERS = {
    "python": ("python", "b0a9bde5d50840d72147b729830fc09628fb84a7", 1),
    "js": ("js", "e324a1c57ebedc0eda1d66871883cb9959ed1dc4", 1),
    "go": ("go", "1f826801fc882c45a65dc83cc4f0e1253dfb8206", 1),
    "dotnet": ("dotnet", "de125120119e4a2ef70a6df0f58d5f87d00e2968", 1),
    "python_pr_1711": ("python", "c2fb5f3631137a8556324659f31bd424a56ba503", 2),
    "js_pr_857": ("js", "844f10a2862377e75cba41a5d09892a52b43aabd", 2),
    "js_pr_866": ("js", "523e9f66c053345a389668b2a603a8091d0b7ff4", 2),
}
# The SDK versions that receive them: the same commits as stage 1.
RECEIVERS = {s: ISSUERS[s][1] for s in ("python", "js", "go", "dotnet")}
# What each SDK's own client sends when it fetches a card: only a2a-js sends A2A-Version: 1.0 (client/card-resolver.ts).
FETCHES = {"python": "bare", "js": "v1", "go": "bare", "dotnet": "bare"}
# The five cards every server serves, and one more where the SDK offers two ways to write the same card.
KINDS = {
    "python": ("plain", "typed", "scheme", "dual", "broken"),
    "js": ("plain", "typed", "scheme", "dual", "broken", "scheme_typed"),
    "go": ("plain", "typed", "scheme", "dual", "broken", "dual_json"),
    "dotnet": ("plain", "typed", "scheme", "dual", "broken"),
}
HEADER = {"alg": "ES256", "kid": "hs-interop-test-v1", "typ": "JOSE"}


def cards():
    with open(CARDS, encoding="utf-8") as f:
        return json.load(f)


def content(kind):
    """The card a server is given, as plain JSON (typed is the same content as plain)."""
    c = cards()
    card = copy.deepcopy(c["plain"])
    if kind in ("scheme", "scheme_typed"):
        card.update(copy.deepcopy(c["scheme"]))
    if kind in ("dual", "dual_json"):
        card["supportedInterfaces"] += copy.deepcopy(c["dual"]["supportedInterfaces"])
    if kind == "scheme_typed":   # the TypeScript type of a2a-js holds a scheme as {scheme: {$case, value}}
        card["securitySchemes"] = {k: {"scheme": {"$case": name, "value": dict({"description": ""}, **v)}}
                                   for k, s in card["securitySchemes"].items() for name, v in s.items()}
    return card


def _legacy(card):
    return [i for i in card["supportedInterfaces"] if i.get("protocolVersion") in ("0.3", "0.3.0")]


# ---- servers ------------------------------------------------------------------------------------------------------
# Each gives {"signed": the value the signature covers, "bare": served, "v1": served}; a served value is
# (the card without signatures, whether it carries signatures).

def python_server(kind, fixed):
    """a2a-python: create_agent_card_signer signs MessageToDict of the message with empty values removed;
    create_agent_card_routes serves agent_card_to_dict, which merges the 0.3 fields in when an interface is 0.3
    (#1711: not when the card is signed). ParseDict and the typed constructor give the same message here."""
    card = content(kind)
    served = copy.deepcopy(card)
    if kind == "dual" and not fixed:
        primary = _legacy(card)[0]
        for k, v in (("url", primary["url"]), ("preferredTransport", primary["protocolBinding"]),
                     ("protocolVersion", primary["protocolVersion"])):
            served.setdefault(k, v)
    return {"signed": readings.python(card), "bare": (served, True), "v1": (served, True)}


def _js_typed(card):
    """The card as the TypeScript type AgentCard of a2a-js asks for it: every member that is not optional, written."""
    out = copy.deepcopy(card)
    out["supportedInterfaces"] = [dict({"tenant": ""}, **i) for i in out["supportedInterfaces"]]
    out["capabilities"] = dict({"extensions": []}, **out["capabilities"])
    out.setdefault("securitySchemes", {})
    out.setdefault("securityRequirements", [])
    out["skills"] = [dict({"examples": [], "inputModes": [], "outputModes": [], "securityRequirements": []}, **s)
                     for s in out["skills"]]
    return out


def _tsproto_json(v, kind="AgentCard"):
    """AgentCard.toJSON of a2a-js (ts-proto): fields of the message only; a plain string, list or map is written when
    not empty, an optional one when set; a oneof from its internal form {$case, value}."""
    if kind == "SecurityScheme":
        s = v.get("scheme") if isinstance(v, dict) else None
        if not isinstance(s, dict):
            return {}
        return {s["$case"]: _tsproto_json(s["value"], cf.SCHEMA["SecurityScheme"][s["$case"]])}
    out = {}
    for name, rule in cf.SCHEMA[kind].items():
        if name not in v:
            continue
        x, base = v[name], rule.rstrip("!?")
        if rule.endswith("?"):
            out[name] = x
        elif base in cf.SCHEMA:
            out[name] = _tsproto_json(x, base)
        elif base[0] == "[":
            if x:
                inner = base[1:-1]
                out[name] = [_tsproto_json(y, inner) if inner in cf.SCHEMA else y for y in x]
        elif base[0] == "{":
            if x:
                inner = base[1:-1]
                out[name] = {k: _tsproto_json(y, inner) if inner in cf.SCHEMA else y for k, y in x.items()}
        elif base == "string":
            if x != "":
                out[name] = x
        elif base == "bool":
            if x is not False:
                out[name] = x
        else:
            out[name] = x
    return out


def _js_compat(card):
    """toCompatAgentCard(card, {embedV1Interfaces: true}), served by the legacy router to a request without A2A-Version."""
    primary = _legacy(card)[0]
    cap = {k: card["capabilities"][k] for k in ("streaming", "pushNotifications") if k in card["capabilities"]}
    if card["capabilities"].get("extensions"):
        cap["extensions"] = card["capabilities"]["extensions"]
    out = {"name": card["name"], "description": card["description"], "version": card["version"], "url": primary["url"],
           "preferredTransport": primary["protocolBinding"], "protocolVersion": primary["protocolVersion"],
           "capabilities": cap, "defaultInputModes": card["defaultInputModes"],
           "defaultOutputModes": card["defaultOutputModes"],
           "skills": [{k: s[k] for k in ("id", "name", "description", "tags", "examples", "inputModes", "outputModes")
                       if k in s and (k in ("id", "name", "description", "tags") or s[k])} for s in card["skills"]],
           "supportedInterfaces": copy.deepcopy(card["supportedInterfaces"])}
    return out


def js_server(kind, fixed):
    """a2a-js: generateAgentCardSignature signs canonicalizeAgentCard (fromJSON, toJSON, empty values removed);
    agentCardHandler serves JSON.stringify(card) (#857 and #866: JSON.stringify(AgentCard.toJSON(card))), and with
    legacyCompat enabled a request without A2A-Version gets the 0.3 superset card instead."""
    card = content(kind)
    if kind == "typed":
        card = _js_typed(card)
    v1 = _tsproto_json(card) if fixed else copy.deepcopy(card)
    bare = _js_compat(card) if kind == "dual" else v1
    return {"signed": readings.SDKS["js"](card), "bare": (bare, True), "v1": (v1, True)}


def _go_marshal(card):
    """json.Marshal of a2a.AgentCard (a2a-go a2a/agent.go): the fields of the struct, with its omitempty tags."""
    def interface(i):
        out = {"url": i["url"], "protocolBinding": i["protocolBinding"]}
        if i.get("tenant"):
            out["tenant"] = i["tenant"]
        out["protocolVersion"] = i["protocolVersion"]
        return out

    def requirements(rs):
        return [{"schemes": {n: ({"list": s["list"]} if s.get("list") else {}) for n, s in r["schemes"].items()}} for r in rs]

    def skill(s):
        out = {"description": s["description"]}
        if s.get("examples"):
            out["examples"] = s["examples"]
        out["id"] = s["id"]
        for k in ("inputModes",):
            if s.get(k):
                out[k] = s[k]
        out["name"] = s["name"]
        for k in ("outputModes",):
            if s.get(k):
                out[k] = s[k]
        if s.get("securityRequirements"):
            out["securityRequirements"] = requirements(s["securityRequirements"])
        out["tags"] = s["tags"]
        return out

    cap = card.get("capabilities", {})
    out = {"supportedInterfaces": [interface(i) for i in card["supportedInterfaces"]],
           "capabilities": dict(({"extensions": cap["extensions"]} if cap.get("extensions") else {}),
                                pushNotifications=bool(cap.get("pushNotifications", False)),
                                streaming=bool(cap.get("streaming", False)),
                                **({"extendedAgentCard": True} if cap.get("extendedAgentCard") else {})),
           "defaultInputModes": card["defaultInputModes"], "defaultOutputModes": card["defaultOutputModes"],
           "description": card["description"]}
    for k in ("documentationUrl", "iconUrl"):
        if card.get(k):
            out[k] = card[k]
    out["name"] = card["name"]
    if card.get("provider"):
        out["provider"] = card["provider"]
    if card.get("securityRequirements"):
        out["securityRequirements"] = requirements(card["securityRequirements"])
    if card.get("securitySchemes"):
        out["securitySchemes"] = {n: {k: {f: x for f, x in v.items() if x != "" or f != "description"} for k, v in s.items()}
                                  for n, s in card["securitySchemes"].items()}
    out["skills"] = [skill(s) for s in card["skills"]]
    out["version"] = card["version"]
    return out


def _go_compat(m):
    """a2acompat/a2av0: CardJSON, json.MarshalIndent(toCompatCard(card)): the 1.0 card and the 0.3 fields together.
    Security schemes in their 0.3 form are not written here: no card that goes through this has one."""
    out = {k: m[k] for k in ("defaultInputModes", "defaultOutputModes", "description", "documentationUrl", "iconUrl",
                             "name", "provider", "version") if k in m}
    out["skills"] = m["skills"]   # agentSkill adds security only when the skill has requirements
    out["capabilities"] = m["capabilities"]
    out["supportedInterfaces"] = m["supportedInterfaces"]
    if "securityRequirements" in m:
        out["securityRequirements"] = m["securityRequirements"]
        out["security"] = [{n: s.get("list", []) for n, s in r["schemes"].items()} for r in m["securityRequirements"]]
    legacy = [i for i in m["supportedInterfaces"] if i["protocolVersion"] == "0.3"]
    out["url"] = legacy[0]["url"] if legacy else ""
    out["protocolVersion"] = "0.3"
    if legacy:
        out["preferredTransport"] = legacy[0]["protocolBinding"]
        if len(legacy) > 1:
            out["additionalInterfaces"] = [{"transport": i["protocolBinding"], "url": i["url"]} for i in legacy[1:]]
    return out


def go_server(kind, fixed):
    """a2a-go: a2asrv.NewSignedCardProducer signs json.Marshal of the card as it is (a2acrypto canonicalizes those
    bytes); a2asrv.NewAgentCardHandler serves json.Marshal of the signed card. dual: a2av0.NewAgentCardProducer around
    the signed producer, so the 0.3 superset is written around a signature over the 1.0 form. dual_json: the
    superset of a2av0.NewStaticAgentCardProducer (CardJSON) signed, then served by the same producer."""
    m = _go_marshal(content(kind))
    if kind == "dual":
        served, signed = _go_compat(m), m
    elif kind == "dual_json":
        served = signed = _go_compat(m)
    else:
        served, signed = m, m
    return {"signed": readings.go(signed), "bare": (served, True), "v1": (served, True)}


def _dotnet_blended(card):
    """V03TypeConverter.ToBlendedAgentCard: the 0.3 card (ToV03AgentCard, which copies no signatures) and the 1.0
    supportedInterfaces. Written from the converter; the serializer's handling of empty and default values is not
    modelled, which does not matter here: the card carries no signature, so no client can admit it."""
    primary = next((i for i in card["supportedInterfaces"] if i["protocolBinding"].upper() == "JSONRPC"), card["supportedInterfaces"][0])
    cap = card.get("capabilities", {})
    return {"name": card["name"], "description": card["description"], "version": card["version"], "url": primary["url"],
            "protocolVersion": "0.3.0", "preferredTransport": primary["protocolBinding"],
            "capabilities": {"streaming": bool(cap.get("streaming", False)), "pushNotifications": bool(cap.get("pushNotifications", False)),
                             "extensions": cap.get("extensions", [])},
            "defaultInputModes": card["defaultInputModes"], "defaultOutputModes": card["defaultOutputModes"],
            "skills": card["skills"], "supportsAuthenticatedExtendedCard": bool(cap.get("extendedAgentCard", False)),
            "supportedInterfaces": copy.deepcopy(card["supportedInterfaces"])}


def dotnet_server(kind, fixed):
    """a2a-dotnet: AgentCardSigning.Sign signs the card's JSON canonicalized under rule 1 of section 8.4.1 (schema
    aware); MapWellKnownAgentCard serves JsonSerializer.Serialize(card) (nulls left out). dual:
    MapAgentCardGetWithV03Compat, which serves the blended 0.3 card to a request without A2A-Version: built from
    ToV03AgentCard, which copies no signatures."""
    card = content(kind)
    served = (copy.deepcopy(card), True)
    bare = (_dotnet_blended(card), False) if kind == "dual" else served
    return {"signed": readings.dotnet(card), "bare": bare, "v1": served}


SERVERS = {"python": python_server, "js": js_server, "go": go_server, "dotnet": dotnet_server}


def serve(issuer, kind):
    """The model of one card: what is signed, and what is served with and without A2A-Version. broken is plain, its name
    changed after signing, in the served card only."""
    sdk = ISSUERS[issuer][0]
    m = SERVERS[sdk]("plain" if kind == "broken" else kind, issuer != sdk)
    if kind == "broken":
        for h in ("bare", "v1"):
            value, has = m[h]
            m[h] = (dict(value, name=cards()["broken_name"]), has)
    return m


# ---- clients ------------------------------------------------------------------------------------------------------

def python_resolver(v):
    """a2a.client.card_resolver.parse_agent_card before ParseDict: the 0.3 fields mapped onto 1.0 (b0a9bde5)."""
    v = copy.deepcopy(v)
    if v.pop("supportsAuthenticatedExtendedCard", None):
        v.setdefault("capabilities", {}).setdefault("extendedAgentCard", True)
    url = v.pop("url", None)
    transport = v.pop("preferredTransport", "JSONRPC")
    version = v.pop("protocolVersion", "0.3.0")
    extra = v.pop("additionalInterfaces", None) or []
    if "supportedInterfaces" not in v and url:
        v["supportedInterfaces"] = [{"url": url, "protocolBinding": transport, "protocolVersion": version}] + [
            {"url": i.get("url"), "protocolBinding": i.get("transport"), "protocolVersion": version} for i in extra]
    legacy = v.pop("security", None)
    if "securityRequirements" not in v and legacy is not None:
        v["securityRequirements"] = [{"schemes": {n: {"list": s} for n, s in r.items()}} for r in legacy]
    for s in v.get("skills", []):
        legacy = s.pop("security", None)
        if "securityRequirements" not in s and legacy is not None:
            s["securityRequirements"] = [{"schemes": {n: {"list": x} for n, x in r.items()}} for r in legacy]
    names = {"apiKey": "apiKeySecurityScheme", "http": "httpAuthSecurityScheme", "oauth2": "oauth2SecurityScheme",
             "openIdConnect": "openIdConnectSecurityScheme", "mutualTLS": "mtlsSecurityScheme"}
    for scheme in (v.get("securitySchemes") or {}).values():
        t = scheme.pop("type", None)
        if any(isinstance(scheme.get(n), dict) for n in names.values()):
            continue
        if t in names:
            if t == "apiKey" and "in" in scheme:
                scheme["location"] = scheme.pop("in")
            inner = dict(scheme)
            scheme.clear()
            scheme[names[t]] = inner
    return v


CLIENTS = {"python": lambda v: readings.python(python_resolver(v)), "js": readings.SDKS["js"], "go": readings.go,
           "dotnet": readings.dotnet}


def canonical(v):
    pairs = lambda x: (cf._Pairs((k, pairs(y)) for k, y in x.items()) if isinstance(x, dict) else [pairs(y) for y in x]
                       if isinstance(x, list) else float(x) if isinstance(x, int) and not isinstance(x, bool) else x)
    return cf.jcs(pairs(v))


def text(value, signed):
    """The served card as text, with a signature entry shaped like the ones the SDKs write."""
    v = copy.deepcopy(value)
    if signed:
        protected = base64.urlsafe_b64encode(json.dumps(HEADER, separators=(",", ":")).encode()).rstrip(b"=").decode()
        v["signatures"] = [{"protected": protected, "signature": "A" * 86}]
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def predict():
    """{issuer: {kind: {"guard": {bare, v1}, receiver: y or n}}}"""
    out = {}
    for issuer, (sdk, _, _) in ISSUERS.items():
        out[issuer] = {}
        for kind in KINDS[sdk]:
            m = serve(issuer, kind)
            signed = canonical(m["signed"])
            row = {"guard": {h: "ny"[not cf.findings(text(*m[h]).encode(), guard=True)] for h in ("bare", "v1")}}
            for r in RECEIVERS:
                value, has = m[FETCHES[r]]
                row[r] = "ny"[bool(has) and canonical(CLIENTS[r](value)) == signed]
            out[issuer][kind] = row
    return out


def document():
    return {"what": "What each official A2A client is expected to answer about each card each official A2A server serves, "
                    "written before any SDK was asked (model.py). y admits, n refuses. guard: common_form.py --guard on "
                    "the card served without A2A-Version (bare) and with A2A-Version: 1.0 (v1), y passes.",
            "issuers": {k: {"sdk": s, "commit": c, "stage": st} for k, (s, c, st) in ISSUERS.items()},
            "receivers": RECEIVERS, "fetches": FETCHES, "answers": predict()}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--check", action="store_true")
    g.add_argument("--write", action="store_true")
    g.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    if a.show:
        for issuer, (sdk, _, _) in ISSUERS.items():
            for kind in KINDS[sdk]:
                m = serve(issuer, kind)
                for h in ("bare", "v1"):
                    print("%s.%s.%s %s" % (issuer, kind, h, text(*m[h])))
        return 0
    doc = json.dumps(document(), ensure_ascii=False, indent=1, sort_keys=False) + "\n"
    if a.write:
        with open(PREDICTION, "w", encoding="utf-8", newline="\n") as f:
            f.write(doc)
    with open(PREDICTION, encoding="utf-8") as f:
        same = f.read() == doc
    print("prediction.json %s" % ("is what the model gives" if same else "DIFFERS from what the model gives"))
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
