#!/usr/bin/env python3
"""TSUNAGI served card: one signed Agent Card, signed and served by the official A2A Python SDK's own server.

served.py runs it inside a checkout of a2aproject/a2a-python, in the environment `uv sync --all-extras` makes there:

    uv run -q python -I <board>/served_card/serve_python.py KIND PORT KEY.pem cards.json

KIND is plain, typed, scheme, dual or broken (cards.json). The card is read into the SDK's AgentCard with
json_format.ParseDict, or for typed written with the SDK's own constructors, signed with
a2a.utils.signing.create_agent_card_signer (ES256, the published test key, kid hs-interop-test-v1), and served on
127.0.0.1:PORT by the routes of a2a.server.routes.create_agent_card_routes, run by uvicorn. broken is plain with its
name changed after signing. The program decides nothing: served.py reads what the server writes.
"""
import json
import sys

KID = "hs-interop-test-v1"


def card_for(kind, cards):
    from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill
    from google.protobuf import json_format

    if kind == "typed":
        return AgentCard(
            name="Served card",
            description="A card served by an official A2A server",
            version="1.0.0",
            supported_interfaces=[AgentInterface(url="https://example.com/a2a/v1", protocol_binding="JSONRPC", protocol_version="1.0")],
            capabilities=AgentCapabilities(streaming=True),
            default_input_modes=["text/plain"],
            default_output_modes=["text/plain"],
            skills=[AgentSkill(id="probe", name="Probe", description="Answers a probe", tags=["probe"])],
        )
    plain = json.loads(json.dumps(cards["plain"]))
    if kind == "scheme":
        plain.update(cards["scheme"])
    elif kind == "dual":
        plain["supportedInterfaces"] += cards["dual"]["supportedInterfaces"]
    elif kind not in ("plain", "broken"):
        raise SystemExit("KIND is plain, typed, scheme, dual or broken, not %r" % kind)
    return json_format.ParseDict(plain, AgentCard())


def main(kind, port, key_path, cards_path):
    from a2a.server.routes import create_agent_card_routes
    from a2a.utils import signing
    from starlette.applications import Starlette
    import uvicorn

    with open(cards_path, encoding="utf-8") as f:
        cards = json.load(f)
    card = card_for(kind, cards)
    with open(key_path, "rb") as f:
        key = f.read()
    signing.create_agent_card_signer(key, {"alg": "ES256", "kid": KID, "typ": "JOSE"})(card)
    if kind == "broken":
        card.name = cards["broken_name"]
    app = Starlette(routes=create_agent_card_routes(card))
    uvicorn.run(app, host="127.0.0.1", port=int(port), log_level="warning")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.stderr.write("usage: serve_python.py KIND PORT KEY.pem cards.json\n")
        sys.exit(2)
    sys.exit(main(*sys.argv[1:]))
