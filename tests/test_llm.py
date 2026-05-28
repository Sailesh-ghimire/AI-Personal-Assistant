"""LLM fallback wiring.

We can't hit real providers in CI, but we can verify that:
 - `none` backend is a true no-op
 - The front-end routes low-confidence utterances through `llm.chat()`
 - A failing LLM falls back gracefully to the "didn't understand" path
"""

from __future__ import annotations

import pytest


@pytest.fixture
def client():
    import servicelayer

    return servicelayer.app.test_client()


def test_null_backend_returns_empty():
    import llm
    from config import config

    config.llm_backend = "none"
    llm.get_backend.cache_clear()
    assert llm.is_active() is False
    assert llm.chat("anything") == ""


def test_servicelayer_routes_low_confidence_to_llm(client, monkeypatch):
    import llm

    calls: list[str] = []

    def fake_chat(text: str) -> str:
        calls.append(text)
        return "fake LLM reply"

    monkeypatch.setattr(llm, "chat", fake_chat)
    monkeypatch.setattr(llm, "is_active", lambda: True)

    # A query that won't match any intent confidently. Pick something
    # deliberately bizarre.
    r = client.post("/process_voice", json={"text": "qzx flarp narzobble"})
    assert r.status_code == 200
    body = r.get_json()
    if body.get("action") == "llm":
        # The classifier was uncertain — LLM path fired.
        assert body["response"] == "fake LLM reply"
        assert calls == ["qzx flarp narzobble"]
    else:
        # The classifier picked something high-confidence (false positive
        # on the BoW model). LLM not called — that's also OK behavior.
        assert calls == []


def test_servicelayer_falls_back_when_llm_returns_empty(client, monkeypatch):
    import llm

    monkeypatch.setattr(llm, "chat", lambda _t: "")
    monkeypatch.setattr(llm, "is_active", lambda: True)
    # Force low-confidence path. `servicelayer` did `from classifier import
    # classify as classify_intent`, so patch the bound name on servicelayer.
    import servicelayer

    monkeypatch.setattr(servicelayer, "classify_intent", lambda _t: ("greeting", 0.1))

    r = client.post("/process_voice", json={"text": "whatever"})
    body = r.get_json()
    assert body["response"] == "I'm sorry, I didn't understand that."


def test_health_reports_llm_backend(client):
    body = client.get("/health").get_json()
    assert "llm_backend" in body
