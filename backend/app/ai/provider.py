"""Order verified evidence only; no model-written prose reaches a BTC report."""

import asyncio
import json
import math
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

PROMPT_VERSION = "btc-evidence-order-1"
OUTPUT_VERSION = "1"
ENDPOINT = "https://api.openai.com/v1/responses"
MAX_RESPONSE_BYTES = 64 * 1024
MAX_ITEMS = 64
SNAPSHOT = re.compile(r"[0-9a-f]{64}\Z")
EVIDENCE = re.compile(r"[a-z][a-z0-9_.:-]{0,63}\Z")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,99}\Z")
INSTRUCTIONS = (
    "你是只读证据排序器。输入只有快照和程序允许的证据编号。"
    "将重要证据排在前面；每个编号必须且只能出现一次。"
    "不可新建候选、增删证据、计算或解读行情、改变任何风控结论。"
    "不得生成数字事实、自然语言、交易建议或外部调用。仅返回指定 JSON。"
)


@dataclass(frozen=True)
class ProviderResult:
    order: tuple[str, ...]
    model: str
    duration_ms: int
    input_tokens: int
    output_tokens: int
    simulated: bool


class ProviderError(Exception):
    """A code safe to surface, and whether the request might have cost money."""

    def __init__(self, code: str, may_be_billed: bool = False):
        super().__init__(code)
        self.code = code
        self.may_be_billed = may_be_billed


class Provider(Protocol):
    async def explain(self, snapshot_id: str, evidence: list[str]) -> ProviderResult: ...


class _Order(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    snapshot_id: str = Field(min_length=64, max_length=64)
    schema_version: Literal["1"]
    order: list[str] = Field(min_length=1, max_length=MAX_ITEMS)


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    mapping: dict[str, object] = {}
    for key, value in pairs:
        if key in mapping:
            raise ValueError("duplicate")
        mapping[key] = value
    return mapping


def _nonfinite(_: str) -> None:
    raise ValueError("nonfinite")


def _decoded(raw: str | bytes) -> object:
    try:
        return json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_nonfinite)
    except (UnicodeError, ValueError, RecursionError):
        raise ProviderError("invalid_json", True) from None


def _evidence(snapshot_id: str, evidence: list[str]) -> tuple[str, ...]:
    if not SNAPSHOT.fullmatch(snapshot_id) or not 1 <= len(evidence) <= MAX_ITEMS:
        raise ProviderError("invalid_input")
    if any(not EVIDENCE.fullmatch(item) for item in evidence) or len(set(evidence)) != len(
        evidence
    ):
        raise ProviderError("invalid_input")
    return tuple(evidence)


def validate_order(raw: str, snapshot_id: str, evidence: tuple[str, ...]) -> tuple[str, ...]:
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ProviderError("output_limit", True)
    try:
        result = _Order.model_validate(_decoded(raw))
    except ValidationError:
        raise ProviderError("invalid_output", True) from None
    if (
        result.snapshot_id != snapshot_id
        or len(result.order) != len(evidence)
        or set(result.order) != set(evidence)
    ):
        raise ProviderError("evidence_mismatch", True)
    return tuple(result.order)


def _schema(snapshot_id: str, evidence: tuple[str, ...]) -> dict:
    return {
        "type": "object",
        "properties": {
            "snapshot_id": {"type": "string", "enum": [snapshot_id]},
            "schema_version": {"type": "string", "enum": [OUTPUT_VERSION]},
            "order": {"type": "array", "items": {"type": "string", "enum": list(evidence)}},
        },
        "required": ["snapshot_id", "schema_version", "order"],
        "additionalProperties": False,
    }


class MockAIProvider:
    """Explicitly simulated, exercises the same validation as real responses."""

    async def explain(self, snapshot_id: str, evidence: list[str]) -> ProviderResult:
        ids = _evidence(snapshot_id, evidence)
        raw = json.dumps(
            {"snapshot_id": snapshot_id, "schema_version": OUTPUT_VERSION, "order": ids[::-1]}
        )
        return ProviderResult(validate_order(raw, snapshot_id, ids), "mock", 0, 0, 0, True)


def _status_error(code: int) -> str:
    return {
        400: "provider_request_rejected",
        401: "provider_unauthorized",
        403: "provider_forbidden",
        404: "model_unavailable",
        429: "provider_limited",
    }.get(code, "provider_unavailable" if code >= 500 else "provider_http")


