"""TTS with pluggable backends.

Two backends:

- `pyttsx3` (default) — wraps SAPI5 / NSSpeech / espeak depending on the host
  OS. Zero extra deps, but synthesis quality is meh.

- `edge-tts` (opt-in) — Microsoft Edge's online neural TTS. Far more natural
  voices, cross-platform, but needs network. Install with:

      uv sync --extra tts

Either way, the public surface is the same one-liner: `Say(text)`. Call sites
don't care which engine is doing the work.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Protocol

from config import config


class TTSBackend(Protocol):
    def say(self, text: str) -> None: ...


class Pyttsx3Backend:
    def __init__(self):
        import pyttsx3

        try:
            engine = pyttsx3.init(config.tts_engine or None)
        except Exception:
            engine = pyttsx3.init()
        voices = engine.getProperty("voices") or []
        if voices and 0 <= config.tts_voice_index < len(voices):
            engine.setProperty("voice", voices[config.tts_voice_index].id)
        engine.setProperty("rate", config.tts_rate)
        self._engine = engine

    def say(self, text: str) -> None:
        self._engine.say(text=text)
        self._engine.runAndWait()


class EdgeTTSBackend:
    """Microsoft Edge online neural TTS. Synthesizes to memory, plays via simpleaudio."""

    def __init__(self, voice: str):
        try:
            import edge_tts  # noqa: F401
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "backend='edge-tts' requires edge-tts. "
                "Install with: uv sync --extra tts"
            ) from exc
        self._voice = voice

    def say(self, text: str) -> None:
        import asyncio
        import io
        import tempfile

        import edge_tts

        async def _synth() -> bytes:
            communicate = edge_tts.Communicate(text, self._voice)
            buf = io.BytesIO()
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio":
                    buf.write(chunk["data"])
            return buf.getvalue()

        audio_bytes = asyncio.run(_synth())
        # Play via the platform default — write to a temp file and let the OS
        # handle it. Keeps us off of yet another audio dep.
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
            f.write(audio_bytes)
            path = f.name
        _play_audio_file(path)


def _play_audio_file(path: str) -> None:
    import subprocess
    import sys

    if sys.platform.startswith("win"):
        # os.startfile dispatches MP3s through the system default handler.
        import os

        os.startfile(path)
    elif sys.platform == "darwin":
        subprocess.run(["afplay", path], check=False)
    else:
        subprocess.run(["aplay", path], check=False)


@lru_cache(maxsize=1)
def get_backend() -> TTSBackend:
    name = config.tts_backend.lower()
    if name == "pyttsx3":
        return Pyttsx3Backend()
    if name == "edge-tts":
        return EdgeTTSBackend(voice=config.tts_edge_voice)
    raise ValueError(f"unknown TTS backend: {name!r}")


def Say(text: str) -> None:
    print(f"\n{config.assistant_name}: {text}\n")
    try:
        get_backend().say(text)
    except Exception as exc:
        print(f"[tts] {exc}")
