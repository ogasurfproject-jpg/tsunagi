// dvefread reads the published files of DVEF-001 (vectors and verdict units) with rules taken from the specification.
// It shares no code with the kit of the authors, and their verifiers were not opened before it was written.
//
//	dvefread vectors FILE...    check every vector, then spoil every expected value and see that it is noticed
//	dvefread unit FILE...       check a verdict unit as far as the published text goes, and say how far that is
package main

import (
	"bytes"
	"crypto/ed25519"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"math/big"
	"os"
	"sort"
	"strings"
)

const Domain = "DVEF-001-v1"

func Message(domain string, payload *Value) []byte {
	h := sha256.Sum256([]byte(Canon(payload)))
	return append(append([]byte(domain), 0), h[:]...)
}

func unhex(s string) []byte {
	b, err := hex.DecodeString(s)
	if err != nil || strings.ToLower(s) != s {
		return nil
	}
	return b
}

func verify(pub, sig, msg []byte) bool {
	return len(pub) == ed25519.PublicKeySize && len(sig) == ed25519.SignatureSize && ed25519.Verify(pub, msg, sig)
}

func didKey(pub []byte) string {
	const abc = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"
	n, r, base, s := new(big.Int).SetBytes(append([]byte{0xed, 0x01}, pub...)), new(big.Int), big.NewInt(58), ""
	for n.Sign() > 0 {
		n.DivMod(n, base, r)
		s = string(abc[r.Int64()]) + s
	}
	return "did:key:z" + s
}

// apply builds the spoiled thing from mutation_spec and from nothing else. An op the file does not explain is an error.
func apply(doc *Value, spec *Value) (note string, err error) {
	path := strings.Split(strings.TrimPrefix(spec.Get("path").S, "/"), "/")
	at := doc
	for _, k := range path[:len(path)-1] {
		if at = at.Get(k); at == nil {
			return "", fmt.Errorf("%s: no such place", spec.Get("path").S)
		}
	}
	last, val := path[len(path)-1], spec.Get("value")
	old := at.Get(last)
	switch op := spec.Get("op").S; {
	case op == "insert" && spec.Get("at") != nil && spec.Get("at").S == "after_first_comma":
		i := strings.Index(old.S, ",") + 1
		at.Set(last, str(old.S[:i]+val.S+old.S[i:]))
	case op == "replace" && spec.Get("find") != nil:
		if !strings.Contains(old.S, spec.Get("find").S) {
			return "", fmt.Errorf("%q is not in the text to change", spec.Get("find").S)
		}
		at.Set(last, str(strings.Replace(old.S, spec.Get("find").S, val.S, 1)))
	case op == "replace":
		if old == nil {
			note = fmt.Sprintf("replace %s: there is nothing to replace, the value was added", spec.Get("path").S)
		}
		at.Set(last, val.Clone())
	default:
		return "", fmt.Errorf("op %q is not explained", op)
	}
	return note, nil
}

type file struct {
	v       *Value
	byID    map[string]*Value
	reasons bool
}

