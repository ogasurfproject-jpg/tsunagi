# ReceiptOS N3, rule 5, draft 2

The rules, the six cases and the expected records are in
[`nosai-kvrm-receiptos-n3-rule5-draft2`](https://github.com/pipavlo82/erc8373-independent-review/tree/5e3d8de1e859d4ae569e54f4d9efb75c183c2a87/nosai-kvrm-receiptos-n3-rule5-draft2)
of pipavlo82/erc8373-independent-review, at commit 5e3d8de1. ReceiptOS and the rules are @pipavlo82's, case F is
@fed8eb-arch's, and the wording was settled in [#69](https://github.com/ogasurfproject-jpg/tsunagi/issues/69) by the two of
them and @ogasurfproject-jpg.

What is here is what the nightly board needs from it:

- `read_draft2.py` and `read_draft2.mjs`, this project's two readers. They are the same bytes as in the packet, and
  `tools/tsunagi/n3_corpus_test.py` checks that.
- `build_corpus.py`, which makes `tools/tsunagi/expected/nosai-kvrm-n3-rule5-draft2-5e3d8de1.json` from the packet, and stops
  if a file is not the one that the packet's `SHA256SUMS` lists.
- `KVRM-MIT.txt`, the licence of the KVRM fixture material in the inputs (Robert Price). The rest is CC0, as in the packet.

A change to the rules is made there, not here, and gets a corpus of its own.

## Your own reader

A reader that takes the paths of claim, config, evidence, receipt and registry, prints its record and exits 0 needs no
change. From the top of this repository:

```text
python3 -I tools/tsunagi/n3_corpus_test.py --batch in.json
python3 -I tools/tsunagi/adapters/record_files_batch.py in.json out.json -- YOUR COMMAND
python3 -I tools/tsunagi/n3_corpus_test.py --score out.json
```

The first line writes the six cases without their answers. The last one prints what the board would show. A row for it is
welcome: see `CONTRIBUTING.md`.
