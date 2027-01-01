"""Checker for draft-wright-verdict-record-03, a corrected copy of vr_check.py (-01, e1cf6085).
Written from the -03 text (sha256 7d2d6163...) and lines 1-136 of the vector README at a867a23b
(file format, held modules by name, test-only formats and rules). The reference checker and the
held/ modules were not read.  Standard library only.
Usage: python3 -I -B vr_check_03.py <masked_dir> <out.json>

Readings where the -03 text leaves a choice are in READINGS and cited where used (Q-n).
Readings kept from vr_check.py keep their R-n number."""
import base64, datetime, decimal, hashlib, json, os, re, sys

READINGS = {
    "R2": "Depth: the record object is level 1, each object or array inside adds one; deeper than 32 is "
          "refused (now stated in -03 2.1).",
    "R3": "Control characters: \\b \\t \\n \\f \\r where one applies, else \\u00xx lowercase (now stated in -03 2.1).",
    "R13": "Policy validity is judged before the bytes: an invalid policy gives no verdict even when the "
           "bytes would be refused (-03 does not order the two).",
    "R14": "application/json: an item verifies when its bytes are strict JSON by 2.1 (strict-JSON and nesting "
           "rules only). -03 Appendix B still lists this as open.",
    "Q1": "Hex form is a rule of 2.1 (-03 2.1: 'a rule of form that this section states and Section 2.2 "
          "applies to a member, such as the form of a time or of hex, is a rule of this section'). A string "
          "in a digest position (supersedes, evidence[].sha256, body.claim.ref.sha256) that holds characters "
          "other than 0-9a-f, or an odd count of them, breaks 2.1 and is refused before any step, even inside "
          "evidence. Lowercase hex of a length other than 64 breaks 2.2 (in evidence: step 2 FAIL).",
    "Q2": "check that is present but has a member other than rule, inputs, result, or a rule that is not a "
          "non-empty string, or no result: step 1 FAIL (2.2 exempts check from refusal before the steps).",
    "Q3": "Step 3 order: rule judgement PASSes first (first sentence of step 3); then a check that does not "
          "name a rule and give a result is NOT RUN; then inputs are resolved.",
    "Q4": "An input bound to an item that is held but that step 2 does not rely on is NOT RUN and its pointer "
          "is not read; an input bound to an item not held is NOT RUN.",
    "Q5": "A value in check.inputs that is neither a string nor an object cannot be resolved: FAIL of step 3.",
    "Q6": "For a rule the checker holds, the set of input names and the type of each input that was read are "
          "checked even when another input is NOT RUN, because a FAIL outranks a NOT RUN within step 3.",
    "Q7": "An item's upper_time_bound (the vector field) is compared with the citing record's bound for every "
          "item, not only for cited verdict records (-03 4.3: 'An item's verification can give it an upper "
          "time bound'). Compared as strings when both are in the 2.1 form; a bound not in that form is not "
          "relied on (Appendix B leaves it open).",
    "Q8": "A cited verdict record is relied on only when its own state is released, checked with its own "
          "upper_time_bound; with no bound its state is held (Section 3), so it is not relied on.",
    "Q9": "Citation depth: the record checked is depth 0; an item at depth d is followed only when "
          "d <= citation_depth.",
    "Q10": "Held hop formats (hold names the modules): appendix_a2_hops_parse_only = a hop item meets the "
           "format when it is strict JSON (signature not checked); appendix_a2_hops_signature_required = the "
           "format requires a signature this checker can not verify on these hops, so no hop item meets it. "
           "Without either module the checker holds no rules for the hop format.",
    "Q11": "Rule at-least takes integers only (a JSON number with a fraction, even 3.0, is the wrong type).",
    "Q12": "Pointer items: strict JSON (UTF-8, no BOM, no duplicate member, no lone surrogate) and depth <= 32; "
           "numbers of any form, compared by mathematical value (Decimal); integer range not applied.",
    "Q13": "Step 1: a kind not listed in judgement_kinds with rule judgement FAILs; any string is a kind.",
    "Q14": "An evidence index with no entry there (evidence not an array, or index out of range) cannot be "
           "resolved: FAIL of step 3. When the entry exists but step 2 FAILed on the evidence array, step 2 "
           "relies on no item, so the input is NOT RUN (Q4).",
}

