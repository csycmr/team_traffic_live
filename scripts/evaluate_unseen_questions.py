"""Evaluate new questions against the frozen policy retrieval implementation."""
import csv
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVALUATION_DIR = ROOT / "docs" / "evaluation"
sys.path.insert(0, str(ROOT))

from newsroom.rag import search_documents
from rescore_semantic_evaluation import coverage_map

# Held-out from the original 30 questions; not used to tune retrieval.
QUESTIONS = [
    ("경로당이 노인복지법상 노인복지시설이라면 그 주변 길도 보호 대상으로 검토할 수 있나요?", "LAW-001"),
    ("동네 주민들이 이용하는 도시공원 주변에도 어르신 보호구역을 둘 수 있나요?", "LAW-005"),
    ("생활체육시설 주변 도로에 고령자를 위한 보호 조치를 할 법적 근거가 있나요?", "LAW-002"),
    ("지방의회가 조례로 정한 노인 왕래 장소도 보호구역 후보가 될 수 있나요?", "LAW-003"),
    ("구역을 정하기 전에 차량 통행량과 주차 수요를 파악해야 하나요?", "RULE-001"),
    ("보호구역 후보지 주변의 신호기와 안전표지 설치 상태도 조사하나요?", "RULE-001"),
    ("시설 정문에서 400m 떨어진 도로를 보호구역으로 지정하려면 어떤 검토가 필요한가요?", "RULE-004"),
    ("출입문이 없는 장소는 보호구역 거리 산정의 기준을 어디로 잡나요?", "RULE-003"),
    ("보호구역을 정할 때 관할 경찰 기관과 논의해야 한다는 규정이 있나요?", "RULE-002"),
    ("이미 지정된 보호구역의 교통환경을 매년 살피고 그 결과를 관리에 반영하나요?", "LAW-004"),
    ("자연공원과 노인복지시설 주변 도로 모두 법정 지정 후보인가요?", "LAW-005 LAW-001"),
    ("보호구역의 거리 기준과 관할 경찰과의 협의 절차를 함께 알려주세요.", "RULE-003 RULE-002"),
    ("보호구역 지정 전 신호기 조사와 지정 이후 정기 실태조사를 구분해주세요.", "RULE-001 LAW-004"),
    ("생활체육시설의 지정 가능 여부와 주 출입문 기준 지정 범위를 알려주세요.", "LAW-002 RULE-003"),
    ("조례에 따른 지정 대상과 지정 전 주변 보행자 통행 조사 항목을 알려주세요.", "LAW-003 RULE-001"),
    ("보호구역 지정 범위와 지정 이후 조사 결과의 해제 반영 의무는 무엇인가요?", "RULE-003 LAW-004"),
    ("서울시 노인보호구역 표지판 한 개의 계약 가격은 얼마인가요?", ""),
    ("노인보호구역의 모든 과속단속 장비는 몇 년마다 의무 교체하나요?", ""),
    ("보호구역을 지정하면 국비 지원 비율은 반드시 몇 퍼센트인가요?", ""),
    ("노인보호구역 내 교통사고 보험료 할인율은 얼마인가요?", ""),
]


def main():
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    coverage = coverage_map()
    rows = []
    for flag, mode in (("0", "tfidf"), ("1", "hybrid")):
        os.environ["SEMANTIC_SEARCH_ENABLED"] = flag
        warm = search_documents(QUESTIONS[0][0])
        if flag == "1" and not any("semantic_score" in item for item in warm):
            raise RuntimeError("Semantic model unavailable")
        batch = []
        for number, (question, expected) in enumerate(QUESTIONS, 1):
            durations = []
            for _ in range(5):
                start = time.perf_counter()
                docs = search_documents(question)
                durations.append((time.perf_counter() - start) * 1000)
                if flag == "1" and docs and not all("semantic_score" in item for item in docs):
                    raise RuntimeError(f"Semantic fallback: question {number}")
            ids = [doc["id"] for doc in docs]
            targets = set(expected.split())
            matched = {
                target for target in targets
                if any(item in coverage.get(target, {target}) for item in ids)
            }
            batch.append({
                "mode": mode,
                "number": number,
                "question": question,
                "expected": expected,
                "retrieved": " ".join(ids),
                "any_hit": int(bool(matched)) if targets else "",
                "all_hit": int(matched == targets) if targets else "",
                "first_correct_rank": next(
                    (i for i, item in enumerate(ids, 1)
                     if any(item in coverage.get(target, {target}) for target in targets)),
                    "",
                ),
                "missing": " ".join(sorted(targets - matched)),
                "unsupported_hits": int(bool(ids)) if not targets else "",
                "median_ms": round(statistics.median(durations), 3),
            })
        rows.extend(batch)
        supported = [row for row in batch if row["expected"]]
        unsupported = [row for row in batch if not row["expected"]]
        print(
            mode,
            "any:", sum(row["any_hit"] for row in supported), "/", len(supported),
            "all:", sum(row["all_hit"] for row in supported), "/", len(supported),
            "rank1:", sum(row["first_correct_rank"] == 1 for row in supported),
            "unsupported_hits:", sum(row["unsupported_hits"] for row in unsupported), "/", len(unsupported),
            "median_ms:", statistics.median(row["median_ms"] for row in batch),
        )
    destination = EVALUATION_DIR / "semantic_evaluation_unseen.csv"
    with destination.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(destination)


if __name__ == "__main__":
    main()
