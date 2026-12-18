# Security policy

Please do not open a public issue for a vulnerability.

1. GitHub private vulnerability reporting: open the **Security** tab of this repository and choose
   **Report a vulnerability**. The report is visible only to you and the maintainers until it is published.
2. Email: contact@the-horizons-innovation.com, with a subject starting with `[security]`. English or Japanese.

Include what you did, the exact file and commit, what you saw, and how to reproduce it.

## What we treat as a security problem

- A way for an implementation's code, run by the board, to change the corpora, the expected answers, the scoring code
  or another row's result, or to reach a token or secret.
- A way for a job that runs outside code to write to this repository.
- A cell that passes when the implementation's answers do not match the corpus, or fails when they do.
- A corpus or pin whose bytes differ from the sha256 the board says it checked.

The board runs outside code only in jobs with a read-only token and no secrets, and the job that commits to this
repository runs no outside code (`.github/workflows/tsunagi-board.yml` describes each job).

We aim to acknowledge a report within three working days and to say what we will do within ten.
