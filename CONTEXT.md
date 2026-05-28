# MadMax — Upgrade Roadmap & TODO Tracker

Living document. Each item is an iteration we can ship independently. Mark items
`[x]` when done, `[~]` when in progress, `[ ]` when pending. Add notes inline.

Legend: **PR#** = a single self-contained iteration. Each PR should leave the
app runnable.

---

## Phase 1 — Stabilize (make the current thing actually work)

### PR1 — Fix broken paths in the two front-ends ✅
- [x] `madmax_AI.py` — replaced single-shot `Main()` with a background listen
      loop driven by `eel.spawn`/`threading`, pushing each turn to JS via
      `update_messages`. Added `start_main_code` + `stop_main_code` controls
      and wake/stop word handling.
- [x] `servicelayer.py` — switched to `TrainData.pth`, accepts JSON
      `{ "text": "..." }` OR an uploaded audio file (transcribed from the file,
      not the mic). Added `/health`. Smoke-tested in-process: classifier hits
      0.9999 confidence on "what time is it" and returns 200.
- [x] `www/index.html` — Stop button, live updates via `eel.expose`d
      `update_messages`, no more one-click-per-utterance.
- [x] README updated: rewritten "Running" section, pruned known rough edges.

### PR2 — Action registry (kill substring dispatch) ✅
- [x] Added `action` field to all 305 intents. 10 actionable (`time`, `date`,
      `wikipedia`, `google`, `open_youtube`, `temperature`, `dictionary`,
      `open_cmd`, `open_word`, `open_vscode`) and 295 informational (`none`).
- [x] New `actions.py` module exposes a `dispatch(action, reply, raw_query)`
      entry point plus a `register()` hook for future plugins.
- [x] Replaced the `if "x" in reply` chains in `madmax_AI.py` and
      `servicelayer.py` with a single `run_action(...)` call. ~50 lines deleted.
- [x] Verified the substring trap is dead: glossary entries (`callback`,
      `cryptography`, `heapsort`, `container`, `documentation`) all resolve to
      `action=none` and no longer mis-fire Word/Time/etc.
- [x] `Train.py` needs no change — it only reads `tag` + `patterns`. The
      existing `TrainData.pth` is still valid (no retrain required).
- [x] README "How intents are dispatched" rewritten to describe the registry.

### PR3 — Config, secrets, cross-platform ✅
- [x] `config.toml` for voice prefs, wake/stop words, confidence threshold,
      model path, per-OS app commands. Committed defaults.
- [x] `config.py` loads TOML + a minimal `.env` reader. No `pydantic-settings`
      dep — stdlib `tomllib` is enough at this size. `.env.example` committed.
- [x] OS-aware `Task._launch(app)` reads `config.apps[<name>]`. Empty string
      ⇒ MadMax politely says it isn't configured for that OS instead of
      crashing. `Task.py` also pruned of the dead `NonInputExecution` /
      `InputExecution` helpers — `actions.py` is now the only entry point.
- [x] `Speak.py` reads `tts_engine`, `tts_rate`, `tts_voice_index` from config
      and reuses a single pyttsx3 engine instead of re-initing on every call.
- [x] `TrainData.pth` moved into `models/` and gitignored (plus `*.pth` and
      `.env`). `Train.py` writes to `config.model_path`. Both front-ends load
      from `config.model_path`.
- [x] `try.py` deleted.
- [ ] `make train` / `uv run madmax train` shortcut — deferred to PR13
      (packaging) where the CLI entry point lives.

---

## Phase 2 — Upgrade the brain

### PR4 — Embedding-based intent matcher ✅
- [x] New `classifier.py` exposes a backend-agnostic `classify(text) ->
      (tag, prob)` interface. Front-ends import that, no longer build a model
      inline.
- [x] `MLPClassifier` (default) — same behavior as before, just relocated.
- [x] `EmbeddingClassifier` — mean-of-patterns prototype per tag, cosine
      similarity, softmax-with-temperature → MLP-comparable [0,1] confidence.
      Caches prototypes to `models/intent_prototypes.npz`, invalidates when
      `intents.json` mtime changes.
- [x] `sentence-transformers` declared as an **optional** extra in
      `pyproject.toml` (`uv sync --extra embeddings`). Default install stays
      lean. Activating without the dep produces a clear actionable error
      instead of a crash.
- [x] `[classifier].backend` + `embedding_model` + `embedding_temperature`
      added to `config.toml` and the `config` dataclass.
- [x] `eval_classifier.py` — A/B harness. MLP achieves 98.3% on its own 922
      training patterns; the 16 misses are clustered around near-synonym tags
      (`computation`/`computing`/`computer`) and all fall below the 0.75
      threshold anyway, so they degrade to "didn't understand" rather than
      firing wrong actions. Embedding head-to-head pending dep install.
