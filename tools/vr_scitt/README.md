# Verdict records carried as SCITT Signed Statements: a checker written from the public text

Sencor AI, S.L. signed four [verdict records](https://datatracker.ietf.org/doc/draft-wright-verdict-record/) on 26 November 2026
and asked us to check them with our own software. They are in
[`scitt-composition`](https://github.com/diggertydog/verdict-record-test-vectors/tree/61c4828c7bb01fb58f8dbf0e609ee8732ffc96df/scitt-composition)
of their test vectors. This folder is the checker, published first, and [its result](#the-result).

| file | what it is |
|---|---|
| `vr_scitt_03.py` | the checker. CBOR, COSE_Sign1, the Sigstore bundle, the rule and the container are read here. The record itself is read by [`vr_read_05.py`](../vr05), our reader of the draft. It opens no connection |
| `selftest.py` | checks on signatures, certificates, a log and records made here, each breaking one point, offline |
| `fetch_items.py` | gets the two evidence items that the folder names but does not hold, and checks their SHA-256 |
| `make_result.py` | writes the result file from the checker's report, and decides nothing |
| `horizon-shield.outsider-check-result.json`, `….sigstore.json` | the result, and the signature over it |

## The result

From [the run](https://github.com/ogasurfproject-jpg/tsunagi/actions/runs/53170774023) at commit `e73434f2`, 1 January 2027, 17:08 UTC,
with the network off:

| | verdict | steps 1, 2, 3 | why |
|---|---|---|---|
| `current/v1`, `late-correction/v1`, `late-correction/v2`, `unrecognized/v1` | accept | PASS, PASS, PASS | |
| `altered-1`, one word of the record changed | held | PASS, PASS, FAIL | the rule run again gives another result, and the container does not carry these bytes |
| `altered-2`, one item of the evidence taken away | held | PASS, NOT RUN, NOT RUN | the record cites an item that is not held |
| `altered-3`, one bit of the container's signature changed | held | PASS, PASS, PASS | the signature does not hold, so nothing shows that the record is its writer's |

The file also lists the places where the text left a choice, and what was chosen. Two of these choices were written down only
after the result was signed, so its list does not have them: a container without CBOR tag 18 is read, and where more than one bundle
signs the same list the earliest log time counts. Neither comes up in the four records.

## Run it

```
pip install "cryptography>=42"
python3 -I -B tools/vr_scitt/selftest.py
git clone https://github.com/diggertydog/verdict-record-test-vectors vectors && git -C vectors checkout 61c4828c7bb01fb58f8dbf0e609ee8732ffc96df
python3 -I -B tools/vr_scitt/fetch_items.py vectors/scitt-composition items
python3 -I -B tools/vr_scitt/vr_scitt_03.py vectors/scitt-composition items
```

The last command checks the four records and three altered copies of one of them, and can run with the network off.

## How it was written, and what was seen

It was written on 1 January 2027 with the help of an AI model, from `RULE.md`, `policy.json`, `anchors.json`, `FETCH.json` and the
posted text of the draft. The Python files of that folder, its `results.json` and its `README.md` were not opened. Signatures and
certificates are read by the package `cryptography`. Where the text leaves a choice, the checker takes one and names it in
`READINGS`.

It was run on the four records while it was written. The result that counts is the signed one, made after this folder was public. A
second reader was written by another session of an AI model from the same files, without this one. The two were then compared on 135
made cases, most of them built to be refused, and that session read this code looking for a way through. What it found was closed
here before this folder was public: a bundle with a member of another type stopped the checker.

The result file is signed in a run of [the workflow](../../.github/workflows/verdict-record-scitt.yml) on `main`. To check the
signature, with cosign 3:

```
cosign verify-blob --bundle horizon-shield.outsider-check-result.sigstore.json \
  --certificate-identity https://github.com/ogasurfproject-jpg/tsunagi/.github/workflows/verdict-record-scitt.yml@refs/heads/main \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com horizon-shield.outsider-check-result.json
```

Sencor asked for this check. Nobody at Sencor saw the checker before it was here, and they paid nothing for it.

## What it does not show

- It checks that the records follow their rule and carry the signatures they should. It does not say whether a figure is right.
- The receipts of the transparency service in the containers are not checked.
- The certificate chain is checked as far as `RULE.md` lists, and no further.
