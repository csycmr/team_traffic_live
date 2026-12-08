"""3단계: 중복 그룹 단위로 train / val / test를 나누고 사람 검수 시트를 만든다.

- test(기본 100건)는 학습·설정 선택에 절대 쓰지 않는다.
- 검수 시트에는 GPT 라벨을 넣지 않는다. 검수자가 GPT 판단에 끌려가지 않게 하기 위해서다.
- 검수자 두 명이 각자 시트를 채우면 merge_review.py로 합친다.

실행 (PowerShell, 저장소 루트):
    .\\.venv-bert\\Scripts\\python.exe scripts\\bert\\split_dataset.py
"""
import argparse
import random
from collections import Counter

from common import (LABELED_CSV, REVIEW_DIR, SPLIT_CSV, TRAIN_VAL_CSV,
                    read_rows, write_rows)
from newsroom.article_risk_data import grouped_split, leakage_report

REVIEW_FIELDS = ["record_id", "clean_title", "source_name", "published_at",
                 "human_label", "note"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--test-size", type=int, default=100)
    parser.add_argument("--val-ratio", type=float, default=0.15)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reviewers", default="A,B", help="검수자 이름(쉼표 구분)")
    parser.add_argument("--force", action="store_true", help="기존 분할을 덮어쓰기")
    args = parser.parse_args()

    if SPLIT_CSV.exists() and not args.force:
        raise SystemExit(
            f"{SPLIT_CSV}가 이미 있습니다. 시험 세트를 바꾸면 검수를 다시 해야 하므로 "
            "정말 다시 나눌 때만 --force를 붙이세요."
        )
    rows = read_rows(LABELED_CSV)
    if not rows:
        raise SystemExit(f"{LABELED_CSV}가 없습니다. gpt_label.py를 먼저 실행하세요.")

    rows = grouped_split(rows, args.test_size, args.val_ratio, args.seed)
    report = leakage_report(rows)
    if report["leaked_groups"]:
        raise SystemExit(f"누수 발견: {report['leaked_groups'][:5]}")
    write_rows(SPLIT_CSV, rows)

    train_val = [r for r in rows if r["split"] in {"train", "val"}]
    write_rows(TRAIN_VAL_CSV, train_val,
               ["record_id", "clean_title", "gpt_label", "split", "duplicate_group"])

    test = [r for r in rows if r["split"] == "test"]
    random.Random(args.seed).shuffle(test)  # GPT 라벨 순서가 드러나지 않게 섞는다
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    for name in [n.strip() for n in args.reviewers.split(",") if n.strip()]:
        write_rows(REVIEW_DIR / f"review_{name}.csv", test, REVIEW_FIELDS)

    print("split별 건수:", report["split_counts"])
    for split in ("train", "val", "test"):
        dist = Counter(r["gpt_label"] for r in rows if r["split"] == split)
        print(f"  {split} GPT 라벨 분포: {dict(dist)}")
    print(f"누수 그룹: 0개\n저장: {SPLIT_CSV}\nColab 업로드용: {TRAIN_VAL_CSV}")
    print(f"검수 시트: {REVIEW_DIR}\\review_*.csv  → human_label 칸에 NORMAL/SUSPECT/UNCERTAIN 입력")


if __name__ == "__main__":
    main()
