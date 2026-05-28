"""Action registry behavior."""

from __future__ import annotations

import actions


def test_known_actions_covers_every_intent_action():
    """Every `action` value in intents.json must have a handler registered."""
    import json
    from pathlib import Path

    data = json.loads(Path("intents.json").read_text(encoding="utf-8"))
    used = {i["action"] for i in data["intents"]}
    missing = used - set(actions.known_actions())
    assert not missing, f"intents.json uses undeclared actions: {missing}"


def test_none_action_speaks_and_returns_reply(spoken):
    out = actions.dispatch("none", "hello there", "hi")
    assert out == "hello there"
    assert "hello there" in spoken


def test_unknown_action_falls_back_to_none(spoken):
    out = actions.dispatch("not_a_real_action", "fallback text", "raw")
    assert out == "fallback text"
    assert "fallback text" in spoken


def test_time_action_returns_HHMM(monkeypatch, spoken):
    # The time action lives in the datetime_plugin module post-PR11.
    from plugins import datetime_plugin

    monkeypatch.setattr(datetime_plugin, "Time", lambda: "12:34")
    out = actions.dispatch("time", "spoken-template", "what time")
    assert out == "12:34"


def test_open_vscode_launches_via_config(monkeypatch, spoken):
    import Task
    from plugins import apps as apps_plugin

    calls: list[str] = []
    monkeypatch.setattr(Task, "_launch", lambda name: (calls.append(name), True)[1])
    monkeypatch.setattr(apps_plugin, "OpenVSCode", lambda: Task._launch("vscode"))
    out = actions.dispatch("open_vscode", "Opening VS Code", "open vs code")
    assert calls == ["vscode"]
    assert out == "Opening VS Code"


def test_handler_exception_does_not_crash_dispatch(monkeypatch, spoken):
    def boom(*_, **__):
        raise RuntimeError("simulated failure")

    actions.register("explodes", boom)
    out = actions.dispatch("explodes", "ignored", "raw")
    assert "explodes" in out.lower() or "failed" in out.lower()
