package main

import "crypto/sha256"
import "encoding/hex"

// The six reference rules of section 7.2. The table there gives no names for what a rule reads; the names (score, threshold,
// tools, denylist, count, limit, required, source_values, min_sources) are taken from the vectors.

var ledger = map[string]string{ // rule_id -> registered version, as the vector file declares them
	"R-DRIFT-THRESHOLD": "1.0.0", "R-BOUNDARY-INCLUSIVE": "1.0.0", "R-DENYLIST-MATCH": "1.0.0",
	"R-RATE-LIMIT": "1.0.0", "R-REQUIRED-FIELD": "1.0.0", "R-SOURCE-AGREEMENT": "1.0.0",
}

const (
	noData  = "IN-DATA-MISSING"
	noParam = "IN-PARAM-AMBIGUOUS"
	noRule  = "IN-RULE-NA"
	split   = "IN-SOURCE-CONFLICT"
)

func kind(v *Value, k Kind) *Value {
	if v != nil && v.Kind == k {
		return v
	}
	return nil
}

// Judge gives the output object of a rule. reasons is false before spec_version 0.3, where there was no reason_code.
func Judge(id, version string, params, in *Value, reasons bool) *Value {
	out := func(verdict string, score float64, reason string) *Value {
		o := object("verdict", str(verdict), "score", num(score), "rule_id", str(id), "rule_version", str(version))
		if verdict == "INCONCLUSIVE" && reasons {
			o.Set("reason_code", str(reason))
		}
		return o
	}
	unknown := func(reason string) *Value { return out("INCONCLUSIVE", 0, reason) }
	verdict := func(fail bool, score float64) *Value {
		if fail {
			return out("FAIL", score, "")
		}
		return out("PASS", score, "")
	}
	// Section 7.1.1: missing data goes before a missing parameter.
	two := func(d, p *Value, f func() *Value) *Value {
		if d == nil {
			return unknown(noData)
		}
		if p == nil {
			return unknown(noParam)
		}
		return f()
	}
	switch id {
	case "R-DRIFT-THRESHOLD", "R-BOUNDARY-INCLUSIVE":
		s, t := kind(in.Get("score"), Num), kind(params.Get("threshold"), Num)
		return two(s, t, func() *Value {
			return verdict(s.F > t.F || id == "R-BOUNDARY-INCLUSIVE" && s.F == t.F, s.F)
		})
	case "R-RATE-LIMIT":
		c, l := kind(in.Get("count"), Num), kind(params.Get("limit"), Num)
		return two(c, l, func() *Value { return verdict(c.F > l.F, c.F) })
	case "R-DENYLIST-MATCH":
		t, d := kind(in.Get("tools"), Arr), kind(params.Get("denylist"), Arr)
		return two(t, d, func() *Value {
			n := 0.0 // every use of a listed tool counts; "hits" could also be read as distinct tools
			for _, x := range t.Arr {
				for _, y := range d.Arr {
					if Canon(x) == Canon(y) {
						n++
						break
					}
				}
			}
			return verdict(n > 0, n)
		})
	case "R-REQUIRED-FIELD":
		r := kind(params.Get("required"), Arr)
		return two(kind(in, Obj), r, func() *Value {
			n := 0.0
			for _, x := range r.Arr {
				if in.Get(x.S) == nil {
					n++
				}
			}
			if n > 0 { // section 7.2 says the score is the number of missing fields; section 7.1 says it has to be 0
				return out("INCONCLUSIVE", n, noData)
			}
			return out("PASS", 0, "")
		})
	case "R-SOURCE-AGREEMENT":
		v, m := kind(in.Get("source_values"), Obj), kind(params.Get("min_sources"), Num)
		return two(v, m, func() *Value {
			if float64(len(v.Keys)) < m.F {
				return unknown(noData)
			}
			seen := map[string]bool{}
			for _, k := range v.Keys {
				seen[Canon(v.M[k])] = true
			}
			if len(seen) > 1 {
				return unknown(split)
			}
			return out("PASS", float64(len(v.Keys)), "")
		})
	}
	return unknown(noRule)
}

func Digest(v *Value) string {
	h := sha256.Sum256([]byte(Canon(v)))
	return hex.EncodeToString(h[:])
}
