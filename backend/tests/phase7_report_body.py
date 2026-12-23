"""Test-only visible report integrity from independently loaded frozen SQLite rows."""

import hashlib
import json
import re
from collections.abc import Mapping

from app.ai.provider import PROMPT_VERSION
from app.ai.report import SCHEMA, TEMPLATE_VERSION, narrative

CONTRACT = "frozen-report-body-v1"
HEX = re.compile(r"[0-9a-f]{64}\Z")
METADATA = {
    "report_id",
    "snapshot_id",
    "provider",
    "model",
    "generated_at",
    "data_as_of",
    "expires_at",
    "schema_version",
    "prompt_version",
    "sections",
    "validation_status",
    "source_references",
    "fallback_reason",
}
SECTION = {"id", "title", "text"}
DISPLAY_WHITESPACE = " \t\r\n"


def _pairs(items):
    value = dict(items)
    assert len(value) == len(items), "duplicate JSON field"
    return value


def _invalid_constant(_):
    raise AssertionError("non-finite JSON")


def loads(value):
    assert isinstance(value, str)
    return json.loads(value, object_pairs_hook=_pairs, parse_constant=_invalid_constant)


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()


def _same(actual, expected, what):
    # Avoid Python's bool/int equality and Pydantic coercion.
    assert type(actual) is type(expected) and actual == expected, what


def _identifier(value):
    assert isinstance(value, str) and HEX.fullmatch(value), "invalid report/snapshot ID"
    return value


def load_snapshot(conn, key):
    """Read raw immutable data through sqlite, never a report or API snapshot parser."""
    row = conn.execute("SELECT at,expires,body FROM ai_snapshot WHERE id=?", (key,)).fetchone()
    assert row is not None, "missing snapshot row"
    stored_at, expires, body = row
    frozen = loads(body)
    assert type(frozen) is dict
    _same(frozen.pop("snapshot_id"), key, "incorrect stored snapshot ID")
    assert digest(frozen) == key, "snapshot digest mismatch"
    _same(frozen["collected_at"], stored_at, "snapshot creation time mismatch")
    _same(frozen["expires_at"], expires, "snapshot expiration mismatch")
    frozen["snapshot_id"] = key
    return frozen


def _group(identifier):
    prefix = identifier.split(":", 1)[0]
    return prefix if prefix in {"frame", "strategy"} else identifier


def _order(expected, order):
    """Independent legal ordering reference, never call production ordered/make_report."""
    ids = [item["id"] for item in expected]
    if order is None:
        return ids
    selected = [key for key in ids if key.startswith(("frame:", "strategy:"))]
    assert len(order) == len(selected) and set(order) == set(selected), "illegal requested order"
    frames = iter(key for key in order if key.startswith("frame:"))
    strategies = iter(key for key in order if key.startswith("strategy:"))
    return [
        next(frames)
        if key.startswith("frame:")
        else next(strategies)
        if key.startswith("strategy:")
        else key
        for key in ids
    ]


