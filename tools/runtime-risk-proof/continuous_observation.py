"""Strict incremental foreground observation; a building block, not a publisher.

Initial evidence still has the original 95-second budget. Later native
checkpoints continue that live session, not a new replay with retimed inputs.
Only a trusted native transport may supply these sequenced checkpoints. No
executable strategy, storage write, I/O, or user-visible price is returned.
"""
from contextlib import contextmanager
from types import SimpleNamespace
import json

import live_core as core
import public_fields
from app.archive import boundary, equal
from app.market import STEPS
from live_replay import MAX_BYTES, MAX_FRAME, MAX_FRAMES, check_live_recording
from risk_inputs import FIELDS, RiskInputs
from closed_settlement_policy import MEASURED_SETTLEMENT_PERIODS, verify_pair_settlement

GAP = 3500
READ_BUDGET = 95000
HEARTBEAT = 25000
HANDOFF = 2000
IDENTITY = ("session", "startWall", "startElapsed")


def verify_volume_recovery(incidents, start, records):
    """Original full new-session admission plus per-period exact affected
    closed rows. No rejected forming values, no cross-period coordinate alias.
    Earlier coordinates outside that period's working window remain exclusions,
    not claims of repaired history. The original five-minute wait is unchanged.
    """
    if (not isinstance(incidents, list) or not 1 <= len(incidents) <= 16
            or type(start) is not int or start < 1500000000000):
        raise ValueError("volume recovery coordinates")
    windows = {}
    confirmed, outside, seen = [], [], set()
    for incident in incidents:
        if not isinstance(incident, dict) or set(incident) != {"period", "open", "priorReceipt"}:
            raise ValueError("volume recovery shape")
        period, opening, prior = incident["period"], incident["open"], incident["priorReceipt"]
        if not isinstance(period, str) or period not in STEPS:
            raise ValueError("volume recovery period")
        step = STEPS[period]
        if (type(opening) is not int or type(prior) is not int
                or not 1500000000000 <= opening <= 9999999999999
                or boundary(period, opening) != opening or not opening <= prior < opening + step
                or (period, opening) in seen or start < max(prior + 300000, opening + step)):
            raise ValueError("volume recovery timing")
        seen.add((period, opening))
        key = f"{period}:{opening}"
        if period not in windows:
            rows = [json.loads(row[1]) for row in records[period]]
            if not rows:
                raise ValueError("volume recovery history")
            windows[period] = {row["time"]: row for row in rows}
        by_open = windows[period]
        if opening < min(by_open):
            outside.append(key)
            continue
        found = by_open.get(opening)
        if (found is None or found["closed"] is not True
                or found["end"] != opening + step or found["requested"] < start):
            raise ValueError("affected period was not independently confirmed")
        confirmed.append(key)
    return {"confirmed": confirmed, "outside": outside}


