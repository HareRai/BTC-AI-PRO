"""Small SQLite transactions shared by the event loop and the private API."""

import json
from contextlib import contextmanager
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from ..strategy.repository import dump


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Schedule(Model):
    running: bool = True
    seconds: int = Field(default=5, ge=2, le=8)
    timeout: int = Field(default=8, ge=2, le=10)
    retention_days: int = Field(default=0, ge=0, le=3650)
    signal_cooldown: int = Field(default=300, ge=0, le=86400)


class Preferences(Model):
    enabled: bool = True
    signal: bool = True
    strategy: bool = True
    price: bool = True
    risk: bool = True
    system: bool = True
    sound: bool = False
    vibration: bool = False
    local: bool = False
    start: int = Field(default=0, ge=0, lt=1440)
    end: int = Field(default=0, ge=0, lt=1440)
    zone: str = Field(default="UTC", max_length=64)
    minimum: int = Field(default=0, ge=0, le=4)
    score: int = Field(default=0, ge=0, le=100)
    cooldown: int = Field(default=60, ge=0, le=86400)
    critical: bool = True

    @field_validator("zone")
    @classmethod
    def zone_valid(cls, value):
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError):
            raise ValueError("时区无效") from None
        return value


Category = Literal["strategy", "signal", "price", "system", "risk"]


@contextmanager
def transaction(engine, write=True):
    with engine.begin() as conn:
        sql = conn.exec_driver_sql
        sql("PRAGMA foreign_keys=ON")
        sql("PRAGMA busy_timeout=2000")
        sql("BEGIN IMMEDIATE" if write else "BEGIN")
        yield sql


def get(sql, key, default=None):
    value = sql("SELECT body FROM monitor_config WHERE name=?", (key,)).scalar()
    return json.loads(value) if value else default


def put(sql, key, value):
    sql(
        "INSERT INTO monitor_config VALUES(?,?) ON CONFLICT(name) DO UPDATE SET body=excluded.body",
        (key, dump(value)),
    )


def schedule(sql):
    return Schedule(**get(sql, "schedule", {}))


def preferences(sql):
    return Preferences(**get(sql, "preferences", {}))


def cleanup(sql, at, days):
    # Only operator-enabled telemetry cleanup. Business history is retained.
    if days:
        sql(
            "DELETE FROM monitor_run WHERE id IN (SELECT id FROM monitor_run WHERE at<? LIMIT 1000)",
            (at - days * 86400000,),
        )
    sql("DELETE FROM price_point WHERE at<?", (at - 86520000,))
