package main

import (
	"math"
	"strings"
	"testing"
)

func TestNumbers(t *testing.T) { // appendix A of the specification, and the two borders next to it
	for in, want := range map[string]string{"1": "1", "1.0": "1", "-0.0": "0", "1e20": "100000000000000000000", "1e21": "1e+21",
		"1e-6": "0.000001", "1e-7": "1e-7", "1.7976931348623157e308": "1.7976931348623157e+308", "5e-324": "5e-324",
		"123456789012345680000": "123456789012345680000", "-1.5e-9": "-1.5e-9", "0.1": "0.1", "1234.5678": "1234.5678"} {
		v, err := Parse([]byte(in))
		if err != nil || Canon(v) != want {
			t.Errorf("%s: %v %v, want %s", in, v, err, want)
		}
	}
	if number(math.MaxFloat64) != "1.7976931348623157e+308" {
		t.Error("the largest number")
	}
}

func TestRefused(t *testing.T) {
	deep := strings.Repeat("[", 33) + strings.Repeat("]", 33)
	for _, s := range []string{`{"a":1,"a":2}`, `{"a":1,"\u0061":2}`, `{"a":{"b":1,"b":1}}`, `"\ud800"`, `"\udc00x"`, `"\ud800\u0041"`, `1e999`,
		`01`, `1.`, `.5`, `+1`, `NaN`, `[1,]`, `{"a":1,}`, `[1] 2`, "\"a\tb\"", `"\x"`, "\xff", deep, "", "\ufeff{}"} {
		if v, err := Parse([]byte(s)); err == nil {
			t.Errorf("%q was read as %s", s, Canon(v))
		}
	}
	if _, err := Parse([]byte(deep[1:65])); err != nil {
		t.Error("32 levels are allowed:", err)
	}
}

func TestOrder(t *testing.T) { // section 5, rule 1: UTF-16 code units, not code points
	v, err := Parse([]byte(`{"\ue000":1,"\ud800\udc00":2,"":3,"a":4,"aa":5,"B":6}`))
	if err != nil || Canon(v) != "{\"\":3,\"B\":6,\"a\":4,\"aa\":5,\"\U00010000\":2,\"\ue000\":1}" {
		t.Error(Canon(v), err)
	}
}

func TestRounded(t *testing.T) {
	for s, want := range map[string]bool{"9007199254740993": true, "9007199254740992": false, "0.1": false, "0.1000000000000000055": true, "1.0": false,
		"1e2": false, "-0.0": false, "1e-400": true, "123456789012345678901234567890": true} {
		if v, err := Parse([]byte(s)); err != nil || v.Rounded() != want {
			t.Errorf("%s: %v", s, err)
		}
	}
}

func TestTwoInputsOneDigest(t *testing.T) { // what section 5 leaves open: two different texts, one digest
	a, _ := Parse([]byte(`{"count":9007199254740993}`))
	b, _ := Parse([]byte(`{"count":9007199254740992}`))
	if Digest(a) != Digest(b) {
		t.Error("they should be the same")
	}
}
