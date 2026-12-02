"""기사 본문 안의 사진 배치 표시 [[사진:번호]] 처리.

표시는 기사 원고(articles.content)에 그대로 저장되고,
- 워크스페이스 미리보기에서는 실제 사진으로 보여 주며
- 자동 사실 검수와 외부 공개 본문에서는 빼고 다룬다.
"""
from __future__ import annotations

import re

MARKER = re.compile(r"\[\[사진:(\d{1,18})\]\]")
CHART_MARKER = re.compile(r"\[\[차트:([a-z0-9-]{3,80})\]\]")
# 표시만 있는 줄(화면의 '사진 넣기'가 만드는 형태)은 줄째 지운다.
_MARKER_LINE = re.compile(r"^[ \t]*\[\[사진:\d{1,18}\]\][ \t]*(?:\r?\n|$)", re.MULTILINE)
# 문장 중간에 손으로 넣은 표시는 표시만 지우고 앞뒤 공백을 하나로 합친다.
_MARKER_INLINE = re.compile(r"[ \t]*\[\[사진:\d{1,18}\]\]([ \t]*)")
_CHART_LINE = re.compile(r"^[ \t]*\[\[차트:[a-z0-9-]{3,80}\]\][ \t]*(?:\r?\n|$)", re.MULTILINE)
_CHART_INLINE = re.compile(r"[ \t]*\[\[차트:[a-z0-9-]{3,80}\]\]([ \t]*)")
_BLANKS = re.compile(r"\n{3,}")


def marker(asset_id: int) -> str:
    return f"[[사진:{int(asset_id)}]]"


def marker_ids(content: str | None) -> list[int]:
    """본문에 나온 순서대로, 중복 없이 사진 번호를 돌려준다."""
    seen: list[int] = []
    for match in MARKER.finditer(content or ""):
        asset_id = int(match.group(1))
        if asset_id not in seen:
            seen.append(asset_id)
    return seen


def chart_ids(content: str | None) -> list[str]:
    """본문에 나온 순서대로, 중복 없이 차트 ID를 돌려준다."""
    seen: list[str] = []
    for match in CHART_MARKER.finditer(content or ""):
        chart_id = match.group(1)
        if chart_id not in seen:
            seen.append(chart_id)
    return seen


def strip_markers(content: str | None) -> str:
    """사진 표시를 지우고, 그 때문에 생긴 빈 줄 뭉치를 정리한다."""
    if not content:
        return content or ""
    cleaned = _MARKER_LINE.sub("", content)
    cleaned = _CHART_LINE.sub("", cleaned)
    cleaned = _MARKER_INLINE.sub(lambda m: " " if m.group(1) else "", cleaned)
    cleaned = _CHART_INLINE.sub(lambda m: " " if m.group(1) else "", cleaned)
    return _BLANKS.sub("\n\n", cleaned).strip()