OPAQUE = "urn:example:verdict-record:format:opaque"
NEVER = "urn:example:verdict-record:format:never-verifies"
VR = "verdict-record/1"
HOP = "https://datatracker.ietf.org/doc/draft-durga-agenttrust-trace-verification/"
RULE_AT_LEAST = "urn:example:verdict-record:rule:at-least"
RULE_EQUALS = "urn:example:verdict-record:rule:equals"
RULE_A2 = "urn:example:verdict-record:rule:hop-continuity-attenuation:v1"
INT_MAX = 2 ** 53 - 1
TIME_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})\.\d{6}Z$")
HEX_CHARS = re.compile(r"^[0-9a-f]*$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
ALLOWED = {"v", "kind", "key", "version", "supersedes", "writer", "actor", "act_time",
           "evidence", "check", "body"}
REQUIRED = {"v", "kind", "key", "version", "writer", "body"}
POLICY_DEFINED = {"judgement_kinds", "formats", "citation_depth", "inputs_from_evidence_only"}


class Refuse(Exception):
    def __init__(self, section, why):
        super().__init__(why)
        self.section = section


class Bad(Exception):
    pass


def _esc(s):
    out = ['"']
    short = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    for ch in s:
        if ch in short:
            out.append(short[ch])
        elif ord(ch) < 0x20:
            out.append("\\u%04x" % ord(ch))  # R3
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def canon(v):
    if v is None:
        return "null"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, str):
        return _esc(v)
    if isinstance(v, list):
        return "[" + ",".join(canon(x) for x in v) + "]"
    if isinstance(v, dict):
        # ASCII names only (2.1), so code-point order equals UTF-16 order
        return "{" + ",".join(_esc(k) + ":" + canon(v[k]) for k in sorted(v)) + "}"
    raise Bad("non-integer number")


