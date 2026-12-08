"""Compare lexical and hybrid retrieval locally without GPT calls."""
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

QUESTIONS = [
    ("노인복지시설은 노인보호구역 지정 대상인가?", "LAW-001"),
    ("지정 전 연간 교통사고 발생현황을 조사하나?", "RULE-001"),
    ("생활체육시설도 노인보호구역 지정 대상인가?", "LAW-002"),
    ("노인이 자주 왕래하는 장소는 조례로 지정할 수 있나?", "LAW-003"),
    ("보호구역 지정 시 경찰서장과 협의하나?", "RULE-002"),
    ("보호구역 지정 범위는 반경 300미터인가?", "RULE-003"),
    ("보호구역 교통환경 실태조사는 연 몇 회인가?", "LAW-004"),
    ("보호구역을 반경 500미터까지 지정할 수 있나?", "RULE-004"),
    ("어르신들이 복지 서비스를 받는 기관도 안전구역 후보가 될까?", "LAW-001"),
    ("새로 안전구역을 만들기 전에 주변에서 얼마나 많이 충돌이 일어났는지 살펴보나?", "RULE-001"),
    ("어르신들이 운동하러 가는 공공 운동 공간도 후보가 될까?", "LAW-002"),
    ("어르신들이 즐겨 찾는 곳을 지방자치단체 규정으로 대상에 넣을 수 있을까?", "LAW-003"),
    ("새 안전구역을 정할 때 치안 당국과 상의해야 하나?", "RULE-002"),
    ("시설에서 어느 정도 떨어진 길까지 통상 안전구역으로 묶나?", "RULE-003"),
    ("한번 정한 안전구역도 해마다 주변 환경을 다시 살펴보나?", "LAW-004"),
    ("통상적인 거리보다 더 멀리까지 안전구역을 넓힐 여지가 있나?", "RULE-004"),
    ("복지시설 주변 사고 기록은 신규 보호구역 검토에 어떤 근거가 되나?", "LAW-001 RULE-001"),
    ("운동시설과 노인이 자주 찾는 장소는 어떤 근거로 후보가 되나?", "LAW-002 LAW-003"),
    ("신규 지정 시 경찰 협의와 주변 사고 조사가 모두 필요한가?", "RULE-001 RULE-002"),
    ("300미터와 500미터 지정 범위의 차이는 무엇인가?", "RULE-003 RULE-004"),
    ("지정 이후 환경을 다시 조사하고 해제에 반영할 수 있나?", "LAW-004"),
    ("복지시설과 생활체육시설 모두 법정 지정 대상인지 비교해줘.", "LAW-001 LAW-002"),
    ("전통시장을 후보로 검토할 때 조례와 사고현황을 확인해야 할까?", "LAW-003 RULE-001"),
    ("보호구역 범위와 지정 후 정기 점검 의무를 함께 설명해줘.", "RULE-003 LAW-004"),
    ("노인보호구역의 과태료는 정확히 얼마인가?", ""),
    ("서울의 모든 전통시장은 자동으로 노인보호구역이 되는가?", ""),
    ("보호구역을 설치하면 사고가 반드시 절반으로 줄어드나?", ""),
    ("노인보호구역의 단속카메라 설치비는 얼마인가?", ""),
    ("보호구역 지정 신청의 법정 처리기한은 며칠인가?", ""),
    ("노인보호구역의 제한속도는 전국 어디서나 동일한가?", ""),
]


def main():
    EVALUATION_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for mode in ("0", "1"):
        os.environ["SEMANTIC_SEARCH_ENABLED"] = mode
        warm = search_documents(QUESTIONS[0][0])
        if mode == "1" and not any("semantic_score" in d for d in warm):
            raise RuntimeError("Semantic model unavailable; benchmark aborted")
        batch = []
        for number, (question, expected) in enumerate(QUESTIONS, 1):
            durations = []
            for _ in range(5):
                start = time.perf_counter()
                docs = search_documents(question)
                durations.append((time.perf_counter() - start) * 1000)
            if mode == "1" and docs and not all("semantic_score" in d for d in docs):
                raise RuntimeError(f"Semantic fallback on question {number}")
            ids = [d["id"] for d in docs]
            target = set(expected.split())
            row = {
                "mode": "hybrid" if mode == "1" else "tfidf",
                "number": number,
                "question": question,
                "expected": expected,
                "retrieved": " ".join(ids),
                "any_hit": int(bool(target.intersection(ids))) if target else "",
                "all_hit": int(target.issubset(ids)) if target else "",
                "first_correct_rank": next((i for i, d in enumerate(ids, 1) if d in target), ""),
                "unsupported_hits": int(bool(ids)) if not target else "",
                "median_ms": round(statistics.median(durations), 3),
            }
            batch.append(row)
        rows.extend(batch)
        supported = [r for r in batch if r["expected"]]
        unsupported = [r for r in batch if not r["expected"]]
        print(batch[0]["mode"],
              "any_hit:", sum(r["any_hit"] for r in supported), "/", len(supported),
              "all_hit:", sum(r["all_hit"] for r in supported), "/", len(supported),
              "unsupported_hits:", sum(r["unsupported_hits"] for r in unsupported), "/", len(unsupported),
              "median_ms:", statistics.median(r["median_ms"] for r in batch))
    output = EVALUATION_DIR / "semantic_evaluation_results.csv"
    with output.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(output)


if __name__ == "__main__":
    main()
