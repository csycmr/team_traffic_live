from newsroom.photo_markers import marker, marker_ids, strip_markers


def test_marker_ids_in_order_without_duplicates():
    body = "첫 문단\n\n[[사진:12]]\n\n둘째 [[사진:3]] 문단\n\n[[사진:12]]"
    assert marker_ids(body) == [12, 3]
    assert marker_ids("") == [] and marker_ids(None) == []
    assert marker(7) == "[[사진:7]]"


def test_strip_markers_removes_lines_and_inline_marks():
    body = "첫 문단\n\n[[사진:12]]\n\n둘째 [[사진:3]] 문단\n\n  [[사진:4]]  \n마지막"
    assert strip_markers(body) == "첫 문단\n\n둘째 문단\n\n마지막"
    assert strip_markers("[[사진:1]]\n본문") == "본문"
    assert strip_markers("본문[[사진:1]]") == "본문"
    assert strip_markers(None) == ""


def test_strip_keeps_numbers_for_fact_check():
    body = "고령 보행자 사고는 120건이다.\n\n[[사진:5]]\n\n1만 명당 3.2건"
    assert strip_markers(body) == "고령 보행자 사고는 120건이다.\n\n1만 명당 3.2건"


def test_board_excerpt_skips_photo_markers():
    import importlib.util, sys, types
    # excerpt는 순수 함수다. SQLAlchemy가 없는 환경에서만 빈 가짜 모듈을 넣어 불러온다.
    if importlib.util.find_spec("sqlalchemy") is None:
        fake = types.ModuleType("sqlalchemy"); fake.text = lambda value: value
        engine = types.ModuleType("sqlalchemy.engine"); engine.Engine = object
        sys.modules.setdefault("sqlalchemy", fake); sys.modules.setdefault("sqlalchemy.engine", engine)
    from pathlib import Path
    spec = importlib.util.spec_from_file_location(
        "publication_for_test", Path(__file__).resolve().parents[1] / "newsroom" / "publication.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    body = "[[사진:3]]\n\n서울 동대문구의   고령 보행자 사고는\n120건이다.\n\n둘째 문단"
    assert module.excerpt(body) == "서울 동대문구의 고령 보행자 사고는 120건이다."
    assert module.excerpt("가" * 200, limit=10) == "가" * 10 + "…"
    assert module.excerpt(None) == ""


def test_public_list_sql_avoids_mysql_reserved_alias():
    # 운영 사고 재발 방지: MySQL 8 예약어(LEAD 등)를 별칭으로 쓰지 않는다.
    import re
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1] / "newsroom" / "publication.py").read_text(encoding="utf-8")
    aliases = {a.lower() for a in re.findall(r"\bAS\s+([A-Za-z_]+)", source)}
    assert not aliases & {"lead", "lag", "rank", "row_number", "groups", "window", "over"}
