"""Compare classifier backends on the existing intent patterns.

Usage:
    uv run python eval_classifier.py              # MLP only (no extra deps)
    uv run python eval_classifier.py --both       # MLP vs embeddings
    uv run python eval_classifier.py --query "what's the weather like in paris"

The "patterns" in intents.json are the model's training data, so MLP accuracy
on them is essentially training accuracy — but it's still a useful sanity
check and a fair head-to-head against the embedding backend (which never saw
this data either way; it averages embeddings, not weights).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

from classifier import get_classifier


def load_patterns(path: Path):
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    cases = []
    for intent in data["intents"]:
        for pattern in intent.get("patterns", []):
            if pattern.strip():
                cases.append((pattern, intent["tag"]))
    return cases


def evaluate(name: str, classify, cases):
    t0 = time.perf_counter()
    correct = 0
    wrong_examples = []
    for sentence, gold in cases:
        pred, prob = classify(sentence)
        if pred == gold:
            correct += 1
        else:
            wrong_examples.append((sentence, gold, pred, prob))
    elapsed = time.perf_counter() - t0
    print(f"\n[{name}] accuracy: {correct}/{len(cases)} = {correct/len(cases):.1%}  ({elapsed:.1f}s)")
    if wrong_examples:
        print(f"[{name}] first 10 misclassifications:")
        for s, g, p, prob in wrong_examples[:10]:
            print(f"  {s[:60]!r:64} gold={g!r} pred={p!r} ({prob:.2f})")
        wrong_by_gold = Counter(g for _, g, _, _ in wrong_examples)
        print(f"[{name}] tags with most misses:", wrong_by_gold.most_common(5))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--both", action="store_true", help="evaluate both backends")
    parser.add_argument("--query", help="classify a single query in both backends")
    args = parser.parse_args()

    intents_path = Path(__file__).resolve().parent / "intents.json"
    cases = load_patterns(intents_path)
    print(f"loaded {len(cases)} (pattern, gold-tag) pairs")

    if args.query:
        for backend in (["mlp", "embeddings"] if args.both else ["mlp"]):
            try:
                clf = get_classifier(backend)
            except RuntimeError as exc:
                print(f"[{backend}] {exc}")
                continue
            tag, prob = clf.classify(args.query)
            print(f"[{backend}] {args.query!r} -> {tag!r} ({prob:.3f})")
        return

    for backend in (["mlp", "embeddings"] if args.both else ["mlp"]):
        try:
            clf = get_classifier(backend)
        except RuntimeError as exc:
            print(f"\n[{backend}] skipped: {exc}")
            continue
        evaluate(backend, clf.classify, cases)


if __name__ == "__main__":
    sys.exit(main())
