"""Time / date — the two simplest actions."""

from __future__ import annotations

from Task import Date, Time


def _time(spoken: str, raw_query: str) -> str:
    return Time() or spoken


def _date(spoken: str, raw_query: str) -> str:
    return str(Date()) or spoken


def setup() -> None:
    from actions import register

    register("time", _time)
    register("date", _date)
