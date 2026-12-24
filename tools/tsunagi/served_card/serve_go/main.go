// TSUNAGI served card: one signed Agent Card, signed and served by the official A2A Go SDK's own server.
//
// served.py copies this file into a checkout of a2aproject/a2a-go, as the package tsunagi_served_go inside the SDK's
// own module, builds it there with the SDK's go.mod, and runs it:
//
//	.tsunagi/served_go KIND PORT KEY.pem cards.json
//
// KIND is plain, typed, scheme, dual, dual_json or broken (cards.json). The card is read into a2a.AgentCard with
// encoding/json, or for typed written as a Go literal of that type. It is signed by a2asrv.NewSignedCardProducer with
// an a2acrypto.Signer (ES256, the published test key, kid hs-interop-test-v1) and served on 127.0.0.1:PORT by
// a2asrv.NewAgentCardHandler at a2asrv.WellKnownAgentCardPath. dual wraps the signed producer in
// a2acompat/a2av0.NewAgentCardProducer, which writes the 0.3 fields around the card. dual_json signs what
// a2av0.NewStaticAgentCardProducer writes (CardJSON) and serves the card through that producer. broken is plain with
// its name changed after signing. The program decides nothing: served.py reads what the server writes.
package main

import (
	"context"
	"crypto"
	"crypto/x509"
	"encoding/json"
	"encoding/pem"
	"fmt"
	"net/http"
	"os"

	"github.com/a2aproject/a2a-go/v2/a2a"
	"github.com/a2aproject/a2a-go/v2/a2acompat/a2av0"
	"github.com/a2aproject/a2a-go/v2/a2acrypto"
	"github.com/a2aproject/a2a-go/v2/a2asrv"
)

const kid = "hs-interop-test-v1"

type cardsFile struct {
	Plain  json.RawMessage `json:"plain"`
	Scheme json.RawMessage `json:"scheme"`
	Dual   struct {
		SupportedInterfaces []*a2a.AgentInterface `json:"supportedInterfaces"`
	} `json:"dual"`
	BrokenName string `json:"broken_name"`
}

func fail(format string, args ...any) {
	fmt.Fprintf(os.Stderr, format+"\n", args...)
	os.Exit(2)
}

func cardFor(kind string, cards cardsFile) *a2a.AgentCard {
	if kind == "typed" {
		return &a2a.AgentCard{
			Name:        "Served card",
			Description: "A card served by an official A2A server",
			Version:     "1.0.0",
			SupportedInterfaces: []*a2a.AgentInterface{
				{URL: "https://example.com/a2a/v1", ProtocolBinding: a2a.TransportProtocolJSONRPC, ProtocolVersion: "1.0"},
			},
			Capabilities:       a2a.AgentCapabilities{Streaming: true},
			DefaultInputModes:  []string{"text/plain"},
			DefaultOutputModes: []string{"text/plain"},
			Skills: []a2a.AgentSkill{
				{ID: "probe", Name: "Probe", Description: "Answers a probe", Tags: []string{"probe"}},
			},
		}
	}
	var card a2a.AgentCard
	if err := json.Unmarshal(cards.Plain, &card); err != nil {
		fail("the plain card: %v", err)
	}
	switch kind {
	case "plain", "broken":
	case "scheme":
		if err := json.Unmarshal(cards.Scheme, &card); err != nil {
			fail("the scheme: %v", err)
		}
	case "dual", "dual_json":
		card.SupportedInterfaces = append(card.SupportedInterfaces, cards.Dual.SupportedInterfaces...)
	default:
		fail("KIND is plain, typed, scheme, dual, dual_json or broken, not %q", kind)
	}
	return &card
}

func main() {
	if len(os.Args) != 5 {
		fail("usage: served_go KIND PORT KEY.pem cards.json")
	}
	kind, port := os.Args[1], os.Args[2]
	raw, err := os.ReadFile(os.Args[4])
	if err != nil {
		fail("cards.json: %v", err)
	}
	var cards cardsFile
	if err := json.Unmarshal(raw, &cards); err != nil {
		fail("cards.json: %v", err)
	}
	card := cardFor(kind, cards)

	keyPEM, err := os.ReadFile(os.Args[3])
	if err != nil {
		fail("the key: %v", err)
	}
	block, _ := pem.Decode(keyPEM)
	if block == nil {
		fail("the key is not PEM")
	}
	parsed, err := x509.ParsePKCS8PrivateKey(block.Bytes)
	if err != nil {
		fail("the key: %v", err)
	}
	key, ok := parsed.(crypto.Signer)
	if !ok {
		fail("the key cannot sign")
	}
	signer, err := a2acrypto.NewSigner(a2acrypto.SignerConfig{PrivateKey: key, KeyID: kid, Algorithm: "ES256"})
	if err != nil {
		fail("the signer: %v", err)
	}
	signers := func(ctx context.Context) ([]*a2acrypto.Signer, error) { return []*a2acrypto.Signer{signer}, nil }
	static := a2asrv.AgentCardProducerFn(func(ctx context.Context) (*a2a.AgentCard, error) { return card, nil })

	var producer a2asrv.AgentCardProducer = a2asrv.NewSignedCardProducer(static, signers)
	switch kind {
	case "broken":
		signed := producer
		producer = a2asrv.AgentCardProducerFn(func(ctx context.Context) (*a2a.AgentCard, error) {
			c, err := signed.Card(ctx)
			if err != nil {
				return nil, err
			}
			changed := *c
			changed.Name = cards.BrokenName
			return &changed, nil
		})
	case "dual":
		producer = a2av0.NewAgentCardProducer(producer)
	case "dual_json":
		compat, ok := a2av0.NewStaticAgentCardProducer(card).(a2asrv.AgentCardJSONProducer)
		if !ok {
			fail("a2av0.NewStaticAgentCardProducer does not write JSON")
		}
		superset, err := compat.CardJSON(context.Background())
		if err != nil {
			fail("CardJSON: %v", err)
		}
		sig, err := signer.Sign(context.Background(), superset)
		if err != nil {
			fail("signing the superset: %v", err)
		}
		signed := *card
		signed.Signatures = []a2a.AgentCardSignature{*sig}
		producer = a2av0.NewStaticAgentCardProducer(&signed)
	}

	mux := http.NewServeMux()
	mux.Handle(a2asrv.WellKnownAgentCardPath, a2asrv.NewAgentCardHandler(producer))
	if err := http.ListenAndServe("127.0.0.1:"+port, mux); err != nil {
		fail("serve: %v", err)
	}
}
