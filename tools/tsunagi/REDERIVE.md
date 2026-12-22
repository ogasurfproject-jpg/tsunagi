# Making a night's board again (re-derivation), and fixing each night's board to Bitcoin

The nightly board is made by this repository's own Actions. Until now a reader had to take the referee on trust: the
numbers on BOARD.md came from runs only this project started. This page describes three things that let anyone check
the referee instead:

1. the **board core**, the part of `board.json` that another run of the same commits must give again, byte for byte;
2. **tsunagi-rederive.yml**, a reusable workflow anyone can call from their own repository to make one night's board
   again and compare its core;
3. **anchors**, an OpenTimestamps proof and a Sigstore attestation of each night's board, so a past board cannot be
   replaced later without it showing.

## What this does not establish

- A re-derivation that agrees shows that a run outside this project's jobs, from the same public commits, got the same
  answers. It does not show the corpora or the referee are right. They are this repository's code, at the
  `repository_commit` the board names, and anyone can read them.
- A run in this project's own account is not independent. BOARD.md marks such runs.
- The receipt of a re-derivation is read from the Sigstore certificate of its own attestation. It shows that a GitHub
  hosted run of that repository, running this workflow at a commit of this repository, attested that result. It does
  not show who controls the repository, or that its owner is independent of anyone.
- An implementation's commit that was force pushed away, or a repository that was deleted, cannot be run again. That
  row is reported as not re-derivable, with the reason, and nothing is guessed in its place.
- An anchor shows that the board's bytes existed by the time of a Bitcoin block. It says nothing about their being
  correct.

## 1. The board core

`board_core.py` takes `board.json` and removes exactly these fields. Nothing else is removed.

| where | field | why it is left out |
|---|---|---|
| `board` | `board_sha256` | the sha256 of the whole board, measured_at included |
| `board` | `board_core_sha256` | this digest itself |
| `board` | `measured_at` | the clock of the run that made the board |
| `board` | `ledger_vlc` | reads the live ledger when the board is made; another run reads another head |
| `board` | `octa_vlc` | OCTA's row, made in its own job from the live front doors; a re-derivation does not run it |
| `board` | `differential` | fresh keys and signatures every run; there is no frozen answer to give again |
| `runs[]` | `seconds` | how long a run took on that runner |

The rest is written as canonical JSON (keys sorted, no spaces, UTF-8) inside `{"schema": "hs-tsunagi-board-core-v1",
"board": ...}`, and its sha256 is `board_core_sha256`. Boards from 2026-12-21 on carry it as a field, inside
`board_sha256`; the keep job refuses a board whose `board_core_sha256` does not recompute. Older boards do not carry
it, and `board_core.py --board <file>` computes it for any board.

The list is fixed by `board_core_test.py`, which compares it with this table. Leaving one more field out of the core
is a change to the code, this page and the test in one pull request.

Run ids and artifact names are not in `board.json` at all, so there is nothing of them to remove.

## 2. Making a night's board again

A night's board is the file `ops/tsunagi/board.json` at the commit the keep job made that night (the commits named
`tsunagi: nightly board <day>`). From that file alone the workflow takes:

- `repository_commit`: this repository's commit the night ran (referee, corpora, registry, adapters);
- `implementations.<id>.commit`: the commit each row ran that night.

It checks out this repository at `repository_commit`, runs each row in a job of its own at the commit the night ran
(read only token, no secret, the same as the nightly row jobs), scores the board in a job where no row's code runs, and
compares the board core with the night's. It does not run the ledger row, OCTA's row or the differential (all three
outside the core).

From your own repository, one job:

```yaml
name: re-derive a TSUNAGI board
on: workflow_dispatch
permissions:
  contents: read
  actions: read          # the scoring job reads the row jobs' own logs in your run
  id-token: write        # the last job attests the result (Sigstore certificate for your run)
  attestations: write
jobs:
  rederive:
    uses: ogasurfproject-jpg/tsunagi/.github/workflows/tsunagi-rederive.yml@<40 hex commit>
    with:
      board_commit: <40 hex: the commit holding that night's ops/tsunagi/board.json>
      tools_commit: <the same 40 hex commit as after @ above>
```

The last job of the run is named `rederived <night> <board core made again> <verdict>` and attests the result
(section 3). The verdict is

- `same`: the board core made again is the night's;
- `not_re_derivable`: every row that could be run again agrees, and some rows could not, because the commit the night
  ran cannot be fetched any more; each is named with the reason;
- `differs`: some cell of a row that was run again is not the same; the run's summary lists every such cell.

A verdict other than `same` is a finding, not a failure: the run stays green. A red run means the tools could not make
the board at all (for example, fewer than half of the row jobs left a readable record).

Rows of the nights before 2026-12-08 (when each row got its own job and the plan named each commit) cannot be made
again this way.

## 3. Receipts: Re-derived by

