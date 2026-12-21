# Governance

TSUNAGI is a board other people's code is scored on. Its rules are written so that the organization that started it
cannot, on its own, decide what the board says about anyone else. This page says who does what, how changes are
decided, what the author of a row can always do, and, plainly, where the project stands today.

## Where things stand (2026-12-21)

- There is one maintainer, from The HORIZONs Co., Ltd., the organization that started the board. There are no outside
  reviewers yet ([REVIEWERS.md](REVIEWERS.md)).
- The repository lives in the GitHub account of that organization, so the rights to merge, to change repository
  settings and to run workflows are held there. The rules below are commitments about how those rights are used, and
  [`tools/tsunagi/governance_test.py`](tools/tsunagi/governance_test.py) checks the parts of them that files in this
  repository can show (see the last section).
- The board's own numbers can be checked without trusting that organization: anyone can make a night's board again in
  their own CI and compare its core digest, and each night's board is timestamped in Bitcoin and in the public Rekor log
  ([`tools/tsunagi/REDERIVE.md`](tools/tsunagi/REDERIVE.md)). What is not yet shared is who decides changes to the
  rules. That is what reviewers are for.
- While there are no reviewers, a row of the maintainers' own organization can be added or changed after waiting
  14 days with the reason written in the pull request (see the table below). This exception ends when the first
  reviewer joins.
- The project intends to move the repository to a neutral home, such as a foundation that accepts it as a project,
  and to have maintainers from more than one organization. Until then, the rules below apply.

## Roles

**Maintainers** merge pull requests and answer for the nightly board. They are listed in
[MAINTAINERS.md](MAINTAINERS.md).

**Reviewers** are people outside the maintainers' organization who review pull requests and say, in a review on
GitHub, whether a change should go in. A reviewer needs no write access. A reviewer's objection to a change that can
turn their own row red stops that change (see below). Reviewers are listed in [REVIEWERS.md](REVIEWERS.md), with the
name and affiliation each of them chose, and only after they agreed to be listed. A reviewer can step down at any
time by saying so.

**Row owners** are the authors of a registered implementation: the owner of the repository a row in
`tools/tsunagi/implementations.json` fetches. A row owner needs no other role.

**Contributors** are everyone who opens an issue or a pull request.

## What a row owner can always do

These do not wait for anyone, and a maintainer carries them out:

- Have their row removed, renamed, or pinned to a commit, or have a pin changed, by asking in an issue or a pull
  request.
- Have a statement about their row published: a short text, with links, that answers a red cell, a disagreement or a
  note on their row. Statements are kept in [OWNER_STATEMENTS.md](OWNER_STATEMENTS.md), which BOARD.md links to, and
  are not edited except at the owner's request.

What a row owner cannot do is make the board drop a disagreement it found. A disagreement stays on the board, with the
owner's statement next to it, until a later night no longer finds it.

## How decisions are made

Most decisions are made in pull requests. A maintainer merges a pull request once the checks pass and the waiting
below is over. Waiting periods count from when the pull request is opened, or from when a change of the kind below was
added to it.

| change | what it waits for |
|---|---|
| Adding a row, opened by its owner | Nothing beyond the checks. |
| Adding a row someone else wrote | The owner's agreement in the pull request or a linked issue. When the owner cannot be reached, the pull request says how they were asked, and waits **14 days** for a review by at least one reviewer. |
| Removing or retiring a row, not at its owner's request | A recorded reason in `implementations.json` ("retired"), the owner told in an issue, and **14 days** for a review by at least one reviewer. |
| Adding or changing a row of the maintainers' own organization (a row marked ours) | The approval of a reviewer. The maintainers do not approve their own rows alone. While the project has at least one reviewer, this does not time out. While it has none, the pull request waits **14 days** and then goes in with the reason written in it. |
| Changing the scoring rules: an expected answer, how an existing corpus is scored, the fields the board core leaves out (`tools/tsunagi/board_core.py`), or the re-derivation rules and their numbers (`tools/tsunagi/REDERIVATION_RULES.md`, `tools/tsunagi/tally_rederivations.py`) | An issue opened first, the authors of the rows it can change asked there, and at least **14 days** open. While the project has reviewers, the approval of one reviewer. A reviewer whose row the change can turn red can stop it. |
| Other changes to the board's code, an adapter or a workflow | While the project has reviewers, one reviewer's review, waited for up to **7 days**. When none comes, the maintainer may merge and says so in the pull request. |
| Recording a nightly board, or only changing documents | Nothing beyond the checks. The nightly board is committed by the board workflow itself, and only under `ops/tsunagi/`. |

When agreement cannot be reached in a pull request, the maintainers decide by simple majority and record the reason in
the pull request. A decision of that kind cannot override a row owner's rights above, and cannot make the maintainers'
own row count as approved.

## Neutrality rules the board keeps

- The board scores implementations itself. A cell says who scored it, the board or the implementation's own report.
- A disagreement found on the board is kept and published. It is never removed to make a row green.
- The rows of the organization that started the board are marked as its own. A pair of its own rows is never counted
  as two independent implementations agreeing, and its own re-derivations are never counted under the re-derivation
  rules.

## Becoming a reviewer or a maintainer

Anyone who has registered an implementation, contributed a pull request, reviewed one, or reported a disagreement the
board then fixed can become a reviewer by asking in an issue; a maintainer adds them to REVIEWERS.md in a pull request
they approve. The maintainers also invite people directly.

A reviewer or contributor who has reviewed or had pull requests merged over at least three months, and who is
nominated by an existing maintainer, becomes a maintainer when no maintainer or reviewer objects within two weeks. The
project wants its maintainers to come from more than one organization.

## Changes to this document

Changes to this document are treated like scoring rule changes in the table above: an issue first, at least 14 days
open, and while the project has reviewers, one reviewer's approval.

## What the checks in this repository show

`tools/tsunagi/governance_test.py` runs on every pull request. It checks that REVIEWERS.md and this page agree on how
many reviewers there are, that the files this page names as scoring rules exist, that the only workflow allowed to
write to the repository is the board workflow and that it commits only under `ops/tsunagi/`, that no workflow merges
pull requests, and that README.md and BOARD.md link here. It cannot check how a maintainer uses the rights GitHub gives
the account; that is what the commitments above are for.
