# Keys of signed Agent Cards, with their days

An Agent Card can be signed. The signature names a key by an address, and it can be checked as long as that address serves
the key. When the host changes its key, moves or closes, a card that somebody kept can no longer be checked. Nor can
anybody say whether the key had ever been the host's.

So the public keys are written down once a week, with the day. Who kept a card can ask later:

```
python3 card_keys.py check card.json https://agent.example/.well-known/agent-card.json --at 2027-01-05T00:00:00Z
```

```
ok    served_then  the signature holds with key <RFC 7638 thumbprint> (bytes as python, js, go, dotnet signs them)
```

Offline, from `log/`. Python 3.9 or later and the package `cryptography`. The four names are the official SDKs: they do not
sign the same bytes for every card ([common_form](../common_form)), so the line says under whose bytes the signature holds.

| Answer | Meaning |
|---|---|
| `served_then` (exit 0) | The look before that time found the key, and so did the look after it, and one of the two is at most eight days away (`--window-days`). When there was no later look, the last one is at most eight days old. |
| `changed_around_then` | The look before found the key and the look after it did not. |
| `nobody_looked` | The looks before and after both found the key, and both are more than eight days away. |
| `served_later` | Only looks after that time found the key. |
| `served_before` | The key was gone at a look before that time, or the last look is too old to say. |

An address that did not answer says nothing: a key is counted as gone only when an address that had served it answers
without it. And a key set can hold keys that sign other things. A key answers for a card only when some look found the card
of that address signed with it.

`card_keys.py keys ADDRESS` lists the keys on file for a card, with the days.

## Where the keys come from

From the weekly [count of Agent Cards](../common_form/README.md#on-cards-that-people-serve): the cards of a public registry
and of two published lists of addresses. That job already fetches the key a signature names, to see whether the signature
fits. No host is asked for anything more, and none more than once a week.

The same job runs the code of four SDKs afterwards. That code runs as a user of its own
([`sdk_stage.sh`](../common_form/sdk_stage.sh)): it is set up with the network and without a card in reach, asked with the
cards, without a network and without the sockets of the host's services, and cannot see the runner's processes, files or tokens. The look is written down before, and it is
kept only when it is the same after. What that user can reach is measured on a GitHub runner by
[`tsunagi-sdk-user.yml`](../../../.github/workflows/tsunagi-sdk-user.yml).

A look is one file, `log/<day>.json`, stamped with OpenTimestamps (`<day>.json.ots`). It holds, for each signed card:

* the SHA-256 of the card's address, and of the card's bytes. The address itself is not written down. Whoever has the card
  has the address. The registry and the lists are public, so this keeps names out of the file, and does not hide them.
* the public members of each key that the addresses in the signature served, and which of these addresses served it.
  Whatever else a host serves in its key set is left out, a private member first of all.
* under whose bytes the signature on the card held with that key.

It also says how many signed cards were not read (`cards_not_read`), and why: `failed`, this program could not read them;
`no_time`, their signatures would take more than a minute to check, or those of the week more than fifteen; `no_room`, the cards of
the week need more than 12 MiB. The ones with the most to check, and the biggest, are the first to be left out. When more
failed than were read, no look is written and the job is red. A key with a member of more than 2,048 characters (RSA over 12,288
bits), or an RSA key with an exponent over 64 bits, is not written down.

The first look is the first weekly run after this was added.

If you serve a card and do not want its keys here, open an issue. The digest of your address goes into
[`LEAVE_OUT.json`](LEAVE_OUT.json), and no later look writes it down.

## What it does not show

* Who holds the private key, or that it was not copied.
* Anything about a day between two looks. A key that came and went within a week is not seen.
* Why a key is gone. A host may replace it, withdraw it, or make a mistake.
* That the host is who its card says it is.
* Independence. One project looks, from GitHub's runners. `look` works on any folder that `census.py fetch` made, so
  somebody else can keep a second log, and two logs can be compared file by file.

A related log in the HORIZON SHIELD repository does the same once a day for the
[witnesses of its ledger](https://github.com/ogasurfproject-jpg/horizon-shield/tree/main/workers/hs-ledger/nenrin/witness-keys-v0)
and for [Google, Microsoft Entra and GitHub Actions](https://github.com/ogasurfproject-jpg/horizon-shield/tree/main/workers/hs-ledger/nenrin/issuer-keys-v0).

Tests, offline: `python3 card_keys_test.py`, 43 checks, and `card_keys_attack_test.py` (14),
`card_keys_attack2_test.py` (9) and `card_keys_attack3_test.py` (4), attempts to get a wrong answer or a wrong file into the log, written by somebody who
did not write the program.
