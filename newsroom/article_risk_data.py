"""BERT 기사 제목 위험 분류용 데이터 처리 함수.

학습 스크립트(scripts/bert/)와 뉴스룸 추론(newsroom/article_risk.py)이
같은 제목 정규화 규칙을 쓰도록 이 모듈 하나에 모아 둔다.
외부 패키지(torch 등) 없이 동작해야 테스트와 로컬 스크립트가 가볍다.
"""
from __future__ import annotations

import hashlib
import random
import re
import unicodedata
from difflib import SequenceMatcher

LABELS = ("NORMAL", "SUSPECT")
EXCLUDED_LABEL = "UNCERTAIN"  # 학습·평가에서 제외하고 건수만 기록한다

# Google News RSS 제목 끝의 " - 발행처" 꼬리표
_SOURCE_SUFFIX = re.compile(r"\s+[-–—|]\s+[^-–—|]{1,40}$")
_SPACES = re.compile(r"\s+")
_KEY_CHARS = re.compile(r"[^0-9a-z가-힣]")


def clean_title(title: str, source_org: str = "") -> str:
    """모델 입력용 제목: 발행처 꼬리표만 떼고 원문 표현(따옴표·느낌표 등)은 살린다.

    낚시성 판단에는 '충격', '…', '?!' 같은 표현이 단서이므로 문장부호를 지우지 않는다.
    """
    text = unicodedata.normalize("NFKC", str(title or "")).strip()
    source_org = str(source_org or "").strip()
    if source_org:
        # 발행처를 알면 그 이름이 끝에 붙은 경우에만 뗀다
        if text.endswith(source_org):
            stripped = text[: -len(source_org)].rstrip()
            if stripped and stripped[-1] in "-–—|":
                text = stripped[:-1].rstrip()
    else:
        text = _SOURCE_SUFFIX.sub("", text)
    return _SPACES.sub(" ", text).strip()


def dedupe_key(title: str) -> str:
    """중복 판별용 키: 문장부호·공백·대소문자 차이를 없앤다."""
    text = unicodedata.normalize("NFKC", clean_title(title)).lower()
    return _KEY_CHARS.sub("", text)


def record_id(title: str, source_url: str = "") -> str:
    """같은 기사가 다시 수집돼도 같은 ID가 나오도록 해시로 만든다."""
    digest = hashlib.sha1(f"{dedupe_key(title)}|{source_url}".encode("utf-8"))
    return "T" + digest.hexdigest()[:12]


def assign_duplicate_groups(titles: list[str], threshold: float = 0.85) -> list[str]:
    """제목만 살짝 바뀐 재전송 기사를 한 그룹으로 묶는다.

    같은 그룹은 반드시 같은 split(학습/검증/시험)에 들어가야 누수가 없다.
    수백~수천 건 규모를 가정한 단순 비교(O(n²))다.
    """
    keys = [dedupe_key(t) for t in titles]
    groups: list[str] = []
    reps: list[tuple[str, str]] = []  # (대표 키, 그룹 ID)
    for key in keys:
        found = None
        for rep_key, gid in reps:
            if key == rep_key:
                found = gid
                break
            if not key or not rep_key:
                continue
            shorter, longer = sorted((len(key), len(rep_key)))
            if longer and shorter / longer < threshold:
                continue  # 길이 차이가 크면 유사도가 기준을 넘을 수 없다
            if SequenceMatcher(None, key, rep_key).ratio() >= threshold:
                found = gid
                break
        if found is None:
            found = f"G{len(reps) + 1:05d}"
            reps.append((key, found))
        groups.append(found)
    return groups


def grouped_split(
    rows: list[dict],
    test_size: int = 100,
    val_ratio: float = 0.15,
    seed: int = 42,
    stratify_key: str = "gpt_label",
) -> list[dict]:
    """duplicate_group 단위로 test / val / train을 나눈다.

    - test: 사람 검수용. stratify_key(GPT 라벨) 비율을 대략 맞춰 그룹 단위로 뽑는다.
      GPT 라벨은 표본 추출에만 쓰고, 시험 정답은 사람이 따로 정한다.
    - UNCERTAIN 또는 라벨 없는 행은 split='excluded'.
    입력 rows를 바꾸지 않고 split이 채워진 새 리스트를 돌려준다.
    """
    rng = random.Random(seed)
    rows = [dict(r) for r in rows]
    usable = [r for r in rows if r.get(stratify_key) in LABELS]
    for r in rows:
        if r.get(stratify_key) not in LABELS:
            r["split"] = "excluded"

    groups: dict[str, list[dict]] = {}
    for r in usable:
        groups.setdefault(r["duplicate_group"], []).append(r)

    def group_label(members):
        labels = [m[stratify_key] for m in members]
        return "SUSPECT" if "SUSPECT" in labels else "NORMAL"

    by_label: dict[str, list[str]] = {lab: [] for lab in LABELS}
    for gid in sorted(groups):
        by_label[group_label(groups[gid])].append(gid)
    for gids in by_label.values():
        rng.shuffle(gids)

    total = len(usable) or 1
    test_ids: set[str] = set()
    for lab in LABELS:
        share = sum(len(groups[g]) for g in by_label[lab]) / total
        # 소수 클래스가 시험에 너무 적으면 평가가 무의미하므로 최소 20%를 목표로 한다
        target = round(test_size * max(share, 0.2 if by_label[lab] else 0))
        count = 0
        for gid in by_label[lab]:
            if count >= target:
                break
            test_ids.add(gid)
            count += len(groups[gid])

    rest = [g for lab in LABELS for g in by_label[lab] if g not in test_ids]
    rng.shuffle(rest)
    rest_rows = sum(len(groups[g]) for g in rest)
    val_ids: set[str] = set()
    count = 0
    for gid in rest:
        if count >= rest_rows * val_ratio:
            break
        val_ids.add(gid)
        count += len(groups[gid])

    for r in usable:
        gid = r["duplicate_group"]
        r["split"] = "test" if gid in test_ids else "val" if gid in val_ids else "train"
    return rows


def leakage_report(rows: list[dict]) -> dict:
    """같은 duplicate_group이 두 split 이상에 걸쳐 있으면 누수다."""
    seen: dict[str, set[str]] = {}
    for r in rows:
        if r.get("split") in {"train", "val", "test"}:
            seen.setdefault(r["duplicate_group"], set()).add(r["split"])
    leaked = sorted(g for g, s in seen.items() if len(s) > 1)
    counts: dict[str, int] = {}
    for r in rows:
        counts[r.get("split", "")] = counts.get(r.get("split", ""), 0) + 1
    return {"leaked_groups": leaked, "split_counts": counts}
