package main

import (
	"fmt"
	"io"
	"os"
)

// Rule R-BLACKBOX-RECONCILE 0.1, from its text of 2026-12-29 (real_event_recompute/RULE_R-BLACKBOX-RECONCILE_v0.1.md).
// Where the text leaves something open, Reconcile gives an error and no verdict.

type Found struct {
	Verdict, Reason      string
	Strong, Weak, Breaks int
}

func (f Found) Score() int {
	if f.Verdict == "MISMATCH" {
		return f.Strong
	}
	return 0
}

var rank = map[string]int{"reference": 0, "authorize": 1}

func level(v *Value, of string) (int, error) {
	if s := kind(v.Get("authority_level"), Str); s != nil {
		if r, ok := rank[s.S]; ok {
			return r, nil
		}
	}
	return 0, fmt.Errorf("the text does not say how to rank the authority_level of %s", of)
}

func link(e *Value) (string, error) {
	scope := kind(e.Get("scope_ref"), Str)
	for _, w := range [][2]string{{"ak", "action_key"}, {"digest", "content_digest"}} {
		if k := kind(e.Get(w[1]), Str); k != nil && scope != nil {
			return Canon(&Value{Kind: Arr, Arr: []*Value{str(w[0]), scope, k}}), nil
		}
	}
	return "", fmt.Errorf("the text does not say how to link an event without scope_ref, or without action_key and content_digest")
}

func only(l *Value, channel string) (out []*Value) {
	for _, e := range l.Arr {
		if c := kind(e.Get("channel"), Str); c != nil && c.S == channel {
			out = append(out, e)
		}
	}
	return out
}

func byLink(l []*Value) (keys []string, m map[string][]*Value, err error) {
	m = map[string][]*Value{}
	for _, e := range l {
		k, err := link(e)
		if err != nil {
			return nil, nil, err
		}
		if m[k] == nil {
			keys = append(keys, k)
		}
		m[k] = append(m[k], e)
	}
	return keys, m, nil
}

func lineage(e *Value) string { // "None treated as empty list"
	if l := e.Get("delegation_lineage"); l != nil && l.Kind != Null {
		return Canon(l)
	}
	return "[]"
}

func Reconcile(in, registry *Value) (f Found, err error) {
	c, x := kind(in.Get("claims"), Arr), kind(in.Get("executions"), Arr)
	if c == nil || x == nil {
		return f, fmt.Errorf("claims and executions have to be lists")
	}
	claims, runs := only(c, "intent"), only(x, "action")
	if len(claims) == 0 || len(runs) == 0 { // 1
		return Found{Verdict: "INCONCLUSIVE", Reason: "E-MISSING-LEDGER"}, nil
	}
	if kind(registry, Obj) == nil {
		return f, fmt.Errorf("without the registry the rule cannot go past its first step")
	}
	for _, e := range runs { // 2
		if s := kind(e.Get("scope_ref"), Str); s == nil || registry.Get(s.S) == nil {
			return Found{Verdict: "INCONCLUSIVE", Reason: "E-SCOPE-UNRESOLVABLE"}, nil
		}
	}
	ck, cm, err := byLink(claims) // 3
	if err != nil {
		return f, err
	}
	xk, xm, err := byLink(runs)
	if err != nil {
		return f, err
	}
	for _, k := range ck { // SAID_NOT_DONE. "Set differences": a key that comes twice counts once.
		if xm[k] == nil {
			f.Strong++
			continue
		}
		for _, a := range cm[k] {
			for _, b := range xm[k] {
				if lineage(a) != lineage(b) {
					if len(cm[k])+len(xm[k]) > 2 {
						return Found{}, fmt.Errorf("the text does not say which events are a pair when a key comes twice")
					}
					f.Weak, f.Breaks = f.Weak+1, f.Breaks+1
				}
			}
		}
	}
	for _, k := range xk { // DONE_NOT_SAID
		if cm[k] == nil {
			f.Strong++
		}
	}
	for _, e := range runs { // PARAM_OUT_OF_SCOPE
		s := e.Get("scope_ref").S
		has, err := level(e, "an execution")
		if err != nil {
			return Found{}, err
		}
		may, err := level(registry.Get(s), "the registry entry "+s)
		if err != nil {
			return Found{}, err
		}
		if has > may {
			f.Strong++
		}
	}
	// CONSEQUENCE_MISMATCH asks for channel "consequence", and the section "Input" has already taken such events out. Read over
	// the list as it was given, or else the gap could never occur.
	for _, e := range only(x, "consequence") {
		if o := kind(e.Get("outcome"), Str); o != nil && o.S == "failure" {
			if s := e.Get("consequence_structured"); s != nil && s.Kind == Obj {
				f.Strong++
			} else {
				f.Weak++
			}
		}
	}
	switch {
	case f.Strong > 0: // 5
		f.Verdict = "MISMATCH"
	case f.Breaks > 0: // 4
		f.Verdict, f.Reason = "INCONCLUSIVE", "DELEGATION_LINEAGE_BREAK"
	case f.Weak > 0:
		f.Verdict, f.Reason = "INCONCLUSIVE", "WEAK_SEMANTIC_EVIDENCE"
	default: // 6
		f.Verdict = "MATCH"
	}
	return f, nil
}

