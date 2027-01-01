"""20 readers with one step of the text changed, and which cases notice them. Each is second.py with one place replaced.

    python3 wrong.py cases.json                         the 22 cases alone
    python3 wrong.py cases.json more_cases_inputs.json  with the 16 further ones
"""
import json
import pathlib
import sys

src = pathlib.Path(__file__).with_name("second.py").read_text(encoding="utf-8")
body = "import hashlib, json\n" + src[src.index("def canon"):src.index("def go(")]
W=[
("gate 2 looks at action events only",'for e in x}-set(reg)','for e in A}-set(reg)'),
("gate 2 looks at the claims too",'for e in x}-set(reg)','for e in x+I}-set(reg)'),
("gate 4 stands before gate 3",'    if len(set(ki))<len(ki) or len(set(ka))<len(ka): return inc("E-DUPLICATE-KEY")\n    L=("reference","authorize")\n','    L=("reference","authorize")\n'),
("the link key leaves scope_ref out",'return (t,e.get("scope_ref"),e[k])','return (t,e[k])'),
("content_digest goes before action_key",'(("action_key","ak"),("content_digest","digest"))','(("content_digest","digest"),("action_key","ak"))'),
("content_digest is never a link key",'(("action_key","ak"),("content_digest","digest"))','(("action_key","ak"),)'),
("an empty action_key is a name",'isinstance(e.get(k),str) and e[k]','isinstance(e.get(k),str)'),
("two nameless events of one ledger are a duplicate",'return ("unresolved",s,i)','return ("unresolved",s)'),
("a duplicate is noticed in the executions only",'len(set(ki))<len(ki) or ',''),
("the level of the claims is checked too",'for e in A): return inc("E-UNK','for e in A) or any(e.get("authority_level") not in L for e in I): return inc("E-UNK'),
("an absent list differs from an empty one",'(ci[k].get("delegation_lineage") or [])!=(xi[k].get("delegation_lineage") or [])','ci[k].get("delegation_lineage")!=xi[k].get("delegation_lineage")'),
("a lineage on one side only is no break",'is None and xi','is None or xi'),
("consequence_structured {} counts as absent",'e.get("consequence_structured") is not None','bool(e.get("consequence_structured"))'),
("a failure in any channel counts",'e.get("channel")=="consequence" and ',''),
("with both weak kinds, the reason is WEAK_SEMANTIC_EVIDENCE",'"DELEGATION_LINEAGE_BREAK" if brk else','"DELEGATION_LINEAGE_BREAK" if brk and brk==weak else'),
("weak gaps count in the score",'("MISMATCH",strong,None)','("MISMATCH",strong+weak,None)'),
("a level below the allowed one is a gap too",'L.index(e["authority_level"])>L.index(','L.index(e["authority_level"])!=L.index('),
("the level is compared for linked events only",'for e in A)\n    brk','for e,k in zip(A,ka) if k in ki)\n    brk'),
("an execution that nobody announced is not a gap",'len(set(ki)^set(ka))','len(set(ki)-set(ka))'),
("a second strong consequence is not counted",'strong+=s2','strong+=min(s2,1)'),
]
GATE3 = '    if len(set(ki))<len(ki) or len(set(ka))<len(ka): return inc("E-DUPLICATE-KEY")\n'
right = {}
exec(body, right)
cases = [c for f in sys.argv[1:] for c in json.load(open(f, encoding="utf-8"))]
good = [right["ans"](c) for c in cases]
passed = 0
for name, a, b in W:
    assert body.count(a) == 1, (name, body.count(a))
    t = body.replace(a, b)
    if name.startswith("gate 4 stands"):
        t = t.replace('return inc("E-UNKNOWN-AUTHORITY-LEVEL")\n', 'return inc("E-UNKNOWN-AUTHORITY-LEVEL")\n' + GATE3)
    m = {}
    exec(t, m)
    bad = [c["name"][:3] for c, g in zip(cases, good) if m["ans"](c) != g]
    passed += not bad
    print("noticed" if bad else "PASSES ", name, *bad[:4])
print(f"{len(cases)} cases: {passed} of {len(W)} wrong readers give the right answer to all")
