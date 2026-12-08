"""Optional CPU-based E5 retrieval; lexical search remains the fallback."""
import logging
import os
from functools import lru_cache
from threading import RLock

logger = logging.getLogger(__name__)
MODEL_NAME = "intfloat/multilingual-e5-small"
_lock = RLock()


def enabled():
    return os.getenv("SEMANTIC_SEARCH_ENABLED", "0").lower() in {"1", "true", "yes"}


@lru_cache(maxsize=1)
def _model():
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(MODEL_NAME, device="cpu", trust_remote_code=False)


@lru_cache(maxsize=8)
def _passages(texts):
    return _model().encode(
        ["passage: " + text for text in texts],
        normalize_embeddings=True,
        show_progress_bar=False,
    )


def semantic_scores(query, texts):
    """Return cosine scores, or None when disabled or unavailable."""
    if not enabled() or not query.strip() or not texts:
        return None
    try:
        with _lock:
            passages = _passages(tuple(texts))
            vector = _model().encode(
                ["query: " + query],
                normalize_embeddings=True,
                show_progress_bar=False,
            )[0]
            return (passages @ vector).tolist()
    except Exception:
        logger.exception("Semantic retrieval unavailable; using lexical fallback")
        return None


def hybrid_scores(lexical, semantic, weight=0.5):
    """Fuse ranks rather than incomparable raw cosine and lexical scores."""
    if semantic is None:
        return None
    if len(lexical) != len(semantic):
        raise ValueError("Score lengths differ")
    def ranks(values):
        order = sorted(range(len(values)), key=lambda i: values[i], reverse=True)
        result = [0] * len(order)
        for rank, i in enumerate(order, 1):
            result[i] = rank
        return result
    a, b = ranks(lexical), ranks(semantic)
    return [(1 - weight) / (60 + x) + weight / (60 + y) for x, y in zip(a, b)]
