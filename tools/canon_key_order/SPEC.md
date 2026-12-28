# canon-key-order-v0: the member order of RFC 8785

A corpus of 18 JSON texts and, for each, the bytes RFC 8785 (JCS) gives it. It tests one rule, section 3.2.3: the names of
every object are sorted by their UTF-16 code units, compared as unsigned integers, at every level, and an array keeps its
order. "Every level" takes in objects in arrays, also in arrays inside arrays. A name that looks like a number is a string
like any other: "10" comes before "9". Every value is a string or an integer of magnitude below 2^53, so the numbers of
section 3.2.2.3 are not tested here; an integer is written in plain decimal. Strings are written as section 3.2.2.2 says,
no whitespace is written (section 3.2.1), and the bytes are UTF-8 (section 3.2.4). No object in the corpus has the same
name twice: section 3.1 does not allow it, and what a writer does with such input is outside this corpus.

## Why these cases

Writers that are right on ASCII names part in two places.

- A JavaScript object lists the names that are array indices, "0" to "4294967294", first and in number order, whatever
  order they were added in. Section 3.2.3 ties its order to the string type of ECMAScript, not to the order in which an
  ECMAScript object lists its names. Sorting the names into a new object and calling `JSON.stringify` on it is therefore
  not RFC 8785 whenever such a name is next to another name that should come before it. "4294967295" is not an index, and
  neither are "01", "-1" or "1.5".
- Python's `json.dumps(sort_keys=True)` and Go's `encoding/json` sort by code point. That is UTF-16 order except where a
  name above U+FFFF (two code units from U+D800) meets one from U+E000 to U+FFFF.

The cases put those names at the top, in nested objects, in objects in arrays, beside the empty name and around the last
array index. Two are RFC 8785's own: the test data of section 3.2.3, whose order the RFC lists, and its plain English
order ("", "a", "aa", "ab").

## How the expected bytes are made

`build_corpus.py` writes `tools/tsunagi/expected/canon-key-order-v0.json` from two writers of this project, `writer.py`
(Python, standard library) and `writer.mjs` (Node), each written from RFC 8785 alone. It stops unless both give the same
bytes for every case and the RFC's sample comes out in the RFC's order. `--check` builds again and compares with the file.
`selftest.py` also runs four plausible wrong writers; each fails at least one case.

## On the board

`"parse": "batch_canonical_referee"`. The board writes `[{"name", "input"}]`, each input a JSON text; your command writes
`{"<name>": {"canonical_hex": "<lower case hex>"}}` and the board compares the bytes exactly. Two rows, both this
project's: `hs-canon-key-order-python` (`writer.py`) and `hs-canon-key-order-js` (`writer.mjs`). They are not independent
of each other or of the corpus; a writer by anyone else is welcome as a row.
