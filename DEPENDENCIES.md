# Dependencies

## The board itself

The board, its referees and its adapters (`tools/tsunagi/`) use the Python standard library only (Python 3.11 or
later). Node.js runs the JavaScript adapters.

## In the workflows

| What | Version (pinned) | License | Used for |
| --- | --- | --- | --- |
| actions/checkout | v7.0.1, full sha | MIT | checkouts |
| actions/setup-python | v7.1.0, full sha | MIT | Python |
| actions/setup-node | v7.2.0, full sha | MIT | Node.js 24 |
| actions/setup-go | v7.1.0, full sha | MIT | Go, for the A2A Go SDK row |
| actions/setup-dotnet | v6.1.0, full sha | MIT | .NET 10, for the A2A .NET SDK row |
| actions/upload-artifact | v7.0.2, full sha | MIT | the score job's board |
| actions/download-artifact | v8.0.2, full sha | MIT | the keep job |
| cryptography (PyPI) | 46.0.7 | Apache-2.0 OR BSD-3-Clause | rows that verify signatures |
| rfc8785 (PyPI) | 0.1.4 | Apache-2.0 | rows that canonicalize JSON |
| uv (PyPI) | 0.8.22 | MIT OR Apache-2.0 | the A2A Python SDK row's own setup |
| corpus-adequacy | 0.8.0, pinned commit | see its repository | optional cross check in tsunagi-adequacy |

Each registered implementation is fetched from its own repository and keeps its own license; `implementations.json`
records it per row. None of them is vendored here.

## Test vectors copied into this repository

| Folder in `tools/tsunagi/expected/` | Source | License |
| --- | --- | --- |
| `trace-anchor-inclusion-v1/`, `trace-canonicalization-v1/`, `trace-policy-resolution-v1/` | agentrust-io/trace-spec, conformance vectors at the commit named in `trace_corpus.py` | Apache-2.0 |
| `trace-registry-verifier-v1/` | agentrust-io/trace-registry, `conformance/verifier-v1.json` at 7eab4ee4 | Apache-2.0 (code) and CC BY 4.0 (data); credited under both to AgenTrust Contributors |
| `cll-ed8cd5e/` | action-state-group/checkpointed-local-log at ed8cd5e0 | Apache-2.0 (`LICENSE-APACHE` kept beside the vectors) |
| `cll-41f5850/` | action-state-group/checkpointed-local-log at 41f58504 | Apache-2.0 (`LICENSE-APACHE` kept beside the vectors) |
| the other files | written for this board | MIT |

## Fetched from ogasurfproject-jpg/horizon-shield at a pinned commit

`tools/tsunagi/fetch_hs.py` copies the paths listed in `tools/tsunagi/hs_pin.json` (that project's reference
implementations and test vectors) into a checkout at one commit. They are not part of this repository and stay under
that repository's license (MIT). `.gitignore` keeps them out of every commit.
