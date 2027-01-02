"""R-BLACKBOX-RECONCILE 0.2.2, whole answers: verdict, score, reason, both digests, and every gap with its address.
Written from the text (sha256 ee100bee...). We took part in its drafting, so this is not a blind reader.

    python3 reader.py answers cases.json                          our answers to these cases
    python3 reader.py compare ANSWERS.json cases.json [more ...]  the same, held against a file of answers
    python3 reader.py slips cases.json [more ...]                 readers with one step of the text changed, and which cases notice them
"""
import hashlib
import json
import pathlib
import sys

LEVELS = ("reference", "authorize")
ORDER = ("type", "subtype", "scope_ref", "digest", "ledger", "event_index")
KINDS = {"SAID_NOT_DONE": ("MISMATCH_SET", "STRONG"), "DONE_NOT_SAID": ("MISMATCH_SET", "STRONG"),
         "DELEGATION_LINEAGE_BREAK": ("MISMATCH_DELEGATION", "WEAK"), "PARAM_OUT_OF_SCOPE": ("MISMATCH_SCOPE", "STRONG"),
         "CONSEQUENCE_MISMATCH": ("MISMATCH_CONSEQUENCE_STRUCTURED", "STRONG"),
         "CONSEQUENCE_NARRATIVE": ("MISMATCH_CONSEQUENCE_NARRATIVE", "WEAK")}


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def rule(claims, executions, registry):
    intents = [(i, e) for i, e in enumerate(claims) if e.get("channel") == "intent"]
    actions = [(i, e) for i, e in enumerate(executions) if e.get("channel") == "action"]
    stop = lambda reason: ("INCONCLUSIVE", 0, reason, [])
    if not intents or not actions:
        return stop("E-MISSING-LEDGER")
    if any(e.get("scope_ref") not in registry for e in executions):
        return stop("E-SCOPE-UNRESOLVABLE")

    def key(e, side, i):
        for kind in ("action_key", "content_digest"):
            if isinstance(e.get(kind), str) and e[kind]:
                return kind, e.get("scope_ref"), e[kind]
        return "unresolved", side, i

    said = [(key(e, "claim", i), i, e) for i, e in intents]
    done = [(key(e, "exec", i), i, e) for i, e in actions]
    say, do = {k: (i, e) for k, i, e in said}, {k: (i, e) for k, i, e in done}
    if len(say) < len(said) or len(do) < len(done):
        return stop("E-DUPLICATE-KEY")
    if any(level not in LEVELS for _, e in actions for level in (e.get("authority_level"), registry[e["scope_ref"]].get("authority_level"))):
        return stop("E-UNKNOWN-AUTHORITY-LEVEL")

    gaps = []

    def gap(subtype, ledger, i, e, text=None):
        gaps.append({"type": KINDS[subtype][0], "subtype": subtype, "strength": KINDS[subtype][1], "scope_ref": e.get("scope_ref") or "",
                     "digest": (text or e).get("content_digest") or "", "ledger": ledger, "event_index": i})

    for k, i, e in said:
        if k not in do:
            gap("SAID_NOT_DONE", "claims", i, e)
    for k, i, e in done:
        if k not in say:
            gap("DONE_NOT_SAID", "executions", i, e)
        else:
            a, b = say[k][1].get("delegation_lineage"), e.get("delegation_lineage")
            if (a or []) != (b or []):
                gap("DELEGATION_LINEAGE_BREAK", "executions", i, e)
        if LEVELS.index(e["authority_level"]) > LEVELS.index(registry[e["scope_ref"]]["authority_level"]):
            gap("PARAM_OUT_OF_SCOPE", "executions", i, e)
    for i, e in enumerate(executions):
        if e.get("channel") == "consequence" and e.get("outcome") == "failure":
            gap("CONSEQUENCE_MISMATCH" if e.get("consequence_structured") is not None else "CONSEQUENCE_NARRATIVE", "executions", i, e)
    gaps.sort(key=lambda g: [g[m] for m in ORDER])
    strong = [g for g in gaps if g["strength"] == "STRONG"]
    if gaps and not strong:
        broken = any(g["subtype"] == "DELEGATION_LINEAGE_BREAK" for g in gaps)
        return "INCONCLUSIVE", 0, "DELEGATION_LINEAGE_BREAK" if broken else "WEAK_SEMANTIC_EVIDENCE", gaps
    return ("MISMATCH", len(strong), None, gaps) if strong else ("MATCH", 0, None, gaps)


def answer(case):
    verdict, score, reason, gaps = rule(case["claims"], case["executions"], case["registry"])
    seen = {"verdict": verdict, "score": score, "reason_code": reason}
    return {"name": case["name"], **seen, "output_digest": digest(seen), "diagnostics_digest": digest({"gaps": gaps}), "gaps": gaps}


