"""Intent classifier with pluggable backends.

Two backends today:

- `mlp` (default) — the existing bag-of-words → 3-layer MLP. Fast, no extra
  deps, but blind to paraphrases and synonyms outside the training patterns.

- `embeddings` — sentence-transformers (e.g. `all-MiniLM-L6-v2`) builds a mean
  embedding per tag from its patterns; inference does cosine similarity vs.
  every tag prototype and softmaxes the result. Handles synonyms and typos
  without retraining. Requires `sentence-transformers` (optional extra).

Pick a backend via `config.toml`:

    [classifier]
    backend = "mlp"   # or "embeddings"

Both backends expose the same `classify(text) -> (tag, prob)` interface so the
front-ends don't care which is active.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import torch

from Brain import NeuralNet
from config import config
from NeuralNetwork import bag_of_words, tokenize

# --------------------------------------------------------------------------- MLP

class MLPClassifier:
    """The original BoW + 3-layer MLP."""

    def __init__(self, model_path: Path):
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        data = torch.load(str(model_path), map_location=self.device)
        self.input_size = data["input_size"]
        self.hidden_size = data["hidden_size"]
        self.output_size = data["output_size"]
        self.all_words = data["all_words"]
        self.tags = data["tags"]

        self.model = NeuralNet(self.input_size, self.hidden_size, self.output_size).to(self.device)
        self.model.load_state_dict(data["model_state"])
        self.model.eval()

    def classify(self, sentence: str) -> tuple[str, float]:
        tokens = tokenize(sentence)
        X = bag_of_words(tokens, self.all_words)
        X = X.reshape(1, X.shape[0])
        X = torch.from_numpy(X).to(self.device)
        with torch.no_grad():
            out = self.model(X)
            probs = torch.softmax(out, dim=1)
            _, idx = torch.max(out, dim=1)
        i = int(idx.item())
        return self.tags[i], float(probs[0][i].item())


# --------------------------------------------------------------------------- Embeddings

class EmbeddingClassifier:
    """Mean-of-patterns prototype per tag + cosine-NN. Lazy-imports sbert."""

    def __init__(self, model_name: str, intents_path: Path, cache_path: Path,
                 temperature: float = 10.0):
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - exercised at runtime
            raise RuntimeError(
                "backend='embeddings' requires sentence-transformers. "
                "Install with: uv add sentence-transformers"
            ) from exc

        self.encoder = SentenceTransformer(model_name)
        self.temperature = temperature

        with intents_path.open("r", encoding="utf-8") as f:
            intents = json.load(f)["intents"]

        # Cache prototypes keyed by (model_name, intents mtime) so we recompute
        # whenever intents.json changes.
        cache_key = f"{model_name}|{intents_path.stat().st_mtime_ns}"
        cache = _load_cache(cache_path)
        if cache and cache.get("key") == cache_key:
            self.tags = list(cache["tags"])
            self.prototypes = np.asarray(cache["prototypes"], dtype=np.float32)
        else:
            self.tags, self.prototypes = self._build_prototypes(intents)
            _save_cache(cache_path, {
                "key": cache_key,
                "tags": self.tags,
                "prototypes": self.prototypes,
            })

    def _build_prototypes(self, intents) -> tuple[list[str], np.ndarray]:
        tags, vectors = [], []
        for intent in intents:
            patterns = intent.get("patterns") or []
            if not patterns:
                continue
            embs = self.encoder.encode(patterns, normalize_embeddings=True)
            vectors.append(np.mean(embs, axis=0))
            tags.append(intent["tag"])
        protos = np.stack(vectors).astype(np.float32)
        # Re-normalize the mean so cosine sim = dot product.
        protos /= np.linalg.norm(protos, axis=1, keepdims=True) + 1e-12
        return tags, protos

    def classify(self, sentence: str) -> tuple[str, float]:
        emb = self.encoder.encode([sentence], normalize_embeddings=True)[0]
        sims = self.prototypes @ emb  # cosine, since both sides are normalized
        # Softmax with temperature gives an MLP-comparable confidence in [0,1].
        scaled = sims * self.temperature
        scaled -= scaled.max()
        probs = np.exp(scaled)
        probs /= probs.sum()
        idx = int(probs.argmax())
        return self.tags[idx], float(probs[idx])


# --------------------------------------------------------------------------- cache helpers

def _load_cache(path: Path):
    if not path.exists():
        return None
    try:
        with np.load(path, allow_pickle=True) as data:
            return {
                "key": str(data["key"]),
                "tags": list(data["tags"]),
                "prototypes": data["prototypes"],
            }
    except Exception:
        return None


def _save_cache(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(
        path,
        key=np.array(payload["key"]),
        tags=np.array(payload["tags"]),
        prototypes=payload["prototypes"],
    )


# --------------------------------------------------------------------------- factory

@lru_cache(maxsize=1)
def get_classifier(backend: str | None = None):
    """Return the singleton classifier for the configured (or overridden) backend."""
    backend = (backend or config.classifier_backend).lower()
    if backend == "mlp":
        return MLPClassifier(config.model_path)
    if backend == "embeddings":
        cache_path = config.model_path.parent / "intent_prototypes.npz"
        return EmbeddingClassifier(
            model_name=config.embedding_model,
            intents_path=Path(__file__).resolve().parent / "intents.json",
            cache_path=cache_path,
            temperature=config.embedding_temperature,
        )
    raise ValueError(f"unknown classifier backend: {backend!r}")


def classify(sentence: str) -> tuple[str, float]:
    """Top-level convenience used by the front-ends."""
    return get_classifier().classify(sentence)
