"""Isolated session admission experiment, not a mobile strategy publisher.

The transport must deliver actual public WS frames and independently observed
REST pages in the same foreground connection. This module never opens a socket
or accepts a caller-provided readiness flag, computed quote or strategy ticket.
Original collector parsing and readiness predicates are extracted verbatim.
"""
from collections import Counter, OrderedDict
from copy import deepcopy
from types import SimpleNamespace
import threading
import json
import zlib

import live_core as core
from app.market import Invalid, STEPS
from app.quote_order import TradeOrder
from app.strategy.config import DEFAULT
from closed_feed import confirmed_period


# Only fixed, audited labels may reach a phone receipt. Never echo raw
# exchange text, exception messages, payload fields or account information.
_FRAME_ERRORS = {
    "oversize/shape": "消息大小或类型不合法",
    "oversize": "消息超过大小限制",
    "ack deadline": "订阅确认超过20秒",
    "heartbeat deadline": "距上次心跳超过25秒",
    "response": "WebSocket业务响应异常",
    "ack": "未知或重复订阅确认",
    "unsubscribed": "消息频道尚未确认订阅",
    "empty": "消息数据为空",
    "id": "成交编号不合法",
    "conflicting trade ID": "同一成交编号内容冲突",
    "symbol": "K线交易品种或数据不合法",
    "regression": "同一未收盘K线成交量倒退",
    "subscription error": "逐笔成交业务响应异常",
    "unexpected topic or empty data": "逐笔成交频道或数据不合法",
    "invalid trade type": "逐笔成交字段类型不合法",
    "invalid trade": "逐笔成交品种或价格不合法",
    "trade timestamp": "逐笔成交时间超出消息校验范围",
    "numeric": "行情数值格式不合法",
    "range": "行情数值超出合法范围",
    "timestamp": "K线时间戳不合法",
    "boundary": "K线时间不在周期边界或晚于接收时间",
    "1m过早帧未及时获得独立合法更新": "1m过早帧未及时获得独立合法更新",
    "1m过早帧重复或超过本轮隔离上限": "1m过早帧重复或超过本轮隔离上限",
    "1m过早帧超过本轮隔离上限": "1m过早帧超过本轮隔离上限",
    "1m过早帧超过单边界隔离上限": "1m过早帧超过单边界隔离上限",
    "1m过早帧开盘冲突": "1m过早帧开盘冲突",
    "OHLC": "K线开高低收关系不合法",
    "candle identity": "K线周期或品种不合法",
    "abnormal range": "K线高低价格范围异常",
}


def frame_failure(exc):
    if isinstance(exc, json.JSONDecodeError):
        return "WebSocket消息不是合法JSON"
    if isinstance(exc, UnicodeError):
        return "消息编码不合法"
    if isinstance(exc, (OSError, EOFError, zlib.error)):
        return "消息解压或读取失败"
    if isinstance(exc, KeyError):
        return "行情消息缺少必需字段"
    if isinstance(exc, (TypeError, IndexError, OverflowError)):
        return "行情消息字段类型或结构异常"
    if (isinstance(exc, Invalid) or type(exc) is ValueError) and len(exc.args) == 1:
        tag = exc.args[0]
        if isinstance(tag, str):
            return _FRAME_ERRORS.get(tag, "行情消息格式或数值异常")
    return "行情消息格式或数值异常"


