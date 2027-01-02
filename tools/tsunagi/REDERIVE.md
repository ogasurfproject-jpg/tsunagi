# Making a night's board again (re-derivation), and fixing each night's board to Bitcoin

The nightly board is made by this repository's own Actions. Until now a reader had to take the referee on trust: the
numbers on BOARD.md came from runs only this project started. This page describes three things that let anyone check
the referee instead:

1. the **board core**, the part of `board.json` that another run of the same commits must give again, byte for byte;
2. **tsunagi-rederive.yml**, a reusable workflow anyone can call from their own repository to make one night's board
   again and compare its core;
3. **anchors**, an OpenTimestamps proof and a Sigstore attestation of each night's board, so a past board cannot be
   replaced later without it showing.

## Start here: one board made again, in five minutes of your time

The shortest way: [ogasurfproject-jpg/tsunagi-rederive-template](https://github.com/ogasurfproject-jpg/tsunagi-rederive-template).
**Use this template** to make a public repository of your own, then **Actions**, **rederive**, **Run workflow** with
nothing filled in: it finds the latest night itself. Its last job prints the one line for step 5 below. Its README says
what runs, how long it takes and what the answer shows. This project's own run from that template is the `self` row of
`ops/tsunagi/rederivations.json`.

The same by hand, in a repository of your own: you need a public GitHub repository of your own (a new, empty one is fine) and the `gh` command, logged in. The
work runs in your repository's GitHub Actions, on GitHub's runners. It runs the same row jobs as the nightly board.
This project's own first re-derivation, of the night of 2026-12-24, took 4 minutes from its first job to its last, and
31 runner minutes in all, for 51 rows. A public repository's Actions minutes are free.

1. Find the two commits. The night is the latest commit named `tsunagi: nightly board <day>`; the tools are today's
   main:

   ```
   gh api 'repos/ogasurfproject-jpg/tsunagi/commits?sha=main&path=ops/tsunagi/board.json&per_page=50' --jq '[.[] | select(.commit.message | startswith("tsunagi: nightly board"))][0] | .sha + " " + .commit.message'
   gh api repos/ogasurfproject-jpg/tsunagi/commits/main --jq .sha
   ```

2. Copy this file into your repository as `.github/workflows/rederive-tsunagi.yml`, and put the second commit in both
   places marked TOOLS (the same 40 hex both times) and the first in BOARD:

   ```yaml
   name: re-derive a TSUNAGI board
   on: workflow_dispatch
   permissions:
     contents: read          # check out ogasurfproject-jpg/tsunagi and each row's public repository
     actions: read           # the scoring job reads the row jobs' own logs, in this run only
     id-token: write         # the last job only: a Sigstore certificate for this run, no key and no secret
     attestations: write     # the last job only: the attestation of the result
   jobs:
     rederive:
       uses: ogasurfproject-jpg/tsunagi/.github/workflows/tsunagi-rederive.yml@TOOLS
       with:
         board_commit: BOARD
         tools_commit: TOOLS
   ```

3. Start it and wait:

   ```
   gh workflow run rederive-tsunagi.yml
   gh run watch "$(gh run list --workflow rederive-tsunagi.yml --limit 1 --json databaseId --jq '.[0].databaseId')"
   ```

4. Read the answer: the last job is named `rederived <night> <board core made again> <verdict>`. The run's summary has
   the table, and the cells that differ if any. `same`, `not_re_derivable` and `differs` are all answers; only a red
   run means the board could not be made. Under the table it may list raw output whose bytes are not that night's: a
   program that prints a clock does this every time, and it is no part of the verdict (section 1). The same goes for a tag
   that an author pushed after that night.

   Since the board has fresh cases (2027-01), your run also asks questions of its own: see "Cases of your own" in section 2.
   The summary says how many of the answers were right and names the wrong ones. They are no part of the verdict.

5. Tell us by pull request: add one line to `ops/tsunagi/rederivations.json`, with a comma after the line before it
   and none after the last line,

   ```json
   {"repo": "you/your-repo", "subject_sha256": "<the result sha256 the last job prints>"}
   ```

   and sign off the commit (`git commit -s`, as CONTRIBUTING.md asks of every commit). The pull request is read at
   once by the workflow `tsunagi-rederivations`, the way the next night will read it: its summary shows the row BOARD.md
   would get, and a line it cannot read is red, with how to put it right. Instead of a pull request, you can open an
   issue holding that one line, from the account that owns `you/your-repo` (for an organization, one of its public
   members), and we add it. A line is added only at the request of its repository's owner, so that nobody's run is
   shown without their knowing.

   The next night's board reads your attestation from GitHub's public API, checks it (section 3 below), and shows your
   repository under "Re-derived by" on BOARD.md, as agrees or disagrees. A line that disagrees stays.

What runs where. Each row runs in a job of its own in your repository, at the commit the night ran, with a read-only
token and no secret: it is other people's code (the rows' authors'), run the same way the nightly board runs it. The
scoring job runs none of it. Only the last job can write anything, and what it writes is the attestation.

If your repository or organisation allows only selected actions, allow `ogasurfproject-jpg/tsunagi` (the reusable
workflow) and the actions it pins: `actions/checkout`, `actions/setup-python`, `actions/setup-node`,
`actions/setup-dotnet`, `actions/setup-go` and `actions/attest`.

From a private repository the attestation is not in the public Rekor log, and the public API does not serve it: see
"named, no public clock" in section 3.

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
- `same` is about the answers and the grades read from what each run printed or wrote. It does not say that the printed
  text was the same bytes; the result lists the runs where it was not.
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
| `runs[]` | `stdout_sha256` | the raw text a run printed; it may hold a clock, and the answers read from it stay in |
| `runs[]` | `report_sha256` | the raw report file a run wrote; it may hold a clock, and the answers read from it stay in |

`differential` also holds the night's fresh cases (`differential.fresh`, from the boards of January 2027 on). They can be
given again, from the seed the board names (README.md, "The same fresh cases again"). They stay outside the core so that a
re-derivation with earlier tools still gives the same core.

The rest is written as canonical JSON (keys sorted, no spaces, UTF-8) inside `{"schema": "hs-tsunagi-board-core-v2",
"board": ...}`, and its sha256 is `board_core_sha256`. Boards from 2026-12-21 on carry it as a field, inside
`board_sha256`; the keep job refuses a new board whose `board_core_sha256` does not recompute. Older boards do not carry
it, and `board_core.py --board <file>` computes it for any board.

The list is fixed by `board_core_test.py`, which compares it with this table. Leaving one more field out of the core
is a change to the code, this page and the test in one pull request, with a new schema.

### What changed from v1 to v2, and why

The first boards that carry a core name it as `hs-tsunagi-board-core-v1` defined it. That one left out the first seven
fields of the table and kept the last two. `board_core.py --board <file> --named` checks the core a board names, and
says which definition it is; `--schema hs-tsunagi-board-core-v1` computes the older one. Nothing in a kept board, an
anchor or an attestation was changed.

The first re-derivation of any night was run by this project on 2026-12-25, of the board of 2026-12-24
([run 51729239591](https://github.com/ogasurfproject-jpg/tsunagi/actions/runs/51729239591)), under v1. Every answer and
every grade came out the same, and the verdict was `differs`, by four cells. All four were the sha256 of raw output with
a clock in it:

- `a2aproject-a2a-python` on `a2a-card-sign-v01/s0-control`: the SDK's own tests print how long they took ("10 passed in
  0.18s");
- `a2aproject-a2a-dotnet` on `a2a-card-sign-v01/s0-control`: the same ("Duration: 91 ms"), and the path of a temporary
  directory;
- `poke-nushi-vate-nenrin-s3-crosswalk`, both of its runs: the report holds the time each check started and finished.

No program is at fault. A digest of such output cannot be given again by anyone, so the core should not have held it,
and v2 does not. On the 20 boards from 2026-12-09 to 2026-12-24, those four cells, and the seconds a run took, are the
only cells of any run that changed from one board to the next while the row's commit stayed the same. The digests stay in
`board.json`, under `board_sha256`, and a re-derivation lists the ones that are not that night's (`outputs_differ` in the
result).

Run ids and artifact names are not in `board.json` at all, so there is nothing of them to remove.

### What a re-derivation takes from the night

Two fields of a run are in the core and are not about an answer: `newer_tag` (the author's repository had a tag of a newer
draft in that hour) and `tag_check` (its tags could not be read). They are true on the night and cannot be made again: on
2026-12-26 the author of the verdict record vectors tagged a newer draft, and the board of the night before, made again,
said `differs` in two cells with every answer the same. Since 2026-12-27 a re-derivation takes these two from the night
before it compares, and lists the ones that are otherwise today (`notes_differ` in the result). The core itself is defined
as before.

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

By hand, `rederive.py verdict` ends with 0 whichever of the three verdicts it reached. If a file it was given cannot be
read (it is not there, it was cut short, or it is not UTF-8 without a byte order mark, as with `>` in Windows PowerShell
5.1), it says what it saw, compares nothing and ends with 4.

Rows of the nights before 2026-12-08 (when each row got its own job and the plan named each commit) cannot be made
again this way.

### Cases of your own

A night's board can be made again only because everything in it is fixed: the commits, the corpora, the answers. For the same
reason, making it again says nothing about cases that are not in it. So since the board has fresh cases, a re-derivation also
draws a seed itself, 32 bytes from its own machine's random source, and makes cases from it with the night's own
[`fresh_cases.py`](fresh_cases.py). They did not exist before your run. Nobody has seen them: not the rows' authors, and not
this project, which cannot have prepared for them either. Each row answers them in the same job as the rest, and your run
counts the answers.

- A row is handed the cases, never the seed or the answers. In the workflow the seed goes from the job that draws it to the
  job that scores, and a job can read only the outputs of the jobs it names in `needs`. With step debug logging
  (`ACTIONS_STEP_DEBUG`) GitHub writes every output into a log that others can read while the run goes on: such a run draws no
  seed, and says so. On your own machine the seed is not mounted in any row's container.
- The result holds the seed, the sha256 of each corpus's cases, how many answers were right for each row, and the wrong
  answers with what the case was: up to 12 for a row on a corpus and 300 in all, the rest counted (the member `fresh`, in the
  same attested file). A row that gave no answers is named as not read, with the reason. Anyone can make your cases again from the seed
  and run any program on them: `python3 -I tools/tsunagi/fresh_cases.py --seed <seed>` at the night's `repository_commit`.
- They are outside the core. A wrong answer changes no verdict: `same` says that the night's board is what it was, and the
  cases of your own say how the same programs did on questions nobody had seen.
- A wrong answer shows that the program and `fresh_cases.py` read the corpus's rule differently on that case. Which of the two
  is wrong is for people to say, and it can be this project's file. Please open an issue with the seed and the case.
- "Re-run failed jobs" counts none, because the seed has then stood in a log. Start a new run instead.
- A night from before the board had fresh cases has no `fresh_cases.py` to make them with: the run says so and goes on.

What they do not show: how a program does outside those fifteen corpora and the kinds of case `fresh_cases.py` makes, which are
written down there. And the draw is your run's own word, as the whole result is: a run in this project's account is not
independent here either.

### Without GitHub: on your own machine

Everything above runs on GitHub's runners. `tools/tsunagi/rederive_local.py` makes the same board again on one Linux
machine of your own with Docker, with no GitHub account, no token and no Actions. It works in two stages, and only the
first needs the network.

1. **Gather** (network). It takes this repository at three commits (the night's board commit, the board's
   `repository_commit`, and the commit you run the script from) and names what the night ran from the board alone
   (`rederive.py plan`, as above). It builds one image with the toolchains the nightly row jobs had
   (`rederive_local.Dockerfile`: Ubuntu 24.04 by digest, its packages from the Ubuntu archive's snapshot of 2026-12-24,
   Python 3.11.18, Node 24.22.3, .NET SDK 10.0.405 and Go 1.26.11, each archive by its sha256, and
   `requirements/board.txt` with hashes). Then, for each row, in a container of its own, it clones the row at the commit
   the night ran and runs only its setup steps (pip, npm, go, dotnet). That container is kept as an image, and what each
   setup step answered is kept beside it. It also fetches the commits the scoring reads files from, and the sources of
   the two corpora built from authors' repositories. `manifest.json` names every piece by commit, sha256 or image id.
2. **Run** (no network). Each row runs its commands in a container made from its gathered image, with
   `--network none`. Its setup steps are answered from what gather kept, so nothing is installed again. Each row's
   container is told that it is offline (`UV_OFFLINE`), so that uv answers from what gather kept instead of asking an
   index it cannot reach. The container first tries to reach the network and refuses to run the row if it can. The row's record goes to the container's own
   output: the same record the nightly row jobs print (`run_board.py --record`). A container in which no row's code is
   present then scores the board from those records (`tape_gate.py`, `run_board.py --replay`) and compares its core with
   the night's (`rederive.py verdict`).

What you need: Linux on x86-64, Docker, git and Python 3. Measured on a GitHub runner
(ubuntu-24.04), for the board of 2026-12-24 (51 rows), in
[run 51787503882](https://github.com/ogasurfproject-jpg/tsunagi/actions/runs/51787503882): gather took 418 seconds and
left 248 MB in the directory and 8.2 GB of images (58 images, as `docker system df` counted them); each run took 98
and 97 seconds; the whole job, the offline tests included, took 13 minutes. On your own machine the numbers will be
different.

```
git clone https://github.com/ogasurfproject-jpg/tsunagi && cd tsunagi
python3 tools/tsunagi/rederive_local.py gather --board-commit <40 hex: the night, as in step 1 of Start here> --dir ~/tsunagi-night
python3 tools/tsunagi/rederive_local.py run --dir ~/tsunagi-night
```

`run` prints `rederived <night> <board core made again> <verdict>`, with the three verdicts above, and then
`your own cases: <cases>, answers: <answers>, right: <right>` (above). Each run draws new ones, so two runs of one night have
different result files and the same core. `--cases night` hands the rows the night's own fresh cases instead and says whether
the same rows read them and answered as they did that night; `--cases none` hands them none. The
result is `~/tsunagi-night/runs/<time>/tsunagi-rederivation.json`, in the same schema as the workflow's
(`hs-tsunagi-rederivation-v1`). Before `run` you can cut the machine off the network: it reads nothing but that
directory and the local images. Run it as often as you like. `rederive_local.py save --dir ~/tsunagi-night` writes the
images into the directory and `load --dir ~/tsunagi-night` reads them back, so the directory alone is enough to make the
night again later, even after a row's repository is gone. Keep it for yourself: each row's code is its authors', under
its own licence.

Every row runs in a container with no capability (`--cap-drop ALL`, `no-new-privileges`), as an unprivileged user, with
no secret, none of your home directory, its own setup record mounted read only, and limits on memory (6 GB), processes
(4096) and time (60 minutes). The scoring container sees the rows' records and the night's board read only, and writes
only the result. `--engine podman` is accepted, but has not been tried.

`.github/workflows/tsunagi-rederive-local.yml` runs this on a GitHub runner, used as that one machine: for every pull
request that changes it, when started by hand, and every Sunday at 04:30 UTC (a path nobody uses breaks without a
sound). It gathers, runs twice with no network, and is red unless both runs say `same`. Its first run, on the pull request
that added it, made the board of 2026-12-24 again: `same` both times, with the night's core
`e32ff2f8d5f8885022c4bbe4d177639b1068dab155d002c7d1fc8ce51da14204`.

What this does not say:

- The result carries no Sigstore attestation, so it never appears under "Re-derived by" on BOARD.md. It is for your own
  eyes.
- Gather still takes what it needs from GitHub and the package registries (PyPI, npm, NuGet, the Go module proxy), as
  the nightly row jobs do. This repository and every row are fixed by commit, the toolchains by sha256,
  `requirements/board.txt` by hash, and each row's own dependencies by whatever lockfile the row has. Not fixed by
  hash: the Ubuntu packages (fixed by the snapshot's date), `ca-certificates` (taken from the base image's own archive,
  so that the snapshot can be read over https), the dependencies of a row whose setup resolves them without a lockfile
  (what the registry serves that day), and the tags of the verdict record repository (read once, when you gather; a
  row's note says when a newer draft exists).
- `actions/setup-python` upgrades pip to whatever PyPI serves that day; the image keeps the pip that Python ships with.
- Gather runs all of a row's setup steps before any of its commands, while the night ran them run by run. A row whose
  setup step changes what an earlier run of the same row reads would give a different answer here, and the verdict
  would name its cells.
- A row whose commands read the network while they run gives a different answer here too, and the verdict names its
  cells. For the board of 2026-12-24, none did.

## 3. Receipts: Re-derived by

The last job of the workflow attests its result with `actions/attest` (Sigstore, no key, no secret). The subject is the
result file `tsunagi-rederivation.json`, canonical JSON (schema `hs-tsunagi-rederivation-v1`: `night`, `board_commit`,
`tools_commit`, `repository_commit`, `board_sha256`, `board_core_sha256`, `core`, `core_schema`, `verdict`,
`not_re_derivable`, `mismatches`, `outputs_differ`, `notes_differ`, and `fresh` when the run had cases of its own), and the
predicate is the same JSON, of type
`https://github.com/ogasurfproject-jpg/tsunagi/blob/main/tools/tsunagi/REDERIVE.md#rederivation-v1`. A mismatch names
its cell as `<implementation id>|<corpus>` (`<implementation id>|` for a row's commit, `board|` for anything else) and
the place inside it as `path`. The values of a mismatch are written as they are, except that a float, or an integer
above 2^53 - 1, anywhere inside is written as `{"json": "<its JSON text>"}`: `actions/attest` reads the predicate with
`JSON.parse` and writes it again with `JSON.stringify`, which would write such a number otherwise (1.0 as 1), and the
predicate would no longer be the subject's bytes.

To have it shown on BOARD.md, add one line to `ops/tsunagi/rederivations.json` by pull request:

```json
{"repo": "owner/name", "subject_sha256": "<64 hex: the sha256 of tsunagi-rederivation.json>"}
```

Nothing else in the line is read. A pull request that changes the file, or adds a bundle, is read the same way
before it is merged, by `.github/workflows/tsunagi-rederivations.yml`, with the program of the pull request's base
commit: the pull request can change the data, never the check. Every night the seal job (read only) takes the attestation of that subject from
GitHub's public API, reads the result from its predicate, checks that the result's bytes are the subject, has
`gh attestation verify` check the bundle for that repository, that signer workflow and that predicate type, and then
reads the certificate's fields itself, because those flags do not bind the attestation to one run:

- `issuer` is GitHub Actions, `runnerEnvironment` is `github-hosted`;
- `sourceRepositoryURI` is the line's repository, `sourceRepositoryOwnerURI` its owner;
- `buildSignerURI` is this repository's `tsunagi-rederive.yml`, and `buildSignerDigest` is the result's `tools_commit`
  and a commit of this repository's history;
- `runInvocationURI` is a run of the line's repository (its run id and attempt are shown);

and recomputes the night's board core from `board_commit`. A result made with an older definition of the core
(`core_schema`) is not compared; it is listed as dropped, with the reason. The named lines are then counted under
[`REDERIVATION_RULES.md`](REDERIVATION_RULES.md) (`tally_rederivations.py`, in the keep job): a new hand's mismatch is an
unconfirmed discrepancy until a second independent hand, the same hand on another night, or an established hand reports
it, one hand can move at most five cells on one night, and a resolved dispute stays seven nights. BOARD.md shows each
line that passes ("named") under
"Re-derived by" as agrees or disagrees, with the run, its attempt and the time of the public Rekor log entry. A line
that disagrees stays; a line that cannot be named is counted, not shown.

One run is one row: a line that repeats an earlier line, or names a run (run id and attempt) that an earlier line
already names, is dropped, and BOARD.md says how many and why. A file that cannot be read (not JSON, empty, not UTF-8,
or starting with a byte order mark), or a night when nothing readable comes from the seal job, is not read as no lines:
BOARD.md keeps the section of the night before, and the night ends red (`tools/tsunagi/night_alarm.py`). Lines that are
not read (one not in the form, or any after the first 200) are named under the section, and the night ends red. When
GitHub's API does not answer, after four tries, the section of the night before is kept as well, and the night ends
red on the second UTC day in a row, as for a row that could not fetch. An API that answers that there is no such
attestation (404) is an answer: that line is counted as not named.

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
python3 tools/tsunagi/board_core.py --board board.json --named   # the board_core_sha256 the .txt names, checked
shasum -a 256 board.json                                     # the board_json_sha256 the .txt names
```
