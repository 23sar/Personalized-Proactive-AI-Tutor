"""Deterministic lightweight dense embeddings (with optional Gemini API embedding hook)."""

import hashlib
import math
import re

from app.config import settings

TOKEN_RE = re.compile(r"[a-z0-9_]+")


def tokenize(text: str) -> list[str]:
    """Lowercase alphanumeric tokenization for both keyword matching and hashing."""
    return TOKEN_RE.findall(text.lower())


def embed_text(text: str, dim: int | None = None) -> list[float]:
    """Generate a normalized dense vector via signed feature hashing over tokens and bigrams."""
    target_dim = dim or settings.embedding_dim
    vec = [0.0] * target_dim
    tokens = tokenize(text)
    if not tokens:
        return vec

    features = list(tokens)
    features.extend(f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1))

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % target_dim
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = math.sqrt(sum(v * v for v in vec))
    if norm > 0.0:
        vec = [v / norm for v in vec]
    return vec


def cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)
