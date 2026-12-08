"""5단계: 검수자 시트를 합쳐 시험 정답(human_label)을 확정한다.

- 두 사람 판정이 같으면 그대로 확정, 다르면 conflicts.csv로 뽑는다.
- 불일치 건은 함께 논의해 conflicts.csv의 final_label 칸을 채운 뒤 다시 실행한다.
- 검수자 간 일치도(Cohen's kappa)와 GPT 라벨 대비 일치율도 함께 출력한다.
  GPT 일치율은 '학습 라벨 품질' 참고용이지 모델 정확도가 아니다.

실행 (PowerShell, 저장소 루트):
    .\\.venv-bert\\Scripts\\python.exe scripts\\bert\\merge_review.py
"""
from collections import Counter

from common import REVIEW_DIR, SPLIT_CSV, TEST_REVIEWED_CSV, read_rows, write_rows

VALID = {"NORMAL", "SUSPECT", "UNCERTAIN"}
CONFLICTS_CSV = REVIEW_DIR / "conflicts.csv"


def main() -> None:
    sheets = sorted(p for p in REVIEW_DIR.glob("review_*.csv"))
    if not sheets:
        raise SystemExit(f"{REVIEW_DIR}에 review_*.csv가 없습니다.")
    reviews = {}
    for path in sheets:
        name = path.stem.removeprefix("review_")
        labels = {r["record_id"]: r["human_label"].strip().upper() for r in read_rows(path)}
        bad = [rid for rid, lab in labels.items() if lab not in VALID]
        if bad:
            raise SystemExit(f"{path.name}: 빈칸이거나 잘못된 라벨 {len(bad)}건 (예: {bad[0]})")
        reviews[name] = labels
    names = list(reviews)
    print("검수자:", names)

    resolved = {r["record_id"]: r.get("final_label", "").strip().upper()
                for r in read_rows(CONFLICTS_CSV)}
    split_rows = {r["record_id"]: r for r in read_rows(SPLIT_CSV)}
    ids = list(reviews[names[0]])

    final, conflicts = {}, []
    for rid in ids:
        votes = [reviews[n].get(rid) for n in names]
        if len(set(votes)) == 1:
            final[rid] = votes[0]
        elif resolved.get(rid) in VALID:
            final[rid] = resolved[rid]
        else:
            row = {"record_id": rid, "clean_title": split_rows.get(rid, {}).get("clean_title", "")}
            row.update({f"label_{n}": reviews[n].get(rid) for n in names})
            row["final_label"] = ""
            conflicts.append(row)

    if len(names) >= 2:
        from sklearn.metrics import cohen_kappa_score
        a = [reviews[names[0]][i] for i in ids]
        b = [reviews[names[1]][i] for i in ids]
        agree = sum(x == y for x, y in zip(a, b))
        print(f"검수자 일치: {agree}/{len(ids)} · Cohen's kappa {cohen_kappa_score(a, b):.3f}")

    if conflicts:
        write_rows(CONFLICTS_CSV, conflicts, list(conflicts[0].keys()))
        print(f"불일치 {len(conflicts)}건 → {CONFLICTS_CSV}의 final_label을 채우고 다시 실행하세요.")
        return

    out = []
    for rid in ids:
        base = split_rows.get(rid, {})
        out.append({"record_id": rid, "clean_title": base.get("clean_title", ""),
                    "human_label": final[rid], "gpt_label": base.get("gpt_label", ""),
                    "duplicate_group": base.get("duplicate_group", "")})
    write_rows(TEST_REVIEWED_CSV, out,
               ["record_id", "clean_title", "human_label", "gpt_label", "duplicate_group"])

    dist = Counter(r["human_label"] for r in out)
    usable = [r for r in out if r["human_label"] != "UNCERTAIN"]
    gpt_agree = sum(r["human_label"] == r["gpt_label"] for r in usable)
    print("사람 정답 분포:", dict(dist), f"(UNCERTAIN {dist.get('UNCERTAIN', 0)}건은 평가 제외)")
    print(f"GPT 라벨과 사람 정답 일치(참고): {gpt_agree}/{len(usable)}")
    print(f"저장: {TEST_REVIEWED_CSV}")


if __name__ == "__main__":
    main()
