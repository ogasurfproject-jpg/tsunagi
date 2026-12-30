// A reader of R-BLACKBOX-RECONCILE 0.2.0, written from its text alone:
// real_event_recompute/RULE_R-BLACKBOX-RECONCILE_v0.2.0.md in deanhan2026-lang/anima-dvef-open-recompute,
// sha256 bec2c5f9273bc934676f4889971f5923c1e1ad6633f1c7a1c86b61bf4304355c.
//
//	go run . cases.json > SUBMISSION.json
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"fmt"
	"os"
	"reflect"
	"sort"
)

type event = map[string]any

type gap struct {
	Type     string `json:"type"`
	Subtype  string `json:"subtype"`
	Strength string `json:"strength"`
	Scope    string `json:"scope_ref"`
	Digest   string `json:"digest"`
}

type answer struct {
	Name    string  `json:"name"`
	Verdict string  `json:"verdict"`
	Score   int     `json:"score"`
	Reason  *string `json:"reason_code"`
	Digest  string  `json:"output_digest"`
	Gaps    []gap   `json:"gaps"`
}

type key struct{ kind, scope, id string }

func events(l []any, channel string) (out []event) { // section 3
	for _, x := range l {
		if e, ok := x.(event); ok && e["channel"] == channel {
			out = append(out, e)
		}
	}
	return out
}

func text(e event, member string) string { // "" when it is absent or not a string
	s, _ := e[member].(string)
	return s
}

// scope keeps an absent scope_ref apart from every string.
func scope(e event) string {
	b, _ := json.Marshal(e["scope_ref"])
	return string(b)
}

func link(e event, side string, i int) key { // section 5: only what stands at the top of the event
	if s := text(e, "action_key"); s != "" {
		return key{"ak", scope(e), s}
	}
	if s := text(e, "content_digest"); s != "" {
		return key{"digest", scope(e), s}
	}
	return key{"unresolved", side, fmt.Sprint(i)}
}

func index(l []event, side string) (map[key]event, []key, bool) {
	m, order, twice := map[key]event{}, []key{}, false
	for i, e := range l {
		k := link(e, side, i)
		if _, ok := m[k]; ok {
			twice = true
		}
		m[k], order = e, append(order, k)
	}
	return m, order, twice
}

var rank = map[string]int{"reference": 0, "authorize": 1}

func level(x any) (int, bool) {
	s, ok := x.(string)
	r, known := rank[s]
	return r, ok && known
}

func lineage(e event) (list any, there bool) { // section 6, 2: None is an empty list once one side has something
	l := e["delegation_lineage"]
	if l == nil {
		return []any{}, false
	}
	return l, true
}

