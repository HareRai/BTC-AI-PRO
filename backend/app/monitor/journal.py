"""Append decisions inside the strategy transaction and consume its durable event log."""

import json

from ..analysis.service import fingerprint
from ..archive import boundary
from ..market import SYMBOL
from ..strategy.config import NAMES, RISK_VERSION, VERSION
from ..strategy.continuity import REASONS
from ..strategy.repository import dump, event
from .delivery import enqueue
from .store import Preferences, put


def archive(sql, key, at):
    last = sql(
        "SELECT state FROM strategy_event WHERE ticket=? ORDER BY seq DESC LIMIT 1", (key,)
    ).scalar()
    if last is None:
        raise LookupError
    if last != "已归档":
        event(sql, key, at, "已归档", "用户手动归档，仅停止观察")


def decision(sql, s, stamp, ok, reasons, published):
    a = s.analysis
    eligible = s.signals if ok else []
    close = boundary("1m", stamp)
    status = "观望" if ok else "暂停生成策略"
    # Prevent repeated polling of an unchanged decision from growing the journal.
    if published:
        eligible = sorted(
            eligible, key=lambda x: (x["name"], x["side"]) == (published["name"], published["side"])
        )
    for item in eligible or [{}]:
        name = item.get("name", "综合")
        side = item.get("side", 0)
        linked = (
            published
            if published and (published["name"], published["side"]) == (name, side)
            else None
        )
        direction = "做多" if side == 1 else "做空"
        kind = ("已确认" if linked else "潜在") + direction if item else status
        bar = item.get("signal", close)
        key = fingerprint([SYMBOL, s.p.version, name, side, bar, kind])
        if (
            item
            and not linked
            and sql(
                "SELECT 1 FROM monitor_signal WHERE id=?",
                (fingerprint([SYMBOL, s.p.version, name, side, bar, "已确认" + direction]),),
            ).first()
        ):
            s.stats["signal_duplicates"] += 1
            continue
        if sql("SELECT 1 FROM monitor_signal WHERE id=?", (key,)).first():
            s.stats["signal_duplicates"] += 1
            continue
        frames = (
            {
                k: dict(
                    end=f.get("latest_confirmed_candle_time"),
                    available=f.get("available_at"),
                    hash=f.get("input_hash"),
                    trend=f.get("trend"),
                    indicators=f.get("indicators"),
                    candle=(f.get("candles") or [None])[-1],
                )
                for k, f in a.get("frames", {}).items()
            }
            if ok
            else {}
        )
        ticket = linked["id"] if linked else None
        score = linked["score"]["total"] if linked else None
        body = dict(
            symbol=SYMBOL,
            name=name,
            version=VERSION,
            config=s.p.version,
            risk_version=RISK_VERSION,
            close=bar,
            period="5m" if item else "1m",
            side=side,
            score=score,
            grade=linked["grade"] if linked else None,
            source="BingX REST + WS",
            freshness=s.c.status()["state"],
            confirmed=bool(linked),
            reason=item.get("evidence") or reasons,
            cancel=linked["cancel"] if linked else REASONS[NAMES.index(name)] if item else None,
            validation=linked["validation"] if linked else reasons or ["未发布"],
            candidate=item,
            frames=frames,
            as_of=a.get("as_of") if ok else None,
        )
        sql(
            "INSERT INTO monitor_signal(id,at,kind,ticket,body) VALUES(?,?,?,?,?)",
            (key, stamp, kind, ticket, dump(body)),
        )
        if item:
            enqueue(
                sql,
                "signal:" + key,
                "signal",
                kind + name,
                kind + " · " + name,
                2,
                stamp,
                target=ticket,
                score=score,
                expires=linked["expires"] if linked else item["expires"],
            )
        put(sql, "last_signal", dict(kind=kind, at=stamp, id=key, name=name))


def project(sql):
    rows = (
        sql("""SELECT e.*,t.body,m.settings FROM monitor_event m
        JOIN strategy_event e ON e.seq=m.seq JOIN strategy_ticket t ON e.ticket=t.id
        ORDER BY m.seq LIMIT 64""")
        .mappings()
        .all()
    )
    for r in rows:
        t = json.loads(r.body)
        state = r.state
        urgent = state in ("触及止损", "事件顺序不确定", "已失效")
        if state != "已归档":
            enqueue(
                sql,
                f"event:{r.seq}",
                "strategy",
                r.ticket + state,
                t["name"]
                + " · "
                + ("新策略单" if r.at == t["published"] and state == "等待入场" else state)
                + " · 非成交",
                4 if urgent else 2,
                r.at,
                target=r.ticket,
                score=t["score"]["total"],
                original=Preferences(**json.loads(r.settings)),
                expires=t["expires"]
                if state in ("等待入场", "已进入区间", "入场条件满足")
                else None,
            )
        if urgent or state.startswith("触及") or state == "监控暂停":
            info = dict(
                reason=r.note,
                source="BingX",
                quality="历史状态事件",
                threshold=t["plan"],
                value=state,
            )
            sql(
                "INSERT INTO monitor_risk(code,level,at,recovered,ticket,body) VALUES(?,?,?,?,?,?)",
                (state, 4 if urgent else 2, r.at, r.at, r.ticket, dump(info)),
            )
        sql("DELETE FROM monitor_event WHERE seq=?", (r.seq,))
