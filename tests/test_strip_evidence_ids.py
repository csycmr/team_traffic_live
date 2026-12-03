import pytest

from newsroom.article_draft import strip_evidence_ids


@pytest.mark.parametrize("before, after", [
    ("노인보호구역은 195곳이다 (F-ZONE-TREND).", "노인보호구역은 195곳이다."),
    ("수치(F-D-13-WIDE, D-01)가 보여준다.", "수치가 보여준다."),
    ("인구가 늘었다[F-POPULATION-CHANGE].", "인구가 늘었다."),
    ("격차가 있다 (근거: F-WALKING-GAP).", "격차가 있다."),
])
def test_removes_internal_evidence_ids(before, after):
    assert strip_evidence_ids(before) == after


@pytest.mark.parametrize("text", [
    "[[차트:zone-trend]]",
    "[[사진:12]]",
    "선거까지 D-30 남았다 (서울시 발표).",
    "[추가 취재 필요: 지정 사유 확인]",
])
def test_keeps_other_markers(text):
    assert strip_evidence_ids(text) == text