// The registry of the three units is not in the bundle, only its digest. This text was found by trying short ones; that it
// is the right one is checked against the digest each time.
const registryText = `{"watchdog:ai":{"authority_level":"authorize"}}`

// What the units write where the text of the rule has another name. No text gives these two steps; dvef_unit.py, published after
// this was written, has them as a table.
var written = map[string]string{"MISMATCH": "FAIL", "E-MISSING-LEDGER": noData}

func reconciled(u, bare *Value, say func(bool, string, ...any)) {
	in := u.Get("inputs")
	registry, _ := Parse([]byte(registryText))
	want := kind(u.Get("params").Get("scope_registry_digest"), Str)
	if want == nil || want.S != Digest(registry) {
		registry = nil
	}
	say(registry != nil, "the registry %s has the digest that params names", registryText)
	f, err := Reconcile(in, registry)
	if err != nil {
		say(false, "the rule: %v", err)
		return
	}
	id, v := u.Get("rule_id"), u.Get("rule_version")
	out := object("verdict", str(f.Verdict), "score", num(float64(f.Score())), "rule_id", id, "rule_version", v)
	if f.Reason != "" {
		out.Set("reason_code", str(f.Reason))
	}
	fmt.Printf("  --   the rule, from the two ledgers and the registry alone: %s\n", Canon(out))
	for _, k := range []string{"verdict", "reason_code"} {
		if s := out.Get(k); s != nil && written[s.S] != "" {
			fmt.Printf("  --   the unit writes %s for %s, a step that no published text gives\n", written[s.S], s.S)
			out.Set(k, str(written[s.S]))
		}
	}
	say("sha256:"+Digest(out) == u.Get("output_digest").S && Canon(out) == Canon(bare), "with that name the output is the one in the unit, and it has the unit's output_digest")
	if e := in.Get("evidence_strength"); e != nil {
		mine := object("strong_gaps", num(float64(f.Strong)), "weak_gaps", num(float64(f.Weak)), "delegation_breaks", num(float64(f.Breaks)),
			"weak_only", &Value{Kind: Bool, B: f.Weak > 0 && f.Strong == 0})
		say(Canon(e) == Canon(mine), "evidence_strength in the inputs is what the rule finds: %s", Canon(mine))
	}
}

// rule answers a list of {claims, executions, registry}, one line each, for judge_check.py.
func rule(name string) int {
	b, err := []byte(nil), error(nil)
	if name == "-" {
		b, err = io.ReadAll(os.Stdin)
	} else {
		b, err = os.ReadFile(name)
	}
	if err != nil {
		fmt.Println(err)
		return 1
	}
	l, err := Parse(b)
	if err != nil || l.Kind != Arr {
		fmt.Println("not a list of cases", err)
		return 1
	}
	for _, c := range l.Arr {
		if f, err := Reconcile(c, c.Get("registry")); err != nil {
			fmt.Println(err)
		} else if f.Reason == "" {
			fmt.Println(f.Verdict, f.Score())
		} else {
			fmt.Println(f.Verdict, f.Score(), f.Reason)
		}
	}
	return 0
}
