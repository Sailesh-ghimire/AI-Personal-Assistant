"""Central config for MadMax.

Reads `config.toml` (committed, defaults for everyone) and overlays values from
environment variables / `.env` (uncommitted, secrets + per-machine overrides).

Why not pydantic-settings? This config surface is small enough that 30 lines
of stdlib (`tomllib` is built into Python 3.11+) is clearer than another dep.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import tomllib

REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = REPO_ROOT / "config.toml"
DEFAULT_ENV = REPO_ROOT / ".env"


def _load_env(path: Path) -> None:
    """Minimal .env loader (no comments-on-same-line, no interpolation)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass
class Config:
    # Assistant identity
    assistant_name: str = "MadMax"
    wake_words: list[str] = field(default_factory=lambda: ["mad max", "madmax", "hey madmax"])
    stop_words: list[str] = field(default_factory=lambda: ["stop", "stop listening", "shut up"])

    # Classifier
    model_path: Path = REPO_ROOT / "models" / "TrainData.pth"
    confidence_threshold: float = 0.75
    classifier_backend: str = "mlp"  # "mlp" | "embeddings"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_temperature: float = 10.0

    # Voice (TTS)
    tts_backend: str = "pyttsx3"             # "pyttsx3" | "edge-tts"
    tts_engine: str = "sapi5"                # pyttsx3 driver; ignored on non-Windows
    tts_rate: int = 170
    tts_voice_index: int = 0
    tts_edge_voice: str = "en-US-AriaNeural"  # edge-tts voice id

    # Speech recognition (ASR)
    asr_backend: str = "google"           # "google" | "whisper"
    whisper_model: str = "base.en"        # tiny.en, base.en, small.en, medium.en
    whisper_device: str = "auto"          # auto | cpu | cuda
    whisper_compute_type: str = "int8"    # int8, int8_float16, float16, float32

    # Wake word
    wake_word_backend: str = "keyword"    # "keyword" | "openwakeword"
    wake_word_model: str = "hey_jarvis"   # pretrained openWakeWord model name
    wake_word_threshold: float = 0.5

    # Cross-platform app paths. Empty string ⇒ skip with a spoken excuse.
    apps: dict[str, str] = field(default_factory=dict)

    # LLM fallback
    llm_backend: str = "none"  # "none" | "gemini" | "anthropic" | "openai_compat"
    llm_model: str = "gemini-2.0-flash"
    llm_system_prompt: str = (
        "You are MadMax, a helpful voice assistant. Keep replies short and "
        "conversational — 1-2 sentences when possible, since they'll be read "
        "aloud. Don't use markdown."
    )
    llm_max_tokens: int = 512
    llm_memory_turns: int = 6

    # Secrets / API keys (read from env, not TOML).
    anthropic_api_key: str | None = None
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    openai_base_url: str | None = None

    @classmethod
    def load(cls, toml_path: Path = DEFAULT_CONFIG, env_path: Path = DEFAULT_ENV) -> Config:
        _load_env(env_path)

        data: dict = {}
        if toml_path.exists():
            with toml_path.open("rb") as f:
                data = tomllib.load(f)

        assistant = data.get("assistant", {})
        classifier = data.get("classifier", {})
        voice = data.get("voice", {})
        asr = data.get("asr", {})
        wake = data.get("wake_word", {})
        llm = data.get("llm", {})
        apps = data.get("apps", {}).get(_os_key(), {})

        return cls(
            assistant_name=assistant.get("name", "MadMax"),
            wake_words=assistant.get("wake_words", ["mad max", "madmax", "hey madmax"]),
            stop_words=assistant.get("stop_words", ["stop", "stop listening", "shut up"]),
            model_path=Path(classifier.get("model_path", REPO_ROOT / "models" / "TrainData.pth")),
            confidence_threshold=float(classifier.get("confidence_threshold", 0.75)),
            classifier_backend=str(classifier.get("backend", "mlp")).lower(),
            embedding_model=classifier.get("embedding_model", "sentence-transformers/all-MiniLM-L6-v2"),
            embedding_temperature=float(classifier.get("embedding_temperature", 10.0)),
            tts_backend=str(voice.get("backend", "pyttsx3")).lower(),
            tts_engine=voice.get("engine", "sapi5"),
            tts_rate=int(voice.get("rate", 170)),
            tts_voice_index=int(voice.get("voice_index", 0)),
            tts_edge_voice=voice.get("edge_voice", "en-US-AriaNeural"),
            asr_backend=str(asr.get("backend", "google")).lower(),
            whisper_model=asr.get("whisper_model", "base.en"),
            whisper_device=asr.get("whisper_device", "auto"),
            whisper_compute_type=asr.get("whisper_compute_type", "int8"),
            wake_word_backend=str(wake.get("backend", "keyword")).lower(),
            wake_word_model=wake.get("model", "hey_jarvis"),
            wake_word_threshold=float(wake.get("threshold", 0.5)),
            llm_backend=str(llm.get("backend", "none")).lower(),
            llm_model=llm.get("model", "gemini-2.0-flash"),
            llm_system_prompt=llm.get(
                "system_prompt",
                "You are MadMax, a helpful voice assistant. Keep replies short "
                "and conversational — 1-2 sentences when possible, since they'll "
                "be read aloud. Don't use markdown.",
            ),
            llm_max_tokens=int(llm.get("max_tokens", 512)),
            llm_memory_turns=int(llm.get("memory_turns", 6)),
            apps=apps,
            anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY"),
            gemini_api_key=os.environ.get("GEMINI_API_KEY"),
            openai_api_key=os.environ.get("OPENAI_API_KEY"),
            openai_base_url=os.environ.get("OPENAI_BASE_URL"),
        )


def _os_key() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


# Module-level singleton — every other module imports `config`.
config = Config.load()
