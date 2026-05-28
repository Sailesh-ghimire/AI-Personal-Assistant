"""Action registry + plugin loader.

The substring-dispatch landmine that lived here pre-PR2 is dead. Every intent
in `intents.json` carries an explicit `action` field, and this module routes
it through a registry that plugins populate.

Plugin model
------------
`plugins/<name>.py` modules each export a `setup()` function. At import time
we discover and call them — each plugin then calls `register(name, handler)`
to add its actions. Drop a new file in `plugins/` and it's wired up; no edit
to this module required.

A plugin's `setup()` is allowed to raise — we log and skip rather than
crashing the whole assistant.
"""

from __future__ import annotations

import importlib
import pkgutil
import warnings
from collections.abc import Callable
from pathlib import Path

from Speak import Say


def _none_handler(spoken: str, raw_query: str) -> str:
    Say(spoken)
    return spoken


_REGISTRY: dict[str, Callable[[str, str], str]] = {"none": _none_handler}


def register(name: str, handler: Callable[[str, str], str]) -> None:
    """Register an action handler. Called by plugins from their `setup()`."""
    _REGISTRY[name] = handler


def known_actions() -> list[str]:
    return sorted(_REGISTRY)


def dispatch(action: str, spoken_reply: str, raw_query: str) -> str:
    """Run the handler for `action` and return the user-facing text.

    Unknown actions fall back to simply speaking the response text — that way a
    typo in `intents.json` degrades to chitchat rather than a crash.
    """
    handler = _REGISTRY.get(action, _none_handler)
    try:
        return handler(spoken_reply, raw_query)
    except Exception as exc:
        msg = f"Sorry, the '{action}' action failed: {exc}"
        Say(msg)
        return msg


def _load_plugins() -> None:
    """Discover and run every `plugins/<name>.py:setup()` once."""
    plugins_dir = Path(__file__).resolve().parent / "plugins"
    if not plugins_dir.exists():
        return
    for info in pkgutil.iter_modules([str(plugins_dir)]):
        if info.name.startswith("_"):
            continue
        try:
            mod = importlib.import_module(f"plugins.{info.name}")
        except Exception as exc:
            warnings.warn(f"plugin import failed: {info.name}: {exc}", stacklevel=2)
            continue
        setup = getattr(mod, "setup", None)
        if callable(setup):
            try:
                setup()
            except Exception as exc:
                warnings.warn(f"plugin setup failed: {info.name}: {exc}", stacklevel=2)


_load_plugins()
