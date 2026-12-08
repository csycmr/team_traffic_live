"""자체 학습 BERT 기사 제목 위험 분류 — 모델 없이 도는 단위 테스트."""
import newsroom.article_risk as article_risk
from newsroom.article_risk_data import (assign_duplicate_groups, clean_title,
                                        grouped_split, leakage_report)

SOURCES = [
    {"id": "S1", "title": "서울시, 노인보호구역 20곳 추가 지정 - 연합뉴스", "source_org": "연합뉴스"},
    {"id": "S2", "title": "결국 터졌다… 충격적인 사고 이유는? - 어떤일보", "source_org": "어떤일보"},
]


def test_disabled_returns_sources_unchanged(monkeypatch):
    monkeypatch.setenv("ARTICLE_RISK_ENABLED", "0")
    result = article_risk.annotate_sources(SOURCES)
    assert result is SOURCES
    assert all("risk_check" not in s for s in result)


def test_enabled_marks_suspect_by_threshold(monkeypatch):
    monkeypatch.setenv("ARTICLE_RISK_ENABLED", "1")
    seen = {}

    def fake_predict(titles):
        seen["titles"] = titles
        return [0.1, 0.9], 0.5, "test-model"

    monkeypatch.setattr(article_risk, "predict_scores", fake_predict)
    result = article_risk.annotate_sources(SOURCES)
    assert seen["titles"][0] == "서울시, 노인보호구역 20곳 추가 지정"  # 발행처 꼬리표 제거
    assert result[0]["risk_check"]["label"] == "NORMAL"
    assert result[1]["risk_check"]["label"] == "SUSPECT"
    assert result[1]["risk_check"]["model_version"] == "test-model"
    assert "risk_check" not in SOURCES[0]  # 원본은 그대로
    summary = article_risk.summary(result)
    assert summary["evaluated"] == 2 and summary["suspect"] == 1


def test_model_failure_is_not_evaluated(monkeypatch):
    monkeypatch.setenv("ARTICLE_RISK_ENABLED", "1")

    def fail(titles):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(article_risk, "predict_scores", fail)
    result = article_risk.annotate_sources(SOURCES)
    assert [s["risk_check"]["status"] for s in result] == ["NOT_EVALUATED"] * 2
    assert article_risk.summary(result)["not_evaluated"] == 2


def test_missing_model_path_is_not_evaluated(monkeypatch):
    monkeypatch.setenv("ARTICLE_RISK_ENABLED", "1")
    monkeypatch.setenv("ARTICLE_RISK_MODEL_PATH", "")
    result = article_risk.annotate_sources(SOURCES)
    assert result[0]["risk_check"]["status"] == "NOT_EVALUATED"


def test_clean_title_keeps_expression_marks():
    assert clean_title("결국 터졌다… 이유는?! - 어떤일보", "어떤일보") == "결국 터졌다… 이유는?!"
    # 발행처가 끝에 없으면 제목을 건드리지 않는다
    assert clean_title("사고 줄었다 - 왜?", "연합뉴스") == "사고 줄었다 - 왜?"


def test_near_duplicate_titles_share_group():
    groups = assign_duplicate_groups([
        "서울시, 노인보호구역 20곳 추가 지정",
        "[속보] 서울시 노인보호구역 20곳 추가 지정",
        "부산 스쿨존 과속 단속 강화",
    ])
    assert groups[0] == groups[1] != groups[2]


def test_grouped_split_has_no_leakage():
    rows = []
    for i in range(300):
        label = "SUSPECT" if i % 5 == 0 else "NORMAL"
        rows.append({"record_id": f"T{i}", "duplicate_group": f"G{i // 2}", "gpt_label": label})
    rows.append({"record_id": "TX", "duplicate_group": "GX", "gpt_label": "UNCERTAIN"})
    result = grouped_split(rows, test_size=60, val_ratio=0.15, seed=42)
    report = leakage_report(result)
    assert report["leaked_groups"] == []
    assert next(r for r in result if r["record_id"] == "TX")["split"] == "excluded"
    test = [r for r in result if r["split"] == "test"]
    assert 50 <= len(test) <= 70
    assert any(r["gpt_label"] == "SUSPECT" for r in test)
