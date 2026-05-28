"""Flask service end-to-end."""

from __future__ import annotations

import pytest


@pytest.fixture
def client():
    import servicelayer

    return servicelayer.app.test_client()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.get_json()
    assert body["status"] == "ok"
    assert body["intents"] > 0
    assert body["classifier_backend"] in {"mlp", "embeddings"}
    assert body["asr_backend"] in {"google", "whisper"}


def test_empty_request_returns_400(client):
    r = client.post("/process_voice", json={"text": ""})
    assert r.status_code == 400


def test_text_path_classifies_time(client):
    r = client.post("/process_voice", json={"text": "what time is it"})
    assert r.status_code == 200
    body = r.get_json()
    assert body["tag"] == "time"
    assert body["action"] == "time"
    assert body["confidence"] > 0.5


def test_glossary_query_does_not_open_apps(client, monkeypatch):
    """Regression test for the substring-dispatch bug."""
    import Task

    called: list[str] = []
    monkeypatch.setattr(Task, "_launch", lambda name: (called.append(name), True)[1])

    r = client.post("/process_voice", json={"text": "cryptography"})
    assert r.status_code == 200
    body = r.get_json()
    # Whatever it classifies as, it must NOT have launched an app.
    assert called == [], f"unexpected app launches: {called}"
    # The action must be 'none' (informational) since cryptography is glossary.
    assert body.get("action") == "none"
