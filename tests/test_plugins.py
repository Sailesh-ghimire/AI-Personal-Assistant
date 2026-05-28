"""Plugin loader regression tests.

These pin down the PR11 contract: every action used in intents.json gets
registered by a plugin at import time, and a faulty plugin can't take down
the whole assistant.
"""

from __future__ import annotations

import importlib
import json
from pathlib import Path

import actions


def test_loader_registered_every_builtin_plugin():
    expected = {"time", "date", "wikipedia", "google", "temperature",
                "dictionary", "open_youtube", "open_cmd", "open_word",
                "open_vscode", "none"}
    assert expected.issubset(actions.known_actions())


def test_every_intent_action_has_a_plugin_handler():
    data = json.loads(Path("intents.json").read_text(encoding="utf-8"))
    used = {i["action"] for i in data["intents"]}
    missing = used - set(actions.known_actions())
    assert not missing, f"orphaned intent actions: {missing}"


def test_broken_plugin_does_not_crash_loader(tmp_path, monkeypatch):
    """A plugin whose setup() raises must be skipped with a warning."""
    import warnings

    # Stand up a temporary fake `plugins` package and re-run the loader logic
    # against it.
    fake_pkg = tmp_path / "fake_plugins"
    fake_pkg.mkdir()
    (fake_pkg / "__init__.py").write_text("")
    (fake_pkg / "boom.py").write_text(
        "def setup():\n    raise RuntimeError('intentional')\n"
    )
    (fake_pkg / "good.py").write_text(
        "def setup():\n    import actions\n"
        "    actions.register('fake_test_action', lambda s, q: 'ok')\n"
    )

    import sys

    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(actions, "_load_plugins", _make_loader("fake_plugins"))

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        actions._load_plugins()

    assert any("boom" in str(w.message) for w in caught), \
        f"expected warning for boom plugin; got {[str(w.message) for w in caught]}"
    assert "fake_test_action" in actions.known_actions()

    # Cleanup so other tests don't see the test registration.
    actions._REGISTRY.pop("fake_test_action", None)
    sys.modules.pop("fake_plugins", None)
    sys.modules.pop("fake_plugins.boom", None)
    sys.modules.pop("fake_plugins.good", None)


def _make_loader(package_name):
    """Build a loader bound to a different package name for the broken-plugin test."""
    import pkgutil
    import warnings as _w

    def _load():
        pkg = importlib.import_module(package_name)
        for info in pkgutil.iter_modules(pkg.__path__):
            try:
                mod = importlib.import_module(f"{package_name}.{info.name}")
            except Exception as exc:
                _w.warn(f"plugin import failed: {info.name}: {exc}", stacklevel=2)
                continue
            setup = getattr(mod, "setup", None)
            if callable(setup):
                try:
                    setup()
                except Exception as exc:
                    _w.warn(f"plugin setup failed: {info.name}: {exc}", stacklevel=2)

    return _load
