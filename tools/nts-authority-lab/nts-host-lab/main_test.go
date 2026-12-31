package main

import (
	"bytes"
	"encoding/binary"
	"testing"
	"time"
)

func ext(typ uint16, body []byte) []byte {
	b := make([]byte, 4)
	binary.BigEndian.PutUint16(b, typ)
	binary.BigEndian.PutUint16(b[2:], uint16(len(body)+4))
	return append(b, body...)
}
func packet(fields ...[]byte) []byte {
	b := make([]byte, 48)
	for _, f := range fields {
		b = append(b, f...)
	}
	return b
}
func TestEvidencePrefixOnly(t *testing.T) {
	uid := ext(0x0104, bytes.Repeat([]byte{0x42}, 32))
	aead := ext(0x0404, []byte{0, 0, 0, 0})
	secret := ext(0x0204, bytes.Repeat([]byte{0x77}, 8))
	var e evidence
	if err := e.ProcessResponse(packet(uid, aead, secret)); err != nil {
		t.Fatal(err)
	}
	if len(e.header) != 96 || len(e.uid) != 64 {
		t.Fatal("incomplete sanitized header/UID")
	}
}
func TestEvidenceRejectsMalformed(t *testing.T) {
	uid := ext(0x0104, bytes.Repeat([]byte{0x42}, 32))
	aead := ext(0x0404, []byte{0, 0, 0, 0})
	shortUid := ext(0x0104, []byte{0, 1, 2, 3})
	for _, p := range [][]byte{nil, packet(), packet(aead), packet(uid), packet(shortUid, aead), packet(uid, uid, aead), packet([]byte{1, 4, 0, 2}), packet([]byte{1, 4, 0, 40})} {
		var e evidence
		if e.ProcessResponse(p) == nil {
			t.Fatalf("unexpected acceptance: %x", p)
		}
	}
}

func TestApprovedNTPDestination(t *testing.T) {
	for _, a := range []string{"time.cloudflare.com:123", "162.159.200.1:123", "162.159.200.123:123", "[2606:4700:f1::1]:123", "[2606:4700:f1::123]:123"} {
		if !allowedNTPDestination(a) {
			t.Fatal(a)
		}
	}
	for _, a := range []string{"162.159.200.1:124", "162.159.200.2:123", "time.cloudflare.com.evil.invalid:123", "example.invalid:123", "127.0.0.1:123", "[::1]:123", "time.cloudflare.com"} {
		if allowedNTPDestination(a) {
			t.Fatal(a)
		}
	}
}

func TestPredeclaredKeyExchangeTarget(t *testing.T) {
	for os, expected := range map[string]string{"linux": "time.cloudflare.com:4460", "android": "162.159.200.1:4460"} {
		g, e := keyExchangeDestination(os, "time.cloudflare.com:4460")
		if e != nil || g != expected {
			t.Fatal(os, g, e)
		}
	}
	for _, addr := range []string{"example.invalid:4460", "162.159.200.123:4460", "time.cloudflare.com:123"} {
		if _, e := keyExchangeDestination("android", addr); e == nil {
			t.Fatal(addr)
		}
	}
}

func TestSeriesPoll(t *testing.T) {
	for _, p := range []time.Duration{0, time.Second, 16 * time.Second, 20 * time.Second} {
		g, e := seriesGap(p)
		if e != nil || g < 16*time.Second || g > 20*time.Second {
			t.Fatal(p, g, e)
		}
	}
	for _, p := range []time.Duration{-1, 21 * time.Second, 64 * time.Second} {
		if _, e := seriesGap(p); e == nil {
			t.Fatal(p)
		}
	}
}

func TestProbeInvalidModeFailsWithoutExiting(t *testing.T) {
	var out bytes.Buffer
	if err := runProbe(0, &out); err == nil {
		t.Fatal("invalid count accepted")
	}
	if !bytes.Contains(out.Bytes(), []byte(`"stage":"ARGS"`)) || !bytes.Contains(out.Bytes(), []byte(`"ready":false`)) {
		t.Fatal(out.String())
	}
}

func TestControlledCancellationBeforeNetwork(t *testing.T) {
	var out bytes.Buffer
	if err := runControlledProbe(5, &out, func() bool { return false }); err == nil || out.Len() != 0 {
		t.Fatal(err, out.String())
	}
}