class Observation(core.Core):
    required_topics = tuple(core.TOPICS)

    def __init__(self):
        self.generation = 0
        self.state = "disconnected"
        self.db = SimpleNamespace(disputed_intervals=lambda: sorted(self.disputed))
        self.changed = threading.Event()
        self.cache_lock = threading.RLock()
        self.trade_order = TradeOrder()
        self.ws = None
        self.reset()

    def reset(self):
        self.acks = set()
        self.forming = {}
        self.forming_regression = None
        # Extracted Collector.status shares the fail-closed checks. Native
        # coordinate persistence and recovery are separate from this worker.
        self.volume_fence = {}
        self.volume_fence_blocked = False
        self.pending = set(STEPS)
        self.last_ping = 0
        self.limited = 0
        self.cache = {}
        self.error = {}
        self.latest = {}
        self.records = {}
        self.disputed = set()
        self.ids = OrderedDict()
        self.stats = Counter()
        self.started = 0
        self.last_failure = None
        self.last_closed_failure = None

    def opened(self, send):
        self.reset()
        self.generation += 1
        self.started = core.now()
        self.state = "connecting"
        self.ws = SimpleNamespace(send=send)
        return self.generation

    def closed(self, session):
        if session == self.generation:
            self.reset()
            self.state = "disconnected"
            self.ws = None

    def feed(self, session, raw):
        # A late callback must never contribute to a new session.
        if session != self.generation or self.ws is None:
            return False
        try:
            if not isinstance(raw, (str, bytes)) or len(raw) > 1048576:
                raise Invalid("oversize/shape")
            if self.state == "connecting" and core.now() - self.started > 20000:
                raise Invalid("ack deadline")
            if core.now() - (self.last_ping or self.started) > 25000:
                raise Invalid("heartbeat deadline")
            self.accept(raw)
            if self.acks == set(self.required_topics):
                self.state = "connected"
            return True
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, OSError, EOFError, zlib.error) as exc:
            detail = frame_failure(exc)
            self.closed(session)
            # Preserve the bounded diagnosis only. All market evidence is
            # still cleared; a later connection cannot inherit this failure.
            self.last_failure = detail
            return False

    def reconciled(self, session, period, pair):
        self.last_closed_failure = None
        if (session != self.generation or self.state != "connected" or self.ws is None
            or period not in STEPS):
            return False
        at = core.now()
        try:
            if any(page["requested"] < self.started for page in pair):
                raise Invalid("previous session")
            records = confirmed_period(period, pair, at)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            # Fixed diagnostics only, never raw exception or market rows.
            codes = {"缺少双次观察":"SHAPE", "收盘边界已变化或请求时间无效":"CLOCK",
                     "K 线数量不足或异常":"COUNT", "未收盘、重复、缺口或最新 K 线未确认":"ROWS",
                     "两次 K 线数据不一致":"MISMATCH", "previous session":"CLOCK",
                     "invalid request timing":"CLOCK", "crossed close":"CLOCK",
                     "timestamp":"BOUNDARY", "boundary":"BOUNDARY", "gap":"GAP",
                     "conflicting duplicate":"ROWS", "no closed candles":"ROWS",
                     "shape":"SHAPE", "empty":"COUNT", "numeric":"NUMBER", "range":"NUMBER",
                     "OHLC":"NUMBER", "abnormal range":"NUMBER"}
            tag = exc.args[0] if isinstance(exc, Invalid) and len(exc.args)==1 else None
            self.last_closed_failure = codes.get(tag,"OTHER") if isinstance(tag,str) else "OTHER"
            self.records.pop(period, None)
            self.latest.pop(period, None)
            self.pending.add(period)
            self.disputed.add(period)
            return False
        self.records[period] = records
        self.latest[period] = core.boundary(period, at)
        self.pending.discard(period)
        self.disputed.discard(period)
        return True

    def rate_limited(self, session):
        if session == self.generation and self.ws is not None:
            # Discard the whole session; REST reads must start afresh later.
            self.closed(session)

    def capture(self, session):
        """Only a current independent live observation, never a published ticket."""
        return self._capture(session, include_records=True)

    def capture_gate(self, session):
        """Run the exact same gate without materializing an unused history copy.

        Only callers that consume readiness/reason, never strategy decisions,
        may use this. The full capture still returns detached records/quote.
        """
        return self._capture(session, include_records=False)

    def _capture(self, session, *, include_records):
        at = core.now()
        status = self.status()
        quote = self.item("price")
        if session != self.generation or self.ws is None or not status["valid"]:
            result = {"ready": False, "reason": status["state"], "publish": False}
            if quote.get("reason") == "quote_order_ambiguity":
                result["detail"] = "同一成交时间出现不同价格，等待更新的可信成交"
            return result
        # Preserve the original compound gate exactly. Only expose a bounded,
        # human-readable diagnostic from the same validated inputs.
        if (set(self.records) != set(STEPS)
            or quote.get("source") != "BingX WS" or quote.get("reason")
            or not 0 <= at - quote["time"] <= DEFAULT.freshness):
            if set(self.records) != set(STEPS):
                detail="收盘历史周期未完整核验"
            elif quote.get("source") != "BingX WS" or quote.get("reason"):
                detail="未取得有效实时逐笔成交"
            else:
                age=at-quote["time"]
                detail=(f"逐笔成交时间比采集时间晚 {-age} 毫秒，禁止使用未来报价"
                        if age<0 else f"逐笔成交已过去 {age} 毫秒，超过 {DEFAULT.freshness//1000} 秒策略时效")
            return {"ready": False, "reason": "quote/history gate", "detail":detail, "publish": False}
        result = {"ready": True, "at": at, "session": session, "publish": False}
        if include_records:
            result.update(records=deepcopy(self.records), quote=deepcopy(quote))
        return result

