"""LLM fallback for low-confidence utterances.

When the intent classifier doesn't have a high-confidence match, the front-end
asks this module for a free-form reply. Provider-agnostic so you can use
whatever you have access to.

Backends (pick in `config.toml` → `[llm].backend`):

- `none` (default)      — no LLM. Caller falls back to "I didn't understand."
- `gemini`              — Google AI Studio (FREE TIER, no card needed).
                          Get key: https://aistudio.google.com → GEMINI_API_KEY
- `anthropic`           — Claude. ANTHROPIC_API_KEY.
- `openai_compat`       — Any OpenAI-style endpoint: OpenAI, Groq, OpenRouter,
                          Together, Fireworks, local Ollama, vLLM, etc.
                          Set OPENAI_API_KEY + (optional) OPENAI_BASE_URL.

Multi-turn memory is a small per-process rolling buffer of (user, assistant)
pairs. Reset via `reset_memory()`.
"""

from __future__ import annotations

from collections import deque
from functools import lru_cache
from typing import Protocol

from config import config


class LLMBackend(Protocol):
    def chat(self, user_text: str, history: list[dict]) -> str: ...


# --------------------------------------------------------------------------- None

class NullLLM:
    def chat(self, user_text: str, history: list[dict]) -> str:
        return ""


# --------------------------------------------------------------------------- Gemini

class GeminiLLM:
    """Google AI Studio. Default for free use."""

    def __init__(self, model: str, system_prompt: str, max_tokens: int):
        try:
            from google import genai
        except ImportError:
            try:
                import google.generativeai as genai
            except ImportError as exc:  # pragma: no cover
                raise RuntimeError(
                    "backend='gemini' requires google-genai. "
                    "Install with: uv sync --extra llm-gemini"
                ) from exc

        if not config.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Get a free key at "
                "https://aistudio.google.com and put it in .env"
            )

        self._genai = genai
        self._model_name = model
        self._system = system_prompt
        self._max_tokens = max_tokens
        # Newer SDK style
        if hasattr(genai, "Client"):
            self._client = genai.Client(api_key=config.gemini_api_key)
            self._style = "new"
        else:
            genai.configure(api_key=config.gemini_api_key)
            self._client = genai.GenerativeModel(model)
            self._style = "legacy"

    def chat(self, user_text: str, history: list[dict]) -> str:
        contents = []
        for turn in history:
            role = "user" if turn["role"] == "user" else "model"
            contents.append({"role": role, "parts": [{"text": turn["content"]}]})
        contents.append({"role": "user", "parts": [{"text": user_text}]})

        if self._style == "new":
            resp = self._client.models.generate_content(
                model=self._model_name,
                contents=contents,
                config={
                    "system_instruction": self._system,
                    "max_output_tokens": self._max_tokens,
                },
            )
            return (resp.text or "").strip()
        # legacy SDK
        resp = self._client.generate_content(
            contents,
            generation_config={"max_output_tokens": self._max_tokens},
        )
        return (resp.text or "").strip()


# --------------------------------------------------------------------------- Anthropic

class AnthropicLLM:
    def __init__(self, model: str, system_prompt: str, max_tokens: int):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "backend='anthropic' requires the anthropic SDK. "
                "Install with: uv sync --extra llm-anthropic"
            ) from exc

        if not config.anthropic_api_key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Add it to .env."
            )

        self._client = anthropic.Anthropic(api_key=config.anthropic_api_key)
        self._model = model
        # System prompt is cacheable — sent on every turn but Anthropic
        # deduplicates internally when it doesn't change.
        self._system = [
            {"type": "text", "text": system_prompt, "cache_control": {"type": "ephemeral"}}
        ]
        self._max_tokens = max_tokens

    def chat(self, user_text: str, history: list[dict]) -> str:
        messages = [{"role": h["role"], "content": h["content"]} for h in history]
        messages.append({"role": "user", "content": user_text})
        resp = self._client.messages.create(
            model=self._model,
            system=self._system,
            messages=messages,
            max_tokens=self._max_tokens,
        )
        # resp.content is a list of content blocks; take all text.
        return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


# --------------------------------------------------------------------------- OpenAI-compatible

class OpenAICompatLLM:
    """Works for OpenAI, Groq, OpenRouter, Together, local Ollama (via /v1), etc."""

    def __init__(self, model: str, system_prompt: str, max_tokens: int):
        try:
            from openai import OpenAI
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "backend='openai_compat' requires the openai SDK. "
                "Install with: uv sync --extra llm-openai"
            ) from exc

        if not config.openai_api_key and not config.openai_base_url:
            raise RuntimeError(
                "Set OPENAI_API_KEY (or OPENAI_BASE_URL for unauthenticated endpoints) in .env."
            )

        kwargs: dict = {}
        if config.openai_api_key:
            kwargs["api_key"] = config.openai_api_key
        else:
            kwargs["api_key"] = "not-needed"  # Ollama etc.
        if config.openai_base_url:
            kwargs["base_url"] = config.openai_base_url

        self._client = OpenAI(**kwargs)
        self._model = model
        self._system = system_prompt
        self._max_tokens = max_tokens

    def chat(self, user_text: str, history: list[dict]) -> str:
        messages = [{"role": "system", "content": self._system}]
        messages.extend({"role": h["role"], "content": h["content"]} for h in history)
        messages.append({"role": "user", "content": user_text})
        resp = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            max_tokens=self._max_tokens,
        )
        return (resp.choices[0].message.content or "").strip()


# --------------------------------------------------------------------------- factory + memory

_MEMORY: deque[dict] = deque(maxlen=12)  # default; overridden by config on first use


@lru_cache(maxsize=1)
def get_backend() -> LLMBackend:
    global _MEMORY
    _MEMORY = deque(maxlen=config.llm_memory_turns * 2)  # 2 entries per turn
    name = config.llm_backend.lower()
    if name == "none":
        return NullLLM()
    if name == "gemini":
        return GeminiLLM(config.llm_model, config.llm_system_prompt, config.llm_max_tokens)
    if name == "anthropic":
        return AnthropicLLM(config.llm_model, config.llm_system_prompt, config.llm_max_tokens)
    if name == "openai_compat":
        return OpenAICompatLLM(config.llm_model, config.llm_system_prompt, config.llm_max_tokens)
    raise ValueError(f"unknown llm backend: {name!r}")


def chat(user_text: str) -> str:
    """Return an LLM reply for `user_text`, updating multi-turn memory.

    Empty string on backend errors so the caller can fall back cleanly.
    """
    try:
        backend = get_backend()
    except Exception as exc:
        print(f"[llm] backend init failed: {exc}")
        return ""

    history = list(_MEMORY)
    try:
        reply = backend.chat(user_text, history)
    except Exception as exc:
        print(f"[llm] chat failed: {exc}")
        return ""

    if reply:
        _MEMORY.append({"role": "user", "content": user_text})
        _MEMORY.append({"role": "assistant", "content": reply})
    return reply


def reset_memory() -> None:
    _MEMORY.clear()


def is_active() -> bool:
    return config.llm_backend.lower() != "none"