def _pairs(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise Bad("duplicate member " + k)
        d[k] = v
    return d


def _nofloat(s):
    raise Bad("number with a fraction or exponent: " + s)


def _noconst(s):
    raise Bad("constant " + s)


def _chk_str(s):
    for ch in s:
        if 0xD800 <= ord(ch) <= 0xDFFF:
            raise Bad("lone surrogate")


def _walk(v, level, record):
    if isinstance(v, (dict, list)):
        if level > 32:
            raise Bad("nested deeper than 32 levels")  # R2
        items = v.items() if isinstance(v, dict) else enumerate(v)
        for k, x in items:
            if isinstance(k, str):
                _chk_str(k)
                if record and any(ord(c) > 0x7F for c in k):
                    raise Bad("member name outside ASCII")
            _walk(x, level + 1, record)
    elif isinstance(v, str):
        _chk_str(v)
    elif isinstance(v, bool) or v is None:
        pass
    elif isinstance(v, int):
        if record and not (-INT_MAX <= v <= INT_MAX):
            raise Bad("integer out of range")


def strict_parse(b, record=True):
    """record=True: all of 2.1 for a record's bytes. record=False: strict JSON and nesting only (Q12)."""
    if b.startswith(b"\xef\xbb\xbf"):
        raise Bad("byte-order mark")
    try:
        t = b.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise Bad("not UTF-8")
    try:
        v = json.loads(t, object_pairs_hook=_pairs,
                       parse_float=_nofloat if record else decimal.Decimal, parse_constant=_noconst)
    except Bad:
        raise
    except (ValueError, RecursionError) as e:
        raise Bad("not JSON: %s" % e)
    _walk(v, 1, record)
    return v


def time_ok(s):
    if not isinstance(s, str):
        return False
    m = TIME_RE.match(s)
    if not m:
        return False
    y, mo, d, h, mi, se = (int(x) for x in m.groups())
    if h > 23 or mi > 59 or se > 59:
        return False
    try:
        datetime.date(y, mo, d)
    except ValueError:
        return False
    return True


def hex_form_bad(s):
    """True when a string in a digest position breaks the hex form of 2.1 (Q1)."""
    return isinstance(s, str) and (not HEX_CHARS.match(s) or len(s) % 2 == 1)


def entry_ok(e):
    return (isinstance(e, dict) and set(e) == {"sha256", "format"}
            and isinstance(e["sha256"], str) and HEX64.match(e["sha256"]) is not None
            and isinstance(e["format"], str) and e["format"] != "")


def parse_record(b):
    """2.1-2.3. Returns the record dict or raises Refuse(section)."""
    # --- Section 2.1
    try:
        v = strict_parse(b, record=True)
        if not isinstance(v, dict):
            raise Bad("not an object")
        if canon(v).encode("utf-8") != b:
            raise Bad("not canonical")
    except Bad as e:
        raise Refuse("2.1", str(e))
    if "act_time" in v and isinstance(v["act_time"], str) and not time_ok(v["act_time"]):
        raise Refuse("2.1", "act_time form")
    if "supersedes" in v and hex_form_bad(v["supersedes"]):
        raise Refuse("2.1", "supersedes hex form")  # Q1
    if isinstance(v.get("evidence"), list):
        for e in v["evidence"]:
            if isinstance(e, dict) and hex_form_bad(e.get("sha256")):
                raise Refuse("2.1", "evidence sha256 hex form")  # Q1
    body = v.get("body")
    if isinstance(body, dict) and isinstance(body.get("claim"), dict):
        ref = body["claim"].get("ref")
        if isinstance(ref, dict) and hex_form_bad(ref.get("sha256")):
            raise Refuse("2.1", "body.claim.ref sha256 hex form")  # Q1
    # --- Section 2.2 (other than evidence and check)
    extra = set(v) - ALLOWED
    if extra:
        raise Refuse("2.2", "member not allowed: " + ",".join(sorted(extra)))
    miss = REQUIRED - set(v)
    if miss:
        raise Refuse("2.2", "member missing: " + ",".join(sorted(miss)))
    if v["v"] != VR:
        raise Refuse("2.2", "v")
    if not isinstance(v["kind"], str):
        raise Refuse("2.2", "kind not a string")
    if not isinstance(v["key"], str) or v["key"] == "":
        raise Refuse("2.2", "key")
    ver = v["version"]
    if not isinstance(ver, int) or isinstance(ver, bool) or ver < 1:
        raise Refuse("2.2", "version")
    if ver == 1:
        if v.get("supersedes") is not None:
            raise Refuse("2.2", "supersedes for version 1")
    else:
        if "supersedes" not in v:
            raise Refuse("2.2", "supersedes absent for a later version")
        s = v["supersedes"]
        if not (isinstance(s, str) and HEX64.match(s)):
            raise Refuse("2.2", "supersedes not a digest")
    if not isinstance(v["writer"], str) or v["writer"] == "":
        raise Refuse("2.2", "writer")
    if "actor" in v:
        a = v["actor"]
        if not isinstance(a, dict) or a.get("type") not in ("person", "system"):
            raise Refuse("2.2", "actor")
        need = {"type", "id"} | ({"model", "model_version"} if a["type"] == "system" else set())
        if set(a) != need:
            raise Refuse("2.2", "actor members")
        if not all(isinstance(a[k], str) for k in need - {"type"}):
            raise Refuse("2.2", "actor value not a string")
    if "act_time" in v and not isinstance(v["act_time"], str):
        raise Refuse("2.2", "act_time not a string")
    if not isinstance(body, dict):
        raise Refuse("2.2", "body not an object")
    # --- Section 2.3
    claim = body.get("claim")
    if claim is None and "claim" not in body:
        raise Refuse("2.3", "body.claim missing")
    if not isinstance(claim, dict) or len(claim) != 1 or not (set(claim) <= {"text", "ref"}):
        raise Refuse("2.3", "body.claim not exactly one of text, ref")
    if "text" in claim and not isinstance(claim["text"], str):
        raise Refuse("2.3", "body.claim.text not a string")
    if "ref" in claim:
        ref = claim["ref"]
        if not entry_ok(ref):
            raise Refuse("2.3", "body.claim.ref not an entry as in evidence")
        ev = v.get("evidence")
        if not isinstance(ev, list) or not any(jeq(ref, e) for e in ev):
            raise Refuse("2.3", "body.claim.ref not in evidence")
    return v


def policy_check(p):
    """4.5. Returns (valid, members_not_used)."""
    if not isinstance(p, dict):
        return False, []
    for k in ("judgement_kinds", "formats", "citation_depth"):
        if k not in p:
            return False, []
    for k in ("judgement_kinds", "formats"):
        if not isinstance(p[k], list) or not all(isinstance(x, str) for x in p[k]):
            return False, []
    m = p["citation_depth"]
    if not (isinstance(m, int) and not isinstance(m, bool) and m >= 0):
        return False, []
    if "inputs_from_evidence_only" in p and not isinstance(p["inputs_from_evidence_only"], bool):
        return False, []
    return True, sorted(set(p) - POLICY_DEFINED)


def jeq(a, b):
    """4.3 equality of JSON values."""
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None:
        return type(a) is type(b) and a == b
    if isinstance(a, str) or isinstance(b, str):
        return isinstance(a, str) and isinstance(b, str) and a == b
    num = (int, decimal.Decimal)
    if isinstance(a, num) or isinstance(b, num):
        return isinstance(a, num) and isinstance(b, num) and decimal.Decimal(a) == decimal.Decimal(b)
    if isinstance(a, list) or isinstance(b, list):
        return (isinstance(a, list) and isinstance(b, list) and len(a) == len(b)
                and all(jeq(x, y) for x, y in zip(a, b)))
    if isinstance(a, dict) and isinstance(b, dict):
        return set(a) == set(b) and all(jeq(a[k], b[k]) for k in a)
    return False


def resolve_pointer(doc, ptr):
    if ptr == "":
        return doc
    if not ptr.startswith("/"):
        raise Bad("pointer does not start with /")
    cur = doc
    for tok in ptr[1:].split("/"):
        if re.search(r"~(?![01])", tok):
            raise Bad("bad escape in pointer")
        tok = tok.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, dict):
            if tok not in cur:
                raise Bad("no member " + tok)
            cur = cur[tok]
        elif isinstance(cur, list):
            if not re.match(r"^(0|[1-9][0-9]*)$", tok) or int(tok) >= len(cur):
                raise Bad("no index " + tok)
            cur = cur[int(tok)]
        else:
            raise Bad("pointer into a scalar")
    return cur


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def is_str_list(x):
    return isinstance(x, list) and all(isinstance(s, str) for s in x)


