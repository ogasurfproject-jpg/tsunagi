# Changelog

Each release is a tag on the commit that adds its manifest in [`releases/`](releases/). How releases work:
[RELEASING.md](RELEASING.md).

## Unreleased

- `tools/nomos_chain`: new cases for readers of the NOMOS trust chain (AgentNOMOS), as Murat of FeedOracle Technologies proposed in #61. From a
  seed come 90 triples of an ALLOW bundle, a DENY bundle and a key set, and a reader says which of the 21 checks do not pass. The answers
  come from the authors' document, with the table of the envelope that they add in their pull request 3. No row on the board yet.
- Fresh cases every night for 17 corpora (`tools/tsunagi/fresh_cases.py`), each read by someone else's program beside ours.
  The frozen corpora are public with their answers, and the README said that refereeing does not stop a program written to
  them; only the NENRIN bundles had new cases each night. Now a seed is drawn each night, and from it come about 515 cases in
  the corpora's own forms: canonical JSON (RFC 8785, ERC-8404's, AER-1's), TRACE anchors, record signatures and policies, the
  TRACE registry's five operations, the ledger's TRACE intake, NENRIN provenance bundles (67 kinds of fault or edge, each at
  least once a night, and the ways of naming no action), a pinned approver's signature, x402 payments and a delivered
  resource. Each case is built from its answer and no reader is asked (the two x402 corpora hold copies of one recorded
  purchase, and the README says what those do not show). The job that runs a program is handed the cases and never the seed.
  The board names the seed once the answers are in, so anyone makes a night's cases again. A wrong answer is listed and
  changes no cell. They stand under `differential`, outside the board core, so every re-derivation still gives the core it
  gave.
- Writing those cases found a fault in AER-1's JavaScript runner: it lost a member named `__proto__`, so two different inputs had one digest,
  and it put whole-number names in number order, against its own Section 7.1. It was reported by mail on 2 January 2027, and Brennan Zambo
  released the fix the same day (aer-1 21e6192, errata E-2027-01-02-1). No published result of AER-1 changed. The fresh cases for its rule
  now hold both kinds of name every night.
- An author's own CI is asked new questions too. Every run of `tsunagi-conformance.yml` or `ci_run.py`, on a row of the board or on one
  corpus and a command, now also draws a seed, makes cases from it that did not exist before, where the corpus allows, and has the
  program answer them. The summary says how many were right, what each wrong one was, and the command that asks them again. They change
  no result and fail no job unless it asks for that (`fresh: fail`). A program that holds the published answers and nothing more passes
  the corpus and is caught here. One that looks for the seed, which is in the same job, is not: that is what the nightly board is for.
- No program the board runs is told where GitHub Actions reads a step's outputs, summary, environment, path and the like from.
- A re-derivation asks questions of its own. Whoever makes a night's board again, with `tsunagi-rederive.yml` in their own repository or
  `rederive_local.py` on their own machine, now also draws a seed there and has every row answer the fresh cases it gives: cases that
  nobody had seen, this project included. The result names the seed, counts the right answers row by row and lists the wrong ones (up to
  300), inside the file that is attested. They change no verdict. `rederive_local.py run --cases night` asks the night's own cases again and says
  whether every row answers as it did.
- A run with step debug logging (`ACTIONS_STEP_DEBUG`) draws no fresh cases, on the board and in a re-derivation: GitHub then writes the
  outputs of every step into the log, the seed with them, while the jobs that run the programs are still to come. It was never on here.
- A command on the board may print 32 MB to each of its two outputs. One that prints more is ended, and its row says so. Until now all of
  it was read into memory, so a program that never stopped printing could have taken down its whole job, and with it the answers the row
  had already given.
- The board's tools and tests run on Windows too. Of the 72 test files 59 pass whole there; the other 13 leave out the cases that need
  a Linux runner, name each one, and end with 77, never with 0. A command is put into a job object before its first instruction, or is
  not run. In a trial on GitHub's Windows and Linux runners this project's rows gave the same board core on both, and the official Go
  SDK's row passed on both.
- A command that is there and cannot be started (a file without the right to run, or that is no program, or whose directory is a file,
  or a command line that is too long) is exit 126 on its row. Until now that row said that the board could not read its answer. When
  nothing can start because the machine has no memory or no file numbers left, no exit is written: the row is not run, and its reason
  names what was missing.
