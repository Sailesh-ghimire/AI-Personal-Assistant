"""Automatic speech recognition with pluggable backends.

Two backends:

- `google` (default) — `speech_recognition` library calling Google's free Web
  ASR endpoint. Needs internet, sends audio off-device, free but unreliable
  and lower accuracy. Zero extra deps.

- `whisper` (opt-in) — `faster-whisper` running locally. Fully offline, much
  more accurate, supports many languages. CTranslate2 backend is CPU-friendly.
  Pick a model in `config.toml` (`tiny.en` is ~75MB, `base.en` ~140MB,
  `small.en` ~460MB). Install with: `uv sync --extra whisper`.

Front-ends call:

    asr.transcribe_microphone()           # capture from mic + transcribe
    asr.transcribe_file(audio_file)       # transcribe an uploaded file

Both return a lowercase string (empty on failure).
"""

from __future__ import annotations

import io
from functools import lru_cache
from typing import Protocol

import speech_recognition as sr

from config import config


class ASRBackend(Protocol):
    def transcribe_audio(self, audio: sr.AudioData) -> str: ...
    def transcribe_file(self, file_obj) -> str: ...


# --------------------------------------------------------------------------- Google

class GoogleASR:
    def __init__(self):
        self._rec = sr.Recognizer()

    def transcribe_audio(self, audio: sr.AudioData) -> str:
        try:
            return self._rec.recognize_google(audio, language="en").lower()
        except Exception:
            return ""

    def transcribe_file(self, file_obj) -> str:
        try:
            with sr.AudioFile(file_obj) as source:
                audio = self._rec.record(source)
            return self._rec.recognize_google(audio, language="en").lower()
        except Exception:
            return ""


# --------------------------------------------------------------------------- Whisper

class WhisperASR:
    def __init__(self, model_size: str, device: str, compute_type: str):
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "backend='whisper' requires faster-whisper. "
                "Install with: uv sync --extra whisper"
            ) from exc

        # `device='auto'` lets CT2 pick CUDA/CPU itself.
        self._model = WhisperModel(model_size, device=device, compute_type=compute_type)

    def _transcribe_path_or_bytes(self, source) -> str:
        segments, _ = self._model.transcribe(source, beam_size=5)
        return " ".join(s.text for s in segments).strip().lower()

    def transcribe_audio(self, audio: sr.AudioData) -> str:
        try:
            wav_bytes = audio.get_wav_data()
            return self._transcribe_path_or_bytes(io.BytesIO(wav_bytes))
        except Exception as exc:
            print(f"[asr/whisper] {exc}")
            return ""

    def transcribe_file(self, file_obj) -> str:
        try:
            # faster-whisper accepts paths or file-like objects with a read().
            return self._transcribe_path_or_bytes(file_obj)
        except Exception as exc:
            print(f"[asr/whisper] {exc}")
            return ""


# --------------------------------------------------------------------------- factory

@lru_cache(maxsize=1)
def get_backend() -> ASRBackend:
    name = config.asr_backend.lower()
    if name == "google":
        return GoogleASR()
    if name == "whisper":
        return WhisperASR(
            model_size=config.whisper_model,
            device=config.whisper_device,
            compute_type=config.whisper_compute_type,
        )
    raise ValueError(f"unknown ASR backend: {name!r}")


# --------------------------------------------------------------------------- top-level API

def transcribe_microphone(timeout: float | None = None, phrase_limit: float | None = 4.0) -> str:
    """Capture one utterance from the default mic and return the transcript."""
    rec = sr.Recognizer()
    rec.pause_threshold = 1
    try:
        with sr.Microphone() as source:
            print("Listening...")
            audio = rec.listen(source, timeout=timeout, phrase_time_limit=phrase_limit)
    except Exception as exc:
        print(f"[asr] mic capture failed: {exc}")
        return ""

    print("Recognizing...")
    text = get_backend().transcribe_audio(audio)
    if text:
        print(f"you said: {text}")
    return text


def transcribe_file(file_obj) -> str:
    """Transcribe an uploaded WAV/AIFF/FLAC."""
    return get_backend().transcribe_file(file_obj)