# Rules held: name -> (input names, type check per input, run)
def _rule_table(hold):
    t = {
        RULE_AT_LEAST: ({"value", "min"}, {"value": is_int, "min": is_int},  # Q11
                        lambda i: "pass" if i["value"] >= i["min"] else "fail"),
        RULE_EQUALS: ({"a", "b"}, {"a": lambda x: True, "b": lambda x: True},
                      lambda i: "equal" if jeq(i["a"], i["b"]) else "different"),
    }
    if "appendix_a2_rule.py" in hold:
        t[RULE_A2] = ({"parent_hash", "parent_digest", "parent_scopes", "child_scopes"},
                      {"parent_hash": lambda x: isinstance(x, str), "parent_digest": lambda x: isinstance(x, str),
                       "parent_scopes": is_str_list, "child_scopes": is_str_list},
                      lambda i: "attenuated_and_linked"
                      if i["parent_hash"] == i["parent_digest"] and set(i["child_scopes"]) <= set(i["parent_scopes"])
                      else "not_attenuated_or_not_linked")
    return t


def verify_item(fmt, b, ubound, ctx, depth):
    """Returns (ok, reason). Format rules only; the item's own bound is compared by the caller (Q7)."""
    if fmt == OPAQUE:
        return True, ""
    if fmt == NEVER:
        return False, "does not verify by its format"
    if fmt == "application/json":
        try:
            strict_parse(b, record=False)
            return True, ""
        except Bad as e:
            return False, "does not verify by its format (not strict JSON: %s)" % e  # R14
    if fmt == HOP and "appendix_a2_hops_parse_only.py" in ctx["hold"]:
        try:
            strict_parse(b, record=False)
            return True, ""
        except Bad as e:
            return False, "does not verify by its format (%s)" % e  # Q10
    if fmt == HOP and "appendix_a2_hops_signature_required.py" in ctx["hold"]:
        return False, "does not verify by its format (no signature the format requires)"  # Q10
    if fmt == VR:
        if depth > ctx["policy"]["citation_depth"]:
            return False, "beyond citation depth"  # Q9
        iub = ctx["items"][hashlib.sha256(b).hexdigest()][1]
        sub = check(b, iub, ctx, depth)  # Q8
        if sub["state"] != "released":
            return False, "cited record state " + sub["state"]
        return True, ""
    return False, "checker holds no rules for the format"


