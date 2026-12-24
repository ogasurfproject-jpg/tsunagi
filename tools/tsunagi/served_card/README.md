# Served card: what an official A2A server writes, and whether the official clients accept it

The board and [`../common_form/`](../common_form/README.md) hand a signed card to a verifier directly. In use there is a
step before that: a server writes the card to `/.well-known/agent-card.json`, and a client reads what it wrote. This
measures that step. Each of the four official SDKs (a2a-python, a2a-js, a2a-go, a2a-dotnet) signs a card with its own
signer and serves it with its own server; each of the four reads every served card with its own verifier. The table is
four servers by four clients, five cards each.

This is a table of cards made for this purpose. It is not a rate of anything in use.

## How it is measured

- `cards.json` holds the content. `plain`: nothing empty, only A2A 1.0 interfaces, no security. `typed`: the same
  content written with the SDK's own types, leaving alone what the card does not use, as a user would write it.
  `scheme`: plain with an API key scheme and a requirement with a scope. `dual`: plain with an A2A 0.3 interface, served
  through the SDK's own 0.3 support. `broken`: plain with its name changed after signing; every client must refuse it,
  and a client that does not is not counted on that server's rows.
- Two SDKs offer two ways to write one card, and both are measured: a2a-js `scheme_typed` (the scheme as the TypeScript
  type holds it, `{scheme: {$case, value}}`), and a2a-go `dual_json` (the 0.3 superset signed as a2av0 writes it, where
  `dual` signs the 1.0 card and lets a2av0 write the superset around it).
- The servers: `serve_python.py` (`create_agent_card_signer`, `create_agent_card_routes` under uvicorn), `serve_js.mjs`
  (`generateAgentCardSignature`, `agentCardHandler` on Express, `legacyCompat` for dual), `serve_go/` (an
  `a2acrypto.Signer` in `a2asrv.NewSignedCardProducer`, `a2asrv.NewAgentCardHandler`, `a2acompat/a2av0` for dual) and
  `serve_dotnet/` (`AgentCardSigning.Sign`, `MapWellKnownAgentCard`, `MapAgentCardGetWithV03Compat` for dual). The key
  is the published test key of a2a-card-sign-v01 (`../common_form/make_cards.py`). It protects nothing.
- `served.py serve` starts each server on 127.0.0.1 and GETs the card twice, without `A2A-Version` and with
  `A2A-Version: 1.0`, and keeps the bytes exactly as they came. a2a-js's own client sends that header and the other three
  do not, so each client reads the card its own client would have fetched; both answers are kept.
- `served.py receive` hands each kept card, as `{"id": ..., "served_card": <the bytes>}`, to the board's own adapter for
  that SDK (`../adapters/`, the row in `../implementations.json`): for a2a-python the card resolver's reader.
- `served.py table` puts the answers next to `common_form.py --guard` on each served card, and next to
  `prediction.json`. A server or a client that could not be set up is shown as `?` with the reason, not as a red run:
  the run is red only when the tool itself fails or not one cell has an answer.

## The prediction

`model.py` writes down, from the sources, what each server signs and writes and what each client then forms and
checks. `prediction.json` is what it gives, committed before any SDK was asked about these cards. A cell where the SDK
answers otherwise is shown in bold with what was predicted, and is not corrected; a new prediction is a separate commit.

## The second stage: the open changes

The table also has three servers that are not on a default branch yet: the changes proposed in
[a2aproject/a2a-python#1711](https://github.com/a2aproject/a2a-python/pull/1711),
[a2aproject/a2a-js#857](https://github.com/a2aproject/a2a-js/pull/857) and
[a2aproject/a2a-js#866](https://github.com/a2aproject/a2a-js/pull/866), at the commits in `model.py`. Below the table,
one line per change says which cells it turns from refused to admitted, and which the other way.

## Every night

The workflow `tsunagi-served-card` runs on a schedule (21:23 UTC) with the head of each SDK's default branch, servers
and clients alike, and its first line says which cells changed since the previous night's table and which commits
moved. When one of the changes above is merged, the night after shows it.

## Reported before

What some cells show was reported first by others, and is cited here by number:

- [a2aproject/a2a-python#1698](https://github.com/a2aproject/a2a-python/issues/1698): a signed card with a 0.3 interface
  is served with 0.3 members its signature does not cover. The change is #1711.
- [a2aproject/a2a-js#856](https://github.com/a2aproject/a2a-js/issues/856): `agentCardHandler` serves security schemes
  in the internal `$case` shape. The changes are #857 and #866.
- [a2aproject/a2a-js#663](https://github.com/a2aproject/a2a-js/issues/663): the bytes a2a-js signs depend on the form the
  card is handed over in.

## What it does not show

- Five cards per server. A card with other members, other schemes or more interfaces can come out differently.
- A client is measured through the board's adapter, which verifies what was served as its SDK documents. An application
  that reads the card into its own types first may do otherwise.
- The SDKs' code runs only in jobs of GitHub Actions with a read-only token and no secrets. The bytes of a card are what
  that SDK's server wrote in that job.
- It says nothing about who holds a key, or whether what a card says is true.

`served_test.py` checks the whole path offline, with stand-ins for every SDK.
