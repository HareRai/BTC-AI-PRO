"""Only artificial telemetry, to check the offline verifier. No market simulation."""

import unittest

from verify_phase4 import INTERVALS, STRATEGIES, verify

COMMIT = "a" * 40
SOURCES = {"test-only": "b" * 64}


def synthetic():
    def sample(label, i, session=1):
        return dict(
            utcMs=i * 60000,
            event=label,
            session=session,
            assessed_session=session,
            acks=9,
            connection="connected",
            live="live",
            market={
                **dict.fromkeys((*INTERVALS, "trades", "heartbeat"), i),
                "rechecked": 8 * session,
                "disconnects": session - 1,
            },
            counters={**dict.fromkeys(STRATEGIES, i), "cycles": i, "assessments": i},
            rows=dict.fromkeys(INTERVALS, 500),
            confirmed_hashes=dict.fromkeys(INTERVALS, "a" * 64),
            pending=[],
            published=0,
            revisions=0,
            disputed=0,
        )

    return [
        dict(event="boot", utcMs=0, commit=COMMIT, sha256=SOURCES),
        dict(event="start", utcMs=0, contract={"symbol": "BTC-USDT"}),
        sample("initial", 1),
        *(sample("minute", j) for j in range(2, 122)),
        dict(
            event="continuous",
            utcMs=7260000,
            seconds=7200,
            errors=0,
            initial_session=1,
            final_session=1,
        ),
        sample("drill_start", 122),
        dict(sample("paused", 123), live="recovering"),
        sample("recovered", 124, 2),
        dict(event="complete", utcMs=7500000, session=2),
    ]


class EvidenceTests(unittest.TestCase):
    def test_no_signal_is_valid(self):
        out = verify(synthetic(), COMMIT, SOURCES)
        self.assertEqual(out["samples"], 121)
        self.assertEqual(out["published_by_end"], 0)

    def test_bad_evidence(self):
        for index, fields in (
            (0, {"commit": "d" * 40}),
            (0, {"sha256": {}}),
            (10, {"session": 2}),
            (20, {"acks": 8}),
            (30, {"utcMs": 0}),
            (-5, {"seconds": 7199}),
            (-5, {"errors": 1}),
            (-3, {"live": "live"}),
            (-2, {"pending": ["1h"]}),
            (-2, {"disputed": 1}),
            (-2, {"assessed_session": 1}),
            (-1, {"event": "failed"}),
        ):
            rows = synthetic()
            rows[index].update(fields)
            with self.subTest(index=index, fields=fields), self.assertRaises(ValueError):
                verify(rows, COMMIT, SOURCES)

    def test_stalls_and_truncation(self):
        for group, name in (("market", "1h"), ("market", "heartbeat"), ("counters", "cycles")):
            rows = synthetic()
            rows[50][group][name] = rows[49][group][name]
            with self.assertRaises(ValueError):
                verify(rows, COMMIT, SOURCES)
        with self.assertRaises(ValueError):
            verify(synthetic()[:-1], COMMIT, SOURCES)
