# Governance

## Roles

**Maintainers** review and merge pull requests, cut changes to the corpora and the scoring code, and answer for the
nightly board. The current maintainers are listed in [MAINTAINERS.md](MAINTAINERS.md).

**Reviewers** review pull requests and say, in a review on GitHub, whether a change should go in. A reviewer's
approval counts as the second pair of eyes this project asks for on any change to the board's code, a corpus, an
adapter or a workflow; it does not give the right to merge. Reviewers are listed in [MAINTAINERS.md](MAINTAINERS.md).
Anyone who has registered an implementation, contributed a pull request or reported a disagreement the board then
fixed can ask to become a reviewer in an issue, and becomes one when a maintainer agrees there. A reviewer can step
down at any time by saying so, and nobody is asked to review a change to their own row.

**Contributors** are everyone who opens an issue or a pull request, including the authors of registered
implementations. Registering an implementation is a pull request that adds one row to
`tools/tsunagi/implementations.json`; it does not require any other role.

## How decisions are made

Most decisions are made in pull requests. A maintainer may merge a pull request once the checks pass and no open
objection from a contributor remains unanswered. While the project has reviewers, a change to the board's code, a
corpus, an adapter or a workflow waits for one reviewer's approval for up to seven days; when none comes, the maintainer
may merge and says so in the pull request. Changes that only record a nightly board, or only change documents, do not
wait. Changes that alter how an existing corpus is scored, or that change
an expected answer, also need the agreement of the authors of the implementations scored on it, asked for in the pull
request or in a linked issue, because a change of that kind can turn their cell red.

When agreement cannot be reached in the pull request, the maintainers decide by simple majority. With a single
maintainer, that maintainer decides and records the reason in the pull request.

## Neutrality rules the board keeps

- The board scores implementations itself. A cell says who scored it, the board or the implementation's own report.
- A disagreement found on the board is kept and published. It is never removed to make a row green.
- The project that started the board has rows of its own. They are marked as its own, and a pair of its own rows is
  never counted as two independent implementations agreeing.
- Removing a row needs the request of its author, or a recorded reason in `implementations.json` ("retired").

## Becoming a maintainer

A contributor or reviewer who has had pull requests merged or reviewed over at least three months, and who is
nominated by an existing maintainer, becomes a maintainer when no maintainer objects within two weeks. The project wants maintainers from more
than one organization and will ask regular contributors directly.

## Changes to this document

Changes to this document follow the same process as any other pull request and need the approval of a majority of
maintainers.