def check(b, ubound, ctx, depth=0):
    """Section 4.  ctx: items (sha256 -> (bytes, upper_time_bound or None)), policy, hold."""
    policy = ctx["policy"]
    try:
        r = parse_record(b)
    except Refuse as e:
        return {"state": "refused", "steps": None, "named": "Section " + e.section,
                "why": "refused before any step: %s" % e}
    if ubound is None:
        return {"state": "held", "steps": None, "named": None, "why": "no upper time bound (Section 3)"}
    steps, why = {}, {}
    # Step 1 (Q2, Q13)
    c = r.get("check")
    if not isinstance(c, dict):
        steps["1"], why["1"] = "FAIL", "check missing or not an object"
    elif set(c) - {"rule", "inputs", "result"}:
        steps["1"], why["1"] = "FAIL", "check has a member other than rule, inputs, result"
    elif not isinstance(c.get("rule"), str) or c["rule"] == "" or "result" not in c:
        steps["1"], why["1"] = "FAIL", "check names no rule or gives no result"
    elif c["rule"] == "judgement" and r["kind"] not in policy["judgement_kinds"]:
        steps["1"], why["1"] = "FAIL", "judgement not allowed for kind " + r["kind"]
    else:
        steps["1"] = "PASS"
    # Step 2
    ev = r.get("evidence")
    relied = {}
    not_relied = []
    ev_ok = isinstance(ev, list) and all(entry_ok(e) for e in ev)
    if not ev_ok:
        steps["2"], why["2"] = "FAIL", "evidence missing or an entry not as in 2.2"
    else:
        for i, e in enumerate(ev):
            h = e["sha256"]
            if h not in ctx["items"]:
                not_relied.append((i, "checker holds no item with that digest"))
                continue
            if e["format"] not in policy["formats"]:
                not_relied.append((i, "policy does not list the format"))
                continue
            ib, iub = ctx["items"][h]
            if iub is not None and not (time_ok(iub) and time_ok(ubound) and iub <= ubound):
                not_relied.append((i, "item's upper time bound later than the record's"))  # Q7
                continue
            ok, reason = verify_item(e["format"], ib, ubound, ctx, depth + 1)
            if not ok:
                not_relied.append((i, reason))
                continue
            relied[i] = True
        if not_relied:
            steps["2"] = "NOT RUN"
            why["2"] = "; ".join("entry %d: %s" % x for x in not_relied)
        else:
            steps["2"] = "PASS"
    # Step 3 (Q3-Q6, Q14)
    body_inputs, ev_inputs = [], []
    rules = _rule_table(ctx["hold"])
    if isinstance(c, dict) and c.get("rule") == "judgement":
        steps["3"] = "PASS"
    elif not isinstance(c, dict) or not isinstance(c.get("rule"), str) or c["rule"] == "" or "result" not in c:
        steps["3"], why["3"] = "NOT RUN", "check does not name a rule and give a result"
    else:
        fails, notrun, vals = [], [], {}
        inputs = c.get("inputs", {})
        if "inputs" in c and not isinstance(inputs, dict):
            fails.append("check.inputs is not an object")
            inputs = {}
        for name in sorted(inputs):
            src = inputs[name]
            if isinstance(src, str):
                if src not in r["body"]:
                    fails.append("input %s: no such member of body" % name)
                elif policy.get("inputs_from_evidence_only") is True:
                    notrun.append("input %s: read from body under an evidence-only policy" % name)
                else:
                    vals[name] = r["body"][src]
                    body_inputs.append(name)
            elif isinstance(src, dict):
                if "evidence" not in src or set(src) - {"evidence", "pointer"}:
                    fails.append("input %s: binding without evidence or with another member" % name)
                    continue
                idx = src["evidence"]
                if not is_int(idx):
                    fails.append("input %s: index of the wrong type" % name)
                    continue
                if "pointer" in src and not isinstance(src["pointer"], str):
                    fails.append("input %s: pointer of the wrong type" % name)
                    continue
                if not isinstance(ev, list) or not (0 <= idx < len(ev)):
                    fails.append("input %s: no such evidence entry" % name)  # Q14
                    continue
                h = ev[idx].get("sha256") if isinstance(ev[idx], dict) else None
                if not ev_ok:
                    notrun.append("input %s: step 2 FAILed, relies on no item" % name)  # Q14
                    continue
                if h not in ctx["items"]:
                    notrun.append("input %s: item not held" % name)  # Q4
                    continue
                if idx not in relied:
                    notrun.append("input %s: item not relied on by step 2" % name)  # Q4
                    continue
                ib = ctx["items"][h][0]
                if "pointer" not in src:
                    vals[name] = hashlib.sha256(ib).hexdigest()
                else:
                    try:
                        doc = strict_parse(ib, record=False)  # Q12
                    except Bad as e:
                        fails.append("input %s: item not JSON by 2.1 (%s)" % (name, e))
                        continue
                    try:
                        vals[name] = resolve_pointer(doc, src["pointer"])
                    except Bad as e:
                        fails.append("input %s: pointer does not resolve (%s)" % (name, e))
                        continue
                ev_inputs.append(name)
            else:
                fails.append("input %s: neither a body member name nor a binding" % name)  # Q5
        held_rule = rules.get(c["rule"])
        if held_rule is not None:  # Q6
            names, types, run = held_rule
            if set(inputs) != names:
                fails.append("inputs %s are not the set the rule takes %s" % (sorted(inputs), sorted(names)))
            for n, x in vals.items():
                if n in types and not types[n](x):
                    fails.append("input %s of the wrong type" % n)
        if fails:
            steps["3"], why["3"] = "FAIL", "; ".join(fails)
        elif notrun:
            steps["3"], why["3"] = "NOT RUN", "; ".join(notrun)
        elif held_rule is None:
            steps["3"], why["3"] = "NOT RUN", "rule specification not held: " + c["rule"]
        else:
            res = held_rule[2](vals)
            if not jeq(res, c["result"]):
                steps["3"], why["3"] = "FAIL", "re-run gave %r, record says %r" % (res, c["result"])
            else:
                steps["3"] = "PASS"
    vals3 = [steps[k] for k in ("1", "2", "3")]
    if "FAIL" in vals3:
        st, named = "refused", "FAIL at step %d" % (vals3.index("FAIL") + 1)
    elif "NOT RUN" in vals3:
        st, named = "held", "NOT RUN at step %d" % (vals3.index("NOT RUN") + 1)
    else:
        st, named = "released", "PASS"
    return {"state": st, "steps": steps, "named": named, "why": why,
            "body_inputs_read": sorted(body_inputs), "evidence_inputs_read": sorted(ev_inputs),
            "not_relied_on": len(not_relied)}