- The keep job's offline test reads the board that is on main, and it did not know a board with fresh cases in it: from the first
  such night on it failed, and the next night's plan would have ended before any program ran. It now checks the kept board's fresh
  cases too, and reads a board whose cases an older maker made.
- A last job of the nightly run, `ahead`, runs every offline test of the plan job again, on main with the board just kept. A board
  that would stop the next night's plan is red the same night, not a day later with a board lost.
- A checker of verdict records that are carried as SCITT Signed Statements (`tools/vr_scitt`), written from the public text of
  draft-wright-verdict-record-03 and of the rule Sencor AI, S.L. published for four records it signed. It reads CBOR, COSE_Sign1 and
  a Sigstore bundle, runs the rule again and opens no connection. Its result came after it, signed in a run of
  `verdict-record-scitt.yml`: the four records are accepted, and three altered copies are held.
- `tools/dvef_reader/blind_0_2_2`: the blind round for `R-BLACKBOX-RECONCILE` 0.2.2 is over, and what we sealed on 30 December is
  opened: our answers to the 42 cases, the same as the authors' in every gap and digest, the program that made them, and 29 readers
  with one step of the text changed. 11 of them were right on the first 30 cases, none is on the 42.
- New corpus `nosai-kvrm-n3-rule5-draft2-5e3d8de1` (6 cases, parse `batch_n3_referee`): the cases C to H of ReceiptOS N3, rule 5,
  draft 2, from pipavlo82/erc8373-independent-review at 5e3d8de1, with one row for this project's Python reader and one for
  its JavaScript reader, as Pavlo Tvardovskyi proposed in #69. The board compares each record byte for byte and shows the two
  booleans that say which comparison failed. Six receipts, one origin, all past rules 1, 3 and 4; the v1 corpus and its rows
  stay as they are. New adapter `record_files_batch.py` for a reader that takes a case's files as arguments and prints one
  record: what the reader writes goes to files with a limit, and what it leaves running in its own group is stopped.
