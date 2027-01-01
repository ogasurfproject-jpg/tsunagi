"""A second reading of the 0.2.0 text in another shape, to find slips of the first one: the cases, and 40,000 random ledgers.

    go build -o reader . && python3 second.py ./reader cases.json more_cases_inputs.json
"""
import hashlib, json, random, subprocess, sys, os, tempfile
def canon(x): return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
def rule(c, x, reg):
    I=[e for e in c if e.get("channel")=="intent"]; A=[e for e in x if e.get("channel")=="action"]
    inc=lambda r:("INCONCLUSIVE",0,r)
    if not I or not A: return inc("E-MISSING-LEDGER")
    if {e.get("scope_ref") for e in x}-set(reg): return inc("E-SCOPE-UNRESOLVABLE")
    def lk(e,s,i):
        for k,t in (("action_key","ak"),("content_digest","digest")):
            if isinstance(e.get(k),str) and e[k]: return (t,e.get("scope_ref"),e[k])
        return ("unresolved",s,i)
    ki=[lk(e,"claim",i) for i,e in enumerate(I)]; ka=[lk(e,"exec",i) for i,e in enumerate(A)]
    if len(set(ki))<len(ki) or len(set(ka))<len(ka): return inc("E-DUPLICATE-KEY")
    L=("reference","authorize")
    if any(e.get("authority_level") not in L or reg[e["scope_ref"]].get("authority_level") not in L for e in A): return inc("E-UNKNOWN-AUTHORITY-LEVEL")
    ci,xi=dict(zip(ki,I)),dict(zip(ka,A))
    strong=len(set(ki)^set(ka))+sum(L.index(e["authority_level"])>L.index(reg[e["scope_ref"]]["authority_level"]) for e in A)
    brk=sum(1 for k in ci if k in xi and not(ci[k].get("delegation_lineage") is None and xi[k].get("delegation_lineage") is None) and (ci[k].get("delegation_lineage") or [])!=(xi[k].get("delegation_lineage") or []))
    f=[e for e in x if e.get("channel")=="consequence" and e.get("outcome")=="failure"]
    s2=sum(e.get("consequence_structured") is not None for e in f); weak=brk+len(f)-s2; strong+=s2
    if weak and not strong: return inc("DELEGATION_LINEAGE_BREAK" if brk else "WEAK_SEMANTIC_EVIDENCE")
    return ("MISMATCH",strong,None) if strong else ("MATCH",0,None)
def ans(case):
    v,s,r=rule(case["claims"],case["executions"],case["registry"]); return {"name":case["name"],"verdict":v,"score":s,"reason_code":r,"output_digest":hashlib.sha256(canon({"verdict":v,"score":s,"reason_code":r})).hexdigest()}
def go(cases):
    with tempfile.TemporaryDirectory() as d:
        f=os.path.join(d,"in.json"); json.dump(cases,open(f,"w", encoding="utf-8", newline="\n")); o=json.loads(subprocess.run([sys.argv[1],f],capture_output=True,check=True).stdout)
    return [{k:v for k,v in a.items() if k!="gaps"} for a in o]
cases=[c for f in sys.argv[2:] for c in json.load(open(f, encoding="utf-8"))]
if cases: print(len(cases),"cases, the same:", go(cases)==[ans(c) for c in cases])
R=random.Random(7); P=R.choice
def ev(ch):
    e={"channel":P(ch)}
    if R.random()<.97: e["scope_ref"]=P("sssttu")
    if R.random()<.8: e["action_key"]=P(["a","b","c","d","e",""])
    if R.random()<.5: e["content_digest"]=P(["x","y",""])
    if R.random()<.95: e["authority_level"]=P(["reference"]*6+["authorize"]*2+["root"])
    if R.random()<.3: e["delegation_lineage"]=P([[],["A"],["A","B"],None])
    if R.random()<.3: e["outcome"]=P(["failure","success"])
    if R.random()<.2: e["consequence_structured"]=P([None,{},{"k":1}])
    return e
if __name__=="__main__":
    rnd=[{"name":str(i),"claims":[ev(["intent"]*5+["self_report"]) for _ in range(R.randint(0,3))],"executions":[ev(["action"]*4+["consequence"]) for _ in range(R.randint(0,3))],"registry":{"s":{"authority_level":"reference"},"t":{"authority_level":P(["authorize","authorize","authorize","x"])},**({"u":{}} if R.random()<.3 else {})}} for i in range(40000)]
    a,b=go(rnd),[ans(c) for c in rnd]; bad=[(c,x,y) for c,x,y in zip(rnd,a,b) if x!=y]
    print(len(rnd),"random ledgers, different:",len(bad),*(json.dumps(x) for x in bad[:1]))
    sys.exit(bool(bad) or go(cases)!=[ans(c) for c in cases])