- [x] `/health` now reports the active backend.
- [x] README "Classifier backends" section added.

### PR5 — LLM fallback for low-confidence ✅ (multi-provider)
- [x] New `llm.py` module with 4 backends — `none` (default, no-op),
      `gemini` (Google AI Studio, FREE tier), `anthropic` (Claude),
      `openai_compat` (Groq, OpenRouter, Together, local Ollama, OpenAI proper
      — anything that speaks the OpenAI Chat Completions API).
- [x] `[llm]` section in `config.toml` + system prompt, model, max_tokens,
      memory_turns fields on the `config` dataclass.
- [x] Provider SDKs are independent optional extras: `llm-gemini`,
      `llm-anthropic`, `llm-openai`. Install only the one you'll use.
- [x] `.env.example` documents all four key env vars with quick-start lines
      for the free options (Gemini, Groq, Ollama).
- [x] Both front-ends route low-confidence utterances through `llm.chat()`
      when a backend is active. Front-end response includes `action: "llm"`
      so callers can distinguish the path.
- [x] Multi-turn memory: in-process rolling deque of last N×2 messages
      (default N=6 turns). `llm.reset_memory()` clears it.
- [x] Anthropic backend uses cache_control on the system prompt for prompt
      caching (cheaper repeated calls once a key is available).
- [x] `tests/test_llm.py`: null-backend no-op, low-confidence routing,
      empty-LLM-reply graceful fallback, /health reports llm_backend.
- [x] `madmax info` and `/health` now report the active LLM backend.
- [ ] Persistent user prefs in SQLite — deferred to a future PR; not blocking.

### PR6 — Slot filling / entity extraction ⏸ deferred
**Blocked on:** same as PR5 (Claude tool-use is the cleanest path). Could be
done with `spaCy` NER instead if we want a fully offline route — flag this
when picking it back up.
- [ ] Replace `.replace("temperature","")` parsing with proper slot extraction.
- [ ] Use Claude tool-use for structured slot output, or spaCy NER for offline.
- [ ] Handlers receive a typed `args` dict, not raw query strings.

---

## Phase 3 — Better I/O

### PR7 — Offline ASR with faster-whisper ✅
- [x] New `asr.py` exposes `transcribe_microphone()` + `transcribe_file()` with
      pluggable backends. `Listen.py` is now a one-line pass-through (kept for
      back-compat).
- [x] `GoogleASR` (default) — same `speech_recognition` + Google Web ASR
      behavior, no new deps.
- [x] `WhisperASR` (opt-in) — `faster-whisper` runs locally. Configurable
      model size (`tiny.en` … `medium.en`), device, compute type.
- [x] `faster-whisper` declared as an optional extra in `pyproject.toml`
      (`uv sync --extra whisper`). Activating the backend without the dep
      raises a clear actionable error.
- [x] `[asr]` section in `config.toml` + `asr_backend` / `whisper_model` /
      `whisper_device` / `whisper_compute_type` on the `config` dataclass.
- [x] `servicelayer.py` file-upload path routes through `asr.transcribe_file`
      — uploading audio now respects the configured backend instead of
      hardcoded Google.
- [x] `/health` reports both `classifier_backend` and `asr_backend`.
- [x] README "ASR backends" section added.
- [ ] Streaming partial transcripts to the UI — deferred to PR9 (the WebSocket
      streaming refactor).

### PR8 — Wake word ✅
- [x] New `wake_word.py` with backend abstraction. `KeywordWakeWord` (default,
      no deps) does substring match on transcripts; `OpenWakeWordBackend`
      (opt-in via `--extra wake`) runs continuous raw-audio detection.
- [x] `[wake_word]` section in `config.toml` + `wake_word_backend` /
      `wake_word_model` / `wake_word_threshold` on the `config` dataclass.
- [x] `madmax_AI._listen_loop` restructured: when `using_pre_detect()` is
      true it blocks on `wake_word.wait_for_wake()` BEFORE running ASR (much
      lower CPU when idle) and goes dormant again after answering each
      request — only intentional wake-word triggers act.
- [x] `openwakeword` declared as optional extra in `pyproject.toml`. Without
      the dep, flipping the backend raises a clean actionable error.
- [x] Custom "Hey MadMax" model is a future job (openWakeWord training). For
      now the config defaults to the bundled `hey_jarvis` model.

