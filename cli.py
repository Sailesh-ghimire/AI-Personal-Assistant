"""MadMax command-line entry point.

After `uv sync` (or `pip install -e .`), three commands are on your PATH:

    madmax run                # launch the Eel desktop app
    madmax server             # run the Flask HTTP service
    madmax train              # retrain the intent classifier
    madmax eval [--query Q]   # evaluate / probe the classifier
    madmax info               # print active backends + model info

`madmax` with no args is equivalent to `madmax run`.
"""

from __future__ import annotations

import argparse
import sys


def cmd_run(args: argparse.Namespace) -> int:
    import os

    import eel

    import madmax_AI  # noqa: F401 — registers eel.expose handlers on import

    if not args.no_browser:
        os.system(f'start msedge.exe --app="http://localhost:{args.port}/index.html"')
    eel.start(
        "index.html",
        mode=None,
        host="localhost",
        port=args.port,
        block=True,
    )
    return 0


def cmd_server(args: argparse.Namespace) -> int:
    from servicelayer import app

    app.run(host=args.host, port=args.port, debug=args.debug)
    return 0


def cmd_train(args: argparse.Namespace) -> int:
    # `Train.py` runs the whole training as top-level code. Re-running here
    # without importing it twice avoids polluting sys.modules.
    import runpy

    runpy.run_path("Train.py", run_name="__main__")
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    sys.argv = ["eval_classifier.py"]
    if args.query:
        sys.argv += ["--query", args.query]
    if args.both:
        sys.argv += ["--both"]
    import runpy

    runpy.run_path("eval_classifier.py", run_name="__main__")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    import json
    from pathlib import Path

    import actions
    from config import config

    intents_count = 0
    intents_path = Path("intents.json")
    if intents_path.exists():
        intents_count = len(json.loads(intents_path.read_text(encoding="utf-8"))["intents"])

    print(f"MadMax — {config.assistant_name}")
    print(f"  classifier backend : {config.classifier_backend}")
    print(f"  model path         : {config.model_path}  (exists: {config.model_path.exists()})")
    print(f"  asr backend        : {config.asr_backend}")
    print(f"  wake-word backend  : {config.wake_word_backend}")
    print(f"  tts backend        : {config.tts_backend}")
    print(f"  llm backend        : {config.llm_backend}  (model: {config.llm_model})")
    print(f"  intents            : {intents_count}")
    print(f"  registered actions : {len(actions.known_actions())}")
    print(f"    -> {', '.join(actions.known_actions())}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="madmax", description="MadMax voice assistant.")
    sub = p.add_subparsers(dest="cmd")

    run = sub.add_parser("run", help="launch the Eel desktop app")
    run.add_argument("--port", type=int, default=8000)
    run.add_argument("--no-browser", action="store_true", help="don't auto-open Edge")
    run.set_defaults(func=cmd_run)

    srv = sub.add_parser("server", help="run the Flask HTTP service")
    srv.add_argument("--host", default="127.0.0.1")
    srv.add_argument("--port", type=int, default=5000)
    srv.add_argument("--debug", action="store_true")
    srv.set_defaults(func=cmd_server)

    tr = sub.add_parser("train", help="retrain the intent classifier")
    tr.set_defaults(func=cmd_train)

    ev = sub.add_parser("eval", help="evaluate or probe the classifier")
    ev.add_argument("--query", help="classify a single utterance instead of running the full eval")
    ev.add_argument("--both", action="store_true", help="run both backends (needs --extra embeddings)")
    ev.set_defaults(func=cmd_eval)

    info = sub.add_parser("info", help="print active backends + model info")
    info.set_defaults(func=cmd_info)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        # `madmax` with no subcommand → `madmax run`
        args = parser.parse_args(["run"])
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
