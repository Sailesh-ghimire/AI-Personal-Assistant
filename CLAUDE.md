# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project summary

"MadMax" is a Windows desktop voice assistant. A PyTorch feed-forward net classifies user utterances into intents defined in `intents.json`, and a small set of Python handlers turn those intents into actions (time/date, open apps, Wikipedia/Google/YouTube, dictionary lookup, temperature scraping). There are two independent front-ends over the same model:

- `madmax_AI.py` — Eel app. Opens `www/index.html` in MS Edge as a standalone window and talks to Python via `eel.expose`.
- `servicelayer.py` — Flask + CORS HTTP API exposing `POST /process_voice`, with `servicelayer.html` as a thin browser client.

`try.py` is a legacy CLI driver kept for reference; it is not wired to either front-end.

## Common commands

Dependency management is via **uv** (`pyproject.toml` + `uv.lock`). uv manages its own `.venv/` — the old `venv/` directory at the repo root is unused and can be ignored. There is no test suite, linter, or build step configured.

- Install / sync deps: `uv sync` (creates `.venv/` on first run; pins come from `uv.lock`)
- Add a dependency: `uv add <package>` (updates `pyproject.toml` and `uv.lock` together — don't edit `pyproject.toml` by hand for deps)
- Retrain the intent model (regenerates `TrainData.pth` from `intents.json`): `uv run python Train.py`
- Run the Eel desktop app: `uv run python madmax_AI.py` (launches MS Edge at `http://localhost:8000/index.html`)
- Run the Flask service: `uv run python servicelayer.py` (serves `http://127.0.0.1:5000/process_voice`)
- Rebuild the scraped intents blob from Wikipedia: `uv run python webscraping.py` (writes `wikioutput.json`; the merged result lives in `webscraping.json` / is folded into `intents.json`)

First-time setup also needs NLTK's `punkt` tokenizer: `uv run python -c "import nltk; nltk.download('punkt')"`.

Python is pinned to `>=3.10,<3.12` in `pyproject.toml` because `torch==2.2.0` and `numpy==1.26.3` predate 3.12/3.13 wheel support. `requirements.txt` is kept only as a reference of the original pin set (it is UTF-16 encoded); `pyproject.toml` is the source of truth.

## Architecture

### Inference pipeline (shared by both front-ends)

1. `Listen.Listen()` captures mic audio via `speech_recognition` and returns lowercased Google-recognized text.
2. `NeuralNetwork.tokenize` + `NeuralNetwork.bag_of_words` (NLTK Porter stemmer + one-hot over `all_words`) produce the input vector.
3. `Brain.NeuralNet` (3-layer MLP, ReLU) predicts a tag; softmax prob must exceed `0.75` or the utterance is dropped.
4. A random `response` is drawn from the matched intent in `intents.json`.
5. Dispatch is keyword-based on the **response string itself**, not the tag: the handler checks for substrings like `"time"`, `"wikipedia"`, `"temperature"`, `"command prompt"`, `"word"`, `"vs code"`, etc. This means intent responses in `intents.json` are effectively action tokens — edit them carefully. Action handlers live in `Task.py` (`NonInputExecution` for no-arg actions, `InputExecution` for ones that need the utterance as argument).
6. `Speak.Say` uses `pyttsx3` with the SAPI5 Windows voice engine (TTS is Windows-only).

### Training

`Train.py` reads `intents.json`, tokenizes/stems every pattern, builds the bag-of-words vocabulary, and trains for 800 epochs (batch 16, hidden 16, Adam lr 1e-3). The output bundle (`model_state`, `input_size`, `hidden_size`, `output_size`, `all_words`, `tags`) is pickled to `TrainData.pth` via `torch.save`. Any change to `intents.json` requires rerunning `Train.py` before either front-end will pick it up — the vocabulary/tag lists are frozen into the `.pth`.

### Known mismatches to watch for

- `servicelayer.py` loads `TrainData3.pth`, which is **not** in the repo (only `TrainData.pth` exists). Either retrain to that filename or update the `FILE` constant before running the Flask service.
- `servicelayer.py` calls `Listen(audio_data)` but `Listen.Listen()` takes no arguments and reads live mic input — the Flask path is currently broken for uploaded audio.
- `madmax_AI.py`'s `Main()` returns after a single utterance (the `return response` sits inside the `while` loop), so the Eel "Start" button processes one command per click rather than staying in a listen loop.

Flag these to the user before "fixing" them unless the task is specifically to repair the service layer or conversation loop.

### External dependencies with side effects

- `pywhatkit.search` (Google action) opens a browser tab.
- `Task.OpenCommandPrompt` / `OpenMicrosoftWord` / `OpenVSCode` spawn real Windows processes via `subprocess`.
- `Task.GetTemperature` scrapes Google search HTML and depends on a specific CSS class (`BNeawe iBp4i AP7Wnd`) that Google changes without notice — treat scraping failures as environmental, not code bugs.

## Adding a new intent

1. Append a new `{tag, patterns, responses}` block to `intents.json`. If the intent needs an action, encode the action as a keyword inside the `responses` string (see existing examples like `"Opening command prompt"`).
2. If a new keyword is introduced, add matching `elif "<keyword>" in reply:` branches in **both** `madmax_AI.py::Main` and `servicelayer.py::process_voice`, plus corresponding logic in `Task.NonInputExecution` / `Task.InputExecution`.
3. Run `python Train.py` to regenerate `TrainData.pth`.
