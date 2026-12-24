# a2a-common-form

An independent tool, not part of the A2A project or its SDKs.

It checks whether an A2A 1.0 Agent Card is in common form: written so that every reading of section 8.4.1 of the A2A
specification gives the same signed bytes. The official SDKs do not agree on those bytes today
([a2aproject/A2A#2122](https://github.com/a2aproject/A2A/issues/2122)). A card in common form gives them nothing to
disagree about, and its signed bytes are the RFC 8785 form of the card itself without `signatures`.

    pip install a2a-common-form              # or: npm install a2a-common-form
    a2a-common-form CARD.json                # exit 0: common form; 1: not, with each reason and its place; 2: unreadable
    a2a-common-form --write CARD.json        # the card written in common form, to be signed; every change is named
    a2a-common-form --bytes CARD.json        # the bytes to sign, for a card in common form
    a2a-common-form --guard CARD.json        # a signed card received, before an SDK's verifier is asked

To try it on a card without installing anything: <https://ogasurfproject-jpg.github.io/tsunagi/agent-card/>. The page runs
the same program, and nothing leaves it.

From code, on the card's bytes as received:

    import common_form                                   # Python 3.9 or later
    common_form.findings(raw)    # [(place, reason)], empty for common form
    common_form.covered(raw)     # the signed bytes
    common_form.written(raw)     # (the card written in common form or None, what was changed, what only you can settle)

    import { findings, covered, written } from 'a2a-common-form'; // Node 20 or later, raw a Uint8Array

No dependency, no network, and the file is never changed: `--write` puts the new card on standard output. It leaves out
only what says nothing under A2A 1.0, never an entry of a list or a map, and members that 1.0 does not define only with
`--drop-undefined`, because clients of A2A 0.3 may read them. Where only the author can decide, as for a security
requirement stated under its 0.3 name alone, it writes no card and names the place. In GitHub Actions the check is one step:
`uses: ogasurfproject-jpg/tsunagi/tools/tsunagi/common_form@<commit>`.

## What it does not say

It says nothing about who holds the key, or whether what the card says is true. A card that carries the A2A 0.3 fields,
or a security requirement without scopes, cannot be in common form. It is written for the fields of A2A 1.0.

## Where it comes from

The package carries `common_form.py` and `common_form.mjs` from
[ogasurfproject-jpg/tsunagi](https://github.com/ogasurfproject-jpg/tsunagi/tree/main/tools/tsunagi/common_form)
unchanged, with the reasons, the tests and how the official SDKs were asked. `VENDORED.json` names the commit and the
SHA-256 of every file copied. MIT License.
