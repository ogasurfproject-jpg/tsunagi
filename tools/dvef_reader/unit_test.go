package main

import (
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"os"
	"path/filepath"
	"testing"
)

// A unit of our own, signed with a key made here, and then the same unit with one member at a time taken out or replaced.

func made(t *testing.T) *Value {
	in, err := Parse([]byte(`{"claims":[` + ev("intent", "a", "reference", "") + `],"executions":[` + ev("action", "b", "reference", "") +
		`],"evidence_strength":{"delegation_breaks":0,"strong_gaps":2,"weak_gaps":0,"weak_only":false}}`))
	if err != nil {
		t.Fatal(err)
	}
	for _, k := range []string{"claims", "executions"} {
		in.Get(k).Arr[0].Set("scope_ref", str("watchdog:ai"))
	}
	registry, _ := Parse([]byte(registryText))
	id, v := str("R-BLACKBOX-RECONCILE"), str("0.1")
	params := object("rule_id", id, "rule_version", v, "scope_registry_digest", str(Digest(registry)))
	out := object("verdict", str("FAIL"), "score", num(2), "rule_id", id, "rule_version", v)
	u := object("spec", str("DVEF-001"), "spec_version", str("0.4"), "verdict_id", str("t"), "rule_id", id, "rule_version", v,
		"inputs", in, "inputs_digest", str("sha256:"+Digest(in)), "params", params, "params_digest", str("sha256:"+Digest(params)),
		"output", out, "output_digest", str("sha256:"+Digest(out)), "produced_by", str("t"), "produced_at", str("2026-12-29T00:00:00Z"))
	key := ed25519.NewKeyFromSeed(make([]byte, 32))
	m := Message(Domain, u)
	h := sha256.Sum256(m)
	u.Set("signature", object("alg", str("Ed25519"), "domain", str(Domain), "pubkey", str(hex.EncodeToString(key.Public().(ed25519.PublicKey))),
		"sig", str(hex.EncodeToString(ed25519.Sign(key, m))), "message_sha256", str(hex.EncodeToString(h[:]))))
	return u
}

func read(t *testing.T, u *Value) int {
	f := filepath.Join(t.TempDir(), "u.json")
	if err := os.WriteFile(f, []byte(Canon(u)), 0o600); err != nil {
		t.Fatal(err)
	}
	keep := os.Stdout
	defer func() { os.Stdout = keep }()
	os.Stdout, _ = os.Open(os.DevNull)
	return unit(f)
}

func TestSpoiledUnits(t *testing.T) {
	u := made(t)
	if read(t, u) != 0 {
		t.Fatal("the unit as it was made is refused")
	}
	may := map[string]bool{"/signature": true, "/signature/message_sha256": true} // these two may be absent
	n := 0
	var walk func(at string, o *Value)
	walk = func(at string, o *Value) {
		names := append([]string(nil), o.Keys...)
		for _, k := range names {
			was, here := o.M[k], at+"/"+k
			try := func(what string, want int) {
				if n++; read(t, u) != want {
					t.Errorf("%s %s: read with %d, want %d", here, what, 1-want, want)
				}
			}
			keys := append([]string(nil), o.Keys...)
			o.Del(k)
			want := 1
			if may[here] {
				want = 0
			}
			try("taken out", want)
			o.M[k], o.Keys = was, keys
			for _, x := range []*Value{{Kind: Null}, num(7), str("x"), {Kind: Arr}, object(), {Kind: Bool, B: true}} {
				o.M[k] = x
				try("replaced by "+Canon(x), 1)
			}
			o.M[k] = was
			if was.Kind == Obj {
				walk(here, was)
			}
			for _, e := range was.Arr {
				walk(here+"/0", e)
			}
		}
	}
	walk("", u)
	if n < 200 {
		t.Error("only", n, "spoiled units")
	}
	if read(t, u) != 0 {
		t.Error("the unit is not as it was")
	}
	u.Set("signature", &Value{Kind: Arr, Arr: []*Value{u.Get("signature")}})
	if read(t, u) != 0 {
		t.Error("a list with one signature is refused")
	}
	u.Get("signature").Arr = append(u.Get("signature").Arr, object("alg", str("Ed25519")))
	if read(t, u) != 1 {
		t.Error("a list with one good signature and one empty one is read")
	}
}
