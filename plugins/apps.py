"""Application launchers — YouTube + per-OS desktop apps."""

from __future__ import annotations

from Speak import Say
from Task import OpenCommandPrompt, OpenMicrosoftWord, OpenVSCode, OpenYouTube


def _open_youtube(spoken: str, raw_query: str) -> str:
    OpenYouTube()
    Say(spoken)
    return spoken


def _open_cmd(spoken: str, raw_query: str) -> str:
    OpenCommandPrompt()
    Say(spoken)
    return spoken


def _open_word(spoken: str, raw_query: str) -> str:
    OpenMicrosoftWord()
    Say(spoken)
    return spoken


def _open_vscode(spoken: str, raw_query: str) -> str:
    OpenVSCode()
    Say(spoken)
    return spoken


def setup() -> None:
    from actions import register

    register("open_youtube", _open_youtube)
    register("open_cmd", _open_cmd)
    register("open_word", _open_word)
    register("open_vscode", _open_vscode)
