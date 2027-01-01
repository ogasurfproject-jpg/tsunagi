# Implementations, as the TSUNAGI board last ran them

For specification authors. One section per corpus, with every implementation the board ran against it and a block of plain text you can paste into an Implementation Status section of an Internet-Draft (RFC 7942) or a Test Cases section of an EIP. Everything here is read from one board run, named below; nothing is added by hand.

- Board run: measured 2027-01-01T19:02:43Z, board_sha256 `1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6` (written inside board.json: the sha256 of the rest of the board in canonical JSON, not the sha256 of the file)
- Cases as in this repository at commit `3b184478c8c9aec9c17f465e373fa36f0994c432`
- This report: implementation_report.json, report_sha256 `ef2b8aa9fc3b9ea9e6d6afc909eecf1bf5885e3e0e510d0f6f3f7f098bd58b7c`
- Rows: 192, of which 191 reproduced every case and 0 did not run; outside authors: AgentAvow, AgentNOMOS, Poke-nushi (VATE maintainer), a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK), action-state-group, agentrust-io, astrogilda, Probity AI, babyblueviper1, diggertydog, kuangmi-bit, luiksksk, pipavlo82, robertcprice, zambodotdev

What a row establishes: that this code, at this commit, reproduced these cases on that run, scored as the row says. What it does not: that the cases cover the specification, that the code is correct elsewhere, or that the specification is right. A failing row, or one that did not run, is listed as it is.

Regenerate from any board.json:

    python3 tools/tsunagi/implementation_report.py --board ops/tsunagi/board.json \
        --implementations tools/tsunagi/implementations.json --out /tmp/report

