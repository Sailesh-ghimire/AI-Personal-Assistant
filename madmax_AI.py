import json
import os
import random
import threading

import eel

import llm
import wake_word
from actions import dispatch as run_action
from classifier import classify as classify_intent
from config import config
from Listen import Listen
from Speak import Say

eel.init("www")

with open("intents.json", encoding='utf-8') as json_data:
    intents = json.load(json_data)


Name = config.assistant_name
WAKE_WORDS = set(config.wake_words)
STOP_WORDS = set(config.stop_words)
CONFIDENCE_THRESHOLD = config.confidence_threshold

_listening = False
_loop_thread = None
_loop_lock = threading.Lock()


def _push(user_text: str, assistant_text: str) -> None:
    """Push a single completed turn to the front-end."""
    try:
        eel.update_messages(  # type: ignore[attr-defined]
            f"User: {user_text}" if user_text else "",
            f"Assistant: {assistant_text}" if assistant_text else "",
        )()
    except Exception as exc:  # eel callbacks raise if no client is connected
        print(f"[ui] push failed: {exc}")


def _status(text: str) -> None:
    """Push an ephemeral status line ("Listening…", "Recognizing…", etc.).

    Distinct from `_push` so the conversation isn't clobbered with placeholders.
    The UI is free to render this in a smaller/secondary slot.
    """
    try:
        eel.update_status(text)()  # type: ignore[attr-defined]
    except Exception:
        # Old front-ends without update_status just silently ignore.
        pass


def _handle(sentence: str) -> str:
    """Classify a single utterance and run its action. Returns the spoken reply."""
    tag, prob = classify_intent(sentence)

    # Low confidence → optionally route to an LLM. If the LLM is disabled or
    # fails, fall through to the silent return that signals "didn't understand".
    if prob <= CONFIDENCE_THRESHOLD:
        if llm.is_active():
            reply = llm.chat(sentence)
            if reply:
                Say(reply)
                return reply
        return ""

    for intent in intents["intents"]:
        if intent["tag"] != tag:
            continue
        reply = random.choice(intent["responses"])
        action = intent.get("action", "none")
        return run_action(action, reply, sentence) or reply

    return ""


def _listen_loop() -> None:
    """Background loop: listen → classify → act → push to UI. Honors wake/stop.

    With `backend = "openwakeword"`, this loop blocks on a wake-word detector
    BEFORE running ASR — so ambient speech is ignored entirely. With the
    default `"keyword"` backend, ASR runs on every utterance and wake/stop
    words are matched in the transcript (less efficient, no extra deps).
    """
    global _listening
    pre_detect = wake_word.using_pre_detect()
    awake = not pre_detect  # If pre-detecting, stay dormant until a wake event.
    _push("", "Listening... say 'stop' to end.")

    while _listening:
        if pre_detect and not awake:
            _status("Waiting for wake word...")
            try:
                if not wake_word.wait_for_wake(timeout=1.0):
                    continue  # let the loop re-check _listening
            except Exception as exc:
                print(f"[wake] {exc}")
                continue
            awake = True
            Say("Yes?")
            _push("", "Yes?")

        _status("Listening...")
        sentence = Listen()
        _status("Recognizing...")
        if not sentence:
            continue

        low = sentence.lower().strip()

        if any(w in low for w in STOP_WORDS):
            Say("Listening stopped.")
            _push(sentence, "Listening stopped.")
            _listening = False
            break

        if not pre_detect and wake_word.is_wake_phrase(low):
            awake = True
            Say("Yes?")
            _push(sentence, "Yes?")
            continue

        if not awake:
            continue

        _status("Thinking...")
        try:
            reply = _handle(sentence)
        except Exception as exc:
            reply = f"Sorry, something went wrong: {exc}"
            Say(reply)

        _push(sentence, reply or "(no response)")
        _status("")

        # After answering one request in pre-detect mode, go dormant again so
        # we only act on intentional wake-word triggers.
        if pre_detect:
            awake = False


@eel.expose
def start_main_code():
    """Start the listen loop in the background. Safe to call repeatedly."""
    global _listening, _loop_thread
    with _loop_lock:
        if _listening and _loop_thread and _loop_thread.is_alive():
            return {"status": "already_running"}
        _listening = True
        _loop_thread = threading.Thread(target=_listen_loop, daemon=True)
        _loop_thread.start()
    return {"status": "started"}


@eel.expose
def stop_main_code():
    """Signal the listen loop to exit."""
    global _listening
    _listening = False
    return {"status": "stopping"}


if __name__ == "__main__":
    os.system('start msedge.exe --app="http://localhost:8000/index.html"')
    eel.start("index.html", mode=None, host="localhost", block=True)
