"""Offline Responses API contract tests. Never use real credentials or network."""

import asyncio
import json

import httpx
import pytest

from app.ai.provider import (
    ENDPOINT,
    MAX_RESPONSE_BYTES,
    MockAIProvider,
    OpenAIProvider,
    ProviderError,
)

S = "a" * 64
IDS = ["frame.1m", "risk.block"]


def available_response(
    *,
    order=None,
    snapshot_id=S,
    status="completed",
    model="offline-contract",
    raw_text=None,
    **overrides,
):
    if raw_text is None:
        raw_text = json.dumps(
            {
                "snapshot_id": snapshot_id,
                "schema_version": "1",
                "order": IDS[::-1] if order is None else order,
            }
        )
    return {
        "model": model,
        "status": status,
        "output": [
            {"type": "reasoning", "summary": []},
            {
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": raw_text}],
            },
        ],
        "usage": {"input_tokens": 112, "output_tokens": 91},
        **overrides,
    }


def run(handler, *, snapshot_id=S, evidence=None, **config):
    async def work():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), follow_redirects=True
        ) as client:
            settings = {
                "model": "offline-contract",
                "api_key": "test-only-value",
                "timeout_seconds": 1,
                "max_output_tokens": 128,
                "authorized": True,
            } | config
            adapter = OpenAIProvider(**settings, client=client)
            return await adapter.explain(snapshot_id, IDS if evidence is None else evidence)

    return asyncio.run(work())


def test_provider_packet_and_response():
    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == ENDPOINT
        assert request.headers["authorization"] == "Bearer test-only-value"
        assert request.headers["accept-encoding"] == "identity"
        payload = json.loads(request.content)
        assert payload["model"] == "offline-contract"
        assert payload["store"] is False and payload["tools"] == []
        assert payload["max_output_tokens"] == 128
        scoped = json.loads(payload["input"][1]["content"])
        assert scoped == {"snapshot_id": S, "ids": IDS}
        format = payload["text"]["format"]
        assert format["type"] == "json_schema" and format["strict"]
        assert not format["schema"]["additionalProperties"]
        return httpx.Response(200, json=available_response())

    result = run(handler)
    assert result.order == tuple(IDS[::-1])
    assert 0 <= result.duration_ms and result.model == "offline-contract"
    assert (result.input_tokens, result.output_tokens, result.simulated) == (112, 91, False)
    mock = asyncio.run(MockAIProvider().explain(S, IDS))
    assert mock.order == result.order and mock.simulated and not mock.input_tokens


