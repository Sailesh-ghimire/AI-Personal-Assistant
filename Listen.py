"""Thin pass-through kept for backwards compatibility.

Real implementation lives in `asr.py`, which supports multiple backends
(Google Web ASR / faster-whisper) selectable via `config.toml`.
"""

from asr import transcribe_microphone


def Listen() -> str:
    return transcribe_microphone()