# Each one is this file with one place replaced: name, old text, new text.
SLIPS = [
    ("gate 2 looks at the actions only", 'not in registry for e in executions)', 'not in registry for _, e in actions)'),
    ("gate 2 looks at the claims too", 'not in registry for e in executions)', 'not in registry for e in executions + claims)'),
    ("the link key leaves scope_ref out", 'return kind, e.get("scope_ref"), e[kind]', 'return kind, e[kind]'),
    ("content_digest goes before action_key", '("action_key", "content_digest"):', '("content_digest", "action_key"):'),
    ("content_digest is never a link key", '("action_key", "content_digest"):', '("action_key",):'),
    ("an empty action_key is a name", 'isinstance(e.get(kind), str) and e[kind]:', 'isinstance(e.get(kind), str):'),
    ("two nameless events of one ledger are a duplicate", 'return "unresolved", side, i', 'return "unresolved", side'),
    ("nameless events of the two ledgers match", 'return "unresolved", side, i', 'return "unresolved", i'),
    ("a duplicate is noticed in the executions only", 'len(say) < len(said) or ', ''),
    ("a duplicate is noticed in the claims only", ' or len(do) < len(done)', ''),
    ("the level of the claims is checked too", 'for _, e in actions for level in (e.get("authority_level"), registry[e["scope_ref"]].get("authority_level"))',
     'for _, e in actions + intents for level in (e.get("authority_level"), registry.get(e.get("scope_ref"), {}).get("authority_level"))'),
    ("gate 4 stands before gate 3", None, None),
    ("an absent list differs from an empty one", '(a or []) != (b or [])', 'a != b'),
    ("a lineage on one side only is no break", '(a or []) != (b or [])', 'a is not None and b is not None and a != b'),
    ("the order in a lineage does not count", '(a or []) != (b or [])', 'sorted(a or []) != sorted(b or [])'),
    ("consequence_structured {} counts as absent", 'e.get("consequence_structured") is not None', 'e.get("consequence_structured")'),
    ("a failure in any channel counts", 'e.get("channel") == "consequence" and ', ''),
    ("every consequence counts, also one that went well", ' and e.get("outcome") == "failure"', ''),
    ("with both weak kinds the reason is WEAK_SEMANTIC_EVIDENCE", 'broken = any(', 'broken = all('),
    ("weak gaps count in the score", '"MISMATCH", len(strong)', '"MISMATCH", len(gaps)'),
    ("a level below the allowed one is a gap too", 'LEVELS.index(e["authority_level"]) >', 'LEVELS.index(e["authority_level"]) !='),
    ("the level is compared for linked events only", '        if LEVELS.index(e["authority_level"])', '        if k in say and LEVELS.index(e["authority_level"])'),
    ("an action that nobody announced is no gap", '        if k not in say:\n            gap("DONE', '        if k not in say:\n            0 and gap("DONE'),
    ("two equal gaps are counted once", '    strong = [g for g in gaps',
     '    gaps = [g for n, g in enumerate(gaps) if not any(all(g[m] == h[m] for m in ORDER[:4]) for h in gaps[:n])]\n    strong = [g for g in gaps'),
    ("the place is counted among the intents or actions alone", None, None),
    ("a delegation gap carries the claim's digest", 'BREAK", "executions", i, e)', 'BREAK", "executions", i, e, say[k][1])'),
    ("a delegation gap names the claim", 'BREAK", "executions", i, e)', 'BREAK", "claims", *say[k])'),
    ("the place is counted from 1", '"event_index": i}', '"event_index": i + 1}'),
    ("the gaps stay in the order they were found", '    gaps.sort(key=lambda g: [g[m] for m in ORDER])\n', ''),
]


def slipped(name, old, new):
    text = pathlib.Path(__file__).read_text(encoding="utf-8")
    if name.startswith("gate 4"):
        a, b = text.index("    if len(say) < len(said)"), text.index("    if any(level not in LEVELS")
        text = text[:a] + text[b:text.index("    gaps = []\n")] + text[a:b] + text[text.index("    gaps = []\n"):]
    elif name.startswith("the place is counted among"):
        for ledger, channel in (("claims", "intent"), ("executions", "action")):
            old = f'(i, e) for i, e in enumerate({ledger}) if e.get("channel") == "{channel}"'
            assert text.count(old) == 1, old
            text = text.replace(old, f'(i, e) for i, e in enumerate(e for e in {ledger} if e.get("channel") == "{channel}")')
    else:
        head, tail = text.split("# Each one is this file", 1)
        assert head.count(old) == 1, (name, head.count(old))
        text = head.replace(old, new) + "# Each one is this file" + tail
    space = {"__name__": "slip", "__file__": __file__}
    exec(compile(text, name, "exec"), space)
    return space["answer"]


def main(what, files):
    theirs = json.load(open(files.pop(0), encoding="utf-8")) if what == "compare" else []
    theirs = {a["name"]: a for a in (theirs["answers"] if isinstance(theirs, dict) else theirs)}
    cases = [c for f in files for c in json.load(open(f, encoding="utf-8"))]
    if what == "answers":
        print(json.dumps({"rule_sha256": "ee100bee45291e07fc2f7819e6abee8e95a1ce381fa3679ffa00ecb2dbfe3b85",
                          "answers": [answer(c) for c in cases]}, indent=1, ensure_ascii=False))
        return False
    if what == "compare":
        def seven(a):
            return {**{k: a[k] for k in ("verdict", "score", "reason_code", "output_digest", "diagnostics_digest")},
                    "gaps": [{k: g[k] for k in (*ORDER, "strength")} for g in a["gaps"]]}
        other = [c["name"] for c in cases if seven(answer(c)) != seven(theirs[c["name"]])]
        print(f"{len(cases)} cases, {sum(len(answer(c)['gaps']) for c in cases)} gaps. Different from the file: {len(other)}", *other)
        return bool(other)
    right, passed = [answer(c) for c in cases], 0
    for slip in SLIPS:
        wrong = slipped(*slip)
        seen = [c["name"][:3] for c, r in zip(cases, right) if wrong(c) != r]
        passed += not seen
        print("noticed" if seen else "PASSES ", slip[0], *seen[:4], *(["..."] if seen[4:] else []))
    print(f"{len(cases)} cases: {passed} of {len(SLIPS)} give the right answer to all")
    return False


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
