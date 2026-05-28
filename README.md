# MadMax — AI Personal Assistant

A Windows desktop voice assistant built around a small PyTorch intent classifier. Say the wake word, speak a command, and MadMax answers aloud or performs an action (open an app, look something up, fetch the weather, etc.).

## Features

- **Voice in, voice out** — speech-to-text via Google Speech Recognition, text-to-speech via `pyttsx3` (SAPI5).
- **Intent classification** — a 3-layer feed-forward net (`Brain.py`) trained on `intents.json` with bag-of-words features.
- **Action handlers** (`Task.py`):
  - Tell time / date
  - Open YouTube, Command Prompt, Microsoft Word, VS Code
  - Wikipedia summaries
  - Google search (via `pywhatkit`)
  - Live temperature for a given place
  - Dictionary lookups (dictionaryapi.dev)
- **Two front-ends over the same model**:
  - `madmax_AI.py` — desktop app using Eel (opens `www/index.html` as a standalone Edge window).
  - `servicelayer.py` — Flask HTTP API (`POST /process_voice`) with `servicelayer.html` as a minimal browser client.

## Requirements

- Cross-platform-ish: app launchers (`cmd`, `word`, `vscode`) are now driven by `config.toml`'s `[apps.<os>]` table, so macOS / Linux can fill in whatever they want. TTS still relies on `pyttsx3`, which uses SAPI5 on Windows, NSSpeech on macOS, and `espeak` on Linux.
- [uv](https://docs.astral.sh/uv/) for dependency management.
- Python 3.10 or 3.11 (uv will install it if needed — `torch==2.2.0` does not support 3.12+).
- A working microphone (only needed for the Eel desktop app — the Flask service accepts text or pre-recorded audio).

## Configuration

- `config.toml` — committed defaults. Voice prefs, wake/stop words, confidence threshold, model path, per-OS app commands, classifier backend.
- `.env` — uncommitted secrets and per-machine overrides. Copy from `.env.example`.
- The trained model lives in `models/TrainData.pth` (gitignored; rebuild with `uv run python Train.py`).

## LLM fallback (optional, free options available)

When the intent classifier is uncertain, MadMax can route the utterance to an LLM instead of giving up. Default is **off** — flip it on in `config.toml`:

```toml
[llm]
backend = "gemini"       # or "anthropic", "openai_compat", "none"
model = "gemini-2.0-flash"
```

### Free options (no credit card)

| Provider | Key env var | Notes |
| --- | --- | --- |
| **Google Gemini** (recommended) | `GEMINI_API_KEY` | Free at [aistudio.google.com](https://aistudio.google.com). `gemini-2.0-flash` model. Install: `uv sync --extra llm-gemini` |
| **Groq** (very fast) | `OPENAI_API_KEY=gsk_...` + `OPENAI_BASE_URL=https://api.groq.com/openai/v1` | Free at [console.groq.com](https://console.groq.com). Pick `llama-3.3-70b-versatile`. Use `backend = "openai_compat"`. Install: `uv sync --extra llm-openai` |
| **Ollama** (local, offline) | `OPENAI_BASE_URL=http://localhost:11434/v1` | Install [ollama](https://ollama.com), `ollama pull llama3.2`. Use `backend = "openai_compat"`. Install: `uv sync --extra llm-openai` |
| **Anthropic Claude** | `ANTHROPIC_API_KEY` | $5 signup credit. Install: `uv sync --extra llm-anthropic` |

Multi-turn memory keeps the last 6 turns in-process (configurable). System prompt is overridable in `config.toml`.

## ASR backends

Two speech-recognition backends, selectable via `config.toml`'s `[asr].backend`:

| Backend | Deps | Notes |
| --- | --- | --- |
| `google` (default) | `speech_recognition` (already required) | Uses Google's free Web ASR. Needs internet. Sends audio off-device. |
| `whisper` | `uv sync --extra whisper` | Local `faster-whisper`. Offline, more accurate, supports many languages. Downloads 75MB–460MB on first run depending on model. |

Whisper model sizes are configurable: `tiny.en`, `base.en`, `small.en`, `medium.en`. The smaller ones are real-time on CPU; bigger ones need a GPU to stay snappy.

## Development

```powershell
uv sync                       # installs dev tools (ruff, mypy, pytest) too
uv run ruff check .           # lint
uv run mypy .                 # type check
uv run pytest -v              # tests (uses fakes; no mic / TTS / network)
```

CI runs all three on every push (see `.github/workflows/ci.yml`).

## Classifier backends

Two backends, selectable via `config.toml`'s `[classifier].backend`:

| Backend | Deps | Strengths |
| --- | --- | --- |
| `mlp` (default) | none beyond `torch` | Fast, requires `Train.py` after editing `intents.json`. ~98% accuracy on its own training patterns. |
| `embeddings` | `uv sync --extra embeddings` | Mean-of-patterns prototype per tag + cosine-NN over `all-MiniLM-L6-v2`. Handles paraphrases and synonyms without retraining. Downloads ~80MB on first run. |

Compare them on the existing data:

```powershell
uv run python eval_classifier.py            # MLP only
uv run python eval_classifier.py --both     # MLP vs embeddings
uv run python eval_classifier.py --query "what's the weather in paris" --both
```

## Setup

```powershell
uv sync
uv run python -c "import nltk; nltk.download('punkt')"
```

`uv sync` creates `.venv/` and installs everything from `uv.lock`. The NLTK download fetches the tokenizer data used by `NeuralNetwork.py`.

## Running

After `uv sync` the `madmax` command is on your PATH:

```powershell
uv run madmax run               # launch the Eel desktop app
uv run madmax server            # run the Flask HTTP service
uv run madmax train             # retrain the intent classifier
uv run madmax info              # print active backends + model info
uv run madmax eval --query "X"  # probe the classifier
```

`madmax run` with no args is the most common entry point.

**Desktop app (Eel) — script-style alternative:**

```powershell
uv run python madmax_AI.py
```

Opens an Edge window at `http://localhost:8000/index.html`. Click **Start Voice Assistant** to begin a continuous listen loop — each utterance is classified and the result is pushed to the UI as it happens. Say a wake word (`mad max` / `hey madmax`) to re-arm after a pause, or `stop` to end. The **Stop** button also halts the loop.

**HTTP service (Flask):**

```powershell
uv run python servicelayer.py
```

Serves `http://127.0.0.1:5000/process_voice`. Two ways to call it:

- JSON: `POST /process_voice` with `{ "text": "what time is it" }` — for chat-style clients that already have a transcript.
- Multipart: `POST /process_voice` with an `audio` file field (WAV/AIFF/FLAC) — the server transcribes it and classifies the result.

`GET /health` returns model + intent counts. The Flask path does **not** open the mic; live mic capture only happens in the Eel desktop app.

## Retraining

After editing `intents.json`, rebuild the model bundle:

```powershell
uv run python Train.py
```

This rewrites `TrainData.pth` (model weights + vocabulary + tag list). The front-ends won't pick up new intents until this finishes.

## Project layout

| File | Purpose |
| --- | --- |
| `madmax_AI.py` | Eel desktop entry point |
| `servicelayer.py` | Flask HTTP entry point |
| `Brain.py` | `NeuralNet` model definition |
| `NeuralNetwork.py` | Tokenize / stem / bag-of-words helpers |
| `Train.py` | Trains the model and writes `TrainData.pth` |
| `Listen.py` | Mic → text (SpeechRecognition) |
| `Speak.py` | Text → speech (pyttsx3 / SAPI5) |
| `Task.py` | Action handlers dispatched from intent responses |
| `webscraping.py` | Scrapes Wikipedia glossary pages into extra intent data |
| `intents.json` | Intent patterns and responses (training data) |
| `models/TrainData.pth` | Trained model bundle (gitignored, rebuild with `Train.py`) |
| `actions.py` | Action registry — maps intent `action` fields to handler functions |
| `config.py` | Loads `config.toml` + `.env` into a typed `config` singleton |
| `config.toml` | Committed defaults: voice, wake words, app paths, threshold |
| `www/` | Static assets served by Eel (`index.html`, `styles.css`, `image.jpg`) |

## How intents are dispatched

Every intent in `intents.json` has an explicit `action` field. The classifier picks a tag, a random `response` is chosen for the spoken reply, and the intent's `action` is looked up in `actions.py`'s registry and run. Built-in actions: `none`, `time`, `date`, `wikipedia`, `google`, `temperature`, `dictionary`, `open_youtube`, `open_cmd`, `open_word`, `open_vscode`. Informational intents (chitchat and the entire Wikipedia glossary) use `action: "none"`, which simply speaks the response.

### Adding a new capability (plugins)

Actions are wired up by plugins in `plugins/<name>.py`. Each plugin defines a `setup()` that calls `actions.register(name, handler)`. The loader runs every plugin's `setup()` at import time — drop a new file in `plugins/` and it's live.

```python
# plugins/note.py
from Speak import Say

def _remember(spoken, raw_query):
    # ...persist the note somewhere...
    Say("Got it.")
    return "Got it."

def setup():
    from actions import register
    register("remember", _remember)
```

Then add `"action": "remember"` to whatever intents in `intents.json` should trigger it. No edits to core required. If a plugin's `setup()` raises, it's logged and skipped — one bad plugin won't take down the assistant.

## Known rough edges

- `Task.GetTemperature` scrapes Google's HTML for a specific CSS class; Google changes these without notice, so temperature results may silently break.