// check returns what is wrong with a vector (nothing when it holds) and what is worth saying about it.
func (f *file) check(v *Value) (bad, notes []string) {
	x := v.Get("expected")
	want := func(name, got string) {
		if e := x.Get(name); e != nil && (e.Kind != Str || e.S != got) {
			bad = append(bad, name)
		}
	}
	switch v.Get("category").S {
	case "canonical":
		want("canonical", Canon(v.Get("input")))
	case "digest":
		want("digest", Digest(v.Get("input")))
	case "verdict":
		o := Judge(v.Get("rule_id").S, v.Get("rule_version").S, v.Get("params"), v.Get("input"), f.reasons)
		want("verdict", o.Get("verdict").S)
		if x.Get("score") == nil || Canon(x.Get("score")) != Canon(o.Get("score")) {
			bad = append(bad, "score")
		}
		if r := x.Get("reason_code"); r != nil && r.Kind != Null {
			if o.Get("reason_code") == nil || o.Get("reason_code").S != r.S {
				bad = append(bad, "reason_code")
			}
		} else if o.Get("reason_code") != nil && f.reasons {
			bad = append(bad, "reason_code")
		}
		want("output_digest", Digest(o))
		if o.Get("verdict").S == "INCONCLUSIVE" && o.Get("score").F != 0 {
			notes = append(notes, "INCONCLUSIVE with score "+Canon(o.Get("score"))+": section 7.2 asks for it, section 7.1 forbids it")
		}
	case "signature":
		key := ed25519.NewKeyFromSeed(unhex(v.Get("seed_hex").S))
		pub := key.Public().(ed25519.PublicKey)
		msg := Message(v.Get("domain").S, v.Get("payload"))
		h := sha256.Sum256(msg)
		want("pubkey_hex", hex.EncodeToString(pub))
		want("did_key", didKey(pub))
		want("message_sha256", hex.EncodeToString(h[:]))
		want("message_digest", hex.EncodeToString(h[:]))
		want("signature_hex", hex.EncodeToString(ed25519.Sign(key, msg)))
		if s := x.Get("signature_hex"); s != nil && !verify(pub, unhex(s.S), msg) {
			bad = append(bad, "signature_hex does not verify")
		}
	case "negative":
		found, note, err := f.negative(v)
		if note != "" {
			notes = append(notes, note)
		}
		if err != nil {
			return []string{err.Error()}, notes
		}
		if (len(found) == 0) != x.Get("valid").B {
			bad = append(bad, "valid")
		}
		if r := x.Get("reason"); r != nil && !has(found, r.S) {
			bad = append(bad, "reason: here "+strings.Join(found, " and "))
		}
		if len(found) > 1 {
			notes = append(notes, "wrong in more than one way ("+strings.Join(found, ", ")+"), and the text gives no order")
		}
	default:
		bad = append(bad, "unknown category")
	}
	return
}

func has(l []string, s string) bool {
	for _, x := range l {
		if x == s {
			return true
		}
	}
	return false
}

func (f *file) negative(v *Value) (found []string, note string, err error) {
	t := f.byID[v.Get("target").S]
	m := v.Get("mutation_spec")
	if t == nil || m == nil {
		return nil, "", fmt.Errorf("no target or no mutation_spec")
	}
	x := t.Get("expected")
	switch t.Get("category").S {
	case "canonical":
		d := object("canonical", str(Canon(t.Get("input"))))
		if note, err = apply(d, m); err == nil && d.Get("canonical").S != Canon(t.Get("input")) {
			found = append(found, "canonical_mismatch")
		}
	case "digest":
		d := object("input", t.Get("input").Clone())
		if note, err = apply(d, m); err == nil && Digest(d.Get("input")) != x.Get("digest").S {
			found = append(found, "digest_mismatch")
		}
	case "verdict":
		id := t.Get("rule_id").S
		truth := Judge(id, t.Get("rule_version").S, t.Get("params"), t.Get("input"), f.reasons)
		d := object("rule_id", t.Get("rule_id").Clone(), "rule_version", t.Get("rule_version").Clone(), "output", truth.Clone())
		if note, err = apply(d, m); err != nil {
			return
		}
		if v, known := ledger[id]; known && d.Get("rule_version").S != v {
			found = append(found, "version_mismatch")
		}
		if Digest(d.Get("output")) != x.Get("output_digest").S {
			found = append(found, "digest_mismatch")
		}
		if Canon(d.Get("output")) != Canon(truth) {
			found = append(found, "verdict_violation")
		}
	case "signature":
		seed := t.Get("seed_hex").S
		d := object("signer_seed_hex", str(seed), "domain", t.Get("domain").Clone(), "payload", t.Get("payload").Clone())
		if note, err = apply(d, m); err != nil {
			return
		}
		sig := unhex(x.Get("signature_hex").S)
		msg := Message(d.Get("domain").S, d.Get("payload"))
		if s := d.Get("signer_seed_hex").S; s != seed {
			sig = ed25519.Sign(ed25519.NewKeyFromSeed(unhex(s)), msg)
		}
		if !verify(unhex(x.Get("pubkey_hex").S), sig, msg) {
			found = append(found, "signature_invalid")
		}
	}
	return
}

