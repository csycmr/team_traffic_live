"""media_assets / article_media 스키마를 비파괴적으로 맞춘다.

- 기존 media_assets 행은 지우거나 바꾸지 않는다(DROP/TRUNCATE/DELETE/UPDATE 없음).
- 없는 테이블은 만들고, 없는 컬럼만 NULL 허용으로 추가한다.
- 기본은 점검만 한다. 실제 적용은 --apply.
사용: python scripts/migrate_media_assets.py [--apply]
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text  # noqa: E402

from newsroom.persistence import engine_from_env  # noqa: E402

ADD = {  # 컬럼: 정의 (모두 NULL 허용이라 기존 행이 그대로 유효)
    "object_key": "VARCHAR(500) NULL",
    "original_filename": "VARCHAR(255) NULL",
    "content_type": "VARCHAR(100) NULL",
    "size_bytes": "BIGINT UNSIGNED NULL",
    "sha256": "CHAR(64) CHARACTER SET ascii NULL",
    "caption": "VARCHAR(1000) NULL",
    "credit": "VARCHAR(200) NULL",
    "tags": "VARCHAR(500) NULL",
    "taken_at": "DATETIME(6) NULL",
    "uploaded_by": "VARCHAR(100) NULL",
    "created_at": "DATETIME(6) NULL",
}
CREATE_ASSETS = """CREATE TABLE IF NOT EXISTS media_assets (
    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    object_key VARCHAR(500) NULL, original_filename VARCHAR(255) NULL,
    content_type VARCHAR(100) NULL, size_bytes BIGINT UNSIGNED NULL,
    sha256 CHAR(64) CHARACTER SET ascii NULL, caption VARCHAR(1000) NULL,
    credit VARCHAR(200) NULL, tags VARCHAR(500) NULL, taken_at DATETIME(6) NULL,
    uploaded_by VARCHAR(100) NULL, created_at DATETIME(6) NULL,
    PRIMARY KEY (id)) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""
CREATE_LINKS = """CREATE TABLE IF NOT EXISTS article_media (
    article_id BIGINT UNSIGNED NOT NULL, media_asset_id BIGINT UNSIGNED NOT NULL,
    note VARCHAR(500) NULL, created_at DATETIME(6) NOT NULL,
    PRIMARY KEY (article_id, media_asset_id),
    KEY ix_article_media_asset (media_asset_id),
    CONSTRAINT fk_article_media_article FOREIGN KEY (article_id) REFERENCES articles (id) ON DELETE CASCADE,
    CONSTRAINT fk_article_media_asset FOREIGN KEY (media_asset_id) REFERENCES media_assets (id) ON DELETE RESTRICT
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""


def main(apply: bool) -> None:
    engine = engine_from_env()
    insp = inspect(engine)
    if insp.has_table("media_assets"):
        have = {c["name"]: c for c in insp.get_columns("media_assets")}
        with engine.connect() as c:
            rows = c.execute(text("SELECT COUNT(*) FROM media_assets")).scalar()
        print(f"media_assets 존재: 행 {rows}건, 컬럼 {list(have)}")
        required = [n for n, c in have.items() if not c["nullable"] and not c.get("autoincrement")
                    and c.get("default") is None and n not in ADD]
        if required:
            print("경고: 알 수 없는 NOT NULL 컬럼이 있어 업로드 INSERT가 실패할 수 있습니다:", required)
        missing = {n: d for n, d in ADD.items() if n not in have}
    else:
        print("media_assets 없음: 새로 만듭니다.")
        missing = {}
    print("추가할 컬럼:", list(missing) or "없음")
    if not apply:
        print("점검만 했습니다. 적용하려면 --apply")
        return
    with engine.begin() as conn:
        conn.execute(text(CREATE_ASSETS))
        for name, ddl in missing.items():
            conn.execute(text(f"ALTER TABLE media_assets ADD COLUMN {name} {ddl}"))
        conn.execute(text(CREATE_LINKS))
    print("완료")


if __name__ == "__main__":
    main("--apply" in sys.argv)
