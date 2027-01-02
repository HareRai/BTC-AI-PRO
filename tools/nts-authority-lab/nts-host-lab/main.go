// Nonpublishing NTS host-only experiment, no system clock changes.
package main

import (
	"bytes"
	"crypto/rand"
	"crypto/sha256"
	"crypto/tls"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"github.com/beevik/ntp"
	"github.com/beevik/nts"
	"golang.org/x/sys/unix"
	"io"
	"net"
	"os"
	"runtime"
	"time"
)

const host = "time.cloudflare.com"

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
func abs(x int64) int64 {
	if x < 0 {
		return -x
	}
	return x
}
func bootTime() (int64, error) {
	var ts unix.Timespec
	err := unix.ClockGettime(unix.CLOCK_BOOTTIME, &ts)
	if err != nil {
		return 0, err
	}
	return ts.Nano(), nil
}
func seriesGap(poll time.Duration) (time.Duration, error) {
	if poll < 0 {
		return 0, errors.New("negative poll")
	}
	if poll < 16*time.Second {
		poll = 16 * time.Second
	}
	if poll > 20*time.Second {
		return 0, errors.New("server poll too long for fixed research freshness")
	}
	return poll, nil
}
func main() {
	count := 1
	if len(os.Args) == 2 && os.Args[1] == "--series" {
		count = 5
	} else if len(os.Args) == 2 && os.Args[1] == "--capture-series" {
		count = 9
	} else if len(os.Args) != 1 {
		fmt.Fprintln(os.Stderr, "unsupported mode")
		os.Exit(1)
	}
	if err := runProbe(count, os.Stdout); err != nil {
		os.Exit(1)
	}
}

// Nonpublishing reusable probe. No process exit or system clock mutation.
// Each invocation owns a fresh native session and uniquely generated scope.
func runProbe(count int, out io.Writer) error {
	return runControlledProbe(count, out, func() bool { return true })
}

