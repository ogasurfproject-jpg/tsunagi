# Releasing

A release is a tag of this repository, `vMAJOR.MINOR.PATCH`, on the commit that adds its manifest
`releases/vMAJOR.MINOR.PATCH.json` and its entry in [CHANGELOG.md](CHANGELOG.md).

## What a manifest fixes

`tools/tsunagi/release_manifest.py` writes it. It names every corpus a single row can be scored on, with its referee, its
number of cases and the sha256 of its cases as the board loads them, and the sha256 of the workflows, of
`tools/tsunagi/implementations.json` and of `tools/tsunagi/hs_pin.json` with the commit it pins. It holds no time and
no commit of its own, so anyone can regenerate it:

    git checkout vX.Y.Z
    python3 -I tools/tsunagi/fetch_hs.py
    python3 -I tools/tsunagi/release_manifest.py check releases/vX.Y.Z.json

The MHW-0 corpus is built from its author's repository at the commit in its name during a run, so its manifest entry
carries the case count and that commit, not a digest.

## Rules

- **A corpus that keeps its name keeps its cases.** A change to the cases or the expected answers of a corpus comes as a
  new corpus name (for example `-v1` after `-v0`), and the old one stays scoreable. Between two releases,
  `release_manifest.py compare old.json new.json` lists what was added, removed and changed, and exits 1 if any corpus
  changed under the same name. A change of that kind also needs the agreement of the authors scored on it
  ([GOVERNANCE.md](GOVERNANCE.md)).
- **Versions.** PATCH: code, adapters or documents, with no corpus added, removed or changed. MINOR: a corpus or a row
  kind added, or one retired with a recorded reason. MAJOR: a change to how an existing corpus is scored, or to the
  inputs of the reusable workflow that breaks a pinned caller.
- **Tags are not moved.** A mistake is fixed by the next release. Pinning to a full commit sha stays the safest way to
  call the reusable workflow; the manifest of a tag says which sha it is.
- **When.** A release follows a change to the corpora or to the reusable workflow, after a nightly board on that commit,
  and at most once a month otherwise. We would welcome the view of AAIF's TC on a cadence for a project of this kind.

## Steps

1. On top of a kept nightly board with every run reproducing, run `fetch_hs.py`, then `release_manifest.py write releases/vX.Y.Z.json`,
   and `compare` it with the previous release.
2. Add the CHANGELOG entry, with the result of `compare`, and commit both with a sign-off.
3. Tag that commit `vX.Y.Z` and publish a GitHub release whose notes are the CHANGELOG entry and the commit sha.