@pytest.mark.parametrize(
    ("code", "config"),
    [
        ("not_authorized", {"authorized": False}),
        ("missing_key", {"api_key": ""}),
        ("missing_key", {"api_key": "new\nheader"}),
        ("invalid_provider_config", {"model": "https://other.example"}),
        ("invalid_provider_config", {"timeout_seconds": float("inf")}),
        ("invalid_provider_config", {"timeout_seconds": 0}),
        ("invalid_provider_config", {"max_output_tokens": 15}),
        ("invalid_provider_config", {"max_input_tokens": 0}),
        ("input_limit", {"max_input_tokens": 1024}),
        ("invalid_input", {"snapshot_id": "overwrite"}),
        ("invalid_input", {"evidence": []}),
        ("invalid_input", {"evidence": [IDS[0], IDS[0]]}),
        ("invalid_input", {"evidence": ["price=70000"]}),
        ("invalid_input", {"evidence": ["abc" + "x" * 65]}),
    ],
)
def test_before_transport(code, config):
    def handler(_request):
        pytest.fail("request must not be sent")

    with pytest.raises(ProviderError) as error:
        run(handler, **config)
    assert error.value.code == code
    assert not error.value.may_be_billed and str(error.value) == code


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (301, "provider_http"),
        (400, "provider_request_rejected"),
        (401, "provider_unauthorized"),
        (403, "provider_forbidden"),
        (404, "model_unavailable"),
        (429, "provider_limited"),
        (500, "provider_unavailable"),
    ],
)
def test_no_redirect_or_retry_and_error_does_not_leak(status, code):
    calls = 0

    def handler(request):
        nonlocal calls
        calls += 1
        assert str(request.url) == ENDPOINT
        return httpx.Response(status, text="UNTRUSTED ERROR", headers={"location": "/v1/other"})

    with pytest.raises(ProviderError) as error:
        run(handler)
    assert error.value.code == code and calls == 1 and error.value.may_be_billed
    assert "UNTRUSTED" not in str(error.value)


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        (available_response(snapshot_id="b" * 64), "evidence_mismatch"),
        (available_response(order=["risk.block"] * 2), "evidence_mismatch"),
        (available_response(order=IDS[:1]), "evidence_mismatch"),
        (available_response(order=[*IDS, "profit.100"]), "evidence_mismatch"),
        (available_response(order=[*IDS[:-1], "release.risk"]), "evidence_mismatch"),
        (available_response(order=[1, 2]), "invalid_output"),
        (available_response(raw_text="{}"), "invalid_output"),
        (available_response(raw_text=""), "invalid_json"),
        (available_response(raw_text="{"), "invalid_json"),
        (available_response(raw_text='{"status":NaN}'), "invalid_json"),
        (available_response(raw_text='{"status":7,"status":8}'), "invalid_json"),
        (available_response(raw_text="[" * 1500), "invalid_json"),
        (
            available_response(
                raw_text=json.dumps(
                    {"snapshot_id": S, "schema_version": "1", "order": IDS, "stop_loss": 42}
                )
            ),
            "invalid_output",
        ),
        (
            available_response(
                raw_text=json.dumps({"snapshot_id": S, "schema_version": "2", "order": IDS})
            ),
            "invalid_output",
        ),
        (available_response(status="incomplete"), "provider_incomplete"),
        (available_response(model="expensive-model"), "unexpected_model"),
        (available_response(output=[{"type": "tool_call"}]), "invalid_envelope"),
        (available_response(output={}), "invalid_envelope"),
        (available_response(output=[None]), "invalid_envelope"),
        (
            available_response(
                output=[
                    {
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "refusal", "refusal": "raw refusal"}],
                    }
                ]
            ),
            "invalid_envelope",
        ),
        (
            available_response(
                output=[
                    {
                        "type": "message",
                        "status": "completed",
                        "role": "assistant",
                        "content": [{"type": "output_text", "text": False}],
                    }
                ]
            ),
            "invalid_envelope",
        ),
        (available_response(usage={}), "invalid_envelope"),
        (available_response(usage={"input_tokens": False, "output_tokens": 2}), "token_limit"),
        (available_response(usage={"input_tokens": 5, "output_tokens": 129}), "token_limit"),
    ],
)
def test_rejects_invalid_or_overauthorized_responses(payload, code):
    with pytest.raises(ProviderError) as error:
        run(lambda _: httpx.Response(200, json=payload))
    assert error.value.code == code and error.value.may_be_billed


@pytest.mark.parametrize(
    ("kwargs", "code"),
    [
        ({"text": "{}"}, "invalid_envelope"),
        (
            {
                "content": b"{}",
                "headers": {"content-encoding": "deflate", "content-type": "application/json"},
            },
            "invalid_envelope",
        ),
        (
            {
                "content": b"x" * (MAX_RESPONSE_BYTES + 1),
                "headers": {"content-type": "application/json"},
            },
            "output_limit",
        ),
    ],
)
def test_wire_bounds(kwargs, code):
    with pytest.raises(ProviderError) as error:
        run(lambda _: httpx.Response(200, **kwargs))
    assert error.value.code == code


@pytest.mark.parametrize(
    ("exception", "code"),
    [
        (httpx.ReadTimeout("dummy"), "provider_timeout"),
        (httpx.ConnectError("dummy"), "provider_network"),
    ],
)
def test_network_exceptions(exception, code):
    def handler(_):
        raise exception

    with pytest.raises(ProviderError) as error:
        run(handler)
    assert error.value.code == code and error.value.may_be_billed


def test_deadline_and_cancellation():
    async def wait_for_transport(_):
        await asyncio.sleep(60)

    with pytest.raises(ProviderError) as error:
        run(wait_for_transport, timeout_seconds=0.01)
    assert error.value.code == "provider_timeout" and error.value.may_be_billed

    async def cancel_request():
        started = asyncio.Event()

        async def handler(request):
            started.set()
            await asyncio.sleep(60)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            provider = OpenAIProvider(
                "offline-contract", "mock", 10, 128, authorized=True, client=client
            )
            task = asyncio.create_task(provider.explain(S, IDS))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task

    asyncio.run(cancel_request())


def test_owned_client_disables_environment_proxy(monkeypatch):
    from app.ai import provider

    original = httpx.AsyncClient

    def new_client(*args, **kwargs):
        assert kwargs["trust_env"] is False
        kwargs["transport"] = httpx.MockTransport(
            lambda _: httpx.Response(200, json=available_response())
        )
        return original(*args, **kwargs)

    monkeypatch.setattr(provider.httpx, "AsyncClient", new_client)
    adapter = OpenAIProvider("offline-contract", "mock", 1, 128, authorized=True)
    assert asyncio.run(adapter.explain(S, IDS)).order == tuple(IDS[::-1])
