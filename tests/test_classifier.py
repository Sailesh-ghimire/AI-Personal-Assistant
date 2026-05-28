"""Smoke tests for the MLP classifier. Skip the embedding backend by default
since it pulls a heavy optional dep."""

from __future__ import annotations

import pytest

from classifier import get_classifier


@pytest.fixture(scope="module")
def mlp():
    return get_classifier("mlp")


@pytest.mark.parametrize(
    "sentence,expected_tag",
    [
        ("what time is it", "time"),
        ("what is today's date", "date"),
        ("open vs code", "vs code"),
        ("open command prompt", "command prompt"),
    ],
)
def test_high_confidence_dispatch(mlp, sentence, expected_tag):
    tag, prob = mlp.classify(sentence)
    assert tag == expected_tag, f"{sentence!r} -> {tag!r} (expected {expected_tag!r})"
    assert prob > 0.5, f"prob {prob:.3f} suspiciously low for {sentence!r}"


def test_glossary_does_not_trigger_app_actions(mlp):
    """The PR2 win: 'cryptography' must NOT classify into an action tag."""
    action_tags = {"time", "date", "wikipedia", "google", "youtube", "temperature",
                   "explain", "command prompt", "word", "vs code"}
    tag, _ = mlp.classify("cryptography")
    assert tag not in action_tags
