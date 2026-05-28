"""Web lookups — Wikipedia, Google search, weather, dictionary."""

from __future__ import annotations

from Speak import Say
from Task import FindMeaning, GetTemperature

from ._helpers import strip


def _wikipedia(spoken: str, raw_query: str) -> str:
    import wikipedia

    name = strip(raw_query, "who is", "about", "what is", "wikipedia", "where is")
    try:
        result = wikipedia.summary(name, sentences=2)
    except Exception as exc:
        result = f"Sorry, I couldn't look that up: {exc}"
    Say(result)
    return result


def _google(spoken: str, raw_query: str) -> str:
    import pywhatkit

    query = strip(raw_query, "google", "search")
    pywhatkit.search(query)
    Say(spoken)
    return spoken


def _temperature(spoken: str, raw_query: str) -> str:
    place = strip(raw_query, "temperature", "what is the", "in", "for")
    return GetTemperature(place) or spoken


def _dictionary(spoken: str, raw_query: str) -> str:
    word = strip(raw_query, "explain", "define", "meaning of", "what does", "mean")
    return FindMeaning(word) or spoken


def setup() -> None:
    from actions import register

    register("wikipedia", _wikipedia)
    register("google", _google)
    register("temperature", _temperature)
    register("dictionary", _dictionary)
