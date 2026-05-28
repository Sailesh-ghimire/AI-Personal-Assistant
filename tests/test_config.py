"""config.toml loading + .env overlay."""

from __future__ import annotations

import os
from pathlib import Path

from config import Config


def test_load_with_no_toml_uses_dataclass_defaults(tmp_path):
    cfg = Config.load(toml_path=tmp_path / "missing.toml", env_path=tmp_path / ".env")
    assert cfg.assistant_name == "MadMax"
    assert cfg.confidence_threshold == 0.75
    assert cfg.classifier_backend == "mlp"
    assert cfg.asr_backend == "google"


def test_toml_overrides(tmp_path: Path):
    toml = tmp_path / "config.toml"
    toml.write_text(
        """
[assistant]
name = "Overridden"
wake_words = ["a", "b"]

[classifier]
confidence_threshold = 0.9
backend = "embeddings"

[asr]
backend = "whisper"
whisper_model = "tiny.en"
""",
        encoding="utf-8",
    )
    cfg = Config.load(toml_path=toml, env_path=tmp_path / ".env")
    assert cfg.assistant_name == "Overridden"
    assert cfg.wake_words == ["a", "b"]
    assert cfg.confidence_threshold == 0.9
    assert cfg.classifier_backend == "embeddings"
    assert cfg.asr_backend == "whisper"
    assert cfg.whisper_model == "tiny.en"


def test_env_file_loaded(tmp_path: Path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("ANTHROPIC_API_KEY=test-key-123\n", encoding="utf-8")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cfg = Config.load(toml_path=tmp_path / "missing.toml", env_path=env)
    assert cfg.anthropic_api_key == "test-key-123"
    # Cleanup so other tests don't see this.
    os.environ.pop("ANTHROPIC_API_KEY", None)
