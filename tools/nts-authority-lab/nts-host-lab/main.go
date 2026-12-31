// Nonpublishing NTS host-only experiment, no system clock changes.
package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/tls"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/beevik/ntp"
	"github.com/beevik/nts"
	"net"
	"os"
	"runtime"
	"time"
)

const host = "time.cloudflare.com"

var origin = time.Now()

func emit(v map[string]any) { _ = json.NewEncoder(os.Stdout).Encode(v) }
func mono() int64           { return time.Since(origin).Nanoseconds() }
func fail(stage string, e error) {
	emit(map[string]any{"stage": stage, "error": e.Error(), "conditional": true, "ready": false, "publish": false})
	os.Exit(1)
}

// NTP runs response extensions in reverse order: the NTS extension added
// by QueryWithOptions authenticates the packet BEFORE this observer.
// Only the public NTP header and hash of UID are retained, never keys/cookies.
type evidence struct{ header, uid string }

func (ev *evidence) ProcessQuery(_ *bytes.Buffer) error { return nil }
func (ev *evidence) ProcessResponse(data []byte) error {
	if len(data) < 48 {
		return errors.New("short NTP header")
	}
	ev.header = hex.EncodeToString(data[:48])
	seen := false
	for off := 48; off+4 <= len(data); {
		kind, n := binary.BigEndian.Uint16(data[off:]), int(binary.BigEndian.Uint16(data[off+2:]))
		if n < 4 || n%4 != 0 || off+n > len(data) {
			return errors.New("bad extension length")
		}
		if kind == 0x0104 {
			if seen || n != 36 {
				return errors.New("invalid UID")
			}
			seen = true
			h := sha256.Sum256(data[off+4 : off+n])
			ev.uid = hex.EncodeToString(h[:])
		}
		if kind == 0x0404 {
			if !seen {
				return errors.New("UID not in authenticated prefix")
			}
			return nil
		}
		off += n
	}
	return errors.New("missing authenticator")
}

// The authenticated NTS-KE response may name Cloudflare's documented
// anycast address instead of its DNS name. Keep an explicit, reject-by-default
// allowlist of those service IPs and port 123, not arbitrary redirects.
// https://developers.cloudflare.com/time-services/ntp/usage/
func allowedNTPDestination(addr string) bool {
	h, p, err := net.SplitHostPort(addr)
	if err != nil || p != "123" {
		return false
	}
	switch h {
	case host, "162.159.200.1", "162.159.200.123", "2606:4700:f1::1", "2606:4700:f1::123":
		return true
	default:
		return false
	}
}

// Single, predeclared Android guest transport experiment. The official
// Cloudflare IPv4 address is fixed before the attempt; TLS still authenticates
// the original DNS identity. No retry, no source substitution, no trust of IP
// as identity. Host remains the DNS-path control.
func keyExchangeDestination(goos, addr string) (string, error) {
	if addr != host+":4460" {
		return "", errors.New("unexpected key exchange address")
	}
	if goos == "android" {
		return "162.159.200.1:4460", nil
	}
	return addr, nil
}
func main() {
	emit(map[string]any{"kind": "start", "host": host, "scope": "isolated process, nonpublishing", "os": runtime.GOOS, "arch": runtime.GOARCH, "ready": false, "publish": false})
	dialCount := 0
	opts := &nts.SessionOptions{Timeout: 8 * time.Second, TLSConfig: &tls.Config{MinVersion: tls.VersionTLS13, ServerName: host},
		Dialer: func(network, addr string, c *tls.Config) (*tls.Conn, error) {
			dialCount++
			if dialCount != 1 || addr != host+":4460" || network != "tcp" || c.InsecureSkipVerify {
				return nil, errors.New("unexpected KE attempt")
			}
			d := net.Dialer{Timeout: 8 * time.Second}
			a := mono()
			target, err := keyExchangeDestination(runtime.GOOS, addr)
			if err != nil || c.ServerName != host {
				return nil, errors.New("unapproved KE target or TLS identity")
			}
			conn, err := tls.DialWithDialer(&d, network, target, c)
			if err != nil {
				return nil, err
			}
			if err = conn.SetDeadline(time.Now().Add(8 * time.Second)); err != nil {
				conn.Close()
				return nil, err
			}
			st := conn.ConnectionState()
			if len(st.VerifiedChains) == 0 || st.NegotiatedProtocol != "ntske/1" || st.Version != tls.VersionTLS13 {
				conn.Close()
				return nil, errors.New("key exchange identity/ALPN rejected")
			}
			cert := sha256.Sum256(st.PeerCertificates[0].Raw)
			emit(map[string]any{"kind": "tls", "duration_ns": mono() - a, "server": addr, "dial_target": target, "verified": true, "alpn": st.NegotiatedProtocol, "cert_sha256": hex.EncodeToString(cert[:])})
			return conn, nil
		}}
	session, e := nts.NewSessionWithOptions(host, opts)
	if e != nil {
		fail("KEY_EXCHANGE", e)
	}
	if !allowedNTPDestination(session.Address()) {
		fail("DESTINATION", fmt.Errorf("unexpected NTP destination %q", session.Address()))
	}
	ev := &evidence{}
	m0, w0 := mono(), time.Now().UnixNano()
	r, e := session.QueryWithOptions(&ntp.QueryOptions{Timeout: 5 * time.Second, Version: 4, Extensions: []ntp.Extension{ev}})
	m1, w1 := mono(), time.Now().UnixNano()
	if e != nil {
		fail("QUERY", e)
	}
	if e = r.Validate(); e != nil {
		fail("VALIDATE", e)
	}
	if ev.header == "" || ev.uid == "" || r.Version != 4 || r.Leap != 0 || r.Stratum == 0 || r.Stratum > 15 || dialCount != 1 {
		fail("RESPONSE", errors.New("response rejected"))
	}
	emit(map[string]any{"kind": "authenticated_sample", "authenticated": true, "source": host, "ntp_destination": session.Address(), "m0_ns": m0, "m1_ns": m1, "w0_ns": w0, "w1_ns": w1, "t1_ns": r.Timestamps.ClientXmit.UnixNano(), "t2_ns": r.Timestamps.ServerRecv.UnixNano(), "t3_ns": r.Timestamps.ServerXmit.UnixNano(), "t4_ns": r.Timestamps.ClientRecv.UnixNano(), "reference_ns": r.ReferenceTime.UnixNano(), "root_delay_ns": int64(r.RootDelay), "root_dispersion_ns": int64(r.RootDispersion), "precision_ns": int64(r.Precision), "round_trip_ns": int64(r.RTT), "stratum": r.Stratum, "leap": r.Leap, "public_header_hex": ev.header, "uid_sha256": ev.uid, "ready": false, "publish": false, "utc_authority_established": false})
}