// spoil changes one expected value into one of the same kind that is not it.
func spoil(e *Value) *Value {
	c := e.Clone()
	switch e.Kind {
	case Str:
		r := []byte(e.S)
		if len(r) == 0 {
			return str("x")
		}
		if r[len(r)-1] == '0' {
			r[len(r)-1] = '1'
		} else {
			r[len(r)-1] = '0'
		}
		return str(string(r))
	case Num:
		return num(e.F + 1)
	case Bool:
		c.B = !e.B
		return c
	}
	return str("IN-RULE-NA") // null: a reason where none may stand
}

func vectors(name string) int {
	b, err := os.ReadFile(name)
	if err != nil {
		fmt.Println(err)
		return 1
	}
	top, err := Parse(b)
	if err != nil {
		fmt.Printf("%s: %v\n", name, err)
		return 1
	}
	h := sha256.Sum256(b)
	sv := top.Get("spec_version").S
	f := &file{v: top, byID: map[string]*Value{}, reasons: sv != "0.1" && sv != "0.2"}
	fmt.Printf("%s\n  sha256 %x, spec_version %s\n", name[strings.LastIndex(name, "/")+1:], h, sv)
	for _, v := range top.Get("vectors").Arr {
		f.byID[v.Get("id").S] = v
	}
	good, total, seen, spoiled, rc := map[string]int{}, map[string]int{}, 0, 0, 0
	for _, v := range top.Get("vectors").Arr {
		id, cat := v.Get("id").S, v.Get("category").S
		bad, notes := f.check(v)
		total[cat]++
		if len(bad) == 0 {
			good[cat]++
		} else {
			rc = 1
			fmt.Printf("  DIFFERS %s %s\n", id, strings.Join(bad, ", "))
		}
		for _, n := range notes {
			fmt.Printf("  note    %s %s\n", id, n)
		}
		for _, k := range v.Get("expected").Keys {
			c := v.Clone()
			c.Get("expected").Set(k, spoil(c.Get("expected").Get(k)))
			spoiled++
			if b2, _ := f.check(c); len(b2) > 0 {
				seen++
			} else {
				fmt.Printf("  UNSEEN  %s: a spoiled %s is not noticed\n", id, k)
				rc = 1
			}
		}
	}
	var cs []string
	g, t := 0, 0
	for c := range total {
		cs = append(cs, c)
		g, t = g+good[c], t+total[c]
	}
	sort.Strings(cs)
	for _, c := range cs {
		fmt.Printf("  %-10s %d of %d\n", c, good[c], total[c])
	}
	fmt.Printf("  all        %d of %d; spoiled expected values noticed: %d of %d\n", g, t, seen, spoiled)
	return rc
}

var must = map[string]Kind{"spec": Str, "spec_version": Str, "verdict_id": Str, "rule_id": Str, "rule_version": Str, "inputs_digest": Str,
	"params": Obj, "params_digest": Str, "output": Obj, "output_digest": Str, "produced_by": Str, "produced_at": Str}

func text(o *Value, k string) string {
	if s := kind(o.Get(k), Str); s != nil {
		return s.S
	}
	return ""
}

func signature(u, s *Value, say func(bool, string, ...any)) {
	say(text(s, "alg") == "Ed25519" && text(s, "domain") == Domain, "alg and domain of the signature")
	p := u.Clone()
	p.Del("signature")
	q := p.Clone()
	q.Get("output").Del("diagnostics")
	ways, hash := []string{}, s.Get("message_sha256") == nil
	for i, x := range []*Value{p, q} {
		m := Message(Domain, x)
		if verify(unhex(text(s, "pubkey")), unhex(text(s, "sig")), m) {
			h := sha256.Sum256(m)
			ways = append(ways, []string{"diagnostics included", "diagnostics left out"}[i])
			hash = hash || bytes.Equal(unhex(text(s, "message_sha256")), h[:])
		}
	}
	say(len(ways) > 0 && hash, "signature verifies, %s", strings.Join(ways, " or "))
	fmt.Printf("  key  %s (nothing in the unit or the bundle says whose key it is)\n", text(s, "pubkey"))
}

