# A proposal: Agent Card signature tests for ACTS

This folder is a proposal, not part of the official A2A conformance suite. It holds a client-side test of Agent Card
signatures for ACTS, the A2A conformance suite run by a2aproject/a2a-itk, as discussed in a2aproject/A2A#2602. It
is here so that the tests can be run in public with the official runner and the official Python, JavaScript,
Go and .NET SDKs before anyone is asked to take them.

| File | What it is |
|---|---|
| `card-signing.acts.yaml` | Seven tests, CLIENT-SIGN-001 to 007, all `may` (signing is optional in A2A). Each sends a signed Agent Card and a key set to the agent, which checks the card as its SDK's client would. 001 to 004 must be accepted; 005, a card changed after it was signed, must be refused. 006 sends the card of 001 with a key set that does not hold its key: there is no verdict to give, so the task must fail, and an answer of `verified: false` is wrong. 007 sends the card and the key of 001 under an `alg` that no SDK has (a name under example.com): nothing was checked, so the task must fail there too. The cards of 001 to 006 are the five `s0-control` cards of the a2a-card-sign-v01 corpus, copied as they are. None of them depends on the open question about section 8.4.1 (a2aproject/A2A#2122): every reading of it gives the same bytes for them. The keys are test keys (the one in 006 is the public example key of RFC 7515, appendix A.3) and must never be trusted. |
| `a2a-python-agent.patch` | For a2aproject/a2a-python at b0a9bde5: the behavior `tck-card-verify` for the SDK's ITK agent. The agent resolves the card with the SDK's own `A2ACardResolver` and signature verifier over an `httpx.MockTransport` (nothing is dialed, no `jku` is fetched) and answers `{verified: true}` or `{verified: false}`. Only a refusal by the verifier is a `false`; a missing key, an `alg` the SDK does not have, or a card it could not read, fails the task, so none of them looks like a card it refused. |
| `a2a-js-agent.patch` | The same behavior for a2aproject/a2a-js at e324a1c5. The card comes from the SDK's own `DefaultAgentCardResolver` over an injected `fetch`, and is checked by the verifier that `Client.getAgentCard` takes. |
| `a2a-go-agent.patch` | The same behavior for a2aproject/a2a-go at 1f826801. The card comes from the SDK's own `agentcard.Resolver`, with its `a2acrypto.Verifier`, over a fake transport. |
| `a2a-dotnet-agent.patch` | The same behavior for a2aproject/a2a-dotnet at de125120. The card comes from the SDK's own `A2ACardResolver`, with an `AgentCardVerificationPolicy`, over a fake transport. |
| `acts_card_sign.py` | Checks the pinned commits and files, makes the four mutant agents, and judges the runner's reports. |
| `acts_card_sign_test.py` | Its offline tests. |
| `requirements-uv.txt` | uv, pinned by sha256. |

## The row for section 11.2

What an agent has to do, in the words of the table of behaviors in the ACTS specification:

| Prefix | Behavior |
|--------|----------|
| `tck-card-verify` | Verify the signed Agent Card in the data part `{agentCard, keys}` with the SDK's own client and verifier, trusting only the public keys (JWKs) in `keys` and fetching no `jku`. Complete with a data artifact: `{verified: true}` if the client accepts the card, `{verified: false}` if its verifier refuses it. If there is no verdict, because the SDK cannot read the card, or because the card is not accepted and one of its signatures names a key that `keys` lacks or an `alg` the SDK does not support, complete with `TASK_STATE_FAILED` and not with `verified: false`. |

006 and 007 exist for the last sentence, which is frostyhand's wording in a2aproject/A2A#2602. The JavaScript, Go and .NET verifiers report a key they could not get as one more
failed signature, and Python's does the same when its key provider raises a `PyJWTError`. An agent that only catches
the verifier's error would answer `verified: false` for a missing key and for a refusal alike. The four patches note
the miss where the key is looked up. This was pointed out for .NET in a2aproject/A2A#2602.

An algorithm the SDK does not have ends the same way: the four verifiers report one more failed signature, although
no signature was checked. The .NET SDK has no EdDSA, for one, so a card correctly signed with Ed25519 would come back as
`verified: false`; that was pointed out there too. After a refusal the Python and JavaScript patches ask the SDK's own
JWS library (PyJWT, jose) whether it has the `alg` of each signature, and the .NET patch looks in the SDK's public list,
`AgentCardSigning.SupportedAlgorithms`. The Go patch goes by the words of the SDK's error, the only thing there that tells
the two apart; if the SDK rewords it, 007 fails. The signature in 007 is the ES256 signature of its bytes, so a verifier
that passes over `alg` and goes by the key alone would say `verified: true`, and 007 catches that as well.

## How it runs

`.github/workflows/tsunagi-acts-card-signing.yml` (started by hand, and on a pull request that changes this folder)
has one job for each of the four SDKs. A job fetches a2aproject/a2a-itk at 04aed595 and the SDK at the commit above, applies
the patch to a copy of the SDK, and runs the runner as it is:

    uv run run_acts.py --mount <sdk>/itk --sdk a2a-<sdk> --suite card-signing.acts.yaml --transport all --spec-version 1.0 --out <dir>

The JavaScript and Go agents are built by the runner's own builder first. The .NET agents are published by it after the
patch, one by one, because the runner starts a published agent as it finds it.

In each job the runner runs seven times, each time on all three bindings (JSON-RPC, gRPC, HTTP+JSON):

| Agent | A2A | Expected |
|---|---|---|
| patched: the SDK's own resolver and verifier | 1.0 | all seven pass |
| patched | 1.1 | reported beside the others; does not decide the result |
| always-true: `tck-card-verify` always says verified | 1.0 | 001 to 004 pass, 005 to 007 fail |
| always-false: `tck-card-verify` always says not verified | 1.0 | 005 passes, the other six fail |
| no-key: a key the test did not send is answered as `verified: false` | 1.0 | 006 fails, the other six pass |
| no-alg: an algorithm the SDK does not have is answered as `verified: false` | 1.0 | 001 to 006 pass, 007 fails |
| bare: the SDK as it is, which does not declare `tck-card-verify` | 1.0 | all seven fail, because the behavior is not declared |

The last five show that the tests tell a working verifier from a broken one. Every test is `may`, and the runner's
own exit code counts `must` tests only, so `acts_card_sign.py judge` reads each test result from the reports itself. The
job is red unless every expectation at 1.0 held. The table is in the job summary, and the runner's reports are in the
artifacts `tsunagi-acts-card-signing-python`, `-js`, `-go` and `-dotnet`.

What a green job establishes: that these seven tests, run by the official runner at that commit, passed on that SDK's
verifier at that commit and caught the five broken agents. What it does not: that the tests are part of ACTS, that an
SDK without a job here passes them, or anything about the cards whose bytes depend on how section 8.4.1 is read. The
Java and Rust SDKs have no verifier and no job here.
