"""In-process contract tests with random disposable owner credentials."""

import secrets
from hashlib import sha256

from fastapi.testclient import TestClient
from test_strategy import AT
from test_strategy import runner as runner

from app.main import Feed, create_app
from app.monitor.alerts import prices
from app.monitor.delivery import dispatch
from app.monitor.service import Monitor
from app.monitor.store import transaction
from app.strategy.api import requests


def test_api(runner, monkeypatch):
    requests.clear()
    app = create_app(Feed())
    s = Monitor(runner.c)
    s.engine = runner.engine
    s.contract = runner.contract
    s.configure(runner.profile)
    s.run_once("timer")
    app.state.strategies = s
    token = secrets.token_hex(32)
    monkeypatch.setenv("BTC_PRIVATE_OWNER_SHA256", sha256(token.encode()).hexdigest())
    monkeypatch.setattr("app.monitor.api.now", lambda: AT)
    path = "/api/v1/monitor/"
    with TestClient(app) as c:

        def post(k, data=None, expected=200):
            r = c.post(path + k, json=data or {})
            assert r.status_code == expected, (k, r.text)
            assert token not in r.text
            return r.json()

        def read(k):
            r = c.get(path + k)
            assert r.status_code == 200, (k, r.text)
            assert "no-store" in r.headers["cache-control"]
            return r.json()

        for action in ("test", "config", "pause", "preferences", "create"):
            post(action, expected=403)
        c.headers["Authorization"] = "Bearer " + secrets.token_hex(32)
        assert c.get(path + "messages").status_code == 403
        c.headers["Authorization"] = "Bearer " + token
        assert c.get(path + "messages?limit=51").status_code == 422
        assert c.get(path + "signals?before=0").status_code == 422
        post("invalid", expected=404)
        post("config", dict(seconds=1), 422)
        post("preferences", dict(zone="example/invalid"), 422)
        post("test", dict(token="X" * 4100), 413)
        post("preferences", dict(enabled=False))
        post("preferences", dict(sound=True))
        assert not read("status")["preferences"]["enabled"]
        post("preferences", dict(enabled=True))
        key = "a" * 32
        spec = dict(name="测试", mode="above", target="100")
        post("create", dict(id=key, rule=spec))
        post("create", dict(id=key, rule=spec))
        post("create", dict(id=key, rule=dict(spec, name="异名")), 422)
        assert len(read("rules")["items"]) == 1
        post("edit", dict(id=key, rule=spec, revision=1))
        post("toggle", dict(id=key, enabled=False, revision=2))
        post("toggle", dict(id=key, enabled=True, revision=3))
        post("toggle", dict(id="b" * 32, enabled=False, revision=1), 404)
        with transaction(s.db) as sql:
            prices(sql, AT + 1, {"price": (AT + 1, "101")})
        assert len(read("hits?rule=" + key)["items"]) == 1
        post("remove", dict(id=key))
        assert not read("rules")["items"]
        post("test", dict(id=key))
        post("test", dict(id=key))
        dispatch(s.db, AT + 100)
        assert read("status")["unread"] == 2
        first = read("messages?limit=1")
        assert len(read("messages?before=" + str(first["cursor"]))["items"]) == 1
        test = read("messages?category=system")["items"][0]
        assert read("messages?id=" + str(test["id"]))["items"] == [test]
        post("read", dict(id=test["id"]))
        assert read("status")["unread"] == 1
        post("read-all")
        assert not read("status")["unread"]
        assert read("metrics")["metrics"]["runs"] == 1
        assert read("runs")["items"]
        assert read("attempts")["items"]
        row = read("tickets/list?active=true")["rows"][0]
        ident = row["snapshot"]["id"]
        assert read("tickets/list?side=1&grade=" + row["snapshot"]["grade"])["rows"]
        assert not read("tickets/list?side=-1")["rows"]
        assert read("signals?ticket=" + ident)["items"][0]["body"]["confirmed"]
        post("archive", dict(id=ident))
        assert not read("tickets/list?active=true")["rows"]
        assert read("tickets/list?state=已归档")["rows"]
        assert post("pause")["config"]["running"] is False
        assert post("resume")["config"]["running"] is True
        s.observe_feed()
        assert read("risks?active=true")["items"]
        assert read("queue")["items"]
        for _ in range(121):
            if c.get(path + "status").status_code == 429:
                break
        else:
            raise AssertionError
    requests.clear()
