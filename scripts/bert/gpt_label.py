"""2단계: GPT로 학습용 '약한 라벨'(NORMAL / SUSPECT / UNCERTAIN)을 붙인다.

- 기준은 docs/bert/LABEL_GUIDE.md와 같다. 기준을 바꾸면 PROMPT_VERSION도 올린다.
- 이미 라벨이 있는 행은 건너뛰므로 중간에 끊겨도 다시 실행하면 이어서 한다.
- 이 라벨은 학습용이다. 시험(평가) 정답은 사람이 따로 정한다.

실행 (PowerShell, 저장소 루트, .env에 OPENAI_API_KEY 필요):
    .\\.venv-bert\\Scripts\\python.exe scripts\\bert\\gpt_label.py
"""
import argparse
import json
import os
import random
from collections import Counter
from datetime import datetime, timedelta, timezone

from common import LABELED_CSV, RAW_CSV, read_rows, write_rows

KST = timezone(timedelta(hours=9))
PROMPT_VERSION = "risk-v2"
VALID = {"NORMAL", "SUSPECT", "UNCERTAIN"}

INSTRUCTIONS = """너는 한국어 뉴스 제목의 '낚시성·과장 표현 위험'을 분류하는 라벨러다.
기사 본문은 없다. 제목만 보고 표현 방식을 판단하며, 내용이 사실인지 거짓인지는 판단하지 않는다.

SUSPECT (낚시성·과장 의심) — 아래 중 하나라도 뚜렷하면:
1. 핵심 정보를 숨겨 클릭을 유도: "결국…", "알고 보니", "이유는?", "정체는", "충격 근황"
2. 과장·선정 수식어로 사실보다 크게 보이게 함: "충격", "경악", "역대급", "공포", "폭탄", "초비상"
3. 단정할 수 없는 인과·효과를 단정: "○○하면 사고 절반", "이것 때문에 죽었다"
4. 감정 자극용 따옴표·말줄임표·물음표·느낌표 남발, 혐오·조롱 표현
5. 제목의 주장과 질문이 기사 주제와 동떨어져 보이는 미끼형 구성

NORMAL — 누가/무엇을/어디서 같은 사실 정보를 담담하게 전달. 큰 수치나 심각한 사건을 다뤄도 표현이 절제되면 NORMAL.
  예: "서울시, 노인보호구역 20곳 추가 지정", "횡단보도 건너던 80대 차에 치여 숨져"

다음은 그것만으로 SUSPECT가 아니다(다른 SUSPECT 신호가 없으면 NORMAL):
- 통계·비율·증감 수치: "사고다발지역 80%가 전통시장 주변", "2년새 7배 증가"
- 출처가 있는 발언·문구의 따옴표 인용: "“실버존 늘려야”", "“이곳은 사고 다발구간 조심하세요”"
- 사실·제도 비교: "음주운전보다 측정 거부 처벌이 더 가볍다"
- 기사 제목에서 흔히 쓰는 관용 표현: "몸살", "비상", "여전", "급증"
- 정책·사건 보도의 말줄임표(…, ...) 한두 개
SUSPECT로 판단할 때는 위 1~5번 중 어떤 것인지와 해당 표현을 reason에 적는다.

UNCERTAIN — 제목이 너무 짧거나 맥락이 없어 판단이 어렵거나, 기준 사이에서 갈리면.

각 항목에 대해 label과 근거(reason, 30자 이내, 어떤 표현 때문인지)를 준다.
JSON object만 응답: {"results":[{"id":"T…","label":"NORMAL","reason":"사실 전달형"}]}"""


def label_batch(client, model: str, batch: list[dict]) -> dict:
    payload = [{"id": r["record_id"], "title": r["clean_title"]} for r in batch]
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "system", "content": INSTRUCTIONS},
                  {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
        response_format={"type": "json_object"},
        temperature=0,
    )
    raw = json.loads(response.choices[0].message.content or "{}")
    out = {}
    for item in raw.get("results", []):
        if isinstance(item, dict) and str(item.get("label", "")).upper() in VALID:
            out[str(item.get("id"))] = (str(item["label"]).upper(),
                                        str(item.get("reason", ""))[:200])
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--batch", type=int, default=20)
    parser.add_argument("--limit", type=int, default=0, help="시험 삼아 무작위 N건만 (0=전체)")
    args = parser.parse_args()

    from dotenv import load_dotenv
    from openai import OpenAI

    load_dotenv()
    if not os.getenv("OPENAI_API_KEY"):
        raise SystemExit(".env에 OPENAI_API_KEY가 필요합니다.")
    model = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
    client = OpenAI(timeout=60, max_retries=2)

    raw_rows = read_rows(RAW_CSV)
    if not raw_rows:
        raise SystemExit(f"{RAW_CSV}가 없습니다. collect_titles.py를 먼저 실행하세요.")
    previous = {r["record_id"]: r for r in read_rows(LABELED_CSV)}
    rows = []
    for r in raw_rows:  # 수집 파일 기준으로 다시 맞추되 기존 라벨은 유지
        old = previous.get(r["record_id"], {})
        for key in ("gpt_label", "gpt_reason", "label_model", "prompt_version", "labeled_at"):
            r[key] = old.get(key, "")
        rows.append(r)

    # 라벨이 없거나 이전 프롬프트 버전으로 붙은 행은 다시 라벨링한다
    todo = [r for r in rows if not r["gpt_label"] or r["prompt_version"] != PROMPT_VERSION]
    if args.limit:  # 파일 앞쪽(같은 검색어)에 몰리지 않게 무작위로 뽑는다
        todo = random.Random(42).sample(todo, min(args.limit, len(todo)))
    print(f"전체 {len(rows)}건 중 라벨링 대상 {len(todo)}건 · 모델 {model} · 프롬프트 {PROMPT_VERSION}")

    for start in range(0, len(todo), args.batch):
        batch = todo[start:start + args.batch]
        try:
            results = label_batch(client, model, batch)
        except Exception as exc:  # 한 묶음 실패는 기록만 하고 다음 실행 때 다시 시도
            print(f"  {start}~ 묶음 실패: {type(exc).__name__}")
            continue
        now = datetime.now(KST).isoformat(timespec="seconds")
        for r in batch:
            if r["record_id"] in results:
                r["gpt_label"], r["gpt_reason"] = results[r["record_id"]]
                r["label_model"], r["prompt_version"], r["labeled_at"] = model, PROMPT_VERSION, now
        write_rows(LABELED_CSV, rows)  # 묶음마다 저장 → 끊겨도 이어서 가능
        print(f"  {min(start + args.batch, len(todo))}/{len(todo)} 완료")

    counts = Counter(r["gpt_label"] or "(미라벨)" for r in rows)
    print("\n라벨 분포:", dict(counts))
    print(f"저장: {LABELED_CSV}")


if __name__ == "__main__":
    main()