def run_vector(v):
    b = base64.b64decode(v["record_b64"])
    items = {}
    for it in v["evidence_items"]:
        ib = base64.b64decode(it["b64"])
        items[hashlib.sha256(ib).hexdigest()] = (ib, it.get("upper_time_bound"))
    hold = set(v.get("hold") or [])
    valid, not_used = policy_check(v["policy"])
    if not valid:
        out = {"state": "no verdict", "steps": None, "named": None, "why": "policy invalid (4.5)"}  # R13
    else:
        ctx = {"items": items, "policy": v["policy"], "hold": hold}
        out = check(b, v.get("upper_time_bound"), ctx)
        out["policy_members_not_used"] = not_used
    out["record_sha256_matches"] = hashlib.sha256(b).hexdigest() == v.get("record_sha256")
    try:
        out["policy_sha256"] = hashlib.sha256(canon(v["policy"]).encode()).hexdigest()
    except Bad:
        out["policy_sha256"] = None
    out["policy_sha256_matches"] = out["policy_sha256"] == v.get("policy_sha256")
    out["upper_time_bound"] = v.get("upper_time_bound")
    return out


def main():
    d, outp = sys.argv[1], sys.argv[2]
    res = {}
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json"):
            v = json.load(open(os.path.join(d, fn), encoding="utf-8"))
            if any(k in v for k in ("expected", "expected_under_02", "depends_on_interpretation", "decided_by")):
                sys.exit("answer field present in input; mask first")
            try:
                res[fn[:-5]] = run_vector(v)
            except Exception as e:  # report, do not stop the run
                res[fn[:-5]] = {"state": "crash", "error": "%s: %s" % (type(e).__name__, e)}
    doc = {"checker": "vr_check_03.py", "draft": "draft-wright-verdict-record-03",
           "readings": READINGS, "results": res}
    data = json.dumps(doc, sort_keys=True, indent=1, ensure_ascii=False, default=str).encode()
    open(outp, "wb").write(data)
    print(hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    main()