def verify_projection(
    response,
    frozen,
    *,
    report_id,
    generated_at,
    provider,
    model=None,
    order=None,
    reason=None,
    allow_group_permutation=False,
):
    """Check every visible key against a committed narrative, not shared actual views."""
    assert type(response) is dict and response.keys() == METADATA, "wrong report fields"
    assert type(generated_at) is int and generated_at >= frozen["collected_at"] > 0
    assert provider in {"local", "mock", "openai"}
    assert not allow_group_permutation or provider != "local" and order is None
    metadata = {
        "report_id": _identifier(report_id),
        "snapshot_id": frozen["snapshot_id"],
        "provider": provider,
        "model": model,
        "generated_at": generated_at,
        "data_as_of": frozen["data_as_of"],
        "expires_at": frozen["expires_at"],
        "schema_version": SCHEMA,
        "prompt_version": PROMPT_VERSION,
        "validation_status": "fallback"
        if reason
        else ("rule" if provider == "local" else "verified"),
        "fallback_reason": reason,
    }
    for name, expected in metadata.items():
        _same(response[name], expected, "incorrect metadata: " + name)
    if provider == "local":
        assert (
            generated_at == frozen["collected_at"]
            if reason is None
            else generated_at >= frozen["collected_at"]
        )
    if not allow_group_permutation:
        assert report_id == digest(
            [
                frozen["snapshot_id"],
                SCHEMA,
                TEMPLATE_VERSION,
                PROMPT_VERSION,
                provider,
                model,
                order,
                reason,
            ]
        ), "report identity disagrees with frozen source/template"
    expected = [item.model_dump(mode="json") for item in narrative(frozen)]
    ids = _order(expected, order)
    assert len(set(ids)) == len(ids), "duplicate canonical section IDs"
    actual = response["sections"]
    assert type(actual) is list and len(actual) == len(ids), "unexpected section count"
    assert all(
        type(item) is dict and item.keys() == SECTION and type(item["id"]) is str for item in actual
    ), "wrong section fields"
    observed = [item["id"] for item in actual]
    assert len(set(observed)) == len(ids) and set(observed) == set(ids), "wrong section identities"
    assert (
        [_group(key) for key in observed] == [_group(key) for key in ids]
        if allow_group_permutation
        else observed == ids
    ), "incorrect section order"
    refs = response["source_references"]
    _same(refs, observed, "incorrect source references")
    assert all(type(ref) is str for ref in refs), "invalid source reference type"
    by_id = {item["id"]: item for item in expected}
    normalized = []
    for item in actual:
        checked = {"id": item["id"]}
        for field in ("title", "text"):
            observed_text = item[field]
            assert type(observed_text) is str, "invalid visible text type"
            checked[field] = observed_text.strip(DISPLAY_WHITESPACE)
            assert checked[field] == by_id[item["id"]][field].strip(DISPLAY_WHITESPACE), (
                "incorrect visible " + field + " for " + item["id"]
            )
        normalized.append(checked)
    normalized_report = response | {"sections": normalized}
    backtest = next((row["text"] for row in normalized if row["id"] == "backtest"), None)
    return {
        "backtest_section_sha256": (
            hashlib.sha256(backtest.encode("utf-8")).hexdigest() if backtest is not None else None
        ),
        "report_id": report_id,
        "snapshot_id": frozen["snapshot_id"],
        "sha256": digest(normalized_report),
        "sections": len(normalized),
    }


def checked_report_body(conn, response, *, provider, model=None, order=None, reason=None):
    assert isinstance(response, Mapping), "report response must be an object"
    key = _identifier(response.get("report_id"))
    snapshot = _identifier(response.get("snapshot_id"))
    frozen = load_snapshot(conn, snapshot)
    row = conn.execute("SELECT snapshot,at,kind,body FROM ai_report WHERE id=?", (key,)).fetchone()
    assert row is not None, "missing persisted report"
    stored_snapshot, timestamp, kind, body = row
    _same(stored_snapshot, snapshot, "report row snapshot mismatch")
    _same(kind, provider, "report row provider mismatch")
    spec = dict(
        report_id=key,
        generated_at=timestamp,
        provider=provider,
        model=model,
        order=order,
        reason=reason,
        allow_group_permutation=(provider != "local" and order is None),
    )
    stored = verify_projection(loads(body), frozen, **spec)
    observed = verify_projection(response, frozen, **spec)
    assert observed == stored, "response differs from verified persisted report"
    return observed


def body_event(conn, local, mock):
    """Hash-only telemetry; private frozen data and full narratives stay in SQLite."""
    frozen = load_snapshot(conn, _identifier(local.get("snapshot_id")))
    selected = [
        item.id for item in narrative(frozen) if item.id.startswith(("frame:", "strategy:"))
    ]
    assert mock["snapshot_id"] == local["snapshot_id"], "Local/Mock snapshot mismatch"
    return dict(
        report_body_contract=CONTRACT,
        report_body_local=checked_report_body(conn, local, provider="local"),
        report_body_mock=checked_report_body(
            conn, mock, provider="mock", model="mock", order=selected[::-1]
        ),
    )