### PR9 — Better TTS + status push ✅
- [x] `Speak.py` rebuilt around a backend protocol. `Pyttsx3Backend` (default)
      and `EdgeTTSBackend` (opt-in via `--extra tts`, neural voices through
      Microsoft Edge's online endpoint).
- [x] `[voice].backend` + `edge_voice` added to `config.toml` and the config
      dataclass.
- [x] Status-push channel: `madmax_AI._status(text)` calls `eel.update_status`
      independently of `update_messages`, so "Listening...", "Recognizing...",
      "Thinking...", "Waiting for wake word..." show in a secondary slot
      without clobbering the conversation. `www/index.html` renders the new
      `statusMessage` div.
- [ ] WebSocket streaming of audio chunks / partial transcripts — still
      deferred. Status pushes get most of the UX benefit; partial-token
      streaming becomes valuable once PR5 (LLM fallback) is unblocked.

### PR11 — Plugin system ✅
- [x] `plugins/` package with `__init__.py` + `_helpers.py`.
- [x] Three built-in plugins replacing the hard-coded handlers in `actions.py`:
      - `plugins/datetime_plugin.py` — time, date
      - `plugins/web.py` — wikipedia, google, temperature, dictionary
      - `plugins/apps.py` — open_youtube, open_cmd, open_word, open_vscode
- [x] `actions.py` is now a small registry + plugin loader. At import time it
      walks `plugins/`, imports each module, and calls its `setup()`. Plugin
      failures are isolated — a `setup()` that raises is warned-and-skipped,
      not fatal.
- [x] `tests/test_plugins.py`: verifies the built-in registration set, pins
      down the "every intent action has a handler" invariant, and proves a
      broken plugin's `setup()` cannot take down the loader.
- [x] PR10 monkey-patch tests updated to target the new plugin modules
      (`plugins.datetime_plugin.Time`, `plugins.apps.OpenVSCode`).
- [x] README's "How intents are dispatched" section rewritten with a
      drop-in plugin example.

---

## Phase 4 — Real-project polish

### PR10 — Tooling ✅
- [x] `dev` dependency group in `pyproject.toml` (ruff, mypy, pytest,
      pytest-mock). Installs by default with `uv sync`.
- [x] `ruff` configured (line 100, py310 target, sensible ruleset). One pass
      with `--fix` cleaned up 21 issues across the codebase; the surviving
      `Train.py` import order error was hand-fixed.
- [x] `mypy` configured (lenient — `ignore_missing_imports`, untyped defs
      allowed). Two real type errors fixed (`classifier.py` tensor index,
      `Train.py` numpy reassignment); type check is now clean.
- [x] `tests/conftest.py` provides autouse fixtures that block real TTS,
      subprocess.Popen, and outbound HTTP — tests cannot accidentally speak,
      launch apps, or hit the network.
- [x] 18 tests across actions / config / classifier / servicelayer:
      - Every `action` field used in `intents.json` has a handler.
      - Action dispatch falls back gracefully for unknown actions and
        exception-throwing handlers.
      - Config loads defaults / overrides / `.env` correctly.
      - MLP classifier still maps `what time is it` etc. to the right tag.
      - **Regression test for PR2**: `cryptography` query never launches an
        app (no `_launch` calls) and resolves to `action=none`.
      - Flask `/health` / `/process_voice` smoke tests.
- [x] GitHub Actions CI (`.github/workflows/ci.yml`) — Linux runner, installs
      portaudio + espeak system deps, runs ruff + mypy + pytest. Retrains the
      model in CI since `models/TrainData.pth` is gitignored.
- [x] README "Development" section added.

### PR11 — Plugin system
- [ ] `plugins/` directory; each skill is a module with a manifest.
- [ ] Plugins register actions and intent patterns at startup.
- [ ] Core becomes a dispatcher; current skills become first-party plugins.

### PR12 — New capabilities (each is a plugin)
- [ ] Gmail read/summarize (via MCP / Google API).
- [ ] Google Calendar agenda + add event.
- [ ] Spotify / system volume control.
- [ ] Notes: "remember that…" → SQLite.
- [ ] File search across the user's drive.
- [ ] Code-assist mode (paste code, ask Claude).
- [ ] Reminders + scheduled tasks (APScheduler).

### PR13 — Packaging ✅
- [x] `cli.py` with argparse subcommands: `madmax run | server | train |
      eval | info`. `madmax` with no args defaults to `run`.
- [x] `[project.scripts] madmax = "cli:main"` entry point in
      `pyproject.toml`. After `uv sync` the `madmax` command is on PATH.
- [x] Hatchling build config with explicit force-include for the flat
      module layout. Wheel built cleanly and installed via `uv sync`.
- [x] `[tool.uv] package = true` enables editable install so the script
      tracks source changes without rebuilding.
- [x] README "Running" section rewritten around the `madmax` CLI.
- [ ] Optional PyInstaller `.exe` — not built, but `uv add --dev pyinstaller`
      + `uv run pyinstaller --onefile cli.py` is a one-shot if you want it.
      Skipped because the artifact is ~500MB and platform-specific.

### PR14 — Observability
- [ ] `structlog` JSON logs.
- [ ] `--debug` mode in the UI: show predicted intent, confidence, route taken,
      latency.

---

## Done log

_Move completed items here with the commit SHA and a one-line note._
