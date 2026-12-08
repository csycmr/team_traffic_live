"""scripts/bert 공용 설정: 경로와 CSV 입출력."""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# 기사 제목 원문은 재배포 권한이 불확실하므로 Git에 올리지 않는다(.gitignore 처리).
DATA_DIR = ROOT / "bert_data"
RAW_CSV = DATA_DIR / "titles_raw.csv"          # 1단계: 수집 + 중복 그룹
LABELED_CSV = DATA_DIR / "titles_labeled.csv"  # 2단계: GPT 학습 라벨
SPLIT_CSV = DATA_DIR / "titles_split.csv"      # 3단계: train/val/test 분할
REVIEW_DIR = DATA_DIR / "review"               # 4단계: 사람 검수 시트
TEST_REVIEWED_CSV = DATA_DIR / "test_reviewed.csv"  # 5단계: 사람 정답 확정
TRAIN_VAL_CSV = DATA_DIR / "train_val.csv"     # Colab 업로드용

FIELDS = [
    "record_id", "title", "clean_title", "source_name", "source_type", "source_url",
    "published_at", "collected_at", "query", "duplicate_group",
    "gpt_label", "gpt_reason", "label_model", "prompt_version", "labeled_at",
    "split",
]


def read_rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_rows(path: Path, rows: list[dict], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or FIELDS
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fields})
