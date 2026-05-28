"""Shared test fixtures.

Two principles:

1. Tests must never speak through the real TTS engine, open the mic, launch
   apps, or hit external APIs. Every side-effect boundary in the codebase
   gets stubbed by an autouse fixture below.

2. Tests are platform-agnostic. CI runs on Linux where SAPI5 / `winword` etc.
   don't exist, so anything that would touch them is replaced.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Make the repo importable when pytest is invoked from a sibling cwd.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def spoken(monkeypatch):
    """Capture what would have been spoken; returns a list of strings.

    Patches all modules that already imported `Say`, so tests don't have to
    know who called it.
    """
    captured: list[str] = []

    def fake_say(text):
        captured.append(str(text))

    import Speak

    monkeypatch.setattr(Speak, "Say", fake_say)
    # Modules that did `from Speak import Say` have their own binding to patch.
    for modname in ("actions", "Task", "madmax_AI", "servicelayer"):
        if modname in sys.modules:
            monkeypatch.setattr(sys.modules[modname], "Say", fake_say, raising=False)
    return captured


@pytest.fixture(autouse=True)
def _silence_tts(monkeypatch):
    """Belt-and-suspenders: ensure pyttsx3 is never actually initialized."""
    import Speak

    def fake_say(text):
        # Intentionally silent. Tests that care use the `spoken` fixture.
        pass

    monkeypatch.setattr(Speak, "Say", fake_say)
    for modname in ("actions", "Task", "madmax_AI", "servicelayer"):
        mod = sys.modules.get(modname)
        if mod is not None and hasattr(mod, "Say"):
            monkeypatch.setattr(mod, "Say", fake_say)


@pytest.fixture(autouse=True)
def _no_subprocess(monkeypatch):
    """No test is allowed to spawn a real process. Stub `subprocess.Popen`."""
    import subprocess

    class FakePopen:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    monkeypatch.setattr(subprocess, "Popen", FakePopen)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Block real outbound HTTP. Individual tests can override per-call."""
    import requests

    def blocked(*args, **kwargs):
        raise RuntimeError(
            f"network call blocked in tests: {args!r} {kwargs!r}. "
            "Mock it explicitly if the test needs it."
        )

    monkeypatch.setattr(requests, "get", blocked)
    monkeypatch.setattr(requests, "post", blocked)
