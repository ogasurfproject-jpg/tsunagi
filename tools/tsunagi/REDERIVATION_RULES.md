# Re-derivation rules v0 (rederivation-rules-v0)

Anyone can re-derive a night of the board in their own CI and send the result back. Re-derivation is open to everyone,
including people who want to break the board and people who would like it to look better than it is. These rules
are written before the first outside re-derivation, so that no single person, on a single night, can change what the
board says. The keep job applies them with `tools/tsunagi/tally_rederivations.py`; the tests in
`tools/tsunagi/test_tally_rederivations.py` cover each rule below.

The sentence on one run in rule 1 was added before any outside row was counted (this file's history has the day). It
changes no count made so far, so the version stays v0; a change after the first outside row is counted will be a new
version.

## Which rows are counted

1. **Named rows only.** A row is shown only when its attestation verifies and its signing certificate names the
   calling repository, the re-derive workflow file at the pinned commit, the run (run id and attempt), a GitHub-hosted
   runner, and the sha256 of the result statement. A row whose certificate does not check is not shown. The row is
   read from the certificate, never from what a pull request says about itself. One run is one row: a row that names
   a run (run id and attempt) that an earlier row of the file already names is shown once and counted once, and the
   others are listed as dropped, with the reason.
2. **Public clock or not.** A row from a public repository carries a public transparency log time
   (rekor.sigstore.dev) and is shown as `public`. A row from a private repository is signed through GitHub's own
   Sigstore instance, has no public log entry, and is shown as `named, no public clock`. Both kinds are counted by
   the rules below; the label is always shown next to the row.
3. **Our own rows are shown and never counted.** A re-derivation called from a repository owned by
   `ogasurfproject-jpg`, the organization that runs the board, is shown as `self`. It does not count toward any number
   in these rules: it cannot establish a hand, confirm or settle a discrepancy, or resolve a dispute.

A **hand** is the owner of the calling repository. Two repositories with the same owner are one hand.
A **cell** is one implementation on one corpus (`implementation id|corpus`). Fields of an implementation's own entry
are the cell `implementation id|`, and fields of the whole board are the cell `board|`. A result can list several lines
for one cell, one per `path`; a second run of the same implementation on the same corpus has a path starting with
`#2 `. Lines are counted per cell: two reports are the same discrepancy only when every line of the cell has the same
path and the same re-derived value.

A UTC day can have more than one board. Each row is compared with the core of the board it re-derived, recomputed by
the keep job from the row's board commit, never with another board of the same day. Nights are still counted by UTC
day: two boards of one day are one night for rules 4, 6 and 9, and a discrepancy is the same cell with the same
re-derived value whichever board of the window it was found on.

A row whose verdict is `not_re_derivable` (an implementation's commit or repository is gone) is shown with its reason
and counted for nothing.

## Hands

4. A hand is **new** until it has re-derived the board digest exactly, with no mismatched cell, on **3 different
   nights**. Then it is **established**. Several runs on the same night count as one night. Agreement on a night
   counts only for later nights, so a hand cannot become established and dispute a cell on the same night.

## Discrepancies

5. When a **new** hand reports a cell that does not match, the cell is shown as an **unconfirmed discrepancy**, not as
   disputed.
6. The cell becomes **disputed** when, within **7 nights**, the same discrepancy (same cell, same re-derived value) is
   reported again by **a second independent hand**, or by **the same hand on another night**. A report from an
   **established** hand makes the cell disputed at once.
7. **Cap.** One hand can move at most **5 cells** to disputed on one night. Cells over the cap stay unconfirmed and
   say why.
8. An unconfirmed discrepancy that nobody reports again within 7 nights leaves the board view. It stays in the
   history.

## Resolution and history

9. A disputed cell is **resolved** when a later night is re-derived exactly by a named hand that is not `self`.
10. A resolved dispute stays on the board, marked resolved with the night and the run, for **7 nights**. After that it
    leaves the board view. Every `disputed`, `resolved` and `reopened` event stays in the history, which is never
    edited or shortened.

## What these rules do not do

- They do not decide who is right about a cell. A disputed cell says that independent people got a different value,
  and links their runs.
- They do not stop one person from opening many accounts. Independent hands are counted by repository owner; the
  cap and the 7 night window limit how fast such accounts can move the board, and every row stays linked to its run.
