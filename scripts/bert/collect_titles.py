"""1단계: 뉴스룸과 같은 Google News RSS로 교통안전 기사 제목을 모은다.

여러 번 실행하면 기존 파일에 새 제목만 누적된다(같은 record_id는 건너뜀).
기사 본문은 읽지 않으며 제목·발행처·발행일·URL 메타데이터만 저장한다.

실행 (PowerShell, 저장소 루트):
    .\\.venv-bert\\Scripts\\python.exe scripts\\bert\\collect_titles.py
"""
import argparse
import time
from calendar import timegm
from collections import Counter
from datetime import datetime, timedelta, timezone

import feedparser
import requests

from common import RAW_CSV, read_rows, write_rows
from newsroom.article_risk_data import assign_duplicate_groups, clean_title, record_id
from newsroom.recommendation import NEWS_RSS

KST = timezone(timedelta(hours=9))

# 교통안전 주제 안에서 표현이 다양한 제목을 모으기 위한 검색어.
# 뉴스룸 search_sources()는 기본 검색어(site: 필터 등)가 좁아 학습 데이터 수집엔 맞지 않으므로
# 여기서는 검색어 하나만으로 RSS를 직접 받는다(검색어당 최대 약 100건).
# 낚시성 제목이 섞일 만한 사건·사고 검색어도 함께 둔다.
KEYWORDS = [
    "노인보호구역", "실버존", "고령 보행자", "어르신 교통사고", "노인 교통사고",
    "고령 운전자", "고령운전자 면허 반납", "보행자 사망", "보행자 교통사고",
    "횡단보도 사고", "무단횡단", "스쿨존", "어린이보호구역", "민식이법",
    "교통사고 충격", "교통사고 블랙박스", "역주행", "급발진", "음주운전",
    "뺑소니", "보행 안전", "과속 단속", "과속 카메라", "교통안전 대책",
    "사고다발지역", "전동킥보드 사고", "버스 사고", "택시 사고", "화물차 사고",
    "교통사고 사망자", "도로교통공단", "운전자 처벌", "교통 법규 위반",
]


def fetch_rss(keyword: str, days: int) -> list[dict]:
    """검색어 하나로 Google News RSS를 받아 기간 안의 항목만 돌려준다."""
    response = requests.get(
        NEWS_RSS,
        params={"q": f"{keyword} when:{days}d", "hl": "ko", "gl": "KR", "ceid": "KR:ko"},
        timeout=15, headers={"User-Agent": "elder-accident-newsroom/0.1"},
    )
    response.raise_for_status()
    parsed = feedparser.parse(response.content)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    items = []
    for entry in parsed.entries:
        link = str(entry.get("link", "")).strip()
        published = entry.get("published_parsed")
        if not link.startswith("https://") or not published:
            continue
        pub_dt = datetime.fromtimestamp(timegm(published), timezone.utc)
        if pub_dt < cutoff:
            continue
        items.append({
            "title": str(entry.get("title", ""))[:500],
            "source_org": str(entry.get("source", {}).get("title", ""))[:200],
            "source_url": link,
            "published_at": pub_dt.isoformat(),
        })
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=365, choices=[30, 90, 365])
    parser.add_argument("--sleep", type=float, default=2.0, help="요청 간 대기(초)")
    args = parser.parse_args()

    rows = read_rows(RAW_CSV)
    # 초기 버전이 뉴스룸 search_sources()로 모은 정책·보도자료 항목은 기사 제목이 아니라
    # 기관 웹페이지 이름(예: '교통사고통계', '> 보도자료 | 서울특별시')이 섞여 있어 제외한다.
    before = len(rows)
    rows = [r for r in rows if r.get("source_type") == "언론" and "|" not in r.get("query", "")]
    if before != len(rows):
        print(f"초기 수집분(정책·보도자료 등) {before - len(rows)}건 제외")
    known = {r["record_id"] for r in rows}
    collected_at = datetime.now(KST).isoformat(timespec="seconds")
    added, errors = 0, []

    for keyword in KEYWORDS:
        try:
            results = fetch_rss(keyword, args.days)
        except (requests.RequestException, ValueError) as exc:
            errors.append(f"{keyword}: {type(exc).__name__}")
            results = []
        for s in results:
            rid = record_id(s["title"], s["source_url"])
            if rid in known:
                continue
            known.add(rid)
            rows.append({
                "record_id": rid,
                "title": s["title"],
                "clean_title": clean_title(s["title"], s["source_org"]),
                "source_name": s["source_org"] or "발행처 미확인",
                "source_type": "언론",
                "source_url": s["source_url"],
                "published_at": s["published_at"],
                "collected_at": collected_at,
                "query": keyword,
            })
            added += 1
        print(f"검색어 '{keyword}' {len(results)}건 받음 · 누적 {len(rows)}건")
        time.sleep(args.sleep)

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