- New corpus `order-one-transfer-v1` (78 cases, refereed by the board with the order corpora). fed8eb-arch ran `order-one-transfer-v0`
  and [named two points](https://github.com/aaif/wg-agentic-commerce/pull/17#issuecomment-8241997099) that it leaves open. A note that a
  transfer was spent on an order counted for the same checkout under a new amount: in v1 an order is a checkout under its terms, and a
  claim names both. And the four parts of a transfer were one text in the answer: in v1 they are four fields. Also new: a claim that does
  not say the terms, or a note that does not say the checkout, settles nothing. 48 plausible wrong readers are each caught. v0 and its
  rows stay as they are, so that what was run can be run again.
- New corpus `order-one-transfer-v0` (54 cases, refereed by the board with the order corpora): two open orders expect the same
  payment, and the chain shows one. A payment that fits does not say which order it was for, so the answer is `unknown` until
  somebody has said whose it is, and a transfer that was kept for one order is not moved by a later claim. The question is
  fed8eb-arch's, on `aaif/wg-agentic-commerce#17`. 35 plausible wrong readers are each caught. The spec of
  `order-open-payment-v0` says now what its `settled` leaves open. None of its cases or answers changes.
- New corpus `order-open-payment-v0` (60 cases, refereed by the board with the order corpora): a payment went out and nobody
  answered. It asks as cases the three points minia2auk made on `aaif/wg-agentic-commerce#17`: the note carries the digest of the
  expected payment and not of the whole order, `exact` or `minimum` is written down, and an empty answer from the chain is absence
  only when the server searched from the attempt to beyond its last height. 41 plausible wrong readers are each caught.
- `tools/tsunagi/card_keys/`: which keys the host of a signed Agent Card served, week by week. A signature on a card can be checked
  as long as the host serves the key. After that, a card somebody kept cannot be. The weekly card count already fetches those
  keys, so their public parts are now written down with the day, under the SHA-256 of the card's address, and `card_keys.py
  check` answers for a kept card and a time. An owner can ask to be left out.
- The weekly card count runs the four SDKs' code as a user of its own, with nothing it could take along. Each SDK is set up with the
  network and with no card in reach, then asked with the cards and without the network, without the sockets of the machine's own
  services, and without a line of what it prints in the public log. `tsunagi-sdk-user.yml` measures on a runner what that user
  can reach.
- `tsunagi-preview.yml` starts for four more folders that its steps open: `approved_completion`, `order_forgotten_key`,
  `order_second_answer` and `ci`. A change in the first one had made one of our own checks false for a day and nothing ran. The case
  `7p` asks for the present text of the proposal now, and `wrong_sellers.py` stops at a file that the right seller does not follow.
  `tools/tsunagi/preview_paths_test.py` names a folder that is missing.
- `tools/ucp_shop/`: a business for the conformance suite of the Universal Commerce Protocol. 82 of the suite's 178 tests are skipped
  against its public sample business. Against this one 176 of the 178 run and pass, each in at least one of five settings. Then one
  rule is left out at a time, 101 in all: the suite notices 86, and 15 wrong businesses pass every test. `stricter.patch` has
  assertions that catch 12 of the 15.
- `tools/dvef_reader/blind_0_2_0/`: a blind round for the next rule text of DVEF-001. Its authors published the text, 22 cases with the
  inputs only and the hash of their answers. A reader written from the text gives its answers before theirs are out. 16 of 20 wrong
  readers would pass the 22 cases, so 16 further cases go back to the authors, with the hash of our answers.
  Both sides have opened their answers since: 38 of 38 are the same. The authors compared the gaps as well, which the digests do not
  cover, and found a bug in their own implementation and three defects of the text.
- `tools/approved_completion/`, third round. The author took all 12 cases of the second round (58 cases now, `bcb7d4e`) and added to
  the text that a refused `complete` leaves the session as it was. Our seller kept the update such a call carried and no longer does.
  3 new cases, `cases_after_58.json`: read as it stands, the new sentence also keeps the hold after a declined payment, and the buyer
  could not use another card until the first token expires.
- `tools/approved_completion/`, second round. The author of ACP #343 took the 13 cases of the first round into the proposal's own
  file (45 cases, `48ad608`), and none of the first 34 wrong sellers passes it any more. 13 new ones do, among them a seller that
  loses the answer to the first `complete` of a 3DS flow and one that lets a refused approval use up the token. 12 new cases,
  `cases_after_45.json`, fail all 13. Our own seller had one of these faults: it reported the end of a mandate as an expired token.
- New corpus `order-one-night-v0` (46 cases, refereed by the board with the order corpora): every decision was right, and something
  is wrong. Nathan Strickland asked for it: one customer with $100 worth of food was fine with him, three different customers with a
  $15 pizza each on one night was not, although he agreed with every one of them. The answer keeps two questions apart: was each
  decision within what the owner allows, and does the owner have to be told about the night. The second counts customers, not gifts
  or money, takes its number from a rule the owner signed before the doors opened, and is `not_known` when the book leaves open
  whether there was one more.
- New corpus `order-second-ticket-v0` (46 cases, refereed by the board with the order corpora): two tickets that look the same, and
  somebody has to act. The first eight cases are the four nights of Nathan Strickland's exercise "The Second Ticket" and its second
  round, in which the customer's approvals are hidden. A second batch rests on a signed approval that still has room for it, not on
  the tickets, the request numbers or the charges. When the register does not write down which approval a ticket names, the night on
  which twelve pizzas are wanted and the night on which six are wanted are the same record, and the answer is to ask.
- New corpus `canon-key-order-v0` (18 cases, refereed by the board as canonical bytes): the member order of RFC 8785
  section 3.2.3 where writers part (names that are array indices, names above U+FFFF, the empty name, nested and in
  arrays, and the RFC's own sample), with this project's Python and Node writers as its two rows
  (`tools/canon_key_order/`).
- New CLL corpora of draft -06: the vector sets of action-state-group/checkpointed-local-log at 41f58504 in
  `expected/cll-41f5850/`, as `cll-03-signature-v2` (31) and `cll-checkpoint-conformance-06-v1/` `ed25519-cose` (14),
  `receipt` (95), `outcome` (1017) and `encoding` (62), with a new row `hs-cll-signed-checkpoint-reader-06` (this
  project's -06 reader); the groups of ed8cd5e and the -03 reader's row keep their names and cases. The new row reads
  `tools/cll_signed_checkpoint_reader/v06` of horizon-shield, unchanged since 82c3cd1f2.
- `hs_pin.json` names ogasurfproject-jpg/horizon-shield `b0502984` (npm nenrin-verify 0.13.0, PyPI 0.14.0, Go v0.8.0). The
  three nenrin verifiers read an observation whose hop or conduct is missing the same way there, and run its 27 bundles as
  three new rows, `nenrin-conformance-v0-pinned-s28`. A bundle can ask for stricter delegation rules (`strict-1`); those 26
  bundles are three more rows, `nenrin-conformance-v0-strict-1`.
- An implementation's output that names a case twice is no output. The last of the two used to be scored and the first
  was never seen (`nenrin_verify/tsunagi.py`, which the board loads from that commit).
- The OCTA row's own reader (`octa_read.py`) refuses a text that reads as another record under the same hash: a member named
  twice, and a number no double can hold (`1e999` and `7e400` were both hashed as the word Infinity). Matthew Moore found the
  number in his own checker (vlc-1 1.4.22-draft) and told us. Every file he has published reads as before (1,583 texts, 14
  days).
- `octa_read.py` keeps an integer digit for digit up to 640 digits and refuses a longer one. Python reads up to 4,300, or as
  few as 640 where `PYTHONINTMAXSTRDIGITS` says so, so the same log could have two answers on two machines. No published
  log comes near it.
- The weekly count of published Agent Cards has a second fixed list: the 690 addresses kuangmi-bit published for 2026-12-28
  (a2aproject/A2A#2122), beside the 812 of 2026-12-21. An address on both lists is fetched once.
- The reusable workflow `tsunagi-conformance.yml` takes `report-only` (boolean, default `false`, which changes nothing).
  When it is `true`, a cell that is not a pass does not fail the job: the summary and the outputs say what ran, and one
  artifact keeps it cell by cell. A run that could not be made still fails. `tsunagi-conformance-outside.yml` at
  `at: head` runs the outside repositories this way and ends with one table of those that are not a pass at their
  default branch (`tools/tsunagi/selftest/head_report.py`, artifact `tsunagi-head-report`); `outside-passed` then looks at
  this repository's seven jobs only. At `at: board` and on a pull request every job must still pass. `tsunagi-preview`
  runs `head_report_test.py`.
- The 14 cases of a review handoff fixture by NFAI Engineering (fed8eb-arch), beside the order readers and with their
  agreement (`tools/order_late_arrival/compare_nfai_handoff.md`): 3 have a place in `order-late-arrival-v0`, none in
  `order-withdrawn-v0`, 11 are named as not mapped. Their point that a resend needs more than an open outcome is in
  the specification now: `same_key_only` is a limit on what may go out and not a permission to send. No case and no answer of
  the corpus changes.
- UCP, the reply to Cancel Checkout lost as well (`tools/order_late_arrival/ucp_cancel_reply.md`, raised by evoleinik and
  williammacarini in Universal-Commerce-Protocol/ucp#1323): every order of events for six ways in which the agent may go on and four
  kinds of store, with a store that forgets its answers after a day and a payment that can still be open. No case and no answer of
  the corpus changes.
- New corpus `order-late-arrival-v0` (41 cases, refereed by the board with the order corpora): the store says that it has no
  order, and the request, which was still waiting in line, is accepted afterwards. A "no" is final only when the store has
  canceled the key, when the request named its own end, the store keeps to it and says "none" later than that, or when no
  request ever left the agent. `tools/order_late_arrival/model.py` goes through every order of events for one request at eight
  kinds of store and finds that the reader does no damage and says "never" exactly where an agent can know it. At a store
  with neither a cancel nor a kept end with a read, no reader can. `order-lost-ack-v0` and `order-withdrawn-v0` rested on
  the opposite without saying so; their specifications say it now.
- New corpus `order-withdrawn-v0` (108 cases, refereed by the board with the order corpora): the customer withdraws the approval
  while the answer to an order is missing. After that nothing goes out, the customer is told at once that the order is open and
  later how it ended, and a store looks for the key before it looks at the approval. lumirosh raised the question in
  aaif/wg-agentic-commerce#17 and found two mistakes in earlier versions of it: the agent asked first and told the customer
  only when the asking had failed, and a customer who had not heard that the order was open was never told how it ended.
  lumirosh also found that until the end of the declared bound the agent could still order while it held the customer's no:
  a reader that holds a withdrawal now stops at once and calls that time `withdrawing`, a word fed8eb-arch's question led to.
  And lumirosh asked what an empty list of withdrawals is worth: a case now names the time for which the reader's source answered
  (`withdrawals_seen`), and a reader whose information is older than the bound answers `unchecked` and looks again before it buys
  or sells. fed8eb-arch asked whose answer that is and for what: the source is declared beforehand and signs its answer, for this
  approval, for this time and with the number of withdrawals it has, and how old an answer may be can be declared apart from the
  bound. WD-80 to WD-108 are new, and WD-71 (a source that names a time after the question) is `unchecked` now, not `stands`.
  Implementations written here from the specifications alone gave every expected answer of `order-withdrawn-v0` (108 cases),
  `order-late-arrival-v0` (41) and `order-lost-ack-v0` (10). They named the places where they had to guess and where another
  reading would have given another answer; the three specifications now say what is meant there. No answer changed.
  fed8eb-arch asked that the outcome of the order and the state of the approval stay two facts, and that "told" is not
  read as "agreed".
- New corpus `order-record-holder-v0` (22 cases, refereed by the board with the order corpora): somebody else keeps the signed
  record of an order and returns it, returns something else, says that it has none, or does not answer. A record is not
  invalid because nobody answered. Five cases are fed8eb-arch's, with their own key and signature.
- New corpus `ai-catalog-trust-v0` (153 cases in three groups, scored by the board): when a signed trust manifest counts for an
  entry of an AI Catalog, from the specification 0.9 (release candidate for 1.0). Its `SPEC.md` lists seven points that the
  specification leaves open.
- The proposal of Agent Card signature tests for ACTS has a seventh test, `CLIENT-SIGN-007`: a card signed with an algorithm
  the SDK does not have. "I cannot tell" is right there, and a green "verified" is wrong (`tools/tsunagi/acts/README.md`).
  frostyhand raised it in a2aproject/A2A#2602.
- The same tests run on the official .NET SDK as well, in a fourth job (`a2a-dotnet-agent.patch`).
- `rederive.py` says in one line which file it could not read, and ends with 4, instead of a traceback or a wrong
  "differs". 0 stays for a comparison that was made (`tools/tsunagi/REDERIVE.md`).
- New: `tools/terms_frozen/`, a reader of whether a payment settled the terms whose digest left with the request when
  the offer changed afterwards (`terms-frozen-4.cjs`, 33 cases), 28 wrong readers with one line changed each, all caught,
  and `cross.py`, which runs it against the 17-case fixture fed8eb-arch posted on aaif/wg-agentic-commerce#17. That
  fixture has no licence and is not in this repository: `cross.py` takes its path and runs nothing of it unless its
  sha256 is the posted block's. An amount of zero or less never settles, and terms with an unpaired surrogate are
  refused before any digest, as minia2auk asked on the same thread. The digest text is written member by member, so
  names that look like numbers keep the key order of RFC 8785 section 3.2.3, as fed8eb-arch pointed out there; three
  cases check it against digests written by a separate Python program. On 2026-12-27 their 17 cases gave the same
  answer on "paid" here, and 24 of our 33 there. `tsunagi-preview` runs the self-test, which uses a stand-in instead of
  their file.
- The offline test of the re-derivation counter (`rederive_test.py`) no longer has a day written in it. It counted on 2026-12-20,
  and the board of 2026-12-28 was the first one outside the counter's seven nights from there, so the test failed on that board
  although the counter was right. It now counts on the night of the board it reads, and passes with the clock 400 days ahead.
- `tools/order_late_arrival/ucp_cancel_reply.py` has a second table, for a checkout that expires while its payment is still being looked
  at (evoleinik in Universal-Commerce-Protocol/ucp#1323). A Platform that stops asking at `expires_at` can stay without an answer even
  when the Business keeps the final status. The first table is as it was. Which of two answers to one key the program looked at used to
  depend on the order of a set, and with it the number of situations in some runs; it looks at both now.

## v0.3.0

This release fixes the corpora, the reusable workflow and the registry as the board ran them on 2026-12-27 (board commit
`0bd072a`, the sha256 of `ops/tsunagi/board.json` at that commit
`3d081b5512c806e5f1ae8d6eae8e603682c4e3ff53f5076e292977af1b311c49`, measured on repository commit `564f6e0`): 155 runs
of 61 implementations, 154 reproducing every expected answer, 143 of them scored by the board itself, 82 of them by
outside authors and organizations, and 46 pairs of implementations compared vector by vector. The other one,
`hs-vr03-reader` on `verdict-record-03-a867a23`, reproduces 90 of the 91 expected answers; the only difference is
`c03-entry-uppercase-hex`, a known difference whose reason is kept on the board in `board.json`.

- 56 corpora a single row can be scored on, each with its referee, its number of cases and the sha256 of its cases (or,
  for a corpus built during a run, the commit in its name) in [`releases/v0.3.0.json`](releases/v0.3.0.json). Compared
  with v0.2.0 by `release_manifest.py compare`: added `nosai-kvrm-reference-v1-5a0ac2b2`, `order-forgotten-key-v0`,
  `order-same-key-v0`, `order-second-answer-v0`, `verdict-record-05-blind-61c4828`; removed none; changed under the
  same name none. The manifest also names `tools/tsunagi/requirements/kvrm.txt`.
- Rows added to `tools/tsunagi/implementations.json`: `hs-order-same-key-python`, `hs-order-same-key-js`,
  `hs-order-forgotten-key-python`, `hs-order-forgotten-key-js`, `hs-order-second-answer-python`,
  `hs-order-second-answer-js`, `hs-vr05-reader`, `diggertydog-vrcheck-05`, `robertcprice-kvrm-receiptos-v1-control`,
  `robertcprice-kvrm-receiptos-v1-current`. Removed: none.
- New corpus `order-same-key-v0` (56 cases, refereed by the board with the order corpora): what a store answers and
  records when a key it has used comes back with the same or other terms. `tools/order_same_key/run_store.py` puts a
  running store to the same question, with a small SQLite example store and its wrong versions.
- `tsunagi-preview` also runs when a pull request changes only `tools/order_lost_ack/`, `tools/order_second_approval/` or
  `tools/order_same_key/`, whose self-tests it runs.
- `tools/order_same_key/run_race.py` sends requests to a running store at the same moment, in 50 rounds: one key with
  the same terms, one key with two sets of terms, and eight keys. `--busy-codes` names a store's "still in progress"
  codes, and `--big-amounts` adds two amounts above 2^53. The example store gains four wrong stores that are wrong only
  when requests come at once, and `--in-progress`. A store that holds in every round has only not been seen to race.
  `tsunagi-preview` runs `race_selftest.py`.
- `run_store.py` and `run_race.py` take `--amounts text`, which sends each amount as a decimal integer in text
  (`pairs_text.json`, 14 pairs, one of them two amounts of a token with 18 decimals), and `--unreadable-codes`, which
  counts a pair the store does not read apart from right and wrong. Each run says which form it sent. The example
  store gains the wrong store `text-as-double` and `--text-only`.
- New corpus `order-forgotten-key-v0` (26 cases, refereed by the board with the order corpora): a confirmation was lost, and
  the store may no longer remember the key when the agent asks. A "not found" counts only as far back as the store says it
  remembers, an order can be found by its checkout, and `resend` says whether a second order could come of sending again.
  fed8eb-arch asked for it in aaif/wg-agentic-commerce#16.
- New: `tools/order_second_answer/rules.json`, what the answer to a repeated order means in ACP, UCP, AP2, x402, MPP and the
  IETF idempotency key draft, as data that an agent can read: 60 rules for 14 places, each with the lines of the text it
  rests on at a pinned commit. A `409` has three meanings there. `check_sources.py --head` says which of those lines have
  changed since. With it the corpus `order-second-answer-v0` (105 cases, refereed by the board with the order corpora), two
  readers and a self-test. The first version, of the same night, had 73 cases and let an x402 request with a payment identifier and
  a credential after an MPP `401` go out again without asking whether the server still keeps the id and whether the payment
  inside has expired. That stood in a note only. It is now `if_known` in the rule, and `next` alone is on the safe side.
  fed8eb-arch found it in aaif/wg-agentic-commerce#17. Reading every rule again for the same fault gave 26 more cases: a
  `202` from an MPP NEAR Intents session is not the end and not a reason to pay again, UCP over MCP and ACP can say
  `complete_in_progress` in a `200`, the lost answer of every place has a rule, what a rule needs before the same request goes
  out again is data in UCP, MPP, ACP's Delegate Authentication and the IETF draft as well, and `keeps` says for each place
  how long the text makes a store remember a key, or that it does not say. The input of one earlier case, SA-49, has the shape
  UCP gives it now (the checkout is the `structuredContent`); its answer is as before.
- Making a night's board again no longer says `differs` because an author tagged a newer draft after that night. What a row
  says about its author's repository in that hour is taken from the night, and listed apart (`tools/tsunagi/REDERIVE.md`,
  section 1). The core and the verdict on every answer are as before.
- New corpus `verdict-record-05-blind-61c4828` (72 cases): the blind cases of the verdict record test vectors by Sencor AI, S.L.,
  whose answers were published only as salted commitments and opened on 2026-12-26. The board computes every commitment again
  before it uses them. Two rows: this project's -05 reader, whose answers were public the day before, and the vectors' own checker.
- New: `tools/approved_completion/`, a small seller written from the text of ACP SEP #325 (completion against the session the
  buyer approved), 34 wrong sellers with one rule left out each, and 13 further cases. The proposal's 32 cases let 14 of the
  34 through; with the 13 none.
- `run_store.py` takes `--same bytes`, for a store that takes only the same bytes for the same request, as UCP asks. The
  pair P-02 (the same terms with their members in another order) then wants a recorded refusal, `refused_bytes`, instead
  of the first answer. The example store gains `--raw-bytes`. `SPEC.md` says what ACP, UCP and x402 take for the same
  request, and that 409 means "still being processed" in the first and "this key is used up" in the other two.
- `tools/vr05`: a reader of draft-wright-verdict-record-04 and -05 written from the text, and its answers to 223 cases of
  the author's test vectors, published before the reveal of the 72 cases whose answers were never public. Its row
  on the board is `hs-vr05-reader`. `tsunagi-preview` runs its self-test and makes the answers again.
- The board core is `hs-tsunagi-board-core-v2`: it no longer holds the sha256 of the raw text a run printed or the raw
  report it wrote (`stdout_sha256`, `report_sha256`), because a program may print a clock. The first re-derivation of a
  night gave every answer and every grade again and differed only by four such digests. A re-derivation now lists them
  apart, and they change no verdict. The core an older board names is still checked, by `board_core.py --named`.
- `implementation_report.py` and `rederive.py` name a board run by its `board_sha256`, the value written inside
  `board.json`, instead of calling it the sha256 of `board.json`.
- An author whose repository has a row on the board can run the same cells in their own CI with one workflow file and
  nothing in it to fill in: `tsunagi-conformance.yml` called without inputs finds the rows that name the calling
  repository and runs every cell of them on the commit under test, with the board's commands, corpora, readings and
  toolchains. `row` names one row instead, `repository` and `ref` name another repository to test. `corpus` and `command`
  are no longer required. `ci_run.py` does the same outside GitHub, and `ci_run.py workflow` prints the file.
  `tsunagi-conformance-outside` calls it this way on every outside repository of the board.
- The summary of a conformance run names the repository its corpora and referee come from. It still said
  ogasurfproject-jpg/horizon-shield, where the board was until 2026-12-19, beside a commit of this repository.
- The project has its first two reviewers from outside the organization that started it, listed in `MAINTAINERS.md`
  with the areas they review. `GOVERNANCE.md`: a reviewer may name areas, and a change outside every named area does
  not wait.
- The first whole night made again by somebody outside this project: pipavlo82 made the board of 2026-12-26 again in a
  repository of their own, from the commits that board names, and every answer and every grade was the same. The board
  lists such runs under "Re-derived by". pipavlo82 has rows on the board, so this is an outside hand, not one without
  an interest.

Other changes since v0.2.0 are in the git log.

Known limits: one maintainer; some reference rows and corpora are fetched from the founding repository at a pinned
commit (ogasurfproject-jpg/horizon-shield `8399831b`, in `tools/tsunagi/hs_pin.json`); the MHW-0 corpus and the
two verdict record corpora are built during a run, so the manifest fixes them by the commit in their names, not by a
digest; the 82 passing runs of outside authors are their implementations, run by this project's board.

## v0.2.0

This release fixes the corpora, the reusable workflow and the registry as the board ran them on 2026-12-24 (board commit
`9c0944e`, the sha256 of `ops/tsunagi/board.json` at that commit
`53a598a2290dffa07b1412928f83e7e2e3eb5ef36eec7623ab2ca1e1cc1fc2ec`, measured on repository commit `5e2fbdd`): 145 runs
of 51 implementations, 144 reproducing every expected answer, 133 of them scored by the board itself, 79 of them by
outside authors and organizations, and 46 pairs of implementations compared vector by vector. The other one,
`hs-vr03-reader` on `verdict-record-03-a867a23`, reproduces 90 of the 91 expected answers; the only difference is
`c03-entry-uppercase-hex`, a known difference whose reason is kept on the board in `board.json`.

- 51 corpora a single row can be scored on, each with its referee, its number of cases and the sha256 of its cases (or,
  for a corpus built during a run, the commit in its name) in [`releases/v0.2.0.json`](releases/v0.2.0.json). Compared
  with v0.1.0 by `release_manifest.py compare`: added `a2a-card-sign-v01/s1-default-valued`,
  `a2a-card-sign-v01/s2-absent-required`, `nosai-agentavow-2026-12-reveal`, `nosai-kvrm-receiptos-v1-1691f0d0`,
  `order-second-approval-v0`, `verdict-record-03-a867a23`; removed none; changed under the same name none.
- Rows added to `tools/tsunagi/implementations.json`: `hs-order-second-approval-python`, `hs-order-second-approval-js`,
  `hs-vr03-reader`, `diggertydog-vrcheck`, `agentnomos-nomos-trust-chain-verifier`, `pipavlo82-receiptos-v1-control`,
  `pipavlo82-receiptos-v1-current`, `agentavow-nosai-2026-12-control`, `agentavow-nosai-2026-12-current`. Removed: none.
- The four official A2A SDKs (a2a-python, a2a-js, a2a-go and a2a-dotnet), measured in four ways:
  - common form ([`tools/tsunagi/common_form/`](tools/tsunagi/common_form/README.md)): an Agent Card that every reading of
    section 8.4.1 signs the same way, the check for it, and what each SDK answers on such cards;
  - candidate (`.github/workflows/tsunagi-candidate.yml`): one commit of an SDK on the 63 signed Agent Cards of
    a2a-card-sign-v01, compared with its main branch, started by hand;
  - served card ([`tools/tsunagi/served_card/`](tools/tsunagi/served_card/README.md)): what each SDK's server writes and
    whether each SDK's client accepts it, on cards made for the purpose;
  - census (`tools/tsunagi/common_form/census.py`): the Agent Cards a public registry lists, counted every week. It keeps
    counts and the sha256 of the whole frame, never a card, a name or an address.
- The common form check as one step of a GitHub workflow
  (`ogasurfproject-jpg/tsunagi/tools/tsunagi/common_form@FULL_COMMIT_SHA`), and as the packages a2a-common-form 0.2.1 on
  [PyPI](https://pypi.org/project/a2a-common-form/0.2.1/) and
  [npm](https://www.npmjs.com/package/a2a-common-form/v/0.2.1). With `--write`, it writes the card out again in common
  form, for its author to sign, leaving out the signatures and only members that say nothing under A2A 1.0; where only the
  author can decide, it writes no card and names the place. In 0.2.1, `--write` writes a card close to the 1 MiB limit on
  one line, so that the card it writes can be read again, and names `size` when even one line is too large; and the same
  check runs in a browser, with nothing to install, at <https://ogasurfproject-jpg.github.io/tsunagi/agent-card/>.
- A proposal, not part of the official A2A conformance suite: six Agent Card signature tests for ACTS
  ([`tools/tsunagi/acts/`](tools/tsunagi/acts/README.md)), run with the official runner on the official Python, JavaScript
  and Go SDKs.

Other changes since v0.1.0 are in the git log.

A correction to the v0.1.0 entry below: the digest it gives for `board.json` is the `board_sha256` written inside that
file, which covers the rest of its contents. The sha256 of the file itself at that commit is
`c14c71088f5e3703af48a901082ce6790950b559799d40ad934b6ccce8602925`.

Known limits: one maintainer; some reference rows and corpora are fetched from the founding repository at a pinned
commit (ogasurfproject-jpg/horizon-shield `8399831b`, in `tools/tsunagi/hs_pin.json`); the MHW-0 and verdict record
corpora are built during a run, so the manifest fixes them by the commit in their names, not by a digest; the served
card table and the candidate use cards made for the purpose, so their counts are not rates of anything in use; a
registry is not the whole of the cards in use, and a card listed there need not be in use.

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
