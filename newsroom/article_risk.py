"""자체 학습 KLUE-BERT 기사 제목 위험(낚시성·과장) 분류 — 편집자 검토 보조용.

- 기존 E5 의미 검색(newsroom/semantic.py)과 별개 기능이며 따로 켜고 끈다.
- ARTICLE_RISK_ENABLED=1 일 때만 동작한다. 꺼져 있으면 검색 결과를 전혀 바꾸지 않는다.
- 켜져 있는데 모델 로딩·추론이 실패하면 각 자료를 NOT_EVALUATED로 표시하고
  기사거리 추천은 그대로 진행된다.
- 결과는 '제목 기준 표시'일 뿐 기사 진위 판정이 아니다. 자동 삭제·차단하지 않는다.

환경 변수
- ARTICLE_RISK_ENABLED      : 1/true/yes 이면 켜짐 (기본 0)
- ARTICLE_RISK_MODEL_PATH   : 학습한 모델 폴더 경로 또는 Hugging Face 모델 ID
- ARTICLE_RISK_THRESHOLD    : SUSPECT 판정 기준 점수 (없으면 모델 폴더의
                              risk_config.json 값, 그것도 없으면 0.5)
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path
from threading import RLock

from newsroom.article_risk_data import clean_title

logger = logging.getLogger(__name__)
_lock = RLock()
MAX_LENGTH = 128
BATCH_SIZE = 16


def enabled() -> bool:
    return os.getenv("ARTICLE_RISK_ENABLED", "0").lower() in {"1", "true", "yes"}


def model_path() -> str:
    return os.getenv("ARTICLE_RISK_MODEL_PATH", "").strip()


@lru_cache(maxsize=1)
def _load(path: str):
    """토크나이저·모델·설정을 한 번만 읽어 프로세스에 캐시한다."""
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(path)
    model = AutoModelForSequenceClassification.from_pretrained(path)
    model.to("cpu")
    model.eval()
    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))

    config = {}
    config_file = Path(path) / "risk_config.json"
    if not config_file.is_file():
        try:  # Hugging Face 저장소 ID로 지정한 경우
            from huggingface_hub import hf_hub_download

            config_file = Path(hf_hub_download(path, "risk_config.json"))
        except Exception:
            logger.warning("risk_config.json 없음: threshold 기본값 사용")
    if config_file.is_file():
        config = json.loads(config_file.read_text(encoding="utf-8"))

    id2label = {int(k): str(v).upper() for k, v in model.config.id2label.items()}
    if "SUSPECT" not in id2label.values():
        raise ValueError("모델 라벨에 SUSPECT가 없습니다. 학습 라벨 매핑을 확인하세요.")
    suspect_index = next(i for i, name in id2label.items() if name == "SUSPECT")
    version = str(config.get("model_version") or Path(path).name or path)
    return tokenizer, model, suspect_index, config, version


def _threshold(config: dict) -> float:
    raw = os.getenv("ARTICLE_RISK_THRESHOLD", "").strip()
    try:
        value = float(raw) if raw else float(config.get("threshold", 0.5))
    except (TypeError, ValueError):
        value = 0.5
    return min(max(value, 0.0), 1.0)


def predict_scores(titles: list[str]) -> tuple[list[float], float, str]:
    """제목별 SUSPECT 점수(0~1), 판정 기준, 모델 버전을 돌려준다. 실패 시 예외."""
    path = model_path()
    if not path:
        raise ValueError("ARTICLE_RISK_MODEL_PATH가 비어 있습니다.")
    import torch

    with _lock:
        tokenizer, model, suspect_index, config, version = _load(path)
        scores: list[float] = []
        with torch.no_grad():
            for start in range(0, len(titles), BATCH_SIZE):
                batch = titles[start:start + BATCH_SIZE]
                encoded = tokenizer(
                    batch, truncation=True, max_length=MAX_LENGTH,
                    padding=True, return_tensors="pt",
                )
                probs = torch.softmax(model(**encoded).logits, dim=-1)
                scores.extend(probs[:, suspect_index].tolist())
    return scores, _threshold(config), version


def _not_evaluated(reason: str) -> dict:
    return {"status": "NOT_EVALUATED", "label": None, "score": None,
            "model_version": None, "reason": reason}


def annotate_sources(sources: list[dict]) -> list[dict]:
    """각 검색 결과에 risk_check를 붙인 새 리스트를 돌려준다.

    꺼져 있으면 입력을 그대로 돌려준다(필드 추가 없음).
    """
    if not enabled() or not sources:
        return sources
    output = [dict(s) for s in sources]
    titles = [clean_title(s.get("title", ""), s.get("source_org", "")) for s in output]
    try:
        scores, threshold, version = predict_scores(titles)
        if len(scores) != len(output):
            raise ValueError("분류 결과 개수가 입력과 다릅니다.")
    except Exception:
        logger.exception("기사 제목 위험 분류 실패; 미평가로 표시하고 계속 진행")
        for item in output:
            item["risk_check"] = _not_evaluated("MODEL_UNAVAILABLE")
        return output

    for item, title, score in zip(output, titles, scores):
        if not title:
            item["risk_check"] = _not_evaluated("EMPTY_TITLE")
            continue
        item["risk_check"] = {
            "status": "EVALUATED",
            "label": "SUSPECT" if score >= threshold else "NORMAL",
            # 보정되지 않은 모델 분류 점수. 진위 확률이 아니다.
            "score": round(float(score), 4),
            "threshold": threshold,
            "model_version": version,
        }
    return output


def summary(sources: list[dict]) -> dict:
    """화면 상단 요약용 집계."""
    checks = [s.get("risk_check") for s in sources if s.get("risk_check")]
    evaluated = [c for c in checks if c["status"] == "EVALUATED"]
    return {
        "enabled": enabled(),
        "evaluated": len(evaluated),
        "suspect": sum(1 for c in evaluated if c["label"] == "SUSPECT"),
        "not_evaluated": len(checks) - len(evaluated),
        "model_version": evaluated[0]["model_version"] if evaluated else None,
    }
