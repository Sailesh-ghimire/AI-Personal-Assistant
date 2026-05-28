"""Wake-word detection with pluggable backends.

Two backends:

- `keyword` (default) — looks for the configured wake phrases inside the ASR
  transcript. Cheap, no extra deps. The trade-off: you're always running ASR
  on every utterance, even ambient noise.

- `openwakeword` (opt-in) — `openwakeword` runs a small NN on raw audio chunks
  and signals when "Hey MadMax / Hey Jarvis / etc." is heard. ASR only runs
  AFTER a wake event. Much lower CPU when idle. Install:

      uv sync --extra wake

  Pick one of the pre-trained models with `[wake_word].model`. To get an
  actual "Hey MadMax" wake word you'd need to train a custom model — see the
  openWakeWord docs.

Two integration points used by the listen loop:

    wake_word.is_wake_phrase(text)          # keyword backend
    wake_word.wait_for_wake(timeout=...)    # openwakeword backend
"""

from __future__ import annotations

from functools import lru_cache

from config import config


class KeywordWakeWord:
    """Substring match against transcribed text. Default."""

    def __init__(self, phrases: list[str]):
        self.phrases = {p.lower() for p in phrases}

    def is_wake_phrase(self, text: str) -> bool:
        low = (text or "").lower().strip()
        return any(p in low for p in self.phrases)

    def wait_for_wake(self, timeout: float | None = None) -> bool:
        # The keyword backend has nothing to wait for — wake detection happens
        # after ASR, not before. Callers handle this by always calling
        # is_wake_phrase() on each transcript.
        raise NotImplementedError(
            "keyword backend doesn't pre-detect; call is_wake_phrase(text) instead"
        )


class OpenWakeWordBackend:
    """Continuous audio wake-word detection."""

    def __init__(self, model_name: str, threshold: float):
        try:
            import numpy as np  # noqa: F401
            import pyaudio  # noqa: F401
            from openwakeword.model import Model
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "backend='openwakeword' requires openwakeword. "
                "Install with: uv sync --extra wake"
            ) from exc

        self._model_name = model_name
        self._threshold = threshold
        self._model = Model(wakeword_models=[model_name])

    def is_wake_phrase(self, text: str) -> bool:
        # When openwakeword is active, transcript-side detection is bypassed.
        # Returning True if the keyword leaked through is harmless.
        return False

    def wait_for_wake(self, timeout: float | None = None) -> bool:
        import time

        import numpy as np
        import pyaudio

        CHUNK = 1280  # 80ms at 16kHz, openwakeword's expected frame size
        SAMPLE_RATE = 16000
        pa = pyaudio.PyAudio()
        stream = pa.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=SAMPLE_RATE,
            input=True,
            frames_per_buffer=CHUNK,
        )
        deadline = (time.monotonic() + timeout) if timeout else None
        try:
            while True:
                if deadline is not None and time.monotonic() > deadline:
                    return False
                pcm = np.frombuffer(stream.read(CHUNK, exception_on_overflow=False), dtype=np.int16)
                scores = self._model.predict(pcm)
                if any(score >= self._threshold for score in scores.values()):
                    return True
        finally:
            stream.stop_stream()
            stream.close()
            pa.terminate()


@lru_cache(maxsize=1)
def get_backend():
    name = config.wake_word_backend.lower()
    if name == "keyword":
        return KeywordWakeWord(config.wake_words)
    if name == "openwakeword":
        return OpenWakeWordBackend(
            model_name=config.wake_word_model,
            threshold=config.wake_word_threshold,
        )
    raise ValueError(f"unknown wake-word backend: {name!r}")


def is_wake_phrase(text: str) -> bool:
    return get_backend().is_wake_phrase(text)


def wait_for_wake(timeout: float | None = None) -> bool:
    return get_backend().wait_for_wake(timeout=timeout)


def using_pre_detect() -> bool:
    """True when the backend listens for wake events before ASR."""
    return config.wake_word_backend.lower() == "openwakeword"
