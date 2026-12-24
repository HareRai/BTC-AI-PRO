from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.main import Feed, Ticker, create_app, now

PATH = "/api/v1/market/ws"


def quote(at):
    return Ticker(symbol="BTC-USDT", source="BingX", price="48000.1", time=at, received=at)


def test_public_websocket_uses_same_quote_and_is_read_only():
    feed = Feed()
    feed.latest = quote(now())
    with TestClient(create_app(feed)) as client, client.websocket_connect(PATH) as ws:
        assert ws.receive_json() == {
            "status": "live",
            "ticker": client.get("/api/v1/market/ticker").json(),
        }
        ws.send_text("unsupported")
        with pytest.raises(WebSocketDisconnect) as err:
            ws.receive_json()
        assert err.value.code == 1008


def test_websocket_clears_stale_ticker():
    feed = Feed()
    with TestClient(create_app(feed)) as client:
        with client.websocket_connect(PATH) as ws:
            assert ws.receive_json() == {"status": "unavailable", "reason": "not_ready"}
        feed.latest = quote(now() - 30_000)
        with client.websocket_connect(PATH) as ws:
            assert ws.receive_json() == {"status": "unavailable", "reason": "stale"}


def test_market_socket_capacity_released():
    with TestClient(create_app(Feed())) as client:
        with ExitStack() as group:
            for _ in range(8):
                sub = group.enter_context(client.websocket_connect(PATH))
                assert sub.receive_json()["status"] == "unavailable"
            with pytest.raises(WebSocketDisconnect) as err, client.websocket_connect(PATH):
                pass
            assert err.value.code == 1013
        with client.websocket_connect(PATH) as ws:
            assert ws.receive_json()["status"] == "unavailable"