class OpenAIProvider:
    """Use only after explicit server-side authorization and budget reservation."""

    def __init__(
        self,
        model: str,
        api_key: str,
        timeout_seconds: float,
        max_output_tokens: int,
        *,
        authorized: bool = False,
        max_input_tokens: int = 8192,
        client: httpx.AsyncClient | None = None,
    ):
        self.model = model
        self._key = api_key
        self.timeout = timeout_seconds
        self.max_output = max_output_tokens
        self.max_input = max_input_tokens
        self.authorized = authorized
        self._client = client

    async def explain(self, snapshot_id: str, evidence: list[str]) -> ProviderResult:
        if not self.authorized:
            raise ProviderError("not_authorized")
        if not self._key or not re.fullmatch(r"[!-~]{1,512}", self._key):
            raise ProviderError("missing_key")
        if (
            not MODEL.fullmatch(self.model)
            or not math.isfinite(self.timeout)
            or not 0 < self.timeout <= 60
            or not 16 <= self.max_output <= 8192
            or not 1 <= self.max_input <= 128000
        ):
            raise ProviderError("invalid_provider_config")
        ids = _evidence(snapshot_id, evidence)
        request = {
            "model": self.model,
            "store": False,
            "tools": [],
            "max_output_tokens": self.max_output,
            "input": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": json.dumps({"snapshot_id": snapshot_id, "ids": ids})},
            ],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "btc_evidence_order",
                    "strict": True,
                    "schema": _schema(snapshot_id, ids),
                }
            },
        }
        encoded = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode()
        # Conservative input screening, not a substitute for billing reservation.
        if len(encoded) + 1024 > self.max_input:
            raise ProviderError("input_limit")
        started = perf_counter()
        try:
            async with asyncio.timeout(self.timeout):
                if self._client is not None:
                    raw = await self._post(self._client, encoded)
                else:
                    async with httpx.AsyncClient(trust_env=False) as client:
                        raw = await self._post(client, encoded)
        except (httpx.TimeoutException, TimeoutError):
            raise ProviderError("provider_timeout", True) from None
        except (httpx.HTTPError, OSError):
            raise ProviderError("provider_network", True) from None
        payload = _decoded(raw)
        if not isinstance(payload, dict) or payload.get("model") != self.model:
            raise ProviderError("unexpected_model", True)
        if payload.get("status") != "completed":
            raise ProviderError("provider_incomplete", True)
        try:
            outputs = payload["output"]
            if not isinstance(outputs, list) or len(outputs) > 16:
                raise ValueError
            messages = [item for item in outputs if item["type"] == "message"]
            if len(messages) != 1 or messages[0]["role"] != "assistant":
                raise ValueError
            if messages[0]["status"] != "completed":
                raise ValueError
            if any(item["type"] not in {"reasoning", "message"} for item in outputs):
                raise ValueError
            parts = messages[0]["content"]
            if not isinstance(parts, list) or len(parts) != 1 or parts[0]["type"] != "output_text":
                raise ValueError
            result_text = parts[0]["text"]
            if not isinstance(result_text, str):
                raise ValueError
            usage = payload["usage"]
            input_tokens = usage["input_tokens"]
            output_tokens = usage["output_tokens"]
            if (
                type(input_tokens) is not int
                or type(output_tokens) is not int
                or not 0 < input_tokens <= self.max_input
                or not 0 < output_tokens <= self.max_output
            ):
                raise ProviderError("token_limit", True)
        except (KeyError, TypeError, ValueError):
            raise ProviderError("invalid_envelope", True) from None
        order = validate_order(result_text, snapshot_id, ids)
        duration = max(0, round((perf_counter() - started) * 1000))
        return ProviderResult(order, self.model, duration, input_tokens, output_tokens, False)

    async def _post(self, client: httpx.AsyncClient, encoded: bytes) -> bytes:
        headers = {
            "Authorization": f"Bearer {self._key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        }
        async with client.stream(
            "POST", ENDPOINT, headers=headers, content=encoded, follow_redirects=False
        ) as response:
            if response.status_code != 200:
                raise ProviderError(_status_error(response.status_code), True)
            if (
                response.headers.get("content-encoding", "identity").lower() != "identity"
                or response.headers.get("content-type", "").split(";", 1)[0].lower()
                != "application/json"
            ):
                raise ProviderError("invalid_envelope", True)
            body = bytearray()
            async for chunk in response.aiter_bytes(chunk_size=8192):
                if len(body) + len(chunk) > MAX_RESPONSE_BYTES:
                    raise ProviderError("output_limit", True)
                body.extend(chunk)
            return bytes(body)
