# A proposal: Agent Card signature tests for ACTS

This folder is a proposal, not part of the official A2A conformance suite. It holds a client-side test of Agent Card
signatures for ACTS, the A2A conformance suite run by a2aproject/a2a-itk, as discussed in a2aproject/A2A#2602. It
is here so that the tests can be run in public with the official runner and the official Python, JavaScript and
Go SDKs before anyone is asked to take them.

| File | What it is |
|---|---|
| `card-signing.acts.yaml` | Five tests, CLIENT-SIGN-001 to 005, all `may` (signing is optional in A2A). Each sends a signed Agent Card and the test key set to the agent, which checks the card as its SDK's client would. 001 to 004 must be accepted; 005, a card changed after it was signed, must be refused. The cards are the five `s0-control` cards of the a2a-card-sign-v01 corpus, copied as they are. None of them depends on the open question about section 8.4.1 (a2aproject/A2A#2122): every reading of it gives the same bytes for them. The key set is a test key and must never be trusted. |
| `a2a-python-agent.patch` | For a2aproject/a2a-python at b0a9bde5: the behavior `tck-card-verify` for the SDK's ITK agent. The agent resolves the card with the SDK's own `A2ACardResolver` and signature verifier over an `httpx.MockTransport` (nothing is dialed, no `jku` is fetched) and answers `{verified: true}` or `{verified: false}`. Only a signature verification error is a `false`; any other error fails the task, so a card the SDK could not read never looks like a card it refused. |
| `a2a-js-agent.patch` | The same behavior for a2aproject/a2a-js at e324a1c5. The card comes from the SDK's own `DefaultAgentCardResolver` over an injected `fetch`, and is checked by the verifier that `Client.getAgentCard` takes. |
| `a2a-go-agent.patch` | The same behavior for a2aproject/a2a-go at 1f826801. The card comes from the SDK's own `agentcard.Resolver`, with its `a2acrypto.Verifier`, over a fake transport. |
| `acts_card_sign.py` | Checks the pinned commits and files, makes the two mutant agents, and judges the runner's reports. |
| `acts_card_sign_test.py` | Its offline tests. |
| `requirements-uv.txt` | uv, pinned by sha256. |

## How it runs

`.github/workflows/tsunagi-acts-card-signing.yml` (started by hand, and on a pull request that changes this folder)
has one job for each of the three SDKs. A job fetches a2aproject/a2a-itk at 04aed595 and the SDK at the commit above, applies
the patch to a copy of the SDK, and runs the runner as it is:

    uv run run_acts.py --mount <sdk>/itk --sdk a2a-<sdk> --suite card-signing.acts.yaml --transport all --spec-version 1.0 --out <dir>

The JavaScript and Go agents are built by the runner's own builder first.

In each job the runner runs five times, each time on all three bindings (JSON-RPC, gRPC, HTTP+JSON):

| Agent | A2A | Expected |
|---|---|---|
| patched: the SDK's own resolver and verifier | 1.0 | all five pass |
| patched | 1.1 | reported beside the others; does not decide the result |
| always-true: `tck-card-verify` always says verified | 1.0 | 001 to 004 pass, 005 fails |
| always-false: `tck-card-verify` always says not verified | 1.0 | 001 to 004 fail, 005 passes |
| bare: the SDK as it is, which does not declare `tck-card-verify` | 1.0 | all five fail, because the behavior is not declared |

The last three show that the tests tell a working verifier from a broken one. Every test is `may`, and the runner's
own exit code counts `must` tests only, so `acts_card_sign.py judge` reads each test result from the reports itself. The
job is red unless every expectation at 1.0 held. The table is in the job summary, and the runner's reports are in the
artifacts `tsunagi-acts-card-signing-python`, `-js` and `-go`.

What a green job establishes: that these five tests, run by the official runner at that commit, passed on that SDK's
verifier at that commit and caught the three broken agents. What it does not: that the tests are part of ACTS, that an
SDK without a job here passes them, or anything about the cards whose bytes depend on how section 8.4.1 is read. The
.NET SDK has a verifier too and has no job here yet; the Java and Rust SDKs have none.
