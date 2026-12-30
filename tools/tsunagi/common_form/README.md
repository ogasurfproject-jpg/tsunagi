# Common form: an Agent Card that every reading of section 8.4.1 signs the same way

The official A2A SDKs do not agree on the bytes a card signature covers
([a2aproject/A2A#2122](https://github.com/a2aproject/A2A/issues/2122)). They differ on three things: a member the
specification does not define, an empty or default value, and an absent REQUIRED field. Whichever way that is settled,
someone's signed cards stop verifying somewhere.

A signer does not have to wait for it. A card that holds none of those three things gives a reader nothing to decide, so
every reading gives the same bytes. We call that common form. The signed bytes of such a card are the RFC 8785 form of the
card itself without `signatures`. Any JCS library and any JWS library can check it, with no schema and no A2A SDK, and
every member of the card is covered.

    python3 common_form.py CARD.json            # before signing: common form, or each reason with its place
    python3 common_form.py --write CARD.json    # the card written in common form, for you to sign
    python3 common_form.py --bytes CARD.json    # the bytes to sign
    python3 common_form.py --guard CARD.json    # on a card received, before the SDK's verifier is asked
    node common_form.mjs CARD.json              # the same answers

Both programs are one file each, need nothing installed beyond Python 3.9 or Node 20, and never use the network. The
JavaScript one also runs in a browser. Neither changes the file it reads.

In a browser, with nothing to install: <https://ogasurfproject-jpg.github.io/tsunagi/agent-card/>. Paste a card, and the
page names each place, writes the card in common form and shows the bytes to sign. It holds `common_form.mjs` byte for
byte and makes no request of its own. Every text of the card is marked so that a browser that translates pages leaves it
out. Downloaded as one file, it works with the network off.

## Writing a card in common form

    python3 common_form.py --write CARD.json > new-card.json                     # names each change on standard error
    python3 common_form.py --write --drop-undefined CARD.json > new-card.json    # also without members 1.0 does not define

The card that comes out is in common form. Sign that one: `signatures` are left out, because they cover other bytes. The
members keep their order. What is left out says nothing under A2A 1.0: `null`, an empty value, or `false` where absence
already means false, each in a field that may be absent. An empty `capabilities` becomes `{"streaming": false}`, which says
the same to a client.

It never takes an entry out of a list or a map, so every skill, interface, scheme and requirement of the card is still
there. It leaves the `params` of an extension alone, because they are the author's own. Where only the author can decide,
it writes no card, names the place and ends with 1: a REQUIRED field that is empty or missing, an empty entry, a value of a
wrong type.

A member that A2A 1.0 does not define stops it too, until `--drop-undefined` says that such members may go. Clients of
A2A 0.3 may read some of them, so a card that has to serve both versions from one file cannot be written this way.

Even then it does not take out `security`, the 0.3 name, while there is no `securityRequirements` beside it: that would
sign away what the card asks of a caller. It stops and names the place, for you to write the requirement in its 1.0 form.
The same holds for `supportsAuthenticatedExtendedCard` and `capabilities.extendedAgentCard`.

## In your own CI

One step in a GitHub workflow checks your cards, for example before you sign them:

    - uses: ogasurfproject-jpg/tsunagi/tools/tsunagi/common_form@FULL_COMMIT_SHA
      with:
        card: .well-known/agent-card.json   # one path a line
        guard: false                         # true to check signed cards received

The step is green when every card is in common form. It is red with each reason and its place, as an annotation and in
the job summary, when one is not, and red as unreadable when a file cannot be read or is not one JSON object in UTF-8 of
at most 1 MiB. It runs `common_form.py`, or `common_form.mjs` on a runner without Python 3.9 (`program: auto`, `python`
or `node`), calls no other action, needs no token and no secret, uses no network and changes no file. Its outputs are
`result` and `report`, a JSON file with every reason. Pin it to a full commit sha of this repository.

## What the check asks of a card

| Reason | What it means | What to do |
|---|---|---|
| `undefined` | A2A 1.0 does not define this member here | write it as 1.0 does, move it into the `params` of an extension, or drop it |
| `empty` | an empty string, list or object, or null, anywhere | leave the member out, or give it a value |
| `default` | `false` in `required` or `pkceRequired`, where absence already means false | leave it out |
| `absent` | a REQUIRED field is missing | add it |
| `type`, `one-of` | not the type the specification gives, or not exactly one scheme or flow | correct it |
| `duplicate`, `text`, `name`, `number`, `depth` | JSON that readers do not all read alike | correct it |
| `size` | only from `--write`: the card it would write is larger than the 1 MiB these programs read | make the card smaller |

`"capabilities": {}` is empty. `"capabilities": {"streaming": false}` says the same to a client and is not.

With `--guard` the signature entries are checked too: `protected` and `signature` only, and a protected header with `alg`
ES256, `kid` and `typ`, which is what all the SDKs measured here accept.

## What it gives, and what it does not

- For a signer: one signature that does not depend on how the open question is settled.
- For a verifier: run the guard first and refuse what it refuses. On the cards it passes, a valid signature covers every
  member. Without it, some SDKs accept a card to which a member they leave out was added after signing.
- Not every card can be written this way. A security requirement without scopes holds an empty list, and a card that also
  carries the 0.3 fields holds undefined members. Such a card can carry one signature per distinct byte string, at most
  one per reading. Then each SDK finds one it accepts, but the members some of them leave out stay uncovered there.
- It says nothing about who holds the key, or whether what the card says is true.
- It is written for the fields of A2A 1.0. A field added later is undefined to this version of the check.
- Restricting input so that all readers agree is an old idea. RFC 7493 (I-JSON) does it for JSON itself.

## How it is tested

`common_form_test.py` (offline, in the workflow `tsunagi-common-form`):

- Random well-typed cards. A card is in common form exactly when a reading that answers each open question at each place at
  random is never asked one. Then every such reading and the functions of all five SDK versions (`readings.py`) give the
  card's own RFC 8785 bytes.
- The two programs give the same reasons in the same order, the same bytes and the same written cards, on those cards and on
  the same texts broken at random.
- What `--write` gives is in common form, and it is the card it was given without the members it names. Each of those said
  nothing, or was undefined and that was asked for. Whatever it leaves to the author is something it may not leave out.
  No requirement is lost that the card states only under its 0.3 name.

`action_test.py` (offline; the workflow `tsunagi-common-form-action` runs it on Linux and Windows runners, with Python and
with Node, and it runs on macOS before each release) gives the action a card in common form, a card for each reason,
signed and unsigned cards for the guard, cards that cannot be read or are one byte too large, several cards at once, a
folder named with spaces and Japanese, and member names that try to write workflow commands. Every answer is written out
in the test, and no text from a card may become a line of its own in the step's log.

`page/page_test.mjs` (in the workflow `tsunagi-page`) opens the page in Chrome with nothing else installed. On random cards
and files, some broken and some with names that are markup, what the page shows is what `common_form.mjs` answers in Node.
The page makes no request, and its policy refuses one, an image and any other script. `page/build.py --check` says whether
`page/index.html` is what the checkout builds.

`packages/build.py` builds the packages a2a-common-form for PyPI and npm from `common_form.py` and `common_form.mjs` of
the commit checked out, byte for byte, and `packages/check.py` (in the workflow `tsunagi-common-form-packages`) installs
them without an index or a registry and compares their answers on every card with those of the two files themselves.
Publishing is a separate step, from a tag, by the maintainer.

`measure.py` (in GitHub Actions only) asks the SDKs themselves. `make_cards.py` makes 644 cards from 40 in common form:
signed, written differently, changed after signing, and signed once per reading. `prediction.json` holds what the guard
says and what each SDK is expected to answer. It was committed before any SDK was asked about these cards. The SDKs are
a2a-python, a2a-js, a2a-go and a2a-dotnet at the commits in `measure.py`, and a2a-python with the change proposed in
[a2aproject/a2a-python#1615](https://github.com/a2aproject/a2a-python/pull/1615). The job is red when one answer differs.

The cards were made for this purpose, so the counts are not rates of anything in use. The test key is published and
protects nothing.

## On cards that people serve

`census.py` asks the same question of real cards: how many could carry one signature that all four official SDKs accept,
whatever the signer does? It fetches every card a public registry lists, once, and keeps the ones written for 1.0. For
each it works out the bytes every SDK would have signed, makes one copy per distinct byte string, signed by the test key,
and asks the SDKs about every copy. Where each SDK admits one copy and no copy is admitted by all four, no single signature
on that card can be. The signatures the cards came with are checked against the same bytes, with the key their header names.

The workflow `tsunagi-card-census` runs it every Monday at 22:41 UTC, with the SDKs at the commits in `measure.py`, and
under each heading the summary says in one line which counts moved since the previous week, whether the frame is the
same, and whether an SDK's commit moved. No card is fetched twice in six days, whoever starts the run, and only this
repository's own runs are believed about it; a pull request runs the offline test alone. A week when the registry cannot
be read is written as not counted. Its summary and its artifact hold counts and the sha256 of the whole frame, never a
name, an address or a card. `census_test.py` tries it offline on a small registry made for the purpose. The public keys that
the signed cards name are kept apart, week by week, under the SHA-256 of a card's address ([card_keys](../card_keys)).

The SDKs' code does not run as the runner's own user. `sdk_stage.sh` makes a user without rights, sets each SDK up as that
user with the network and with no card in reach, then hands it the copies and asks it without any network, and takes back one
file of answers in one form (`answers_in.py`). `tsunagi-sdk-user.yml` measures on a runner what that user can reach.

The same counts are made each week on the fixed lists of addresses in `fixed_lists.json`, beside the registry's: for now
the lists that kuangmi-bit published for their censuses of 2026-12-21 (812 addresses) and 2026-12-28 (690, of which 687 are
on the first list too) ([a2aproject/A2A#2122](https://github.com/a2aproject/A2A/issues/2122)). A list is not copied here. It is fetched at a
fixed revision and counted only when its sha256 is the one named; every address is fetched once, whichever part lists
it, and each part is counted on its own. The addresses of a fixed list do not move, so its line on the previous week
shows what the cards did. Under it the summary sets the counts the list's makers published for that day beside the
same cuts here, and each side counts by its own rule.

- A registry is not the whole of the cards in use, and a card listed there need not be in use.
- The summary also says for how many of the cards `--write` gives one in common form, with and without `--drop-undefined`,
  and how many ask for security only under its 0.3 name, which the 1.0 specification does not define.
- The counts say what the cards allow, not why they were written so. Cards that serve clients of versions 0.3 and 1.0 from
  one file carry the old members on purpose, and some servers of the official SDKs add them after the card is signed
  ([a2aproject/a2a-python#1698](https://github.com/a2aproject/a2a-python/issues/1698)).
- kuangmi-bit counted the members of these cards first
  ([a2aproject/A2A#2122](https://github.com/a2aproject/A2A/issues/2122)). This is a second count, by another program on
  another day, and it adds the answers of the SDKs.
