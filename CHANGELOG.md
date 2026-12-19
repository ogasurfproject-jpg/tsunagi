# Changelog

Each release is a tag on the commit that adds its manifest in [`releases/`](releases/). How releases work:
[RELEASING.md](RELEASING.md).

## v0.1.0

The first tagged release. It fixes the corpora, the reusable workflow and the registry as the board ran them on
2026-12-19 (board commit `674b91a`, `board.json` sha256 `0ff40882a09f933499c723c5acdc69825d579bfb652f5a5841bff9ad9d110e8f`,
measured on repository commit `9cfe08a`): 122 runs of 42 implementations, 122 reproducing every expected answer, 112 of
them scored by the board itself, 59 of them by outside authors and organizations, and 46 pairs of implementations
compared vector by vector.

- 45 corpora a single row can be scored on, each with its referee, its number of cases and the sha256 of its cases in
  [`releases/v0.1.0.json`](releases/v0.1.0.json). `python3 -I tools/tsunagi/ci_run.py list` prints the same list.
- The reusable workflow `.github/workflows/tsunagi-conformance.yml`. A caller can pin it to the tag or, safer, to the
  full commit sha the tag points at.
- The HORIZON SHIELD reference rows and corpora fetched at ogasurfproject-jpg/horizon-shield `8399831b`, the commit in
  `tools/tsunagi/hs_pin.json`.
- New: `tools/tsunagi/release_manifest.py` (write, check, compare) and its offline test, run on every pull request.

Since the board began on 2026-10-08 it has kept its history: it moved into this repository on 2026-12-19 with every
commit, including those of outside authors. Earlier changes are in the git log.

Known limits: one maintainer; some reference rows and corpora are fetched from the founding repository at a pinned
commit; the MHW-0 corpus is built during a run, so the manifest fixes it by the commit in its name, not by a digest.
