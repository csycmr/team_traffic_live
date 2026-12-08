"""1단계: 뉴스룸과 같은 Google News RSS로 교통안전 기사 제목을 모은다.

여러 번 실행하면 기존 파일에 새 제목만 누적된다(같은 record_id는 건너뜀).
기사 본문은 읽지 않으며 제목·발행처·발행일·URL 메타데이터만 저장한다.

실행 (PowerShell, 저장소 루트):
    .\\.venv-bert\\Scripts\\python.exe scripts\\bert\\collect_titles.py
"""
import argparse
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

from common import RAW_CSV, read_rows, write_rows
from newsroom.article_risk_data import assign_duplicate_groups, clean_title, record_id
from newsroom.recommendation import CATEGORIES, search_sources

KST = timezone(timedelta(hours=9))

# 교통안전 주제 안에서 표현이 다양한 제목을 모으기 위한 검색어.
# 낚시성 제목이 섞일 만한 사건·사고 검색어도 함께 둔다.
KEYWORDS = [
    "", "노인보호구역", "실버존", "고령 보행자", "어르신 교통사고", "고령 운전자",
    "보행자 사망", "횡단보도 사고", "무단횡단", "스쿨존", "어린이보호구역",
    "교통사고 충격", "역주행", "급발진", "음주운전", "보행 안전", "과속 단속",
    "교통안전 대책", "사고다발지역", "전동킥보드 사고",
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=365, choices=[30, 90, 365])
    parser.add_argument("--sleep", type=float, default=2.0, help="요청 간 대기(초)")
    args = parser.parse_args()

    rows = read_rows(RAW_CSV)
    known = {r["record_id"] for r in rows}
    collected_at = datetime.now(KST).isoformat(timespec="seconds")
    added, errors = 0, []

    for keyword in KEYWORDS:
        for category in CATEGORIES:
            result = search_sources(args.days, [category], keyword)
            errors.extend(result["errors"])
            for s in result["sources"]:
                rid = record_id(s["title"], s["source_url"])
                if rid in known:
                    continue
                known.add(rid)
                rows.append({
                    "record_id": rid,
                    "title": s["title"],
                    "clean_title": clean_title(s["title"], s["source_org"]),
                    "source_name": s["source_org"],
                    "source_type": s["source_type"],
                    "source_url": s["source_url"],
                    "published_at": s["published_at"],
                    "collected_at": collected_at,
                    "query": f"{category}|{keyword}",
                })
                added += 1
            time.sleep(args.sleep)
        print(f"검색어 '{keyword or '(기본)'}' 완료 · 누적 {len(rows)}건")

    # 매번 전체를 다시 묶어야 새로 들어온 재전송 기사도 같은 그룹이 된다
    groups = assign_duplicate_groups([r["clean_title"] for r in rows])
    for r, g in zip(rows, groups):
        r["duplicate_group"] = g
    write_rows(RAW_CSV, rows)

    sizes = Counter(groups)
    print(f"\n새로 추가 {added}건 / 전체 {len(rows)}건 / 중복 그룹 {len(sizes)}개")
    print(f"2건 이상 묶인 그룹 {sum(1 for n in sizes.values() if n > 1)}개")
    if errors:
        print(f"검색 실패 {len(errors)}회 (예: {errors[0]})")
    print(f"저장: {RAW_CSV}")


if __name__ == "__main__":
    main()
