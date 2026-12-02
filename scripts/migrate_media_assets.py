"""비공개 사진 라이브러리 스키마를 기존 Railway MySQL 구조에 맞춘다.

기존 media_assets 행과 메타데이터는 수정·삭제하지 않는다.
기본 실행은 점검만 하며, 실제 적용은 --apply를 지정한다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import inspect, text  # noqa: E402

from newsroom.persistence import engine_from_env  # noqa: E402

# 기존 테이블(asset_id, title, image_path 등)에 필요한 업로드 전용 컬럼만 추가한다.
ADD = {
    "content_type": "VARCHAR(100) NULL",
    "size_bytes": "BIGINT UNSIGNED NULL",
    "sha256": "CHAR(64) CHARACTER SET ascii NULL",
    "taken_at": "DATETIME(6) NULL",
    "uploaded_by": "VARCHAR(100) NULL",
}
REQUIRED_EXISTING = {"asset_id", "title", "keywords", "source_name", "source_url",
                     "rights_status", "caption", "related_article", "photographer",
                     "image_path", "created_at"}

CREATE_ASSETS = """CREATE TABLE IF NOT EXISTS media_assets (
    asset_id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
    title VARCHAR(255) NOT NULL,
    keywords TEXT NULL,
    source_name VARCHAR(255) NULL,
    source_url TEXT NULL,
    rights_status VARCHAR(100) NOT NULL DEFAULT '이용 허가 여부 미확인',
    caption TEXT NULL,
    related_article VARCHAR(500) NULL,
    photographer VARCHAR(255) NULL,
    image_path TEXT NULL,
    content_type VARCHAR(100) NULL,
    size_bytes BIGINT UNSIGNED NULL,
    sha256 CHAR(64) CHARACTER SET ascii NULL,
    taken_at DATETIME(6) NULL,
    uploaded_by VARCHAR(100) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (asset_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""

CREATE_LINKS = """CREATE TABLE IF NOT EXISTS article_media (
    article_id BIGINT UNSIGNED NOT NULL,
    media_asset_id BIGINT UNSIGNED NOT NULL,
    note VARCHAR(500) NULL,
    created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
    PRIMARY KEY (article_id, media_asset_id),
    KEY ix_article_media_asset (media_asset_id),
    CONSTRAINT fk_article_media_article
        FOREIGN KEY (article_id) REFERENCES articles (id) ON DELETE CASCADE,
    CONSTRAINT fk_article_media_asset
        FOREIGN KEY (media_asset_id) REFERENCES media_assets (asset_id) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"""


def main(apply: bool) -> None:
    engine = engine_from_env()
    try:
        inspector = inspect(engine)
        has_assets = inspector.has_table("media_assets")
        has_articles = inspector.has_table("articles")
        has_links = inspector.has_table("article_media")

        if has_assets:
            columns = {column["name"] for column in inspector.get_columns("media_assets")}
            with engine.connect() as connection:
                count = connection.execute(
                    text("SELECT COUNT(*) FROM media_assets")
                ).scalar_one()
            print(f"media_assets 존재: 행 {count}건, 컬럼 {sorted(columns)}")
            incompatible = REQUIRED_EXISTING - columns
            if incompatible:
                print("중단: 기존 사진 테이블이 예상 구조와 다릅니다. 누락 컬럼:",
                      sorted(incompatible))
                raise SystemExit(2)
            missing = {name: ddl for name, ddl in ADD.items() if name not in columns}
        else:
            print("media_assets 없음: 호환 구조로 새로 만듭니다.")
            missing = {}

        if not has_articles:
            print("중단: 기사 연결 대상인 articles 테이블이 없습니다.")
            raise SystemExit(2)

        if has_links:
            link_columns = {column["name"] for column in inspector.get_columns("article_media")}
            expected = {"article_id", "media_asset_id", "note", "created_at"}
            incompatible_links = expected - link_columns
            if incompatible_links:
                print("중단: 기존 article_media 구조가 예상과 다릅니다. 누락 컬럼:",
                      sorted(incompatible_links))
                raise SystemExit(2)

        print("추가할 컬럼:", sorted(missing) or "없음")
        print("추가할 기사 연결 테이블:", "아니오" if has_links else "예")

        if not apply:
            print("점검만 했습니다. 적용하려면 --apply")
            return

        with engine.begin() as connection:
            if not has_assets:
                connection.execute(text(CREATE_ASSETS))
            for name, ddl in missing.items():
                connection.execute(
                    text(f"ALTER TABLE media_assets ADD COLUMN {name} {ddl}")
                )
            if not has_links:
                connection.execute(text(CREATE_LINKS))

        print("완료: 기존 media_assets 행은 변경하지 않았습니다.")
    finally:
        engine.dispose()


def schema_sql() -> str:
    """DB에 접속하지 않고, 웹 Query에 붙여 넣을 SQL을 만든다.

    기존 media_assets(필수 컬럼 확인 완료)와 articles가 있고
    article_media가 없는 상태를 전제로 한다. 한 번만 실행한다.
    """
    add = ",\n  ".join(f"ADD COLUMN {name} {ddl}" for name, ddl in ADD.items())
    return (
        "-- 1) media_assets에 업로드용 컬럼 추가(기존 행은 그대로, 모두 NULL 허용)\n"
        f"ALTER TABLE media_assets\n  {add};\n\n"
        "-- 2) 기사-사진 연결 테이블\n"
        f"{CREATE_LINKS};\n"
    )


if __name__ == "__main__":
    if "--print-sql" in sys.argv:
        print(schema_sql())
    else:
        main("--apply" in sys.argv)
