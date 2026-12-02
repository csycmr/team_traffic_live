import importlib.util
import io
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "import_media_photos", ROOT / "scripts" / "import_media_photos.py"
)
imp = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = imp  # dataclass가 모듈을 찾을 수 있게 등록
spec.loader.exec_module(imp)

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"1" * 20

INFO = """관악노인종합복지관 인근 노인보호구역
[출처] '노인보호구역' 어디일까?
[원본링크] https://mediahub.seoul.go.kr/archives/2008080?utm_source=chatgpt.com
[작성자] 시민기자 최윤정

노인보호구역 안내 표지판
[출처] 기사 A
[원본링크] httpsmediahub.seoul.go.krarchives1
[작성자] 기자 A

노인보호구역 안내 표지판
[출처] 기사 B
[원본링크] https://mediahub.seoul.go.kr/archives/2
[작성자] 기자 B

사진 없는 항목
[출처] 기사 C

차도와 도보를 분리했다.
[출처] 기사 D
"""


def make_zip(files: dict[str, bytes]) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer


def load(tmp_path, files):
    path = tmp_path / "photos.zip"
    path.write_bytes(make_zip(files).getvalue())
    text, images = imp.read_source(path)
    return imp.match_photos(imp.parse_info(text), images)


def test_clean_url_strips_tracking_and_rejects_broken():
    assert imp.clean_url("https://a.kr/x?utm_source=chatgpt.com") == "https://a.kr/x"
    assert imp.clean_url("https://a.kr/x?id=1&utm_source=z") == "https://a.kr/x?id=1"
    assert imp.clean_url("httpsa.krx") is None


def test_matching_duplicates_existing_rows_and_warnings(tmp_path):
    photos, warnings = load(tmp_path, {
        "info.txt": INFO.encode("utf-8"),
        "관악노인종합복지관 인근 노인보호구역.png": PNG,
        "노인보호구역 안내 표지판 (2).jpg": JPEG + b"b",
        "노인보호구역 안내 표지판.jpg": JPEG + b"a",
        "설명없음.jpg": JPEG + b"c",
        "차도와 도보를 분리했다.jpg": JPEG + b"d",
    })
    assert [p.filename for p in photos] == [
        "관악노인종합복지관 인근 노인보호구역.png",
        "노인보호구역 안내 표지판.jpg",
        "노인보호구역 안내 표지판 (2).jpg",
        "차도와 도보를 분리했다.jpg",  # 캡션 끝 마침표는 파일 이름에 없음
    ]
    assert photos[3].entry.caption == "차도와 도보를 분리했다."
    assert photos[0].existing_title == "관악노인종합복지관 인근 노인보호구역"
    assert photos[0].mime == "image/png"
    assert photos[1].entry.article == "기사 A"
    assert photos[2].entry.article == "기사 B"
    assert photos[1].key.startswith("photos/import/") and photos[1].key.endswith(".jpg")
    assert any("사진 파일 없음" in w and "사진 없는 항목" in w for w in warnings)
    assert any("설명 없는 사진" in w for w in warnings)
    assert any("링크 형식이 깨져" in w for w in warnings)


def test_build_sql_inserts_new_and_updates_existing(tmp_path):
    photos, _ = load(tmp_path, {
        "info.txt": INFO.encode("utf-8"),
        "관악노인종합복지관 인근 노인보호구역.png": PNG,
        "노인보호구역 안내 표지판.jpg": JPEG + b"a",
        "노인보호구역 안내 표지판 (2).jpg": JPEG + b"b",
    })
    sql = imp.build_sql(photos)
    assert sql.count("UNION ALL") == 1  # 새 행 2건
    assert "AS `sha256`" in sql and "WHERE NOT EXISTS" in sql
    assert "utm_source" not in sql
    assert "'''노인보호구역'' 어디일까?'" in sql  # 작은따옴표 이스케이프
    assert "WHERE title = '관악노인종합복지관 인근 노인보호구역' AND image_path IS NULL" in sql
    assert "caption = COALESCE(caption," in sql  # 기존 메타데이터는 덮어쓰지 않음
    assert "이용 허가 여부 미확인" in sql


def test_cp949_zip_names_are_decoded(tmp_path):
    name = "노인보호구역 노면 표시.jpg"
    # Windows 기본 압축처럼 UTF-8 플래그 없이 CP949 바이트로 이름을 저장한다.
    raw_name = name.encode("cp949")
    placeholder = b"x" * (len(raw_name) - 4) + b".jpg"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(placeholder.decode("ascii"), JPEG)
        archive.writestr("info.txt", "노인보호구역 노면 표시\n[작성자] A\n".encode("cp949"))
    path = tmp_path / "w.zip"
    path.write_bytes(buffer.getvalue().replace(placeholder, raw_name))
    text, images = imp.read_source(path)
    photos, warnings = imp.match_photos(imp.parse_info(text), images)
    assert [p.filename for p in photos] == [name]
