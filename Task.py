"""Side-effecting handlers used by `actions.py`.

Cross-platform launchers read commands from `config.toml`'s `[apps.<os>]`
table. An empty string means "MadMax has no launcher configured for this OS"
and we politely speak that fact instead of crashing.
"""

from __future__ import annotations

import datetime
import shlex
import subprocess
import sys
import webbrowser

import requests
from bs4 import BeautifulSoup

from config import config
from Speak import Say


def Time() -> str:
    t = datetime.datetime.now().strftime("%H:%M")
    Say(t)
    return t


def Date() -> str:
    d = str(datetime.date.today())
    Say(d)
    return d


def OpenYouTube() -> str:
    webbrowser.open("https://www.youtube.com")
    return "YouTube opened."


def _launch(app_name: str) -> bool:
    """Launch an app via `config.apps[<name>]`. Returns False if not configured."""
    cmd = config.apps.get(app_name, "")
    if not cmd:
        Say(f"I don't have {app_name} configured on this system.")
        return False
    try:
        # On Windows, `start <cmd>` only works via shell=True. On *nix, splitting
        # the string is the safe default. We pick per-platform here.
        if sys.platform.startswith("win"):
            subprocess.Popen(cmd, shell=True)
        else:
            subprocess.Popen(shlex.split(cmd))
        return True
    except Exception as exc:
        Say(f"Sorry, I couldn't open {app_name}: {exc}")
        return False


def OpenCommandPrompt() -> bool:
    return _launch("cmd")


def OpenMicrosoftWord() -> bool:
    return _launch("word")


def OpenVSCode() -> bool:
    return _launch("vscode")


def GetTemperature(place: str) -> str:
    """Best-effort scrape. Google's HTML changes — treat failures as environmental."""
    try:
        r = requests.get(f"https://www.google.com/search?q={place} temperature", timeout=5)
        soup = BeautifulSoup(r.text, "html.parser")
        elem = soup.find("div", class_="BNeawe iBp4i AP7Wnd")
        if elem:
            msg = f"The current temperature in {place} is {elem.text}"
        else:
            msg = f"Sorry, I couldn't find the temperature for {place}"
    except Exception as exc:
        msg = f"Sorry, temperature lookup failed: {exc}"
    Say(msg)
    return msg


def FindMeaning(word: str) -> str:
    try:
        r = requests.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{word}", timeout=5)
        if r.status_code != 200:
            msg = f"Sorry, I couldn't find the meaning for '{word}'."
        else:
            data = r.json()
            definition = data[0]["meanings"][0]["definitions"][0]["definition"]
            msg = f"The meaning of '{word}' is: {definition}"
    except Exception as exc:
        msg = f"Sorry, dictionary lookup failed: {exc}"
    Say(msg)
    return msg