func unit(name string) int {
	b, err := os.ReadFile(name)
	if err != nil {
		fmt.Println(err)
		return 1
	}
	u, err := Parse(b)
	if err != nil {
		fmt.Printf("%s: %v\n", name, err)
		return 1
	}
	fmt.Printf("%s\n", name[strings.LastIndex(name, "/")+1:])
	rc := 0
	say := func(ok bool, f string, a ...any) {
		w := "ok  "
		if !ok {
			w, rc = "NO  ", 1
		}
		fmt.Printf("  %s %s\n", w, fmt.Sprintf(f, a...))
	}
	miss := []string{}
	for k, t := range must {
		if kind(u.Get(k), t) == nil {
			miss = append(miss, k)
		}
	}
	sort.Strings(miss)
	say(len(miss) == 0, "the required fields are there %s", strings.Join(miss, " "))
	if len(miss) > 0 {
		return 1
	}
	for _, k := range []string{"inputs", "params"} {
		if o := u.Get(k); o != nil {
			say(u.Get(k+"_digest").S == "sha256:"+Digest(o), "%s_digest", k)
		}
	}
	out := u.Get("output")
	bare := out.Clone()
	bare.Del("diagnostics")
	d := u.Get("output_digest").S
	switch {
	case d == "sha256:"+Digest(out):
		say(true, "output_digest, over the whole output object (section 6)")
	case d == "sha256:"+Digest(bare):
		say(true, "output_digest, but only after diagnostics is taken out of output (section 7.1); over the object as it stands (section 6) it is another value")
	default:
		say(false, "output_digest")
	}
	reason, inc := out.Get("reason_code"), text(out, "verdict") == "INCONCLUSIVE"
	score := kind(out.Get("score"), Num)
	say(text(out, "verdict") != "" && score != nil && inc == (kind(reason, Str) != nil) && inc == (reason != nil) && (!inc || score.F == 0), "verdict, score and reason_code go together")
	say(text(out, "rule_id") == u.Get("rule_id").S && text(out, "rule_version") == u.Get("rule_version").S, "the rule named twice is the same")
	if s := u.Get("signature"); s == nil {
		fmt.Println("  --   no signature")
	} else {
		all := []*Value{s}
		if s.Kind == Arr { // section 8: a list when more than one has signed
			all = s.Arr
			say(len(all) > 0, "signatures in the list: %d", len(all))
		}
		for _, s := range all {
			signature(u, s, say)
		}
	}
	id := u.Get("rule_id").S
	if id == "R-BLACKBOX-RECONCILE" && u.Get("rule_version").S == "0.1" {
		reconciled(u, bare, say)
	} else if v, ok := ledger[id]; ok && v == u.Get("rule_version").S {
		o := Judge(id, v, u.Get("params"), u.Get("inputs"), true)
		say(Canon(o) == Canon(bare), "the rule gives the same output")
	} else {
		fmt.Printf("  --   the verdict %s with score %s was not recomputed: %s %s is in no published text\n", text(out, "verdict"), Canon(out.Get("score")), id, u.Get("rule_version").S)
	}
	return rc
}

func main() {
	do := map[string]func(string) int{"vectors": vectors, "unit": unit, "rule": rule}
	if len(os.Args) < 3 || do[os.Args[1]] == nil {
		fmt.Println("usage: dvefread vectors|unit|rule FILE...")
		os.Exit(2)
	}
	rc := 0
	for _, n := range os.Args[2:] {
		rc |= do[os.Args[1]](n)
	}
	os.Exit(rc)
}
