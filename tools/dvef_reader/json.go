package main

// A JSON reader that keeps what the usual ones throw away: the text of a number, the order of members, a member name
// that comes twice, a surrogate that stands alone. DVEF-001 says how a value is written (section 5); what may be read is
// left open there, so everything that could be read in two ways is an error here and is named.

import (
	"fmt"
	"math"
	"math/big"
	"sort"
	"strconv"
	"strings"
	"unicode/utf16"
	"unicode/utf8"
)

type Kind int

const (
	Null Kind = iota
	Bool
	Num
	Str
	Arr
	Obj
)

type Value struct {
	Kind Kind
	B    bool
	Text string  // a number as it was written
	F    float64 // the same number as binary64
	S    string
	Arr  []*Value
	Keys []string
	M    map[string]*Value
}

func (v *Value) Get(k string) *Value {
	if v == nil || v.Kind != Obj {
		return nil
	}
	return v.M[k]
}

func (v *Value) Set(k string, x *Value) {
	if _, ok := v.M[k]; !ok {
		v.Keys = append(v.Keys, k)
	}
	v.M[k] = x
}

func (v *Value) Del(k string) {
	if _, ok := v.M[k]; !ok {
		return
	}
	delete(v.M, k)
	for i, n := range v.Keys {
		if n == k {
			v.Keys = append(v.Keys[:i:i], v.Keys[i+1:]...)
			return
		}
	}
}

func (v *Value) Clone() *Value {
	if v == nil {
		return nil
	}
	c := *v
	c.Arr = make([]*Value, len(v.Arr))
	for i, x := range v.Arr {
		c.Arr[i] = x.Clone()
	}
	if v.Kind == Obj {
		c.Keys = append([]string(nil), v.Keys...)
		c.M = make(map[string]*Value, len(v.M))
		for k, x := range v.M {
			c.M[k] = x.Clone()
		}
	}
	return &c
}

func str(s string) *Value { return &Value{Kind: Str, S: s} }
func num(f float64) *Value {
	return &Value{Kind: Num, F: f, Text: number(f)}
}
func object(kv ...any) *Value {
	o := &Value{Kind: Obj, M: map[string]*Value{}}
	for i := 0; i < len(kv); i += 2 {
		o.Set(kv[i].(string), kv[i+1].(*Value))
	}
	return o
}

type parser struct {
	b     []byte
	i     int
	depth int
}

const maxDepth = 32 // section 13

func Parse(b []byte) (v *Value, err error) {
	defer func() {
		if r := recover(); r != nil {
			e, ok := r.(perr)
			if !ok {
				panic(r)
			}
			v, err = nil, fmt.Errorf("%s", string(e))
		}
	}()
	if !utf8.Valid(b) {
		return nil, fmt.Errorf("not UTF-8")
	}
	p := &parser{b: b}
	v = p.value()
	p.ws()
	if p.i != len(b) {
		return nil, fmt.Errorf("something follows the value at byte %d", p.i)
	}
	return v, nil
}

type perr string

func (p *parser) fail(f string, a ...any) { panic(perr(fmt.Sprintf(f, a...))) }
func (p *parser) ws() {
	for p.i < len(p.b) && strings.IndexByte(" \t\r\n", p.b[p.i]) >= 0 {
		p.i++
	}
}
func (p *parser) peek() byte {
	p.ws()
	if p.i >= len(p.b) {
		p.fail("the text ends early")
	}
	return p.b[p.i]
}
func (p *parser) lit(s string) {
	if !strings.HasPrefix(string(p.b[p.i:]), s) {
		p.fail("unknown word at byte %d", p.i)
	}
	p.i += len(s)
}

func (p *parser) value() *Value {
	switch c := p.peek(); {
	case c == 'n':
		p.lit("null")
		return &Value{Kind: Null}
	case c == 't':
		p.lit("true")
		return &Value{Kind: Bool, B: true}
	case c == 'f':
		p.lit("false")
		return &Value{Kind: Bool}
	case c == '"':
		return str(p.str())
	case c == '[' || c == '{':
		if p.depth++; p.depth > maxDepth {
			p.fail("E-LIMIT: nested deeper than %d", maxDepth)
		}
		p.i++
		var v *Value
		if c == '[' {
			v = &Value{Kind: Arr}
			if p.peek() == ']' {
				p.i++
			} else {
				for {
					v.Arr = append(v.Arr, p.value())
					if d := p.peek(); d == ',' {
						p.i++
					} else if d == ']' {
						p.i++
						break
					} else {
						p.fail("expected , or ]")
					}
				}
			}
		} else {
			v = &Value{Kind: Obj, M: map[string]*Value{}}
			if p.peek() == '}' {
				p.i++
			} else {
				for {
					if p.peek() != '"' {
						p.fail("expected a member name")
					}
					k := p.str()
					if _, twice := v.M[k]; twice {
						p.fail("the member %q comes twice", k)
					}
					if p.peek() != ':' {
						p.fail("expected :")
					}
					p.i++
					v.Set(k, p.value())
					if d := p.peek(); d == ',' {
						p.i++
					} else if d == '}' {
						p.i++
						break
					} else {
						p.fail("expected , or }")
					}
				}
			}
		}
		p.depth--
		return v
	default:
		return p.num()
	}
}

