from newsroom.semantic import hybrid_scores, semantic_scores


def test_disabled_search(monkeypatch):
    monkeypatch.setenv("SEMANTIC_SEARCH_ENABLED", "0")
    assert semantic_scores("보행 안전", ["노인보호구역"]) is None


def test_fallback():
    assert hybrid_scores([0.2, 0.5], None) is None


def test_semantic_ranking():
    scores = hybrid_scores([0.9, 0.1], [0.1, 0.9], weight=0.75)
    assert scores[1] > scores[0]


def test_model_failure(monkeypatch):
    import newsroom.semantic as semantic

    def fail(texts):
        raise RuntimeError("model unavailable")

    monkeypatch.setenv("SEMANTIC_SEARCH_ENABLED", "1")
    monkeypatch.setattr(semantic, "_passages", fail)
    assert semantic_scores("보행 안전", ["노인보호구역"]) is None
