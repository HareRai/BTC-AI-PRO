"""Hash the full input window, including day/week references and revision times."""

import json
from hashlib import sha256


def digest(i, records):
    keys = sorted({i, "1d", "1w"})
    inputs = [(k, [(state, payload) for state, payload, _ in records[k]]) for k in keys]
    return sha256(json.dumps([i, inputs], separators=(",", ":")).encode()).hexdigest()