// Cancellation applies before KE, before each UDP query, during pacing and
// before receipt publication to the local caller. A running blocking network
// request still obeys existing timeouts; late results are discarded.
func runControlledProbe(count int, out io.Writer, active func() bool) error {
	origin := time.Now()
	mono := func() int64 { return time.Since(origin).Nanoseconds() }
	emit := func(v map[string]any) error {
		if !active() {
			return errors.New("reference cancelled")
		}
		return json.NewEncoder(out).Encode(v)
	}
	fail := func(stage string, e error) error {
		_ = emit(map[string]any{"stage": stage, "error": e.Error(), "conditional": true, "ready": false, "publish": false})
		return e
	}
	if active == nil || !active() {
		return errors.New("reference cancelled")
	}
	if count != 1 && count != 5 && count != 9 && count != 365 {
		return fail("ARGS", errors.New("unsupported mode"))
	}
	generationBytes := make([]byte, 16)
	if _, e := rand.Read(generationBytes); e != nil {
		return fail("GENERATION", e)
	}
	generation := hex.EncodeToString(generationBytes)
	if err := emit(map[string]any{"kind": "start", "host": host, "scope": "isolated process, nonpublishing", "os": runtime.GOOS, "arch": runtime.GOARCH, "count": count, "generation": generation, "ready": false, "publish": false}); err != nil {
		return err
	}
	dialCount := 0
	opts := &nts.SessionOptions{Timeout: 8 * time.Second, TLSConfig: &tls.Config{MinVersion: tls.VersionTLS13, ServerName: host},
		Dialer: func(network, addr string, c *tls.Config) (*tls.Conn, error) {
			dialCount++
			if !active() || dialCount != 1 || addr != host+":4460" || network != "tcp" || c.InsecureSkipVerify {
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
			if err := emit(map[string]any{"kind": "tls", "duration_ns": mono() - a, "server": addr, "dial_target": target, "verified": true, "alpn": st.NegotiatedProtocol, "cert_sha256": hex.EncodeToString(cert[:])}); err != nil {
				conn.Close()
				return nil, err
			}
			return conn, nil
		}}
	session, e := nts.NewSessionWithOptions(host, opts)
	if e != nil {
		return fail("KEY_EXCHANGE", e)
	}
	if !allowedNTPDestination(session.Address()) {
		return fail("DESTINATION", fmt.Errorf("unexpected NTP destination %q", session.Address()))
	}
	var priorBoot, priorMono, priorWall int64
	seen := map[string]bool{}
	for index := 0; index < count; index++ {
		if !active() {
			return errors.New("reference cancelled")
		}
		ev := &evidence{}
		b0, err := bootTime()
		if err != nil {
			return fail("BOOT_CLOCK", err)
		}
		m0, w0 := mono(), time.Now().UnixNano()
		if count > 1 {
			if err := emit(map[string]any{"kind": "attempt", "index": index, "generation": generation, "m0_ns": m0, "w0_ns": w0, "boot0_ns": b0}); err != nil {
				return err
			}
		}
		r, e := session.QueryWithOptions(&ntp.QueryOptions{Timeout: 5 * time.Second, Version: 4, Extensions: []ntp.Extension{ev}})
		m1, w1 := mono(), time.Now().UnixNano()
		b1, err := bootTime()
		if err != nil {
			return fail("BOOT_CLOCK", err)
		}
		if e != nil {
			return fail("QUERY", e)
		}
		if e = r.Validate(); e != nil {
			return fail("VALIDATE", e)
		}
		if ev.header == "" || ev.uid == "" || r.Version != 4 || r.Leap != 0 || r.Stratum == 0 || r.Stratum > 15 || dialCount != 1 {
			return fail("RESPONSE", errors.New("response rejected"))
		}
		row := map[string]any{"kind": "authenticated_sample", "index": index, "generation": generation, "boot0_ns": b0, "boot1_ns": b1, "poll_ns": int64(r.Poll), "authenticated": true, "source": host, "ntp_destination": session.Address(), "m0_ns": m0, "m1_ns": m1, "w0_ns": w0, "w1_ns": w1, "t1_ns": r.Timestamps.ClientXmit.UnixNano(), "t2_ns": r.Timestamps.ServerRecv.UnixNano(), "t3_ns": r.Timestamps.ServerXmit.UnixNano(), "t4_ns": r.Timestamps.ClientRecv.UnixNano(), "reference_ns": r.ReferenceTime.UnixNano(), "root_delay_ns": int64(r.RootDelay), "root_dispersion_ns": int64(r.RootDispersion), "precision_ns": int64(r.Precision), "round_trip_ns": int64(r.RTT), "stratum": r.Stratum, "leap": r.Leap, "public_header_hex": ev.header, "uid_sha256": ev.uid, "ready": false, "publish": false, "utc_authority_established": false}
		if count > 1 {
			d := m1 - m0
			rd, dp, prec := int64(r.RootDelay), int64(r.RootDispersion), int64(r.Precision)
			if d <= 0 || d > 300_000_000 || abs((b1-b0)-d) > 5_000_000 || abs((w1-w0)-d) > 5_000_000 || rd < 0 || dp < 0 || prec < 0 || d-(r.Timestamps.ServerXmit.UnixNano()-r.Timestamps.ServerRecv.UnixNano())+rd+2*(dp+prec+28_000_000) > 300_000_000 {
				row["kind"] = "sample_refused"
				row["conditional_valid"] = false
				_ = emit(row)
				return fail("SERIES_BOUND", errors.New("sample outside conditional research bounds"))
			}
			if priorBoot != 0 && (abs((b0-priorBoot)-(m0-priorMono)) > 5_000_000 || abs((w0-priorWall)-(m0-priorMono)) > 10_000_000) {
				row["kind"] = "sample_refused"
				row["conditional_valid"] = false
				_ = emit(row)
				return fail("SERIES_CONTINUITY", errors.New("suspend or wall discontinuity"))
			}
			priorBoot, priorMono, priorWall = b0, m0, w0
			if seen[ev.uid] {
				row["kind"] = "sample_refused"
				row["conditional_valid"] = false
				_ = emit(row)
				return fail("SERIES_UID", errors.New("duplicate receipt UID"))
			}
			seen[ev.uid] = true
		}
		row["conditional_valid"] = true
		if err := emit(row); err != nil {
			return err
		}
		if count > 1 {
			if index+1 < count {
				gap, e := seriesGap(r.Poll)
				if e != nil {
					return fail("SERIES_POLL", e)
				}
				if count == 365 && gap < 20*time.Second {
					gap = 20 * time.Second
				}
				end := time.Now().Add(gap)
				for time.Now().Before(end) {
					if !active() {
						return errors.New("reference cancelled")
					}
					remain := time.Until(end)
					if remain > 200*time.Millisecond {
						remain = 200 * time.Millisecond
					}
					if remain > 0 {
						time.Sleep(remain)
					}
				}
			}
		}
	}

	return nil
}