| corpus | cases | implementations | outside this project | every row reproduced |
|---|---|---|---|---|
| nenrin-interop-v0 | 5 | 5 | babyblueviper1, kuangmi-bit | yes |
| nenrin-interop-v0.1 | 13 | 5 | babyblueviper1, kuangmi-bit | yes |
| nenrin-interop-v0.2-edge | 36 | 5 | babyblueviper1, kuangmi-bit | yes |
| nenrin-interop-v0.2-action-presence | 9 | 5 | astrogilda, Probity AI, kuangmi-bit | yes |
| nenrin-interop-v0.3-survivors | 9 | 4 | babyblueviper1 | yes |
| nenrin-interop-v0.3-own-proto | 7 | 4 | babyblueviper1 | yes |
| nenrin-conformance-v0-pinned | 45 | 3 | none | yes |
| nenrin-conformance-v0-pinned-s28 | 27 | 3 | none | yes |
| nenrin-conformance-v0-strict-1 | 26 | 3 | none | yes |
| nenrin-interop-v0.4-second-kill | 9 | 3 | none | yes |
| nenrin-trace-intake-v0 | 28 | 5 | luiksksk | yes |
| nenrin-trace-bind-v0 | 28 | 3 | none | yes |
| nenrin-trace-span-v0 | 16 | 3 | none | yes |
| musubi-approval-v2 | 9 | 2 | babyblueviper1 | yes |
| a2a-card-sign-v01/s3-unknown-fields (unknown-retain) | 13 | 1 | astrogilda, Probity AI | yes |
| a2a-card-sign-v01/s4-dual-name | 5 | 1 | astrogilda, Probity AI | yes |
| a2a-card-sign-v01/s0-control | [5, 10, 11] | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| a2a-card-sign-v01/s3-unknown-fields | 13 | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| a2a-card-sign-v01/s3-unknown-isolated | 4 | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| a2a-card-sign-v01/s1-default-valued | 10 | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| a2a-card-sign-v01/s2-absent-required | 11 | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| a2a-card-sign-v01/s5-rule1-seven-inputs | 20 | 4 | a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk), a2aproject (the official A2A Python SDK) | yes |
| vate-nenrin-s3-crosswalk-v0 | 3 | 1 | Poke-nushi (VATE maintainer) | yes |
| erc8404-rvr-canonical-json-v0 | 38 | 3 | pipavlo82 | yes |
| erc8404-v4-lab-v0 | 109 | 3 | pipavlo82 | yes |
| x402-delivered-resource-v0 | 12 | 2 | babyblueviper1 | yes |
| x402-delivered-resource-v1 | 14 | 2 | babyblueviper1 | yes |
| order-lost-ack-v0 | 10 | 2 | none | yes |
| order-second-approval-v0 | 8 | 2 | none | yes |
| order-same-key-v0 | 56 | 2 | none | yes |
| order-forgotten-key-v0 | 26 | 2 | none | yes |
| order-second-answer-v0 | 105 | 2 | none | yes |
| order-withdrawn-v0 | 108 | 2 | none | yes |
| order-late-arrival-v0 | 41 | 2 | none | yes |
| order-record-holder-v0 | 22 | 2 | none | yes |
| order-second-ticket-v0 | 46 | 2 | none | yes |
| order-one-night-v0 | 46 | 2 | none | yes |
| order-open-payment-v0 | 60 | 2 | none | yes |
| order-one-transfer-v0 | 54 | 2 | none | yes |
| order-one-transfer-v1 | 78 | 2 | none | yes |
| ai-catalog-trust-v0/endorsement | 129 | 2 | none | yes |
| ai-catalog-trust-v0/extensions | 12 | 2 | none | yes |
| ai-catalog-trust-v0/catalog | 12 | 2 | none | yes |
| check-payment-v0 | 7 | 2 | babyblueviper1 | yes |
| check-payment-v1 | 9 | 2 | babyblueviper1 | yes |
| a2a-task-evidence-canon-v0/reference | 7 | 1 | none | yes |
| a2a-task-evidence-canon-v0/rfc8785 | 7 | 2 | action-state-group | yes |
| a2a-task-evidence-canon-v0/codepoint-ascii-integer | 7 | 3 | zambodotdev | yes |
| canon-key-order-v0 | 18 | 2 | none | yes |
| trace-anchor-inclusion-v1 | 27 | 3 | agentrust-io | yes |
| trace-canonicalization-v1 | 4 | 3 | agentrust-io | yes |
| trace-policy-resolution-v1 | 13 | 2 | agentrust-io | yes |
| trace-registry-verifier-v1/batch_inclusion | 16 | 2 | agentrust-io | yes |
| trace-registry-verifier-v1/producer_signature | 4 | 2 | agentrust-io | yes |
| trace-registry-verifier-v1/mmr_inclusion | 3 | 2 | agentrust-io | yes |
| trace-registry-verifier-v1/mmr_consistency | 2 | 2 | agentrust-io | yes |
| trace-registry-verifier-v1/checkpoint_signature | 3 | 2 | agentrust-io | yes |
| nenrin-cll-proofs-v1/mmr_inclusion | 14 | 2 | agentrust-io | yes |
| nenrin-cll-proofs-v1/mmr_consistency | 12 | 2 | agentrust-io | yes |
| cll-03-signature-v1 | 26 | 1 | none | yes |
| cll-checkpoint-conformance-pre03-v1/ed25519-raw | 54 | 1 | none | yes |
| cll-checkpoint-conformance-pre03-v1/ed25519-cose | 14 | 1 | none | yes |
| cll-checkpoint-conformance-pre03-v1/receipt | 90 | 1 | none | yes |
| cll-checkpoint-conformance-pre03-v1/outcome | 537 | 1 | none | yes |
| cll-03-signature-v2 | 31 | 1 | none | yes |
| cll-checkpoint-conformance-06-v1/ed25519-cose | 14 | 1 | none | yes |
| cll-checkpoint-conformance-06-v1/receipt | 95 | 1 | none | yes |
| cll-checkpoint-conformance-06-v1/outcome | 1017 | 1 | none | yes |
| cll-checkpoint-conformance-06-v1/encoding | 62 | 1 | none | yes |
| mhw-0-b8868ae | 10 | 2 | babyblueviper1 | yes |
| verdict-record-03-a867a23 | 91 | 2 | diggertydog | **no** |
| verdict-record-05-blind-61c4828 | 72 | 2 | diggertydog | yes |
| nomos-trust-chain-verifier/test-vectors (the author's own) | 12 | 1 | AgentNOMOS | yes |
| nosai-kvrm-receiptos-v1-1691f0d0 | 3 | 2 | pipavlo82 | yes |
| nosai-kvrm-n3-rule5-draft2-5e3d8de1 | 6 | 2 | none | yes |
| nosai-agentavow-2026-12-reveal | 6 | 2 | AgentAvow | yes |
| nosai-kvrm-reference-v1-5a0ac2b2 | 3 | 2 | robertcprice | yes |

## nenrin-interop-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 5 of 5 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 5 of 5 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 5 of 5 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the implementation | 5 of 5 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the board | 5 of 5 |
| babyblueviper1-nenrin-cleanroom | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 5 of 5 |

Text to paste:

```text
Implementations of nenrin-interop-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

5 implementations ran against the 5 cases, and all 5 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by babyblueviper1 and kuangmi-bit.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

o  kuangmi-bit-nenrin-independent-verifiers
   Maintained by: kuangmi-bit
   Code: https://github.com/kuangmi-bit/nenrin-independent-verifiers
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation (the author's statement in the repository README)
   Tested at: commit f2c9a5dddd23205536854df17fd74eccb3d31ce1 (its default branch head that night)
   Result: all 5 cases reproduced, as the implementation reported it
   Result: all 5 cases reproduced, scored by the board

o  babyblueviper1-nenrin-cleanroom
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation or any other NENRIN verifier (the author's statement in examples/nenrin-cleanroom-verifier/README.md)
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and kuangmi-bit-nenrin-independent-verifiers: 5 of 5 cases give the same answer
   hs-nenrin-reference and babyblueviper1-nenrin-cleanroom: 5 of 5 cases give the same answer
   kuangmi-bit-nenrin-independent-verifiers and babyblueviper1-nenrin-cleanroom: 5 of 5 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 13 of 13 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 13 of 13 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 13 of 13 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the implementation | 13 of 13 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the board | 13 of 13 |
| babyblueviper1-nenrin-cleanroom | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 13 of 13 |

Text to paste:

```text
Implementations of nenrin-interop-v0.1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

5 implementations ran against the 13 cases, and all 5 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by babyblueviper1 and kuangmi-bit.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  kuangmi-bit-nenrin-independent-verifiers
   Maintained by: kuangmi-bit
   Code: https://github.com/kuangmi-bit/nenrin-independent-verifiers
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation (the author's statement in the repository README)
   Tested at: commit f2c9a5dddd23205536854df17fd74eccb3d31ce1 (its default branch head that night)
   Result: all 13 cases reproduced, as the implementation reported it
   Result: all 13 cases reproduced, scored by the board

o  babyblueviper1-nenrin-cleanroom
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation or any other NENRIN verifier (the author's statement in examples/nenrin-cleanroom-verifier/README.md)
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and kuangmi-bit-nenrin-independent-verifiers: 13 of 13 cases give the same answer
   hs-nenrin-reference and babyblueviper1-nenrin-cleanroom: 13 of 13 cases give the same answer
   kuangmi-bit-nenrin-independent-verifiers and babyblueviper1-nenrin-cleanroom: 13 of 13 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.2-edge

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 36 of 36 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 36 of 36 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 36 of 36 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the implementation | 36 of 36 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the board | 36 of 36 |
| babyblueviper1-nenrin-cleanroom | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 36 of 36 |

Text to paste:

```text
Implementations of nenrin-interop-v0.2-edge, as the TSUNAGI board ran them on 2027-01-01 (UTC)

5 implementations ran against the 36 cases, and all 5 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by babyblueviper1 and kuangmi-bit.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 36 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 36 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 36 cases reproduced, scored by the board

o  kuangmi-bit-nenrin-independent-verifiers
   Maintained by: kuangmi-bit
   Code: https://github.com/kuangmi-bit/nenrin-independent-verifiers
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation (the author's statement in the repository README)
   Tested at: commit f2c9a5dddd23205536854df17fd74eccb3d31ce1 (its default branch head that night)
   Result: all 36 cases reproduced, as the implementation reported it
   Result: all 36 cases reproduced, scored by the board

o  babyblueviper1-nenrin-cleanroom
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation or any other NENRIN verifier (the author's statement in examples/nenrin-cleanroom-verifier/README.md)
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 36 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and kuangmi-bit-nenrin-independent-verifiers: 36 of 36 cases give the same answer
   hs-nenrin-go and kuangmi-bit-nenrin-independent-verifiers: 36 of 36 cases give the same answer
   hs-nenrin-reference and babyblueviper1-nenrin-cleanroom: 36 of 36 cases give the same answer
   kuangmi-bit-nenrin-independent-verifiers and babyblueviper1-nenrin-cleanroom: 36 of 36 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.2-action-presence

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 9 of 9 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the implementation | 9 of 9 |
| kuangmi-bit-nenrin-independent-verifiers | kuangmi-bit | Python | MIT | `f2c9a5dddd23` | the board | 9 of 9 |
| agent-evidence-atlas-action-presence | astrogilda, Probity AI | Python | Apache-2.0 | `495aab8005f7` | the board | 9 of 9 |

Text to paste:

```text
Implementations of nenrin-interop-v0.2-action-presence, as the TSUNAGI board ran them on 2027-01-01 (UTC)

5 implementations ran against the 9 cases, and all 5 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by astrogilda, Probity AI and kuangmi-bit.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  kuangmi-bit-nenrin-independent-verifiers
   Maintained by: kuangmi-bit
   Code: https://github.com/kuangmi-bit/nenrin-independent-verifiers
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation (the author's statement in the repository README)
   Tested at: commit f2c9a5dddd23205536854df17fd74eccb3d31ce1 (its default branch head that night)
   Result: all 9 cases reproduced, as the implementation reported it
   Result: all 9 cases reproduced, scored by the board

o  agent-evidence-atlas-action-presence
   Maintained by: astrogilda, Probity AI
   Code: https://github.com/probityai/agent-evidence-atlas
   Language: Python; licence Apache-2.0
   Tested at: commit 495aab8005f7506f115c791e612785f8b98a071c (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and kuangmi-bit-nenrin-independent-verifiers: 9 of 9 cases give the same answer
   hs-nenrin-go and kuangmi-bit-nenrin-independent-verifiers: 9 of 9 cases give the same answer
   hs-nenrin-reference and agent-evidence-atlas-action-presence: 9 of 9 cases give the same answer
   kuangmi-bit-nenrin-independent-verifiers and agent-evidence-atlas-action-presence: 9 of 9 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.3-survivors

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 9 of 9 |
| babyblueviper1-nenrin-cleanroom | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 9 of 9 |

Text to paste:

```text
Implementations of nenrin-interop-v0.3-survivors, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 9 cases, and all 4 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  babyblueviper1-nenrin-cleanroom
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation or any other NENRIN verifier (the author's statement in examples/nenrin-cleanroom-verifier/README.md)
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and babyblueviper1-nenrin-cleanroom: 9 of 9 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.3-own-proto

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 7 of 7 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 7 of 7 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 7 of 7 |
| babyblueviper1-nenrin-cleanroom | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 7 of 7 |

Text to paste:

```text
Implementations of nenrin-interop-v0.3-own-proto, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 7 cases, and all 4 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  babyblueviper1-nenrin-cleanroom
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Written from: VERIFIER.md alone, without reading the reference implementation or any other NENRIN verifier (the author's statement in examples/nenrin-cleanroom-verifier/README.md)
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and babyblueviper1-nenrin-cleanroom: 7 of 7 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-conformance-v0-pinned

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 45 of 45 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 45 of 45 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 45 of 45 |

Text to paste:

```text
Implementations of nenrin-conformance-v0-pinned, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 45 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 45 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 45 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 45 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-conformance-v0-pinned-s28

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 27 of 27 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 27 of 27 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 27 of 27 |

Text to paste:

```text
Implementations of nenrin-conformance-v0-pinned-s28, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 27 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-conformance-v0-strict-1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 26 of 26 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 26 of 26 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 26 of 26 |

Text to paste:

```text
Implementations of nenrin-conformance-v0-strict-1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 26 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-interop-v0.4-second-kill

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 9 of 9 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 9 of 9 |

Text to paste:

```text
Implementations of nenrin-interop-v0.4-second-kill, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 9 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-trace-intake-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 28 of 28 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 28 of 28 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 28 of 28 |
| hs-ledger-trace-pin | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 28 of 28 |
| luiksksk-nenrin-trace-intake-cleanroom | luiksksk | JavaScript | MIT | `0016e8e4bb22` | the board | 28 of 28 |

Text to paste:

```text
Implementations of nenrin-trace-intake-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

5 implementations ran against the 28 cases, and all 5 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by luiksksk.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  hs-ledger-trace-pin
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  luiksksk-nenrin-trace-intake-cleanroom
   Maintained by: luiksksk
   Code: https://github.com/luiksksk/nenrin-trace-intake-cleanroom
   Language: JavaScript; licence MIT
   Written from: workers/hs-ledger/nenrin/trace-bind-v0/SPEC.md section 2 alone; no existing JS, Python, or Go verifier consulted
   Tested at: commit 0016e8e4bb226788e124c70f2a07796a9f503712 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-nenrin-reference and luiksksk-nenrin-trace-intake-cleanroom: 28 of 28 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-trace-bind-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 28 of 28 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 28 of 28 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 28 of 28 |

Text to paste:

```text
Implementations of nenrin-trace-bind-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 28 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 28 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-trace-span-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-nenrin-reference | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 16 of 16 |
| hs-nenrin-go | ogasurfproject-jpg (this project) | Go |  | `3b184478c8c9` | the board | 16 of 16 |
| hs-nenrin-pypi | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 16 of 16 |

Text to paste:

```text
Implementations of nenrin-trace-span-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 16 cases, and all 3 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-nenrin-reference
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 16 cases reproduced, scored by the board

o  hs-nenrin-go
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Go
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 16 cases reproduced, scored by the board

o  hs-nenrin-pypi
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 16 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## musubi-approval-v2

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| babyblueviper1-approval-v2 | babyblueviper1 | Python | MIT | `de47a39ce456` | the implementation | 9 of 9 |
| babyblueviper1-approval-v2 | babyblueviper1 | Python | MIT | `de47a39ce456` | the board | 9 of 9 |
| hs-settle-v1.10-approval | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the implementation | 9 of 9 |
| hs-settle-v1.10-approval | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 9 of 9 |

Text to paste:

```text
Implementations of musubi-approval-v2, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 9 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  babyblueviper1-approval-v2
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Tested at: commit de47a39ce456189af38edd0e269ab4b195e54705 (its default branch head that night)
   Result: all 9 cases reproduced, as the implementation reported it
   Result: all 9 cases reproduced, scored by the board

o  hs-settle-v1.10-approval
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, as the implementation reported it
   Result: all 9 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   babyblueviper1-approval-v2 and hs-settle-v1.10-approval: 9 of 9 cases give the same answer
   babyblueviper1-approval-v2 and hs-settle-v1.10-approval: 9 of 9 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s3-unknown-fields (unknown-retain)

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| probity-a2a-card-readers | astrogilda, Probity AI | Python | Apache-2.0 | `23a2bb4dc2da` | the implementation | 13 of 13 |
| probity-a2a-card-readers | astrogilda, Probity AI | Python | Apache-2.0 | `23a2bb4dc2da` | the board | 13 of 13 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s3-unknown-fields (unknown-retain), as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 13 cases, and it reproduced every case.
It is maintained outside HORIZON SHIELD, by astrogilda, Probity AI.

o  probity-a2a-card-readers
   Maintained by: astrogilda, Probity AI
   Code: https://github.com/probityai/agent-evidence-vectors
   Language: Python; licence Apache-2.0
   Tested at: commit 23a2bb4dc2da4f6a3afae6a3d1bfdcd482191856 (its default branch head that night)
   Result: all 13 cases reproduced, as the implementation reported it
   Result: all 13 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s4-dual-name

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| probity-a2a-card-readers | astrogilda, Probity AI | Python | Apache-2.0 | `23a2bb4dc2da` | the implementation | 5 of 5 |
| probity-a2a-card-readers | astrogilda, Probity AI | Python | Apache-2.0 | `23a2bb4dc2da` | the board | 5 of 5 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s4-dual-name, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 5 cases, and it reproduced every case.
It is maintained outside HORIZON SHIELD, by astrogilda, Probity AI.

o  probity-a2a-card-readers
   Maintained by: astrogilda, Probity AI
   Code: https://github.com/probityai/agent-evidence-vectors
   Language: Python; licence Apache-2.0
   Tested at: commit 23a2bb4dc2da4f6a3afae6a3d1bfdcd482191856 (its default branch head that night)
   Result: all 5 cases reproduced, as the implementation reported it
   Result: all 5 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s0-control

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the implementation | 10 of 10 |
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 5 of 5 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the implementation | 11 of 11 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 5 of 5 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 5 of 5 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 5 of 5 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s0-control, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 5 / 10 / 11 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 10 cases reproduced, as the implementation reported it
   Result: all 5 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 11 cases reproduced, as the implementation reported it
   Result: all 5 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 5 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   a2aproject-a2a-python and a2aproject-a2a-dotnet: 5 of 5 cases give the same answer
   a2aproject-a2a-python and a2aproject-a2a-js: 5 of 5 cases give the same answer
   a2aproject-a2a-python and a2aproject-a2a-go: 5 of 5 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s3-unknown-fields

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 13 of 13 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 13 of 13 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 13 of 13 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 13 of 13 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s3-unknown-fields, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 13 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s3-unknown-isolated

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 4 of 4 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 4 of 4 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 4 of 4 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 4 of 4 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s3-unknown-isolated, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 4 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s1-default-valued

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 10 of 10 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 10 of 10 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 10 of 10 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 10 of 10 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s1-default-valued, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 10 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s2-absent-required

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 11 of 11 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 11 of 11 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 11 of 11 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 11 of 11 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s2-absent-required, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 11 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 11 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 11 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 11 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 11 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-card-sign-v01/s5-rule1-seven-inputs

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| a2aproject-a2a-python | a2aproject (the official A2A Python SDK) | Python | Apache-2.0 | `b2d1b4b0353f` | the board | 20 of 20 |
| a2aproject-a2a-dotnet | a2aproject (the official A2A .NET SDK) | C# | Apache-2.0 | `9f3bb4063f71` | the board | 20 of 20 |
| a2aproject-a2a-js | a2aproject (the official A2A JS SDK, @a2a-js/sdk) | TypeScript | Apache-2.0 | `5e23fb60dbd7` | the board | 20 of 20 |
| a2aproject-a2a-go | a2aproject (the official A2A Go SDK) | Go | Apache-2.0 | `2b2d7dea5a5c` | the board | 20 of 20 |

Text to paste:

```text
Implementations of a2a-card-sign-v01/s5-rule1-seven-inputs, as the TSUNAGI board ran them on 2027-01-01 (UTC)

4 implementations ran against the 20 cases, and all 4 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by a2aproject (the official A2A .NET SDK), a2aproject (the official A2A Go SDK), a2aproject (the official A2A JS SDK, @a2a-js/sdk) and a2aproject (the official A2A Python SDK).

o  a2aproject-a2a-python
   Maintained by: a2aproject (the official A2A Python SDK)
   Code: https://github.com/a2aproject/a2a-python
   Language: Python; licence Apache-2.0
   Tested at: commit b2d1b4b0353fc82be091435103a163f8a95f5344 (its default branch head that night)
   Result: all 20 cases reproduced, scored by the board

o  a2aproject-a2a-dotnet
   Maintained by: a2aproject (the official A2A .NET SDK)
   Code: https://github.com/a2aproject/a2a-dotnet
   Language: C#; licence Apache-2.0
   Tested at: commit 9f3bb4063f71c69588cad052c2ace9f11552630f (its default branch head that night)
   Result: all 20 cases reproduced, scored by the board

o  a2aproject-a2a-js
   Maintained by: a2aproject (the official A2A JS SDK, @a2a-js/sdk)
   Code: https://github.com/a2aproject/a2a-js
   Language: TypeScript; licence Apache-2.0
   Tested at: commit 5e23fb60dbd79121f54b4ede75c0ef56c2fb0a1c (its default branch head that night)
   Result: all 20 cases reproduced, scored by the board

o  a2aproject-a2a-go
   Maintained by: a2aproject (the official A2A Go SDK)
   Code: https://github.com/a2aproject/a2a-go
   Language: Go; licence Apache-2.0
   Tested at: commit 2b2d7dea5a5cd98fe2aa96848b2b7b881bb61368 (its default branch head that night)
   Result: all 20 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## vate-nenrin-s3-crosswalk-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| poke-nushi-vate-nenrin-s3-crosswalk | Poke-nushi (VATE maintainer) | Python | Apache-2.0 | `79a9f91a468b` pinned | the board | 3 of 3 (saved reports) |
| poke-nushi-vate-nenrin-s3-crosswalk | Poke-nushi (VATE maintainer) | Python | Apache-2.0 | `79a9f91a468b` pinned | the board | 3 of 3 |

Text to paste:

```text
Implementations of vate-nenrin-s3-crosswalk-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 3 cases, and it reproduced every case.
It is maintained outside HORIZON SHIELD, by Poke-nushi (VATE maintainer).

o  poke-nushi-vate-nenrin-s3-crosswalk
   Maintained by: Poke-nushi (VATE maintainer)
   Code: https://github.com/Poke-nushi/Verifiable-Agent-Trust-Envelope
   Language: Python; licence Apache-2.0
   Tested at: commit 79a9f91a468be6ef238697baafb5dfe3927a365b (pinned as agreed with its author)
   Result: all 3 cases reproduced, scored by the board, from the reports the author saved
   Result: all 3 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## erc8404-rvr-canonical-json-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-rvr-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 38 of 38 |
| pipavlo82-rvr-v0-python | pipavlo82 | Python | Apache-2.0 | `b46c9b8d08f6` pinned | the board | 38 of 38 |
| pipavlo82-rvr-v0-typescript | pipavlo82 | TypeScript (Bun 1.3.14) | Apache-2.0 | `b46c9b8d08f6` pinned | the board | 38 of 38 |

Text to paste:

```text
Implementations of erc8404-rvr-canonical-json-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 38 cases, and all 3 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by pipavlo82.

o  hs-rvr-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the text of ERC-8404 (ethereum/ERCs 1924c292 on 2026-12-01, followed to 9952d15e on 2026-12-02), without its reference code
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 38 cases reproduced, scored by the board

o  pipavlo82-rvr-v0-python
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/recomputable-verification-receipts
   Language: Python; licence Apache-2.0
   Tested at: commit b46c9b8d08f65fb8884074a793ac4f7ae59f9fa3 (pinned as agreed with its author)
   Result: all 38 cases reproduced, scored by the board

o  pipavlo82-rvr-v0-typescript
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/recomputable-verification-receipts
   Language: TypeScript (Bun 1.3.14); licence Apache-2.0
   Tested at: commit b46c9b8d08f65fb8884074a793ac4f7ae59f9fa3 (pinned as agreed with its author)
   Result: all 38 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-rvr-reader and pipavlo82-rvr-v0-python: 38 of 38 cases give the same answer
   hs-rvr-reader and pipavlo82-rvr-v0-typescript: 38 of 38 cases give the same answer
   pipavlo82-rvr-v0-python and pipavlo82-rvr-v0-typescript: 38 of 38 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## erc8404-v4-lab-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| pipavlo82-erc8404-v4-lab-python | pipavlo82 | Python | Apache-2.0 | `20227d884145` pinned | the board | 109 of 109 |
| pipavlo82-erc8404-v4-lab-typescript | pipavlo82 | TypeScript (Bun 1.3.14) | Apache-2.0 | `20227d884145` pinned | the board | 109 of 109 |
| hs-erc8404-v4-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 109 of 109 |

Text to paste:

```text
Implementations of erc8404-v4-lab-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 109 cases, and all 3 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by pipavlo82.

o  pipavlo82-erc8404-v4-lab-python
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/recomputable-verification-receipts
   Language: Python; licence Apache-2.0
   Tested at: commit 20227d884145cae1547898bcf2c10de6406bec4f (pinned as agreed with its author)
   Result: all 109 cases reproduced, scored by the board

o  pipavlo82-erc8404-v4-lab-typescript
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/recomputable-verification-receipts
   Language: TypeScript (Bun 1.3.14); licence Apache-2.0
   Tested at: commit 20227d884145cae1547898bcf2c10de6406bec4f (pinned as agreed with its author)
   Result: all 109 cases reproduced, scored by the board

o  hs-erc8404-v4-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the text of the ERC-8404 V4 candidate (ERC8404_CANDIDATE_V4.md at pipavlo82/recomputable-verification-receipts 20227d88: the recomputation procedure, steps 1 to 10, and the report paragraph), without the lab's model code
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 109 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   pipavlo82-erc8404-v4-lab-python and pipavlo82-erc8404-v4-lab-typescript: 109 of 109 cases give the same answer
   hs-erc8404-v4-reader and pipavlo82-erc8404-v4-lab-python: 109 of 109 cases give the same answer
   hs-erc8404-v4-reader and pipavlo82-erc8404-v4-lab-typescript: 109 of 109 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## x402-delivered-resource-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-x402-receipt-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 12 of 12 |
| babyblueviper1-invinoveritas-receipt-check | babyblueviper1 | Python | Apache-2.0 | `4d8bbe2f0a7a` | the board | 12 of 12 |

Text to paste:

```text
Implementations of x402-delivered-resource-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 12 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-x402-receipt-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the receipt's five files, their README and the author's published key (babyblueviper1/invinoveritas 358ece05); it shares no code with the author's check.py
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

o  babyblueviper1-invinoveritas-receipt-check
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/invinoveritas
   Language: Python; licence Apache-2.0
   Tested at: commit 4d8bbe2f0a7a1b319590357c3cd38b5aba8d1118 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-x402-receipt-reader and babyblueviper1-invinoveritas-receipt-check: 12 of 12 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## x402-delivered-resource-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-x402-receipt-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 14 of 14 |
| babyblueviper1-invinoveritas-receipt-check | babyblueviper1 | Python | Apache-2.0 | `4d8bbe2f0a7a` | the board | 14 of 14 |

Text to paste:

```text
Implementations of x402-delivered-resource-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 14 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-x402-receipt-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the receipt's five files, their README and the author's published key (babyblueviper1/invinoveritas 358ece05); it shares no code with the author's check.py
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

o  babyblueviper1-invinoveritas-receipt-check
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/invinoveritas
   Language: Python; licence Apache-2.0
   Tested at: commit 4d8bbe2f0a7a1b319590357c3cd38b5aba8d1118 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-x402-receipt-reader and babyblueviper1-invinoveritas-receipt-check: 14 of 14 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-lost-ack-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-lost-ack-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 10 of 10 |
| hs-order-lost-ack-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 10 of 10 |

Text to paste:

```text
Implementations of order-lost-ack-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 10 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-lost-ack-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

o  hs-order-lost-ack-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-second-approval-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-second-approval-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 8 of 8 |
| hs-order-second-approval-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 8 of 8 |

Text to paste:

```text
Implementations of order-second-approval-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 8 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-second-approval-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 8 cases reproduced, scored by the board

o  hs-order-second-approval-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 8 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-same-key-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-same-key-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 56 of 56 |
| hs-order-same-key-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 56 of 56 |

Text to paste:

```text
Implementations of order-same-key-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 56 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-same-key-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 56 cases reproduced, scored by the board

o  hs-order-same-key-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 56 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-forgotten-key-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-forgotten-key-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 26 of 26 |
| hs-order-forgotten-key-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 26 of 26 |

Text to paste:

```text
Implementations of order-forgotten-key-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 26 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-forgotten-key-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

o  hs-order-forgotten-key-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-second-answer-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-second-answer-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 105 of 105 |
| hs-order-second-answer-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 105 of 105 |

Text to paste:

```text
Implementations of order-second-answer-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 105 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-second-answer-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 105 cases reproduced, scored by the board

o  hs-order-second-answer-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 105 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-withdrawn-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-withdrawn-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 108 of 108 |
| hs-order-withdrawn-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 108 of 108 |

Text to paste:

```text
Implementations of order-withdrawn-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 108 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-withdrawn-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 108 cases reproduced, scored by the board

o  hs-order-withdrawn-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 108 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-late-arrival-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-late-arrival-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 41 of 41 |
| hs-order-late-arrival-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 41 of 41 |

Text to paste:

```text
Implementations of order-late-arrival-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 41 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-late-arrival-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 41 cases reproduced, scored by the board

o  hs-order-late-arrival-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 41 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-record-holder-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-record-holder-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 22 of 22 |
| hs-order-record-holder-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 22 of 22 |

Text to paste:

```text
Implementations of order-record-holder-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 22 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-record-holder-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 22 cases reproduced, scored by the board

o  hs-order-record-holder-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 22 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-second-ticket-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-second-ticket-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 46 of 46 |
| hs-order-second-ticket-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 46 of 46 |

Text to paste:

```text
Implementations of order-second-ticket-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 46 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-second-ticket-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 46 cases reproduced, scored by the board

o  hs-order-second-ticket-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 46 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-one-night-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-one-night-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 46 of 46 |
| hs-order-one-night-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 46 of 46 |

Text to paste:

```text
Implementations of order-one-night-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 46 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-one-night-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 46 cases reproduced, scored by the board

o  hs-order-one-night-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 46 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-open-payment-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-open-payment-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 60 of 60 |
| hs-order-open-payment-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 60 of 60 |

Text to paste:

```text
Implementations of order-open-payment-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 60 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-open-payment-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 60 cases reproduced, scored by the board

o  hs-order-open-payment-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 60 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-one-transfer-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-one-transfer-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 54 of 54 |
| hs-order-one-transfer-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 54 of 54 |

Text to paste:

```text
Implementations of order-one-transfer-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 54 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-one-transfer-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 54 cases reproduced, scored by the board

o  hs-order-one-transfer-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 54 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## order-one-transfer-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-order-one-transfer-v1-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 78 of 78 |
| hs-order-one-transfer-v1-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 78 of 78 |

Text to paste:

```text
Implementations of order-one-transfer-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 78 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-order-one-transfer-v1-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 78 cases reproduced, scored by the board

o  hs-order-one-transfer-v1-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 78 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## ai-catalog-trust-v0/endorsement

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-ai-catalog-trust-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 129 of 129 |
| hs-ai-catalog-trust-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 129 of 129 |

Text to paste:

```text
Implementations of ai-catalog-trust-v0/endorsement, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 129 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-ai-catalog-trust-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 129 cases reproduced, scored by the board

o  hs-ai-catalog-trust-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 129 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## ai-catalog-trust-v0/extensions

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-ai-catalog-trust-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 12 of 12 |
| hs-ai-catalog-trust-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 12 of 12 |

Text to paste:

```text
Implementations of ai-catalog-trust-v0/extensions, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 12 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-ai-catalog-trust-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

o  hs-ai-catalog-trust-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## ai-catalog-trust-v0/catalog

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-ai-catalog-trust-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 12 of 12 |
| hs-ai-catalog-trust-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 12 of 12 |

Text to paste:

```text
Implementations of ai-catalog-trust-v0/catalog, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 12 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-ai-catalog-trust-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

o  hs-ai-catalog-trust-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## check-payment-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-x402-check-payment-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 7 of 7 |
| babyblueviper1-invinoveritas-check-payment-d860b8d | babyblueviper1 | Python | Apache-2.0 | `d860b8dc0e53` pinned | the board | 7 of 7 |

Text to paste:

```text
Implementations of check-payment-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 7 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-x402-check-payment-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the seven cases, their README and the docstring of check_payment.py (babyblueviper1/invinoveritas d860b8dc; the v1 rule from the cases' README and expected.json at b2f7257); it shares no code with the author's check_payment.py
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  babyblueviper1-invinoveritas-check-payment-d860b8d
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/invinoveritas
   Language: Python; licence Apache-2.0
   Tested at: commit d860b8dc0e539dc7c9a888e2600196a94804ad4c (pinned as agreed with its author)
   Result: all 7 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-x402-check-payment-reader and babyblueviper1-invinoveritas-check-payment-d860b8d: 7 of 7 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## check-payment-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-x402-check-payment-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 9 of 9 |
| babyblueviper1-invinoveritas-check-payment | babyblueviper1 | Python | Apache-2.0 | `4d8bbe2f0a7a` | the board | 9 of 9 |

Text to paste:

```text
Implementations of check-payment-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 9 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-x402-check-payment-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the seven cases, their README and the docstring of check_payment.py (babyblueviper1/invinoveritas d860b8dc; the v1 rule from the cases' README and expected.json at b2f7257); it shares no code with the author's check_payment.py
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

o  babyblueviper1-invinoveritas-check-payment
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/invinoveritas
   Language: Python; licence Apache-2.0
   Tested at: commit 4d8bbe2f0a7a1b319590357c3cd38b5aba8d1118 (its default branch head that night)
   Result: all 9 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-x402-check-payment-reader and babyblueviper1-invinoveritas-check-payment: 9 of 9 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-task-evidence-canon-v0/reference

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-a2a-task-evidence-canon | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 7 of 7 |

Text to paste:

```text
Implementations of a2a-task-evidence-canon-v0/reference, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 7 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-a2a-task-evidence-canon
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the reference implementation's canonical_json_digest (capsule-emit daff26e1, examples/a2a-task-evidence/evidence_extension.py) and RFC 8785 sections 3.2.2 and 3.2.3; for codepoint-ascii-integer, the rule as the author of AER-1 described it (draft-zambo-aer1-26 Section 7.1)
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-task-evidence-canon-v0/rfc8785

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-a2a-task-evidence-canon | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 7 of 7 |
| action-state-group-capsule-emit-task-evidence | action-state-group | Python | Apache-2.0 | `b7900b352339` | the board | 7 of 7 |

Text to paste:

```text
Implementations of a2a-task-evidence-canon-v0/rfc8785, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 7 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by action-state-group.

o  hs-a2a-task-evidence-canon
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the reference implementation's canonical_json_digest (capsule-emit daff26e1, examples/a2a-task-evidence/evidence_extension.py) and RFC 8785 sections 3.2.2 and 3.2.3; for codepoint-ascii-integer, the rule as the author of AER-1 described it (draft-zambo-aer1-26 Section 7.1)
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  action-state-group-capsule-emit-task-evidence
   Maintained by: action-state-group
   Code: https://github.com/action-state-group/capsule-evidence
   Language: Python; licence Apache-2.0
   Tested at: commit b7900b3523394ff87fd2860f77fe198ae358ea20 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-a2a-task-evidence-canon and action-state-group-capsule-emit-task-evidence: 7 of 7 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## a2a-task-evidence-canon-v0/codepoint-ascii-integer

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-a2a-task-evidence-canon | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 7 of 7 |
| zambodotdev-aer-1-python | zambodotdev | Python | MIT | `f4d18ff09354` | the board | 7 of 7 |
| zambodotdev-aer-1-js | zambodotdev | JavaScript | MIT | `f4d18ff09354` | the board | 7 of 7 |

Text to paste:

```text
Implementations of a2a-task-evidence-canon-v0/codepoint-ascii-integer, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 7 cases, and all 3 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by zambodotdev.

o  hs-a2a-task-evidence-canon
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the reference implementation's canonical_json_digest (capsule-emit daff26e1, examples/a2a-task-evidence/evidence_extension.py) and RFC 8785 sections 3.2.2 and 3.2.3; for codepoint-ascii-integer, the rule as the author of AER-1 described it (draft-zambo-aer1-26 Section 7.1)
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  zambodotdev-aer-1-python
   Maintained by: zambodotdev
   Code: https://github.com/zambodotdev/aer-1
   Language: Python; licence MIT
   Tested at: commit f4d18ff093542a9822120075a69701ba95021ebe (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

o  zambodotdev-aer-1-js
   Maintained by: zambodotdev
   Code: https://github.com/zambodotdev/aer-1
   Language: JavaScript; licence MIT
   Tested at: commit f4d18ff093542a9822120075a69701ba95021ebe (its default branch head that night)
   Result: all 7 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   hs-a2a-task-evidence-canon and zambodotdev-aer-1-python: 7 of 7 cases give the same answer
   zambodotdev-aer-1-python and zambodotdev-aer-1-js: 7 of 7 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## canon-key-order-v0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-canon-key-order-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 18 of 18 |
| hs-canon-key-order-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 18 of 18 |

Text to paste:

```text
Implementations of canon-key-order-v0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 18 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-canon-key-order-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: RFC 8785 (sections 3.2.2.2 and 3.2.3) alone
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 18 cases reproduced, scored by the board

o  hs-canon-key-order-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Written from: RFC 8785 (sections 3.2.2.2 and 3.2.3) alone
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 18 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-anchor-inclusion-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-tests | agentrust-io | Python | Apache-2.0 | `7910c1159095` | the board | 27 of 27 |
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 27 of 27 |
| hs-trace-anchor-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 27 of 27 |

Text to paste:

```text
Implementations of trace-anchor-inclusion-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 27 cases, and all 3 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-tests
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-spec
   Language: Python; licence Apache-2.0
   Tested at: commit 7910c1159095613f9ee804861a21f2edce0ec8cc (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

o  hs-trace-anchor-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: TRACE Registry Anchor Format v1 (agentrust-io/trace-spec, spec/registry-anchor-v1.md at e349f18f, sections 1 to 3, 5.1 and 6) and the vectors; for the registry's corpus, also the registry's docs/anchor-format.md on its two anchor-leaf constructions and the corpus's README (agentrust-io/trace-registry at 7eab4ee4), with trace-verify's verify_inclusion read beside them for the as-transmitted construction. It shares no code with trace-tests, with trace-verify or with the JavaScript cross-check beside the vectors
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 27 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-tests and hs-trace-anchor-reader: 27 of 27 cases give the same answer
   agentrust-trace-verify and hs-trace-anchor-reader: 27 of 27 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-canonicalization-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-tests | agentrust-io | Python | Apache-2.0 | `7910c1159095` | the board | 4 of 4 |
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 4 of 4 |
| hs-trace-signature-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 4 of 4 |

Text to paste:

```text
Implementations of trace-canonicalization-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

3 implementations ran against the 4 cases, and all 3 reproduced every case.
2 of them are maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-tests
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-spec
   Language: Python; licence Apache-2.0
   Tested at: commit 7910c1159095613f9ee804861a21f2edce0ec8cc (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  hs-trace-signature-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: TRACE v0.2 (agentrust-io/trace-spec, spec/trace-v0.2.md at e349f18f, section 3.2.2), RFC 8785, RFC 8032 and RFC 4648, and the TRACE registry's producer-key schema and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); it shares no code with trace-verify or trace-tests
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-tests and hs-trace-signature-reader: 4 of 4 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-policy-resolution-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-tests | agentrust-io | Python | Apache-2.0 | `7910c1159095` | the board | 13 of 13 |
| hs-trace-policy-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 13 of 13 |

Text to paste:

```text
Implementations of trace-policy-resolution-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 13 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-tests
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-spec
   Language: Python; licence Apache-2.0
   Tested at: commit 7910c1159095613f9ee804861a21f2edce0ec8cc (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

o  hs-trace-policy-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: TRACE v0.2 (agentrust-io/trace-spec, spec/trace-v0.2.md at e349f18f, section 3.3 step 5 and section 4.3), the claim schema's policy block (schema/trace-claim.json at e349f18f: the bundle_hash pattern and policy_uri of format uri), RFC 3986 for the absolute URI and its characters, and the README of the policy-resolution vectors (conformance/tests/vectors/policy-resolution/README.md at e349f18f); trace-tests' tr_pol.py was opened only after the reader gave the 13 statuses, to write the board's adapter for it, and the reader shares no code with trace-tests
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 13 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-tests and hs-trace-policy-reader: 13 of 13 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-registry-verifier-v1/batch_inclusion

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 16 of 16 |
| hs-trace-anchor-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 16 of 16 |

Text to paste:

```text
Implementations of trace-registry-verifier-v1/batch_inclusion, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 16 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 16 cases reproduced, scored by the board

o  hs-trace-anchor-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: TRACE Registry Anchor Format v1 (agentrust-io/trace-spec, spec/registry-anchor-v1.md at e349f18f, sections 1 to 3, 5.1 and 6) and the vectors; for the registry's corpus, also the registry's docs/anchor-format.md on its two anchor-leaf constructions and the corpus's README (agentrust-io/trace-registry at 7eab4ee4), with trace-verify's verify_inclusion read beside them for the as-transmitted construction. It shares no code with trace-tests, with trace-verify or with the JavaScript cross-check beside the vectors
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 16 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-anchor-reader: 16 of 16 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-registry-verifier-v1/producer_signature

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 4 of 4 |
| hs-trace-signature-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 4 of 4 |

Text to paste:

```text
Implementations of trace-registry-verifier-v1/producer_signature, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 4 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

o  hs-trace-signature-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: TRACE v0.2 (agentrust-io/trace-spec, spec/trace-v0.2.md at e349f18f, section 3.2.2), RFC 8785, RFC 8032 and RFC 4648, and the TRACE registry's producer-key schema and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); it shares no code with trace-verify or trace-tests
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 4 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-signature-reader: 4 of 4 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-registry-verifier-v1/mmr_inclusion

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 3 of 3 |
| hs-trace-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 3 of 3 |

Text to paste:

```text
Implementations of trace-registry-verifier-v1/mmr_inclusion, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 3 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

o  hs-trace-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the MMR profile (draft-bryce-cose-receipts-mmr-profile-03, now draft-ietf-scitt-receipts-mmr-profile) as draft-mih-scitt-checkpointed-local-log-02 and its known-answer vectors use it, for positions, heights, peaks, included_root, the leaf value and the interior hash; the TRACE registry's docs/mmr-checkpoint.md and schema/registry-entry.schema.json for the checkpoint and the proofs, docs/evidence/witness-2026-09-07/README.md for what the key signs (the ASCII lowercase SHA-256 hex digest of sorted-key compact JSON over nine members), and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); trace-verify's src/trace_verify/_mmr.py and _checkpoint.py were read beside them, and are the only source for two constructions the documents leave unwritten: the bagging of the peaks into one root, and how the signing body's JSON writes characters outside ASCII. It shares no code with trace-verify
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-checkpoint-reader: 3 of 3 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-registry-verifier-v1/mmr_consistency

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 2 of 2 |
| hs-trace-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 2 of 2 |

Text to paste:

```text
Implementations of trace-registry-verifier-v1/mmr_consistency, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 2 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 2 cases reproduced, scored by the board

o  hs-trace-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the MMR profile (draft-bryce-cose-receipts-mmr-profile-03, now draft-ietf-scitt-receipts-mmr-profile) as draft-mih-scitt-checkpointed-local-log-02 and its known-answer vectors use it, for positions, heights, peaks, included_root, the leaf value and the interior hash; the TRACE registry's docs/mmr-checkpoint.md and schema/registry-entry.schema.json for the checkpoint and the proofs, docs/evidence/witness-2026-09-07/README.md for what the key signs (the ASCII lowercase SHA-256 hex digest of sorted-key compact JSON over nine members), and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); trace-verify's src/trace_verify/_mmr.py and _checkpoint.py were read beside them, and are the only source for two constructions the documents leave unwritten: the bagging of the peaks into one root, and how the signing body's JSON writes characters outside ASCII. It shares no code with trace-verify
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 2 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-checkpoint-reader: 2 of 2 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## trace-registry-verifier-v1/checkpoint_signature

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 3 of 3 |
| hs-trace-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 3 of 3 |

Text to paste:

```text
Implementations of trace-registry-verifier-v1/checkpoint_signature, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 3 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

o  hs-trace-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the MMR profile (draft-bryce-cose-receipts-mmr-profile-03, now draft-ietf-scitt-receipts-mmr-profile) as draft-mih-scitt-checkpointed-local-log-02 and its known-answer vectors use it, for positions, heights, peaks, included_root, the leaf value and the interior hash; the TRACE registry's docs/mmr-checkpoint.md and schema/registry-entry.schema.json for the checkpoint and the proofs, docs/evidence/witness-2026-09-07/README.md for what the key signs (the ASCII lowercase SHA-256 hex digest of sorted-key compact JSON over nine members), and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); trace-verify's src/trace_verify/_mmr.py and _checkpoint.py were read beside them, and are the only source for two constructions the documents leave unwritten: the bagging of the peaks into one root, and how the signing body's JSON writes characters outside ASCII. It shares no code with trace-verify
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-checkpoint-reader: 3 of 3 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-cll-proofs-v1/mmr_inclusion

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 14 of 14 |
| hs-trace-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 14 of 14 |

Text to paste:

```text
Implementations of nenrin-cll-proofs-v1/mmr_inclusion, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 14 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

o  hs-trace-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the MMR profile (draft-bryce-cose-receipts-mmr-profile-03, now draft-ietf-scitt-receipts-mmr-profile) as draft-mih-scitt-checkpointed-local-log-02 and its known-answer vectors use it, for positions, heights, peaks, included_root, the leaf value and the interior hash; the TRACE registry's docs/mmr-checkpoint.md and schema/registry-entry.schema.json for the checkpoint and the proofs, docs/evidence/witness-2026-09-07/README.md for what the key signs (the ASCII lowercase SHA-256 hex digest of sorted-key compact JSON over nine members), and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); trace-verify's src/trace_verify/_mmr.py and _checkpoint.py were read beside them, and are the only source for two constructions the documents leave unwritten: the bagging of the peaks into one root, and how the signing body's JSON writes characters outside ASCII. It shares no code with trace-verify
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-checkpoint-reader: 14 of 14 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nenrin-cll-proofs-v1/mmr_consistency

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentrust-trace-verify | agentrust-io | Python | Apache-2.0 | `243b07b9ccc9` | the board | 12 of 12 |
| hs-trace-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 12 of 12 |

Text to paste:

```text
Implementations of nenrin-cll-proofs-v1/mmr_consistency, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 12 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by agentrust-io.

o  agentrust-trace-verify
   Maintained by: agentrust-io
   Code: https://github.com/agentrust-io/trace-registry
   Language: Python; licence Apache-2.0
   Tested at: commit 243b07b9ccc95372c9f1d219dbc03f5fd7500368 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

o  hs-trace-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the MMR profile (draft-bryce-cose-receipts-mmr-profile-03, now draft-ietf-scitt-receipts-mmr-profile) as draft-mih-scitt-checkpointed-local-log-02 and its known-answer vectors use it, for positions, heights, peaks, included_root, the leaf value and the interior hash; the TRACE registry's docs/mmr-checkpoint.md and schema/registry-entry.schema.json for the checkpoint and the proofs, docs/evidence/witness-2026-09-07/README.md for what the key signs (the ASCII lowercase SHA-256 hex digest of sorted-key compact JSON over nine members), and the corpus's README (agentrust-io/trace-registry at 7eab4ee4); trace-verify's src/trace_verify/_mmr.py and _checkpoint.py were read beside them, and are the only source for two constructions the documents leave unwritten: the bagging of the peaks into one root, and how the signing body's JSON writes characters outside ASCII. It shares no code with trace-verify
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 12 cases reproduced, scored by the board

Compared case by case between implementations by different people:
   agentrust-trace-verify and hs-trace-checkpoint-reader: 12 of 12 cases give the same answer

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-03-signature-v1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 26 of 26 |

Text to paste:

```text
Implementations of cll-03-signature-v1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 26 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-03, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, the MMR profile's included_root, and the README files and JSON of the two vector sets; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 26 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-pre03-v1/ed25519-raw

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 54 of 54 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-pre03-v1/ed25519-raw, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 54 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-03, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, the MMR profile's included_root, and the README files and JSON of the two vector sets; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 54 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-pre03-v1/ed25519-cose

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 14 of 14 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-pre03-v1/ed25519-cose, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 14 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-03, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, the MMR profile's included_root, and the README files and JSON of the two vector sets; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-pre03-v1/receipt

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 90 of 90 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-pre03-v1/receipt, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 90 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-03, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, the MMR profile's included_root, and the README files and JSON of the two vector sets; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 90 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-pre03-v1/outcome

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 537 of 537 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-pre03-v1/outcome, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 537 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-03, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, the MMR profile's included_root, and the README files and JSON of the two vector sets; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 537 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-03-signature-v2

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader-06 | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 31 of 31 |

Text to paste:

```text
Implementations of cll-03-signature-v2, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 31 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader-06
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-06, draft-ietf-scitt-receipts-mmr-profile-01, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, RFC 3339, and the README files and JSON of the vector sets where -06 says nothing; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 31 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-06-v1/ed25519-cose

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader-06 | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 14 of 14 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-06-v1/ed25519-cose, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 14 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader-06
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-06, draft-ietf-scitt-receipts-mmr-profile-01, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, RFC 3339, and the README files and JSON of the vector sets where -06 says nothing; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 14 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-06-v1/receipt

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader-06 | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 95 of 95 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-06-v1/receipt, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 95 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader-06
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-06, draft-ietf-scitt-receipts-mmr-profile-01, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, RFC 3339, and the README files and JSON of the vector sets where -06 says nothing; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 95 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-06-v1/outcome

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader-06 | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 1017 of 1017 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-06-v1/outcome, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 1017 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader-06
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-06, draft-ietf-scitt-receipts-mmr-profile-01, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, RFC 3339, and the README files and JSON of the vector sets where -06 says nothing; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 1017 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## cll-checkpoint-conformance-06-v1/encoding

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-cll-signed-checkpoint-reader-06 | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 62 of 62 |

Text to paste:

```text
Implementations of cll-checkpoint-conformance-06-v1/encoding, as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 62 cases, and it reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-cll-signed-checkpoint-reader-06
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft-mih-scitt-checkpointed-local-log-06, draft-ietf-scitt-receipts-mmr-profile-01, RFC 8032, RFC 8949, RFC 9052, RFC 9162, RFC 9679, RFC 9964, RFC 3339, and the README files and JSON of the vector sets where -06 says nothing; nothing was imported from the checkpointed-local-log repository and none of its code was run or read
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 62 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## mhw-0-b8868ae

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-mhw0-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 10 of 10 |
| babyblueviper1-mhw0-check | babyblueviper1 | Python | MIT | `b8868aed3866` pinned | the board | 10 of 10 |

Text to paste:

```text
Implementations of mhw-0-b8868ae, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 10 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by babyblueviper1.

o  hs-mhw0-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: draft 0: the draft's SPEC.md and vectors.json alone, before check_mhw.py was read. Draft 0.1: the 0.1 SPEC.md (which lists every fine id) and peers.json; check_mhw.py had been read by then to compare answers, and no code was taken from it
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 10 cases reproduced, scored by the board

o  babyblueviper1-mhw0-check
   Maintained by: babyblueviper1
   Code: https://github.com/babyblueviper1/preaction-governance-conformance
   Language: Python; licence MIT
   Tested at: commit b8868aed38669dd709bd286c53ad621dd60c9d11 (pinned as agreed with its author)
   Result: all 10 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## verdict-record-03-a867a23

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-vr03-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | **90 of 91, not a pass** |
| diggertydog-vrcheck | diggertydog | Python | BSD-3-Clause | `a867a23bbaf8` pinned | the board | 91 of 91 |

Text to paste:

```text
Implementations of verdict-record-03-a867a23, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 91 cases; 1 of them reproduced every case, and the others are listed below with what they reproduced.
1 of them is maintained outside HORIZON SHIELD, by diggertydog.

o  hs-vr03-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: the -03 text and lines 1-136 of the vectors' README at a867a23 (the file format, the held modules by name, the test-only formats and rules). The reference checker and the held/ modules were not read. Its answers were frozen before they were compared with the expected answers
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: 90 of 91 cases reproduced, scored by the board (not a pass)

o  diggertydog-vrcheck
   Maintained by: diggertydog
   Code: https://github.com/diggertydog/verdict-record-test-vectors
   Language: Python; licence BSD-3-Clause
   Tested at: commit a867a23bbaf88df942f6c09f7e002b7ddda5814d (pinned as agreed with its author)
   Result: all 91 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## verdict-record-05-blind-61c4828

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-vr05-reader | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 72 of 72 |
| diggertydog-vrcheck-05 | diggertydog | Python | BSD-3-Clause | `61c4828c7bb0` pinned | the board | 72 of 72 |

Text to paste:

```text
Implementations of verdict-record-05-blind-61c4828, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 72 cases, and all 2 reproduced every case.
1 of them is maintained outside HORIZON SHIELD, by diggertydog.

o  hs-vr05-reader
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Written from: Sections 1 to 7 of the posted text and the parts of the vectors' README that describe the case files, the held modules and the test-only formats and rules (tools/vr05/README.md). The reference checker was not read. The answers were fixed in public before the reveal
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 72 cases reproduced, scored by the board

o  diggertydog-vrcheck-05
   Maintained by: diggertydog
   Code: https://github.com/diggertydog/verdict-record-test-vectors
   Language: Python; licence BSD-3-Clause
   Tested at: commit 61c4828c7bb01fb58f8dbf0e609ee8732ffc96df (pinned as agreed with its author)
   Result: all 72 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nomos-trust-chain-verifier/test-vectors (the author's own)

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentnomos-nomos-trust-chain-verifier | AgentNOMOS | Python | Apache-2.0 | `237e0685dc90` pinned | the implementation | 12 of 12 |

Text to paste:

```text
Implementations of nomos-trust-chain-verifier/test-vectors (the author's own), as the TSUNAGI board ran them on 2027-01-01 (UTC)

1 implementation ran against the 12 cases, and it reproduced every case.
It is maintained outside HORIZON SHIELD, by AgentNOMOS.

o  agentnomos-nomos-trust-chain-verifier
   Maintained by: AgentNOMOS
   Code: https://github.com/AgentNOMOS/nomos-trust-chain-verifier
   Language: Python; licence Apache-2.0
   Tested at: commit 237e0685dc906a2407fa4c1c2a2b39dd680d92ce (pinned as agreed with its author)
   Result: all 12 cases reproduced, as the implementation reported it

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nosai-kvrm-receiptos-v1-1691f0d0

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| pipavlo82-receiptos-v1-control | pipavlo82 | Python and JavaScript (Node) | CC0-1.0 | `1691f0d0c8f9` pinned | the board | 3 of 3 |
| pipavlo82-receiptos-v1-current | pipavlo82 | Python and JavaScript (Node) | CC0-1.0 | `d5b4be2020e6` | the board | 3 of 3 |

Text to paste:

```text
Implementations of nosai-kvrm-receiptos-v1-1691f0d0, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 3 cases, and all 2 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by pipavlo82.

o  pipavlo82-receiptos-v1-control
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/erc8373-independent-review
   Language: Python and JavaScript (Node); licence CC0-1.0
   Tested at: commit 1691f0d0c8f945a222712d52d5bf03c1f001c54a (pinned as agreed with its author)
   Result: all 3 cases reproduced, scored by the board

o  pipavlo82-receiptos-v1-current
   Maintained by: pipavlo82
   Code: https://github.com/pipavlo82/erc8373-independent-review
   Language: Python and JavaScript (Node); licence CC0-1.0
   Tested at: commit d5b4be2020e6b8c8ed1c05e7ab6b479cf49d0077 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nosai-kvrm-n3-rule5-draft2-5e3d8de1

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| hs-n3-rule5-draft2-python | ogasurfproject-jpg (this project) | Python |  | `3b184478c8c9` | the board | 6 of 6 |
| hs-n3-rule5-draft2-js | ogasurfproject-jpg (this project) | JavaScript |  | `3b184478c8c9` | the board | 6 of 6 |

Text to paste:

```text
Implementations of nosai-kvrm-n3-rule5-draft2-5e3d8de1, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 6 cases, and all 2 reproduced every case.
All of them are maintained by HORIZON SHIELD; no outside implementation has run against these cases yet.

o  hs-n3-rule5-draft2-python
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: Python
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 6 cases reproduced, scored by the board

o  hs-n3-rule5-draft2-js
   Maintained by: ogasurfproject-jpg (HORIZON SHIELD)
   Code: https://github.com/ogasurfproject-jpg/horizon-shield (this repository)
   Language: JavaScript
   Tested at: commit 3b184478c8c9aec9c17f465e373fa36f0994c432 (its default branch head that night)
   Result: all 6 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nosai-agentavow-2026-12-reveal

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| agentavow-nosai-2026-12-control | AgentAvow | JavaScript (Node) | MIT (verify.mjs) and CC-BY-4.0 (the round's files) | `7777f60e7da6` pinned | the board | 6 of 6 |
| agentavow-nosai-2026-12-current | AgentAvow | JavaScript (Node) | MIT (verify.mjs) and CC-BY-4.0 (the round's files) | `7b00e54b9ac7` | the board | 6 of 6 |

Text to paste:

```text
Implementations of nosai-agentavow-2026-12-reveal, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 6 cases, and all 2 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by AgentAvow.

o  agentavow-nosai-2026-12-control
   Maintained by: AgentAvow
   Code: https://github.com/AgentAvow/nosai-attestation-fixtures
   Language: JavaScript (Node); licence MIT (verify.mjs) and CC-BY-4.0 (the round's files)
   Tested at: commit 7777f60e7da608598b2776216c4befbe304daa34 (pinned as agreed with its author)
   Result: all 6 cases reproduced, scored by the board

o  agentavow-nosai-2026-12-current
   Maintained by: AgentAvow
   Code: https://github.com/AgentAvow/nosai-attestation-fixtures
   Language: JavaScript (Node); licence MIT (verify.mjs) and CC-BY-4.0 (the round's files)
   Tested at: commit 7b00e54b9ac74df25be2eb0898379b77ec827b6b (its default branch head that night)
   Result: all 6 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```

## nosai-kvrm-reference-v1-5a0ac2b2

| implementation | maintained by | language | licence | commit | scored by | result |
|---|---|---|---|---|---|---|
| robertcprice-kvrm-receiptos-v1-control | robertcprice | Python | MIT | `5a0ac2b2fc1e` pinned | the board | 3 of 3 |
| robertcprice-kvrm-receiptos-v1-current | robertcprice | Python | MIT | `ba9300225cc4` | the board | 3 of 3 |

Text to paste:

```text
Implementations of nosai-kvrm-reference-v1-5a0ac2b2, as the TSUNAGI board ran them on 2027-01-01 (UTC)

2 implementations ran against the 3 cases, and all 2 reproduced every case.
All of them are maintained outside HORIZON SHIELD, by robertcprice.

o  robertcprice-kvrm-receiptos-v1-control
   Maintained by: robertcprice
   Code: https://github.com/robertcprice/KVRM
   Language: Python; licence MIT
   Tested at: commit 5a0ac2b2fc1e82c5c8115823d2ea406d3bef5981 (pinned as agreed with its author)
   Result: all 3 cases reproduced, scored by the board

o  robertcprice-kvrm-receiptos-v1-current
   Maintained by: robertcprice
   Code: https://github.com/robertcprice/KVRM
   Language: Python; licence MIT
   Tested at: commit ba9300225cc4464a81e701c5d31d13789e741e21 (its default branch head that night)
   Result: all 3 cases reproduced, scored by the board

Source: TSUNAGI, https://github.com/ogasurfproject-jpg/horizon-shield/blob/main/ops/tsunagi/IMPLEMENTATIONS.md
Board run measured 2027-01-01T19:02:43Z, board_sha256 1c1f7f5529e536d5bd576f23ce3d1fe1a95ead34776017d11c5a70b3a7dd7cb6;
cases as in ogasurfproject-jpg/horizon-shield at commit 3b184478c8c9aec9c17f465e373fa36f0994c432.
A result shows that the code at that commit reproduced these cases on that run.
It does not show that the cases cover the specification, or that the code is
correct beyond them.
```
