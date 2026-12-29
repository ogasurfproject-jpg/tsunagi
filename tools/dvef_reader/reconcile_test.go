package main

import (
	"fmt"
	"strings"
	"testing"
)

// One event: channel, key, level, and what else it carries. The three real units reach only two of the six steps; these reach
// the others. They are ours, not the authors'.
func ev(channel, key, level, more string) string {
	return fmt.Sprintf(`{"channel":%q,"action_key":%q,"scope_ref":"s","authority_level":%q%s}`, channel, key, level, more)
}

func TestReconcile(t *testing.T) {
	say, did := ev("intent", "a", "reference", ""), ev("action", "a", "reference", "")
	line := func(e, l string) string { return strings.TrimSuffix(e, "}") + `,"delegation_lineage":` + l + "}" }
	digest := func(channel, d string) string {
		return `{"channel":"` + channel + `","content_digest":"` + d + `","scope_ref":"s","authority_level":"reference"}`
	}
	fail := ev("consequence", "a", "reference", `,"outcome":"failure"`)
	hard := ev("consequence", "a", "reference", `,"outcome":"failure","consequence_structured":{"x":1}`)
	const ref, auth = `{"s":{"authority_level":"reference"}}`, `{"s":{"authority_level":"authorize"}}`
	for _, c := range []struct{ name, claims, runs, registry, want string }{
		{"the same key on both sides", say, did, ref, "MATCH 0 "},
		{"no claim", "", did, ref, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
		{"no execution", say, "", ref, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
		{"claims of another channel only", did, did, ref, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
		{"executions of another channel only", say, hard, ref, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
		{"an empty ledger goes before an unknown scope", "", did, `{}`, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
		{"a scope that is not registered", say, did, `{"other":{"authority_level":"authorize"}}`, "INCONCLUSIVE 0 E-SCOPE-UNRESOLVABLE"},
		{"an unknown scope goes before a gap", say, ev("action", "b", "reference", ""), `{}`, "INCONCLUSIVE 0 E-SCOPE-UNRESOLVABLE"},
		{"said, not done", say + "," + ev("intent", "b", "reference", ""), did, ref, "MISMATCH 1 "},
		{"done, not said", say, did + "," + ev("action", "b", "reference", ""), ref, "MISMATCH 1 "},
		{"another key on each side", say, ev("action", "b", "reference", ""), ref, "MISMATCH 2 "},
		{"a key that comes twice on one side", say + "," + ev("intent", "b", "reference", "") + "," + ev("intent", "b", "reference", ""), did, ref, "MISMATCH 1 "},
		{"more than the registry allows", say, ev("action", "a", "authorize", ""), ref, "MISMATCH 1 "},
		{"as much as the registry allows", say, ev("action", "a", "authorize", ""), auth, "MATCH 0 "},
		{"less than the registry allows", say, did, auth, "MATCH 0 "},
		{"linked by digest", digest("intent", "d"), digest("action", "d"), ref, "MATCH 0 "},
		{"a key and a digest of the same text are two keys", digest("intent", "a"), did, ref, "MISMATCH 2 "},
		{"other fields do not count", ev("intent", "a", "reference", `,"actor":"x","at":1`), ev("action", "a", "reference", `,"actor":"y","at":2`), ref, "MATCH 0 "},
		{"the same key, another digest", ev("intent", "a", "reference", `,"content_digest":"1"`), ev("action", "a", "reference", `,"content_digest":"2"`), ref, "MATCH 0 "},
		{"a consequence that is no failure", say, did + "," + strings.Replace(hard, "failure", "success", 1), ref, "MATCH 0 "},
		{"a failure told in words", say, did + "," + fail, ref, "INCONCLUSIVE 0 WEAK_SEMANTIC_EVIDENCE"},
		{"a failure with an object", say, did + "," + hard, ref, "MISMATCH 1 "},
		{"another lineage", line(say, `["x"]`), line(did, `["y"]`), ref, "INCONCLUSIVE 0 DELEGATION_LINEAGE_BREAK"},
		{"the same lineage", line(say, `["x"]`), line(did, `["x"]`), ref, "MATCH 0 "},
		{"null is an empty lineage", line(say, `null`), line(did, `[]`), ref, "MATCH 0 "},
		{"a lineage on one side only", say, line(did, `["x"]`), ref, "INCONCLUSIVE 0 DELEGATION_LINEAGE_BREAK"},
		{"a lineage goes before words", line(say, `["x"]`), did + "," + fail, ref, "INCONCLUSIVE 0 DELEGATION_LINEAGE_BREAK"},
		{"weak gaps do not enter the score", line(say, `["x"]`), did + "," + fail + "," + ev("action", "b", "reference", ""), ref, "MISMATCH 1 "},
		{"a level with another name", say, ev("action", "a", "root", ""), ref, "error"},
		{"no level", say, `{"channel":"action","action_key":"a","scope_ref":"s"}`, ref, "error"},
		{"no key and no digest", say, `{"channel":"action","scope_ref":"s","authority_level":"reference"}`, ref, "error"},
		{"which pair has the other lineage?", say + "," + line(say, `["x"]`), did, ref, "error"},
		{"no registry", say, did, `null`, "error"},
		{"no registry, and nothing to look up", say, "", `null`, "INCONCLUSIVE 0 E-MISSING-LEDGER"},
	} {
		in, err := Parse([]byte(`{"claims":[` + c.claims + `],"executions":[` + c.runs + `]}`))
		if err != nil {
			t.Fatal(c.name, err)
		}
		r, err := Parse([]byte(c.registry))
		if err != nil {
			t.Fatal(c.name, err)
		}
		f, err := Reconcile(in, r)
		got := fmt.Sprintf("%s %d %s", f.Verdict, f.Score(), f.Reason)
		if err != nil {
			got = "error"
		}
		if got != c.want {
			t.Errorf("%s: %s, want %s (%v)", c.name, got, c.want, err)
		}
	}
}
