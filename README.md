# TSUNAGI

[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/18395/badge)](https://www.bestpractices.dev/projects/18395)

TSUNAGI (繋, "to connect") is a nightly conformance board for verifiers of agent evidence: signed agent cards, trust
records, receipts, ledger proofs and the canonical bytes they are built on. Every night it fetches each registered
implementation from its author's own repository, at the default branch head or at a pinned commit, runs it against the
same corpora, scores the answers itself case by case, and writes down where implementations agree and where they do
not. A disagreement is kept on the board, never removed. The published cases have published answers, so for 16 corpora it
also makes cases every night that nobody has seen before, and names their seed once the answers are in.

Implementations come from different people and organizations: the official A2A SDKs for Python, JavaScript, Go and
.NET, the TRACE registry's own verifier, independent clean-room verifiers written only from a specification, and the
reference readers of the project that started the board. Pairs of implementations written by different people are
compared vector by vector, so a corpus is not only checked against frozen answers.

- The board: [`ops/tsunagi/BOARD.md`](ops/tsunagi/BOARD.md), with the whole run in `board.json` (sha256 inside),
  streaks in `history.json` and a badge per implementation in `ops/tsunagi/badges/`.
- How it works, what a green cell does and does not establish, and how to add your implementation:
  [`tools/tsunagi/README.md`](tools/tsunagi/README.md).
- Run your own implementation against one corpus in your own CI with the reusable workflow
  [`.github/workflows/tsunagi-conformance.yml`](.github/workflows/tsunagi-conformance.yml).
- Make a whole night's board again in a repository of your own and compare it with ours:
  [tsunagi-rederive-template](https://github.com/ogasurfproject-jpg/tsunagi-rederive-template).
- Write an A2A Agent Card so that the four official SDKs that verify signatures read the same signed bytes, whichever way
  the open question of the specification is settled: [`tools/tsunagi/common_form/`](tools/tsunagi/common_form/README.md).
- Try it on your card in the browser, with nothing to install:
  [Agent Card check](https://ogasurfproject-jpg.github.io/tsunagi/agent-card/). Nothing leaves the page.
- Check your own cards for that form in your CI with one step,
  `uses: ogasurfproject-jpg/tsunagi/tools/tsunagi/common_form@<commit>`
  ([how](tools/tsunagi/common_form/README.md#in-your-own-ci)).
- What the four official A2A servers write when they serve a signed card, and whether the four official clients accept
  it, measured every night: [`tools/tsunagi/served_card/`](tools/tsunagi/served_card/README.md).
- What the answer to a repeated order means in ACP, UCP, AP2, x402, MPP and the IETF idempotency key draft, as one JSON file
  an agent can read, with the source line behind every rule:
  [`tools/order_second_answer/`](tools/order_second_answer/SPEC.md).
- Releases: each tag fixes the corpora, their cases and the workflows in a manifest anyone can regenerate
  ([`releases/`](releases/), [CHANGELOG.md](CHANGELOG.md), [RELEASING.md](RELEASING.md)).

TSUNAGI began on 2026-10-08 inside
[ogasurfproject-jpg/horizon-shield](https://github.com/ogasurfproject-jpg/horizon-shield) and was split out into this
repository with its history. Some rows run that project's reference implementations and some corpora are its test
vectors; they stay in that repository under its own license and are fetched at a pinned commit
(`tools/tsunagi/fetch_hs.py`, `tools/tsunagi/hs_pin.json`).

Governance: [GOVERNANCE.md](GOVERNANCE.md). Contributing: [CONTRIBUTING.md](CONTRIBUTING.md). Security:
[SECURITY.md](SECURITY.md). License: MIT ([LICENSE](LICENSE)); third-party test vectors copied into
`tools/tsunagi/expected/` keep their own licenses, listed in [DEPENDENCIES.md](DEPENDENCIES.md).