func (p *parser) num() *Value {
	s := p.i
	at := func() byte {
		if p.i < len(p.b) {
			return p.b[p.i]
		}
		return 0
	}
	digits := func() int {
		n := 0
		for at() >= '0' && at() <= '9' {
			p.i++
			n++
		}
		return n
	}
	if at() == '-' {
		p.i++
	}
	if at() == '0' {
		p.i++
	} else if digits() == 0 {
		p.fail("not a value")
	}
	if at() == '.' {
		p.i++
		if digits() == 0 {
			p.fail("a number ends with a point")
		}
	}
	if at() == 'e' || at() == 'E' {
		p.i++
		if at() == '+' || at() == '-' {
			p.i++
		}
		if digits() == 0 {
			p.fail("an exponent without digits")
		}
	}
	t := string(p.b[s:p.i])
	f, err := strconv.ParseFloat(t, 64)
	if err != nil || math.IsInf(f, 0) {
		p.fail("E-NUMBER: %.40s is no finite binary64", t)
	}
	return &Value{Kind: Num, Text: t, F: f}
}

func (p *parser) hex4() rune {
	if p.i+4 > len(p.b) {
		p.fail("a cut escape")
	}
	n, err := strconv.ParseUint(string(p.b[p.i:p.i+4]), 16, 16)
	if err != nil {
		p.fail("a bad escape")
	}
	p.i += 4
	return rune(n)
}

func (p *parser) str() string {
	var o strings.Builder
	p.i++
	for {
		if p.i >= len(p.b) {
			p.fail("a string does not end")
		}
		c := p.b[p.i]
		switch {
		case c == '"':
			p.i++
			return o.String()
		case c < 0x20:
			p.fail("a control character in a string")
		case c != '\\':
			r, n := utf8.DecodeRune(p.b[p.i:])
			o.WriteRune(r)
			p.i += n
		default:
			if p.i+1 >= len(p.b) {
				p.fail("a cut escape")
			}
			e := p.b[p.i+1]
			p.i += 2
			if k := strings.IndexByte(`"\/bfnrt`, e); k >= 0 {
				o.WriteByte("\"\\/\b\f\n\r\t"[k])
				continue
			}
			if e != 'u' {
				p.fail("an unknown escape")
			}
			r := p.hex4()
			if utf16.IsSurrogate(r) {
				if r >= 0xDC00 || p.i+2 > len(p.b) || p.b[p.i] != '\\' || p.b[p.i+1] != 'u' {
					p.fail("a surrogate that stands alone")
				}
				p.i += 2
				if r = utf16.DecodeRune(r, p.hex4()); r == utf8.RuneError {
					p.fail("a surrogate that stands alone")
				}
			}
			o.WriteRune(r)
		}
	}
}

// Rounded says whether the number as written is another value than the one its binary64 is written as.
func (v *Value) Rounded() bool {
	if v.Kind != Num {
		return false
	}
	a, ok1 := new(big.Rat).SetString(v.Text)
	b, ok2 := new(big.Rat).SetString(number(v.F))
	return !ok1 || !ok2 || a.Cmp(b) != 0
}

// number is ECMAScript Number::toString, built from the shortest digits that give the same binary64 back.
func number(f float64) string {
	if f == 0 {
		return "0"
	}
	if f < 0 {
		return "-" + number(-f)
	}
	s := strconv.FormatFloat(f, 'e', -1, 64) // d.ddde±xx
	m, x, _ := strings.Cut(s, "e")
	d := strings.Replace(m, ".", "", 1)
	e, _ := strconv.Atoi(x)
	k, n := len(d), e+1 // digits, and where the point stands
	switch {
	case k <= n && n <= 21:
		return d + strings.Repeat("0", n-k)
	case 0 < n && n <= 21:
		return d[:n] + "." + d[n:]
	case -6 < n && n <= 0:
		return "0." + strings.Repeat("0", -n) + d
	}
	sign := "+"
	if n-1 < 0 {
		sign = "-"
	}
	abs := n - 1
	if abs < 0 {
		abs = -abs
	}
	if k == 1 {
		return d + "e" + sign + strconv.Itoa(abs)
	}
	return d[:1] + "." + d[1:] + "e" + sign + strconv.Itoa(abs)
}

func quote(s string) string {
	var o strings.Builder
	o.WriteByte('"')
	for _, r := range s {
		switch {
		case r == '"' || r == '\\':
			o.WriteByte('\\')
			o.WriteRune(r)
		case r < 0x20:
			if k := strings.IndexRune("\b\f\n\r\t", r); k >= 0 {
				o.WriteString([]string{`\b`, `\f`, `\n`, `\r`, `\t`}[k])
			} else {
				fmt.Fprintf(&o, `\u%04x`, r)
			}
		default:
			o.WriteRune(r)
		}
	}
	o.WriteByte('"')
	return o.String()
}

func less16(a, b string) bool {
	x, y := utf16.Encode([]rune(a)), utf16.Encode([]rune(b))
	for i := 0; i < len(x) && i < len(y); i++ {
		if x[i] != y[i] {
			return x[i] < y[i]
		}
	}
	return len(x) < len(y)
}

// Canon is section 5.
func Canon(v *Value) string {
	switch v.Kind {
	case Null:
		return "null"
	case Bool:
		return strconv.FormatBool(v.B)
	case Num:
		return number(v.F)
	case Str:
		return quote(v.S)
	case Arr:
		p := make([]string, len(v.Arr))
		for i, x := range v.Arr {
			p[i] = Canon(x)
		}
		return "[" + strings.Join(p, ",") + "]"
	}
	ks := append([]string(nil), v.Keys...)
	sort.Slice(ks, func(i, j int) bool { return less16(ks[i], ks[j]) })
	p := make([]string, len(ks))
	for i, k := range ks {
		p[i] = quote(k) + ":" + Canon(v.M[k])
	}
	return "{" + strings.Join(p, ",") + "}"
}