The last job of the workflow attests its result with `actions/attest` (Sigstore, no key, no secret). The subject is the
result file `tsunagi-rederivation.json`, canonical JSON (schema `hs-tsunagi-rederivation-v1`: `night`, `board_commit`,
`tools_commit`, `repository_commit`, `board_sha256`, `board_core_sha256`, `core`, `verdict`, `not_re_derivable`,
`mismatches`), and the predicate is the same JSON, of type
`https://github.com/ogasurfproject-jpg/tsunagi/blob/main/tools/tsunagi/REDERIVE.md#rederivation-v1`. A mismatch names
its cell as `<implementation id>|<corpus>` (`<implementation id>|` for a row's commit, `board|` for anything else) and
the place inside it as `path`.

To have it shown on BOARD.md, add one line to `ops/tsunagi/rederivations.json` by pull request:

```json
{"repo": "owner/name", "subject_sha256": "<64 hex: the sha256 of tsunagi-rederivation.json>"}
```

Nothing else in the line is read. Every night the seal job (read only) takes the attestation of that subject from
GitHub's public API, reads the result from its predicate, checks that the result's bytes are the subject, has
`gh attestation verify` check the bundle for that repository, that signer workflow and that predicate type, and then
reads the certificate's fields itself, because those flags do not bind the attestation to one run:

- `issuer` is GitHub Actions, `runnerEnvironment` is `github-hosted`;
- `sourceRepositoryURI` is the line's repository, `sourceRepositoryOwnerURI` its owner;
- `buildSignerURI` is this repository's `tsunagi-rederive.yml`, and `buildSignerDigest` is the result's `tools_commit`
  and a commit of this repository's history;
- `runInvocationURI` is a run of the line's repository (its run id and attempt are shown);

and recomputes the night's board core from `board_commit`. The named lines are then counted under
[`REDERIVATION_RULES.md`](REDERIVATION_RULES.md) (`tally_rederivations.py`, in the keep job): a new hand's mismatch is an
unconfirmed discrepancy until a second independent hand, the same hand on another night, or an established hand reports
it, one hand can move at most five cells on one night, and a resolved dispute stays seven nights. BOARD.md shows each
line that passes ("named") under
"Re-derived by" as agrees or disagrees, with the run, its attempt and the time of the public Rekor log entry. A line
that disagrees stays; a line that cannot be named is counted, not shown.

How they are counted:

- **outside**: a repository outside this project's organization whose attestation is in the public Rekor log;
- **named, no public clock**: a private repository. Its attestation is kept by GitHub, not in the public log, and the
  public API does not serve it: add its bundle as `ops/tsunagi/rederivations/<subject_sha256>.json` and name it in the
  line as `"bundle"`. It is shown, and counted apart;
- **self**: a repository of this project's own organization. Shown as self, never counted as outside.

## 4. Anchors

After the board is scored, the seal job (read only, the only job that runs the OpenTimestamps client, pinned by hash in
`requirements/ots.txt`) writes `ops/tsunagi/anchors/<UTC day>.board.txt`:

```
hs-tsunagi-board-anchor-v1
measured_at <measured_at>
repository_commit <repository_commit>
board_sha256 <board_sha256>
board_core_sha256 <board_core_sha256>
board_json_sha256 <sha256 of the bytes of board.json>
```

and stamps it, giving `<UTC day>.board.ots`. A second board on the same day is `<UTC day>.2.board.txt`. When a
calendar has a Bitcoin attestation for it, a later night writes `<UTC day>.board.ots.upgraded` beside it. A file in
`anchors/` is never rewritten, so its sha256 never changes once it is on main.

The keep job, which writes, never runs outside code. It writes an anchor file only when the name is of this form and
free, the `.txt` names the board it is keeping, the `.ots` is an OpenTimestamps proof of the sha256 of that `.txt`,
and an `.upgraded` commits to the same digest as the `.ots` already on main (`board_anchor.py accept`).

One calendar that answers is enough for the stamp (`ots stamp -m 1`). When none answers, or the seal job does not
finish, the keep job still keeps the board, and then ends red (`night_alarm.py`, since 2026-12-22): a night's board
can be stamped only that night, since a stamp made later proves only the later time, so a night without an anchor is
never made good afterwards and is not left green.

The keep job also attests the night's `board.json` and its board core (`board-core.json`, the canonical bytes whose
sha256 is `board_core_sha256`) with `actions/attest`, so each kept board has a second outside clock, the public Rekor
log, besides Bitcoin. To check it:

```
gh attestation verify board.json --repo ogasurfproject-jpg/tsunagi
```

To check one:

```
ots verify -f ops/tsunagi/anchors/<day>.board.txt ops/tsunagi/anchors/<day>.board.ots.upgraded
python3 tools/tsunagi/board_core.py --board board.json      # the board_core_sha256 the .txt names
shasum -a 256 board.json                                     # the board_json_sha256 the .txt names
```
