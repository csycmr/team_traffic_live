"""사진 zip(또는 폴더)을 비공개 사진 라이브러리에 일괄 등록한다.

Railway MySQL은 외부 접속이 막혀 있으므로 이 스크립트는 DB에 직접 붙지 않는다.
1. 사진 원본은 Railway Bucket에 올린다(--upload).
2. 메타데이터는 Railway 웹 Query에 붙여 넣을 SQL 파일로 만든다.

사용법
    # 점검만: 사진·설명 대조 결과와 SQL 미리보기(아무것도 올리지 않음)
    python scripts/import_media_photos.py 사진.zip

    # 업로드: flask 서비스의 MEDIA_STORAGE_* 변수로 Bucket에 올리고 SQL 파일 생성
    railway run --service flask python scripts/import_media_photos.py 사진.zip --upload

설명 파일(.txt) 형식: 사진마다 빈 줄로 구분된 블록
    <캡션 = 파일 이름(확장자 제외)>
    [출처] <기사 제목>
    [원본링크] <URL>
    [작성자] <이름>

같은 캡션이 여러 번 나오면 "캡션.jpg", "캡션 (2).jpg" 순서로 짝짓는다.
다시 실행해도 안전하다: Bucket 키는 파일 SHA-256으로 정해지고,
SQL은 같은 sha256 행이 이미 있으면 넣지 않는다.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import unicodedata
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_NAME = "서울시 미디어허브"
RIGHTS_STATUS = "이용 허가 여부 미확인"
UPLOADED_BY = "일괄 등록(import_media_photos)"
KEY_PREFIX = "photos/import"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".webp"}

# 이미 메타데이터만 등록돼 있던 행(media_assets.title) → 붙일 사진 캡션.
# 이 행들은 새로 만들지 않고 파일 정보만 채운다(비어 있는 메타데이터만 보충).
EXISTING_ROWS = {
    "성대전통시장 주변 노인보호구역":
        "전통시장 주변 도로로는 전국 최초로 성대전통시장이 노인보호구역으로 지정됐다.",
    "관악노인종합복지관 인근 노인보호구역":
        "관악노인종합복지관 인근 노인보호구역",
    "노인보호구역 내 과속 단속 카메라":
        "노인보호구역 내 과속 단속 카메라",
}

KEYWORD_RULES = (
    ("노인보호구역", ("노인보호구역", "노인", "실버존", "경로당")),
    ("어린이보호구역", ("어린이", "초등학교", "옐로우 카펫", "휴교일")),
    ("장애인보호구역", ("장애인",)),
    ("전통시장", ("전통시장",)),
)


@dataclass
class Entry:
    caption: str
    article: str | None = None
    url: str | None = None
    author: str | None = None


@dataclass
class Photo:
    entry: Entry
    filename: str
    data: bytes = field(repr=False)
    mime: str = ""
    ext: str = ""
    sha256: str = ""
    existing_title: str | None = None

    @property
    def key(self) -> str:
        return f"{KEY_PREFIX}/{self.sha256}.{self.ext}"

    @property
    def keywords(self) -> str:
        # 기사 제목은 여러 보호구역을 함께 다뤄 부정확하므로 사진 캡션만 본다.
        text = self.entry.caption
        found = [label for label, words in KEYWORD_RULES if any(w in text for w in words)]
        return ", ".join((found or ["보호구역"]) + [SOURCE_NAME])


def nfc(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def clean_url(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if not re.match(r"^https?://", url):
        return None  # 깨진 링크는 저장하지 않는다(점검 결과에 경고로 표시)
    url = re.sub(r"[?&]utm_[^=&]+=[^&]*", "", url)
    return url.rstrip("?&")


def parse_info(text: str) -> list[Entry]:
    entries = []
    for block in re.split(r"\n\s*\n", text.replace("\r\n", "\n").strip()):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        entry = Entry(caption=nfc(lines[0]))
        for line in lines[1:]:
            match = re.match(r"^\[(출처|원본링크|작성자)\]\s*(.*)$", line)
            if not match:
                continue
            label, value = match.group(1), nfc(match.group(2))
            if label == "출처":
                entry.article = value or None
            elif label == "원본링크":
                entry.url = value or None
            else:
                entry.author = value or None
        entries.append(entry)
    return entries


def sniff(data: bytes):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg", "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png", "png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif", "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp", "webp"
    return None


def read_source(path: Path) -> tuple[str, dict[str, bytes]]:
    """(설명 txt 내용, {파일 이름: 바이트})를 돌려준다."""
    files: dict[str, bytes] = {}
    if path.is_dir():
        for item in sorted(path.iterdir()):
            if item.is_file():
                files[nfc(item.name)] = item.read_bytes()
    else:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                name = info.filename
                if not info.flag_bits & 0x800:  # Windows 압축기의 cp949 파일 이름
                    try:
                        name = name.encode("cp437").decode("cp949")
                    except (UnicodeEncodeError, UnicodeDecodeError):
                        pass
                files[nfc(Path(name).name)] = archive.read(info)
    texts = [name for name in files if name.lower().endswith(".txt")]
    if len(texts) != 1:
        raise SystemExit(f"설명 txt 파일이 정확히 1개 있어야 합니다(찾은 수: {len(texts)}).")
    raw = files.pop(texts[0])
    for encoding in ("utf-8-sig", "cp949"):
        try:
            return raw.decode(encoding), files
        except UnicodeDecodeError:
            continue
    raise SystemExit("설명 txt의 인코딩을 읽을 수 없습니다(UTF-8 또는 CP949).")


def match_photos(entries: list[Entry], files: dict[str, bytes]):
    """설명 블록과 사진 파일을 짝짓는다. (사진 목록, 경고 목록)"""
    images = {
        name: data for name, data in files.items()
        if Path(name).suffix.lower() in IMAGE_EXT
    }
    used: set[str] = set()
    photos: list[Photo] = []
    warnings: list[str] = []

    def candidates(caption: str) -> list[str]:
        # 파일 이름에는 문장 끝 마침표가 빠지므로 비교할 때만 떼어 낸다.
        base = re.escape(caption.rstrip(". ")) + r"\.?"
        found = []
        for name in images:
            stem = Path(name).stem
            match = re.fullmatch(base + r"(?: \((\d+)\))?", stem)
            if match:
                found.append((int(match.group(1) or 1), name))
        return [name for _, name in sorted(found)]

    for entry in entries:
        free = [name for name in candidates(entry.caption) if name not in used]
        if not free:
            warnings.append(f"사진 파일 없음, 건너뜀: {entry.caption}")
            continue
        name = free[0]
        used.add(name)
        data = images[name]
        kind = sniff(data)
        if not kind:
            warnings.append(f"이미지가 아님, 건너뜀: {name}")
            continue
        if entry.url and not clean_url(entry.url):
            warnings.append(f"링크 형식이 깨져 비워 둠: {name}")
        photo = Photo(entry=entry, filename=name, data=data, mime=kind[0], ext=kind[1],
                      sha256=hashlib.sha256(data).hexdigest())
        photos.append(photo)

    for name in sorted(set(images) - used):
        warnings.append(f"설명 없는 사진, 건너뜀: {name}")

    by_caption = {photo.entry.caption: photo for photo in photos}
    for title, caption in EXISTING_ROWS.items():
        photo = by_caption.get(caption)
        if photo:
            photo.existing_title = title
        else:
            warnings.append(f"기존 행에 붙일 사진 없음: {title}")

    seen: dict[str, str] = {}
    for photo in photos:
        if photo.sha256 in seen:
            warnings.append(f"같은 사진 중복: {photo.filename} = {seen[photo.sha256]}")
        seen.setdefault(photo.sha256, photo.filename)
    return photos, warnings


def sql_value(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, int):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace("'", "''")
    return f"'{text}'"


def build_sql(photos: list[Photo]) -> str:
    """웹 Query에 문장 하나씩 붙여 넣을 수 있는 SQL을 만든다."""
    columns = ["title", "keywords", "source_name", "source_url", "rights_status",
               "caption", "related_article", "photographer", "image_path",
               "content_type", "size_bytes", "sha256", "uploaded_by"]
    statements = []
    new_rows = [photo for photo in photos if not photo.existing_title]
    if new_rows:
        selects = []
        for number, photo in enumerate(new_rows):
            values = [
                photo.entry.caption, photo.keywords, SOURCE_NAME,
                clean_url(photo.entry.url), RIGHTS_STATUS, photo.entry.caption,
                photo.entry.article, photo.entry.author, photo.key, photo.mime,
                len(photo.data), photo.sha256, UPLOADED_BY,
            ]
            if number == 0:  # 첫 SELECT가 파생 테이블의 열 이름을 정한다
                parts = [f"{sql_value(v)} AS `{c}`" for v, c in zip(values, columns)]
            else:
                parts = [sql_value(v) for v in values]
            selects.append("SELECT " + ", ".join(parts))
        statements.append(
            f"-- 1) 새 사진 {len(new_rows)}건 등록(같은 sha256·경로가 이미 있으면 건너뜀)\n"
            f"INSERT INTO media_assets ({', '.join(columns)})\n"
            "SELECT n.* FROM (\n  " + "\n  UNION ALL ".join(selects) + "\n) AS n\n"
            "WHERE NOT EXISTS (SELECT 1 FROM media_assets AS m "
            "WHERE m.sha256 = n.`sha256` OR m.image_path = n.`image_path`);"
        )

    for index, photo in enumerate(
        [p for p in photos if p.existing_title], start=2
    ):
        statements.append(
            f"-- {index}) 기존 행에 사진 연결: {photo.existing_title}\n"
            "UPDATE media_assets SET\n"
            f"  image_path = {sql_value(photo.key)},\n"
            f"  content_type = {sql_value(photo.mime)},\n"
            f"  size_bytes = {len(photo.data)},\n"
            f"  sha256 = {sql_value(photo.sha256)},\n"
            f"  uploaded_by = COALESCE(uploaded_by, {sql_value(UPLOADED_BY)}),\n"
            f"  keywords = COALESCE(keywords, {sql_value(photo.keywords)}),\n"
            f"  source_name = COALESCE(source_name, {sql_value(SOURCE_NAME)}),\n"
            f"  source_url = COALESCE(source_url, {sql_value(clean_url(photo.entry.url))}),\n"
            f"  caption = COALESCE(caption, {sql_value(photo.entry.caption)}),\n"
            f"  related_article = COALESCE(related_article, {sql_value(photo.entry.article)}),\n"
            f"  photographer = COALESCE(photographer, {sql_value(photo.entry.author)})\n"
            f"WHERE title = {sql_value(photo.existing_title)} AND image_path IS NULL;"
        )

    statements.append(
        "-- 확인: 파일이 연결된 행 수와 전체 행 수\n"
        "SELECT COUNT(*) AS total, SUM(image_path IS NOT NULL) AS with_file, "
        f"SUM(rights_status = {sql_value(RIGHTS_STATUS)}) AS rights_unconfirmed "
        "FROM media_assets;"
    )
    return "\n\n".join(statements) + "\n"


def upload(photos: list[Photo]) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from newsroom.media import bucket_name, storage_client

    client = storage_client()
    bucket = bucket_name()
    for number, photo in enumerate(photos, start=1):
        try:
            client.head_object(Bucket=bucket, Key=photo.key)
            status = "이미 있음"
        except Exception:
            client.put_object(Bucket=bucket, Key=photo.key, Body=photo.data,
                              ContentType=photo.mime)
            status = "업로드"
        print(f"[{number:2}/{len(photos)}] {status}: {photo.filename}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("source", type=Path, help="사진 zip 또는 폴더")
    parser.add_argument("--upload", action="store_true",
                        help="Bucket에 실제로 올리고 SQL 파일을 쓴다")
    parser.add_argument("--sql", type=Path, default=Path("media_import.sql"),
                        help="만들 SQL 파일 경로(기본 media_import.sql)")
    args = parser.parse_args(argv)

    text, files = read_source(args.source)
    photos, warnings = match_photos(parse_info(text), files)

    new_count = sum(1 for p in photos if not p.existing_title)
    print(f"사진 {len(photos)}장: 새로 등록 {new_count}건, 기존 행 연결 {len(photos) - new_count}건")
    for photo in photos:
        mark = f"→ 기존 행 '{photo.existing_title}'" if photo.existing_title else "새 행"
        print(f"  - {photo.filename} ({len(photo.data) // 1024}KB, {mark})")
    for warning in warnings:
        print("경고:", warning)

    if not args.upload:
        print("\n점검만 했습니다. 올리려면 railway run --service flask ... --upload")
        return 0

    upload(photos)
    args.sql.write_text(build_sql(photos), encoding="utf-8")
    print(f"\nSQL 저장: {args.sql} — Railway MySQL → Database → Query에 문장 하나씩 붙여 실행하세요.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
