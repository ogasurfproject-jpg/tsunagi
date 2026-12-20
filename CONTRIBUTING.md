# Contributing

Thank you for taking the time. Two kinds of contribution are most common here.

## Put your implementation on the board

Open one pull request that adds your row to `tools/tsunagi/implementations.json`. `tools/tsunagi/README.md` says what a
row holds: your public repository, its license, the command the board runs, and the corpus it is scored on. Before you
open it, you can try your row against your own working copy:

    python3 -I tools/tsunagi/fetch_hs.py
    python3 tools/tsunagi/run_board.py --out /tmp/b --only YOUR-ID --local YOUR-ID=/path/to/your/checkout

The pull request runs the preview workflow, which scores your row the way the nightly board will. A row is yours: you
can ask for it to be pinned to a commit, renamed or removed, and the maintainers will do that.

## Change the board, a corpus or an adapter

Open an issue first when the change would alter how an existing corpus is scored or change an expected answer, so the
authors of the implementations scored on it can say what they think (see GOVERNANCE.md). Run the offline checks before
you push:

    python3 -I tools/tsunagi/fetch_hs.py
    for t in tools/tsunagi/*_test.py tools/tsunagi/selftest/*_test.py; do python3 -I "$t" || break; done

## Tests come with the change

New or changed behavior of the board, a referee, an adapter, a corpus or a workflow comes with a test in the same pull
request: a case in `tools/tsunagi/*_test.py`, in a corpus's own self test, or in `tools/tsunagi/selftest/`. A pull
request without one is asked for a test before it is merged, unless it only changes documents. The tests run offline
(commands above) and on every pull request in the preview workflow, which also compiles this repository's own Python
with warnings treated as errors. CodeQL runs on every pull request too.

## Review other people's changes

A review is as useful as a pull request. Any approval or objection on a pull request is read before it is merged, and
the project wants reviewers from outside the organization that started it. If you would like to be listed as a
reviewer, say so in an issue (see GOVERNANCE.md and REVIEWERS.md). If your implementation is on the board, you can
also have a statement about your row published in OWNER_STATEMENTS.md.

## Reporting a bug or a security issue

Bugs and wrong answers on the board: a GitHub issue, with the run, the row and the case. Security issues: privately,
as [SECURITY.md](SECURITY.md) says, not in a public issue.

## Sign-off (DCO)

Every commit must be signed off under the [Developer Certificate of Origin](https://developercertificate.org/), with a
line like this at the end of the commit message:

    Signed-off-by: Your Name <you@example.com>

`git commit -s` adds it for you. By signing off you certify that you wrote the change, or otherwise have the right to
submit it under the project's license.

## Conduct

Be direct and kind. Say what you measured and where. A report that contradicts the board's own result is the most
useful kind of report and is always welcome.
