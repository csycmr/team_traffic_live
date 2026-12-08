"""data 폴더의 모든 CSV를 기사거리 탐색 대상으로 만드는 카탈로그.

전체 파일 목록은 항상 AI 입력에 포함하되, 행 데이터는 주제·지역·연도에 맞는
최대 8개 파일만 읽는다. 서로 다른 기준의 자료를 무작정 합치지 않기 위해
검증 상태, 중복 판본, 사용 제한을 함께 제공한다.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from newsroom.semantic import semantic_scores, hybrid_scores

from newsroom.paths import processed_data_dir


RULES = {
    "01": ("사고", "고령보행자", "자치구", "인구", "사망", "사고율"),
    "02": ("사고상세", "동대문구", "도봉구", "법규위반", "기상", "도로형태"),
    "03": ("사고다발지역", "핫스팟", "사망", "좌표", "자치구"),
    "04": ("노인보호구역", "지정연도", "시설", "명단", "자치구"),
    "05": ("노인보호구역", "경계", "CCTV", "제한속도", "시설", "지도"),
    "06": ("사고다발지역", "노인보호구역", "중첩", "거리", "공간분석"),
    "07": ("사고다발지역", "노인보호구역", "500m", "거리", "공간분석"),
    "09": ("어린이보호구역", "지도", "CCTV", "시설", "자치구"),
    "10": ("어린이", "보행사고", "어린이보호구역", "사망", "부상"),
    "11": ("서울", "연령별인구", "주민등록인구", "어린이", "고령"),
    "12": ("어린이보호구역", "시설유형", "경찰청", "지정현황"),
    "13": ("OECD", "국제비교", "고령자", "보행사망", "순위"),
    "14": ("서울시예산", "예산", "정책", "사업", "증감"),
    "15": ("전국", "서울", "교통사고", "추이", "시군구"),
    "16": ("경찰청", "교통사고", "2024", "2025", "전년비교"),
    "17": ("전국", "교통사망", "65세이상", "보행", "비중"),
    "18": ("전국", "65세이상", "주민등록인구", "고령인구"),
    "19": ("시도", "월별인구", "65세이상", "주민등록인구"),
    "20": ("어린이보호구역", "무인단속카메라", "설치전후", "보행사고", "선례"),
    "21": ("어린이보호구역", "2025", "시설명", "지정연도", "자치구"),
    "22": ("어린이보호구역", "2026", "시설명", "지정연도", "자치구"),
    "23": ("노인보호구역", "신규지정", "행정문서", "사고조사", "시설개선"),
    "24": ("노인보호구역", "도로구간", "연장", "시점", "종점"),
    "25": ("어린이보호구역", "노인보호구역", "연도별", "고령인구", "비교"),
    "26": ("어린이인구", "고령인구", "인구변화", "KOSIS", "비교"),
    "27": ("도보이동", "연령대", "계절표본", "보행량", "이동량"),
    "28": ("도보이동", "고령층", "자치구", "계절표본", "이동량"),
    "29": ("도보이동", "노인보호구역", "고령층", "자치구", "격차"),
    "30": ("노인보호구역", "안전시설", "명단대조", "CCTV", "제한속도"),
    "31": ("무인단속카메라", "과속", "신호", "불법주정차", "보호구역", "자치구"),
    "32": ("무인단속카메라", "노인보호구역", "어린이보호구역", "자치구", "격차"),
    "33": ("노인보호구역", "시설유형", "잠정분류", "경로당", "복지관"),
    "34": ("노인복지시설", "보호구역", "시설유형", "잠정분류", "지정현황"),
    "REVIEW": ("노인보호구역", "명단", "API", "대조", "검수"),
}

PRIORITY = {"01", "03", "04", "06", "14", "17", "20", "23", "25", "26", "29", "32"}
DISTRICT_COLUMNS = ("자치구명", "자치구", "시군구명", "signguNm", "시군구")
YEAR_COLUMNS = ("사고연도", "연도", "기준시점", "기준연월", "기준일", "지정연도", "자료ID연도")
OMIT_FIELDS = {
    "다발지역폴리곤", "경계WKT", "원문행", "PDF쪽_텍스트행", "phoneNumber",
    "경도", "위도", "longitude", "latitude", "lnmadr", "rdnmadr",
}


def _key(filename: str) -> str:
    match = re.match(r"(\d{2})_", filename)
    return match.group(1) if match else "REVIEW"


def _dataset_id(filename: str) -> str:
    if filename.startswith("13_OECD_고령지표"):
        return "D-13-WIDE"
    if filename.startswith("13_OECD_정제"):
        return "D-13-LONG"
    if filename.startswith("15_TAAS"):
        return "D-15-DETAIL"
    if filename.startswith("15_전국서울"):
        return "D-15-TREND"
    key = _key(filename)
    return f"D-{key}" if key != "REVIEW" else "D-REVIEW-MATCH"


def _status(key: str) -> str:
    if key in {"33", "34"}:
        return "PROVISIONAL"
    if key in {"27", "28", "29", "30", "31", "32", "REVIEW"}:
        return "EXPLORATORY"
    return "CHECKED"


def _limitations(key: str) -> list[str]:
    if key in {"27", "28", "29"}:
        return ["2025년 1·4·7·10월 계절 표본이며 고유 이용자 수나 도로별 노출량이 아닙니다."]
    if key in {"30", "31", "32"}:
        return ["공개 명단·관리번호 기록으로 실제 장비 대수나 설치율과 다를 수 있습니다."]
    if key in {"33", "34"}:
        return ["시설명·주소에 따른 잠정 분류이며 공식 지정률로 사용할 수 없습니다."]
    if key == "02":
        return ["동대문구·도봉구 사고 상세에 한정된 자료입니다."]
    if key == "06" or key == "07":
        return ["사고다발지역 폴리곤·거리 분석이며 개별 사고 전체의 비율이 아닙니다."]
    if key == "13":
        return ["국가·연도별 수록 범위가 달라 같은 판본·지표끼리 비교해야 합니다."]
    if key == "14":
        return ["예산서 편성액이며 실제 집행액이나 사업 효과가 아닙니다."]
    if key == "20":
        return ["설치 전후 비교만으로 카메라의 인과 효과를 단정할 수 없습니다."]
    return ["열 이름의 연도·지역·단위와 원자료 출처를 확인한 범위에서 사용합니다."]


@lru_cache(maxsize=1)
def catalog() -> list[dict]:
    """모든 CSV의 가벼운 메타데이터. 파일 추가 시 자동으로 카탈로그에 들어간다."""
    items = []
    for path in sorted(processed_data_dir().glob("*.csv")):
        key = _key(path.name)
        columns = pd.read_csv(path, encoding="utf-8-sig", nrows=0).columns.astype(str).tolist()
        items.append({
            "id": _dataset_id(path.name),
            "filename": path.name,
            "title": path.stem.replace("_", " "),
            "status": _status(key),
            "topics": list(RULES.get(key, ("교통안전", "검수"))),
            "key_fields": [column for column in columns if column not in OMIT_FIELDS][:10],
            "limitations": _limitations(key),
            "duplicate_group": "OECD-13" if key == "13" else "TRAFFIC-15" if key == "15" else None,
            "priority": key in PRIORITY,
            "size_bytes": path.stat().st_size,
        })
    return items


def _terms(text: str) -> set[str]:
    return {
        token for token in re.findall(r"[가-힣A-Za-z0-9]+", text.lower())
        if len(token) >= 2
    }


def select_catalog(keyword: str, memo: str, district: str, year: int, limit: int = 8) -> list[dict]:
    """취재 입력과 가까운 데이터셋 5~8개를 고르고 중복 판본은 하나만 우선한다."""
    query = f"고령 보행자 노인보호구역 교통안전 {keyword} {memo} {district} {year}"
    terms = _terms(query)
    ranked = []
    for item in catalog():
        searchable = " ".join([item["filename"], *item["topics"], *item["key_fields"]]).lower()
        matches = sum(1 for term in terms if term in searchable)
        score = matches * 6 + (4 if item["priority"] else 0)
        if district != "서울 전체" and district in searchable:
            score += 5
        if str(year) in searchable:
            score += 2
        ranked.append((score, item["size_bytes"] < 2_000_000, item))
    lexical_ranked = sorted(ranked, key=lambda row: (row[0], row[1], row[2]["filename"]), reverse=True)
    semantic = semantic_scores(query, [" ".join([item["filename"], *item["topics"], *item["key_fields"]]) for _, _, item in ranked])
    fused = hybrid_scores([row[0] for row in ranked], semantic)
    if fused is not None:
        ranked = [(fused[i], row[1], row[2]) for i, row in enumerate(ranked)]
    ranked.sort(key=lambda row: (row[0], row[1], row[2]["filename"]), reverse=True)

    # Reserve one directly matching source per explicit reporting topic.
    focus_terms = sorted(_terms(f"{keyword} {memo}") - {"서울", "자치구별", "비교", "격차", "현황", "분석", "설치", "교통안전", "시설"})
    core = []
    if fused is not None:
        for term in focus_terms:
            matches = [row for row in lexical_ranked if term in " ".join(
                [row[2]["filename"], *row[2]["topics"]]
            ).lower()]
            if matches:
                core.append(matches[0])
        core = list({row[2]["filename"]: row for row in core}.values())
        core = core[:max(2, min(int(limit), 8) // 2)]
    selected, duplicate_groups, seen = [], set(), set()
    for _, _, item in core + ranked:
        if item["filename"] in seen:
            continue
        seen.add(item["filename"])
        group = item["duplicate_group"]
        if group and group in duplicate_groups:
            continue
        selected.append(item)
        if group:
            duplicate_groups.add(group)
        if len(selected) >= max(5, min(int(limit), 8)):
            break
    return selected


def _json_value(value):
    if pd.isna(value):
        return None
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float):
        return round(value, 4)
    return str(value)[:160] if not isinstance(value, (int, bool)) else value


def _matching_rows(frame: pd.DataFrame, district: str, year: int) -> tuple[pd.DataFrame, list[str]]:
    rows = frame
    filters = []
    if district != "서울 전체":
        for column in DISTRICT_COLUMNS:
            if column in frame and frame[column].astype(str).eq(district).any():
                rows = rows[rows[column].astype(str).eq(district)]
                filters.append(f"{column}={district}")
                break
    for column in YEAR_COLUMNS:
        if column in rows:
            values = rows[column].astype(str)
            mask = values.eq(str(year)) | values.str.startswith(f"{year}-")
            if mask.any():
                rows = rows[mask]
                filters.append(f"{column}={year}")
                break
    return rows, filters


def dataset_preview(item: dict, district: str, year: int) -> dict:
    path = processed_data_dir() / item["filename"]
    frame = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    rows, filters = _matching_rows(frame, district, year)
    scope_notes = []
    if not any(note.split("=")[0] in YEAR_COLUMNS for note in filters):
        scope_notes.append(f"요청 연도 {year} 일치 미확인: 비교·참고 자료로만 사용합니다.")
    if district != "서울 전체" and not any(note.split("=")[0] in DISTRICT_COLUMNS for note in filters):
        scope_notes.append(f"요청 지역 {district} 일치 미확인: 지역 수치로 단정하지 않습니다.")
    fields = [column for column in item["key_fields"] if column in rows][:8]
    records = [
        {column: _json_value(value) for column, value in record.items()}
        for record in rows[fields].head(3).to_dict(orient="records")
    ] if fields else []
    return {
        **{key: item[key] for key in (
            "id", "filename", "title", "status", "topics", "key_fields", "limitations", "duplicate_group"
        )},
        "limitations": [*item["limitations"], *scope_notes],
        "total_rows": int(len(frame)),
        "matched_rows": int(len(rows)),
        "record_scope": " · ".join(filters) if filters else "자료 전체",
        "sample_records": records,
        "sample_rule": "대표 기록은 표본 행이며 전체 합계·평균으로 해석하지 않습니다.",
    }


def catalog_reporting_pack(keyword: str, memo: str, district: str, year: int) -> dict:
    selected = select_catalog(keyword, memo, district, year)
    previews = [dataset_preview(item, district, year) for item in selected]
    findings = []
    for item in previews:
        findings.append({
            "id": f"F-{item['id']}",
            "status": item["status"],
            "finding": (
                f"{item['filename']}: 전체 {item['total_rows']:,}행 중 "
                f"분석 범위({item['record_scope']}) {item['matched_rows']:,}행을 확인했다."
            ),
            "source": item["filename"],
            "records": item["sample_records"],
            "limitations": [*item["limitations"], item["sample_rule"]],
        })
    return {
        "catalog_count": len(catalog()),
        "catalog_overview": [
            {key: item[key] for key in ("id", "filename", "status", "topics", "duplicate_group")}
            for item in catalog()
        ],
        "selected_datasets": previews,
        "findings": findings,
    }