class ContinuousObservation:
    def __init__(self, *, dual=False):
        if type(dual) is not bool:
            raise ValueError("admission mode")
        self.dual = dual
        self.close()

    def _mode(self, packet):
        return (packet.get("admissionMode") == "closed-dual-v1" if self.dual
                else "admissionMode" not in packet)

    def close(self):
        # No partial state is carried into a later native connection.
        previous = getattr(self, "observation", None)
        if previous is not None:
            previous.closed(previous.generation)
        self.observation = self.risk = self.identity = None
        self.wall = self.elapsed = self.next_frame = 0
        self.last_request = self.last_received = None
        self.checkpoint_ready = False
        self.prepared = None

    @staticmethod
    def receipt(reason, ready=False, **extra):
        return {"ready": ready, "reason": reason, "publish": False, **extra}

    def fail(self, reason):
        self.close()
        return self.receipt(reason)

    @contextmanager
    def _clock(self, wall):
        # The isolated worker is single-caller, like the original recorder.
        old_now, old_time, old_public = core.now, core.time, public_fields.now
        clock = [wall]
        try:
            core.now = lambda: clock[0]
            core.time = SimpleNamespace(time=lambda: clock[0] / 1000)
            public_fields.now = core.now
            yield clock
        finally:
            core.now, core.time, public_fields.now = old_now, old_time, old_public

    def _point(self, wall, elapsed):
        _, start, mono = self.identity
        return (type(wall) is int and type(elapsed) is int and
                wall >= start and elapsed >= mono and
                abs((wall - start) - (elapsed - mono)) <= 500)

    def _read(self, page, cutoff, cutoff_elapsed):
        """Independent raw dual-clock evidence and original global REST pace."""
        w, e, r, re = (page[k] for k in
                      ("requested", "requestedElapsed", "received", "receivedElapsed"))
        if (not self._point(w, e) or not self._point(r, re) or
                not w <= r <= cutoff or not e <= re <= cutoff_elapsed or
                r - w > 12000 or re - e > 10000 or
                cutoff - w > READ_BUDGET or cutoff_elapsed - e > READ_BUDGET):
            raise ValueError("REST clock/budget")
        if self.last_request is not None:
            pw, pe = self.last_request
            rw, ree = self.last_received
            if w - pw < GAP or e - pe < GAP or w <= rw or e < ree:
                raise ValueError("REST pacing")
        self.last_request, self.last_received = (w, e), (r, re)

    def start(self, packet, periods, profile):
        self.close()
        try:
            if not self._mode(packet) or (self.dual and "volumeRecovery" in packet):
                return self.fail("admission mode mismatch")
            self.identity = tuple(packet[k] for k in IDENTITY)
            self.wall, self.elapsed = packet["wall"], packet["elapsed"]
            if not self._point(self.wall, self.elapsed):
                return self.fail("initial clock")
            # Native order: seven high periods, three public risk inputs,
            # then the final 1m pair. No cached/missing/reordered read.
            for period in reversed(tuple(STEPS)):
                if period == "1m":
                    for name in ("contracts", "premiumIndex", "fundingRate"):
                        self._read(packet["riskInputs"][name], self.wall, self.elapsed)
                verify_pair_settlement(period, periods[period])
                for page in periods[period]:
                    self._read(page, self.wall, self.elapsed)

            recovery = None
            inspection_stage = "INSPECTION"

            def inspect(observation, sid, raw, clock):
                nonlocal recovery, inspection_stage
                inspection_stage = "INSPECTION_VOLUME"
                if "volumeRecovery" in packet:
                    recovery = verify_volume_recovery(
                        packet["volumeRecovery"], self.identity[1], observation.records)
                inspection_stage = "INSPECTION_PROFILE"
                risk = RiskInputs()
                risk.configure(profile)
                end = clock[0]
                try:
                    for name in ("contracts", "premiumIndex", "fundingRate"):
                        inspection_stage = {"contracts":"INSPECTION_CONTRACTS","premiumIndex":"INSPECTION_PREMIUM",
                                            "fundingRate":"INSPECTION_FUNDING"}[name]
                        value = raw[name]
                        clock[0] = value["received"]
                        if not risk.accept(observation, sid, name, value["requested"],
                                           value["received"], value["raw"]):
                            raise ValueError("initial risk evidence")
                finally:
                    clock[0] = end
                inspection_stage = "INSPECTION_VIEW"
                if not risk.view(observation, sid)["ready"]:
                    raise ValueError("initial risk/profile")
                self.observation, self.risk = observation, risk
                self.next_frame = len(packet["frames"])
                return True

            if self.dual:
                result = check_live_recording(packet, periods, inspection=inspect, dual=True)
            else:
                result = check_live_recording(packet, periods, inspection=inspect)
            if not result.get("ready") or result.get("inspection") is not True:
                detail=result.get("diagnostic","UNKNOWN")
                return dict(self.fail("initial strict admission failed"),
                            diagnostic=inspection_stage if detail=="INSPECTION" else detail)
            # Never 'promote' an initial frozen capture to a current strategy.
            return self.receipt("awaiting current same-session checkpoint",
                                **({"volume_recovery": recovery} if recovery is not None else {}))
        except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError) as exc:
            # Only fixed diagnostic categories, never a raw exception,
            # private profile, REST body or strategy candidate.
            if type(exc) is ValueError and exc.args == ("REST pacing",):
                return self.fail("initial REST pacing")
            if type(exc) is ValueError and exc.args == ("REST clock/budget",):
                return self.fail("initial REST clock/budget")
            return self.fail("initial protocol")

    def _refresh(self, updates, clock):
        o, sid = self.observation, self.observation.generation
        if not isinstance(updates, list) or len(updates) > 19:
            raise ValueError("REST batch")
        attempts = 0
        for update in updates:
            name, kind = update["name"], update["kind"]
            if kind == "period" and name in STEPS:
                pair = update["pair"]
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ValueError("double read")
                verify_pair_settlement(name, pair)
                attempts += 2
                for page in pair:
                    self._read(page, self.wall, self.elapsed)
                end = boundary(name, self.wall)
                if end <= o.latest.get(name, 0):
                    raise ValueError("unchanged/old period")
                old_rows = [json.loads(r[1]) for r in o.records[name]]
                before = {bar["time"]: bar for bar in old_rows}
                clock[0] = self.wall
                if not o.reconciled(sid, name, pair):
                    raise ValueError("period pair")
                overlap = 0
                last_overlap = False
                for record in o.records[name]:
                    bar = json.loads(record[1])
                    if bar["time"] in before:
                        if not equal(before[bar["time"]], bar):
                            raise ValueError("confirmed history revision")
                        overlap += 1
                        last_overlap = last_overlap or bar["time"] == old_rows[-1]["time"]
                if not overlap or (self.dual and not last_overlap):
                    raise ValueError("confirmed history overlap missing")
            elif kind == "risk" and name in FIELDS:
                attempts += 1
                data = update["value"]
                self._read(data, self.wall, self.elapsed)
                clock[0] = data["received"]
                if not self.risk.accept(o, sid, name, data["requested"],
                                        data["received"], data["raw"]):
                    raise ValueError("risk refresh")
            else:
                raise ValueError("unknown read")
            if attempts > 19:
                raise ValueError("REST attempt cap")
        clock[0] = self.wall

    def refresh_needs(self, at):
        """Public input names only. The caller may not substitute its own values.
        Proactive refresh is an acquisition schedule, not a readiness exception.
        """
        o = self.observation
        if o is None or self.risk is None:
            return []
        due = ["period:" + k for k in reversed(tuple(STEPS))
               if k != "1m" and o.latest.get(k) != boundary(k, at)]
        for name in ("contracts", "premiumIndex", "fundingRate"):
            value = self.risk.observed.get(name)
            lead = 50000 if name == "premiumIndex" else READ_BUDGET
            if (value is None or value[0] != o.generation or
                    at - value[1] >= FIELDS[name] - lead or
                    (name == "premiumIndex" and value[2]["nextFundingTime"] <= at)):
                due.append("risk:" + name)
        if o.latest.get("1m") != boundary("1m", at):
            due.append("period:1m")
        if self.dual:
            # The actual 2026-12-30 12:00 UTC six-period rollover missed
            # the 1m pair: larger windows consumed its acquisition window.
            # Read the short-deadline minute first, then unmeasured long
            # periods while measured periods settle. Stable order within
            # each group. This changes acquisition order ONLY, not readiness,
            # expiry, budget, settlement floor, or pair verification.
            def priority(need):
                if need == "period:1m":
                    return 0
                if need.startswith("risk:"):
                    return 3
                return 2 if need.split(":", 1)[1] in MEASURED_SETTLEMENT_PERIODS else 1

            due.sort(key=priority)
        return due

    def _step_diagnostic(self, market, risk, at):
        """Fixed first-rejection label only; never decides readiness."""
        if not market["ready"]:
            o = self.observation
            quote = o.item("price")
            if quote.get("reason") == "quote_order_ambiguity":
                return "MARKET_QUOTE_AMBIGUITY"
            reason = {"closed_coherence":"MARKET_COHERENCE",
                      "stale":"MARKET_STALE", "gap":"MARKET_GAP",
                      "recovering":"MARKET_RECOVERING",
                      "quote/history gate":"MARKET_QUOTE_HISTORY",
                      "limited":"MARKET_LIMITED"}.get(market["reason"], "MARKET_OTHER")
            if self.dual and reason == "MARKET_STALE":
                if not o.last_ping or not 0 <= at-o.last_ping <= HEARTBEAT:
                    return "MARKET_HEARTBEAT_STALE"
                if (quote.get("source") == "BingX WS" and not quote.get("reason")
                        and type(quote.get("time")) is int and type(quote.get("received")) is int):
                    if quote["time"] > at:
                        return "MARKET_QUOTE_FUTURE"
                    from app.strategy.config import DEFAULT
                    if at-quote["time"] > DEFAULT.freshness or at-quote["received"] > DEFAULT.freshness:
                        return "MARKET_QUOTE_OLD"
            return reason
        if not risk["ready"]:
            return {"session":"RISK_SESSION", "risk inputs missing/stale":"RISK_STALE",
                    "funding rollover":"RISK_ROLLOVER", "market admission failed":"RISK_MARKET",
                    "risk profile not configured":"RISK_PROFILE"}.get(risk["reason"], "RISK_OTHER")
        return "READY"

    def step(self, packet, observed_wall):
        """Advance only with the next native sequence and a current receipt.

        'active' describes the transport, never market readiness. Any protocol
        fault destroys the whole state. Ordinary boundary/expiry gaps withhold
        analysis until fresh independent inputs are obtained in the same session.
        """
        self.checkpoint_ready = False
        if self.observation is None:
            return self.receipt("no continuous session")
        try:
            if (not self._mode(packet) or packet["active"] is not True or
                    tuple(packet[k] for k in IDENTITY) != self.identity or
                    any(type(packet[k]) is not int for k in IDENTITY) or
                    type(packet["first"]) is not int or packet["first"] != self.next_frame):
                return self.fail("session or sequence changed")
            wall, elapsed = packet["wall"], packet["elapsed"]
            if (not self._point(wall, elapsed) or type(observed_wall) is not int or
                    not 0 <= observed_wall - wall <= HANDOFF or
                    not 0 <= wall - self.wall <= HEARTBEAT or
                    not 0 < elapsed - self.elapsed <= HEARTBEAT or
                    abs((wall - self.wall) - (elapsed - self.elapsed)) > 500):
                return self.fail("checkpoint expired/clock changed")
            frames = packet["frames"]
            if not isinstance(frames, list) or len(frames) > MAX_FRAMES:
                return self.fail("frame batch")
            o, sid = self.observation, self.observation.generation
            last_wall, last_elapsed = self.wall, self.elapsed
            total = 0
            with self._clock(wall) as clock:
                for f in frames:
                    w, e, raw = f["wall"], f["elapsed"], f["raw"]
                    if (not self._point(w, e) or not last_wall <= w <= wall or
                            not last_elapsed <= e <= elapsed or not isinstance(raw, str) or
                            len(raw) > MAX_FRAME):
                        return self.fail("frame time/order")
                    size = len(raw.encode("utf-8", errors="strict"))
                    total += size
                    if size > MAX_FRAME or total > MAX_BYTES:
                        return self.fail("frame size")
                    clock[0] = w
                    if not o.feed(sid, raw):
                        return self.fail("original frame admission failed")
                    last_wall, last_elapsed = w, e
                self.wall, self.elapsed = wall, elapsed
                clock[0] = wall
                if not o.last_ping or not 0 <= wall - o.last_ping <= HEARTBEAT:
                    return self.fail("heartbeat expired")
                if packet["updates"]:
                    # Even identical public values are newly sampled evidence;
                    # never finalize a prior decision across a REST refresh.
                    self.prepared = None
                self._refresh(packet["updates"], clock)
                self.next_frame += len(frames)
                # Check at actual worker handoff, not the older last frame.
                clock[0] = observed_wall
                current = o.capture_gate(sid)
                risk = self.risk.view(o, sid)
                needs = self.refresh_needs(observed_wall)
                if not current["ready"] or not risk["ready"]:
                    self.prepared = None
                    return self.receipt("current market/risk not verified",
                                        frame_count=self.next_frame, needs=needs,
                                        diagnostic=self._step_diagnostic(current, risk, observed_wall))
                self.checkpoint_ready = True
                return self.receipt("same-session rolling observation", True,
                                    frame_count=self.next_frame, periods=len(o.records), needs=needs, diagnostic="READY")
        except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError):
            return self.fail("invalid incremental evidence")

    def _current(self, observed_wall):
        return (self.observation is not None and self.checkpoint_ready and
                type(observed_wall) is int and 0 <= observed_wall - self.wall <= HANDOFF)

    def shadow(self, observed_wall):
        # Internal only; native current-watermark check and publication/lifecycle
        # are not wired to this prototype. Never display or persist a ticket.
        if not self._current(observed_wall):
            return self.receipt("shadow receipt missing or expired")
        from shadow_eval import evaluate
        try:
            with self._clock(observed_wall):
                v = evaluate(self.observation, self.risk, self.observation.generation)
                if v.get("publish") is not False:
                    return self.fail("publication forbidden")
                return self.receipt("shadow only", False,
                                    evaluated_families=v.get("family_count", 0))
        except (ValueError, TypeError, KeyError, ArithmeticError):
            return self.receipt("shadow unavailable")


    def prepare_private(self, observed_wall):
        """First stage using the original live engine. Never expose a candidate.

        This is private-only groundwork: a native controller must also
        validate an exact current-session watermark before using the later
        private result for the independent storage transaction.
        """
        self.prepared = None
        if not self._current(observed_wall):
            return self.receipt("first current checkpoint required", prepared=False)
        from copy import deepcopy
        from app.strategy.config import DEFAULT
        from app.strategy.signals import admit, detect
        from two_phase_eval import original_analysis
        try:
            o, sid = self.observation, self.observation.generation
            with self._clock(observed_wall):
                risk = self.risk.view(o, sid)
                if not risk["ready"]:
                    return self.receipt("first risk expired", prepared=False)
                analysis, captured = original_analysis(o, sid)
                if admit(analysis, captured["at"], DEFAULT, quality_only=True):
                    return self.receipt("first analysis invalid", prepared=False)
                self.prepared = dict(
                    identity=self.identity, wall=self.wall, elapsed=self.elapsed,
                    next_frame=self.next_frame, observed=observed_wall,
                    records=deepcopy(captured["records"]), risk=deepcopy(risk),
                    analysis=analysis, signals=detect(analysis, DEFAULT),
                )
                return self.receipt("awaiting second current checkpoint", prepared=True)
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError):
            return self.receipt("first analysis failed", prepared=False)

    def finalize_private(self, observed_wall):
        """Rebuild/validate the original decision on fresh ordered raw evidence.

        Not a publisher. A positive result carries only a private, one-use
        rollback payload to the trusted native transaction; never to the DOM.
        No intermediate candidate or denied result carries any ticket.
        """
        prior, self.prepared = self.prepared, None
        if (prior is None or not self._current(observed_wall) or
                self.identity != prior["identity"] or self.wall < prior["wall"] or
                self.elapsed <= prior["elapsed"] or self.next_frame <= prior["next_frame"] or
                observed_wall < prior["observed"] or observed_wall-prior["observed"] > 8000):
            return self.receipt("second current checkpoint required")
        from two_phase_eval import decision_on_fresh_observation
        try:
            o, sid = self.observation, self.observation.generation
            with self._clock(observed_wall):
                final = o.capture(sid)
                risk = self.risk.view(o, sid)
                if (not final["ready"] or not risk["ready"] or
                        final["records"] != prior["records"] or risk != prior["risk"]):
                    return self.receipt("second history or risk changed")
                result = decision_on_fresh_observation(
                    prior["analysis"], prior["signals"], final, risk, observed_wall)
                if result.get("publish") is not False:
                    return self.fail("publication forbidden")
                labels = {"候选通过二次独立校验", "行情或结构变化",
                          "无合格候选或风控拒绝", "独立风控验证未通过"}
                state = result.get("state")
                if state not in labels:
                    return self.receipt("second analysis invalid")
                candidate = state == "候选通过二次独立校验"
                if not candidate:
                    return self.receipt("private second decision: " + state, independent_candidate=False)
                # Same exact bounded private contract as the original
                # two-recording rollback proof. No publication or storage I/O.
                private = {k: result[k] for k in ("ticket", "limits", "quote", "at")}
                if (not all(isinstance(private[k], dict) for k in ("ticket", "limits", "quote"))
                        or type(private["at"]) is not int or private["at"] != observed_wall
                        or len(json.dumps(private, ensure_ascii=False, allow_nan=False, default=str)) > 120000):
                    return self.fail("invalid private rollback payload")
                return self.receipt("private second decision: " + state,
                                    independent_candidate=True, rehearsal=private)
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError):
            return self.receipt("second analysis failed")