func reconcile(claims, executions []any, registry map[string]any) (verdict string, score int, reason string, gaps []gap) {
	open := func(r string) (string, int, string, []gap) { return "INCONCLUSIVE", 0, r, []gap{} }
	said, done := events(claims, "intent"), events(executions, "action")

	if len(said) == 0 || len(done) == 0 { // gate 1
		return open("E-MISSING-LEDGER")
	}
	for _, x := range executions { // gate 2: every event of the second ledger, whatever its channel
		e, _ := x.(event)
		s, isText := e["scope_ref"].(string)
		if _, ok := registry[s]; !isText || !ok {
			return open("E-SCOPE-UNRESOLVABLE")
		}
	}
	saidBy, saidKeys, twice := index(said, "claim") // gate 3
	doneBy, doneKeys, again := index(done, "exec")
	if twice || again {
		return open("E-DUPLICATE-KEY")
	}
	may := func(e event) any { r, _ := registry[text(e, "scope_ref")].(map[string]any); return r["authority_level"] }
	for _, e := range done { // gate 4
		_, a := level(e["authority_level"])
		_, b := level(may(e))
		if !a || !b {
			return open("E-UNKNOWN-AUTHORITY-LEVEL")
		}
	}

	add := func(kind, sub, strength string, e event) {
		gaps = append(gaps, gap{kind, sub, strength, text(e, "scope_ref"), text(e, "content_digest")})
	}
	for _, k := range saidKeys {
		other, ok := doneBy[k]
		if !ok {
			add("MISMATCH_SET", "SAID_NOT_DONE", "STRONG", saidBy[k])
			continue
		}
		a, one := lineage(saidBy[k])
		b, two := lineage(other)
		if (one || two) && !reflect.DeepEqual(a, b) {
			add("MISMATCH_DELEGATION", "DELEGATION_LINEAGE_BREAK", "WEAK", saidBy[k])
		}
	}
	for _, k := range doneKeys {
		if _, ok := saidBy[k]; !ok {
			add("MISMATCH_SET", "DONE_NOT_SAID", "STRONG", doneBy[k])
		}
	}
	for _, e := range done {
		has, _ := level(e["authority_level"])
		allowed, _ := level(may(e))
		if has > allowed {
			add("MISMATCH_SCOPE", "PARAM_OUT_OF_SCOPE", "STRONG", e)
		}
	}
	for _, e := range events(executions, "consequence") {
		if e["outcome"] != "failure" {
			continue
		}
		if e["consequence_structured"] != nil {
			add("MISMATCH_CONSEQUENCE_STRUCTURED", "CONSEQUENCE_MISMATCH", "STRONG", e)
		} else {
			add("MISMATCH_CONSEQUENCE_NARRATIVE", "CONSEQUENCE_NARRATIVE", "WEAK", e)
		}
	}
	sort.SliceStable(gaps, func(i, j int) bool {
		a, b := gaps[i], gaps[j]
		for _, p := range [][2]string{{a.Type, b.Type}, {a.Subtype, b.Subtype}, {a.Scope, b.Scope}, {a.Digest, b.Digest}} {
			if p[0] != p[1] {
				return p[0] < p[1]
			}
		}
		return false
	})

	strong, broken := 0, false // section 7
	for _, g := range gaps {
		if g.Strength == "STRONG" {
			strong++
		}
		broken = broken || g.Subtype == "DELEGATION_LINEAGE_BREAK"
	}
	switch {
	case strong > 0:
		return "MISMATCH", strong, "", gaps
	case broken:
		return "INCONCLUSIVE", 0, "DELEGATION_LINEAGE_BREAK", gaps
	case len(gaps) > 0:
		return "INCONCLUSIVE", 0, "WEAK_SEMANTIC_EVIDENCE", gaps
	}
	return "MATCH", 0, "", []gap{}
}

// canon writes the three members that the digest is over (section 2). All of them are ASCII words, whole numbers or null.
func canon(verdict string, score int, reason *string) []byte {
	r := []byte("null")
	if reason != nil {
		r, _ = json.Marshal(*reason)
	}
	v, _ := json.Marshal(verdict)
	return []byte(fmt.Sprintf(`{"reason_code":%s,"score":%d,"verdict":%s}`, r, score, v))
}

func main() {
	raw, err := os.ReadFile(os.Args[1])
	if err != nil {
		panic(err)
	}
	var cases []struct {
		Name               string
		Claims, Executions []any
		Registry           map[string]any
	}
	d := json.NewDecoder(bytes.NewReader(raw))
	d.UseNumber()
	if err := d.Decode(&cases); err != nil {
		panic(err)
	}
	out := []answer{}
	for _, c := range cases {
		v, n, why, gaps := reconcile(c.Claims, c.Executions, c.Registry)
		a := answer{Name: c.Name, Verdict: v, Score: n, Gaps: gaps}
		if why != "" {
			a.Reason = &why
		}
		h := sha256.Sum256(canon(v, n, a.Reason))
		a.Digest = hex.EncodeToString(h[:])
		out = append(out, a)
	}
	e := json.NewEncoder(os.Stdout)
	e.SetIndent("", " ")
	e.Encode(out)
}
