# 자체 학습 BERT — 기사 제목 낚시성 의심 표시

방식 2를 쓴다. GPT가 학습 라벨을 만들고, 그 라벨로 KLUE-BERT를 미세조정한 뒤, 사람이 검수한 시험 세트로 평가한다.
학습한 모델은 뉴스룸 기사거리 추천에서 RSS 제목마다 **낚시성 의심 / 특이 징후 미탐지 / 미평가** 표시를 붙인다.

- 기존 E5 의미 검색(`SEMANTIC_SEARCH_ENABLED`)과는 **별개 기능**이다. 두 모델은 서로를 대체하지 않는다.
- 결과는 **편집자 검토 보조 표시**다. 기사 진위 판정이 아니고, 자동으로 삭제하거나 차단하지 않는다.
- BERT 결과는 GPT 기사거리 추천 입력에 넣지 않는다. 추천 판단은 그대로 두고 화면 표시만 한다.

## 전체 흐름

```
① collect_titles.py   RSS 제목 수집 + 중복 그룹      → bert_data/titles_raw.csv
② gpt_label.py        GPT 학습 라벨                  → bert_data/titles_labeled.csv
③ split_dataset.py    그룹 단위 train/val/test 분할  → train_val.csv, review/review_A.csv, review_B.csv
④ (팀원)              검수 시트 human_label 채우기
⑤ merge_review.py     사람 정답 확정                  → bert_data/test_reviewed.csv
⑥ Colab 노트북        학습·평가·모델 저장             → klue-bert-risk-날짜.zip, 평가 결과
⑦ 뉴스룸 연동         ARTICLE_RISK_ENABLED=1          → 기사거리 추천 화면에 표시
```

`bert_data/`(기사 제목 원문)와 `models/`(모델 파일)는 `.gitignore`에 들어 있어서 GitHub에 올라가지 않는다.
제목 원문은 재배포 권한을 확인하지 않았기 때문이다. 대신 코드, 라벨 기준, 건수와 분포, 평가 결과를 올린다.

## 단계별 실행 (Windows PowerShell, 저장소 루트)

모든 명령은 기존 `.venv-bert` 가상환경을 쓴다.

### ① 제목 수집

```powershell
.\.venv-bert\Scripts\python.exe scripts\bert\collect_titles.py
```

- **정상 결과**: 검색어마다 `누적 N건`이 찍히고, 마지막에 `새로 추가 / 전체 / 중복 그룹` 건수가 나온다.
- 한 번 돌리면 2~3분 걸린다. 건수가 모자라면 날을 바꿔 다시 실행한다. 새 제목만 쌓인다.
- 목표는 수백~천 건이다. 보고서에는 실제로 모인 건수를 적는다.

### ② GPT 라벨링

`.env`에 `OPENAI_API_KEY`가 있어야 한다.

```powershell
# 먼저 20건만 시험해서 라벨이 그럴듯한지 확인
.\.venv-bert\Scripts\python.exe scripts\bert\gpt_label.py --limit 20
# 괜찮으면 전체 실행 (중간에 끊겨도 다시 실행하면 이어서 함)
.\.venv-bert\Scripts\python.exe scripts\bert\gpt_label.py
```

- **정상 결과**: 마지막에 `라벨 분포: {'NORMAL': …, 'SUSPECT': …, 'UNCERTAIN': …}`가 나온다.
- SUSPECT가 너무 적으면(예: 30건 미만) 평가가 어렵다. ①로 돌아가 사건·사고 검색어를 늘려 더 모은다.

### ③ 데이터 분할 + 검수 시트

```powershell
.\.venv-bert\Scripts\python.exe scripts\bert\split_dataset.py --reviewers 이름1,이름2
```

- **정상 결과**: split별 건수, `누수 그룹: 0개`, 검수 시트 경로가 나온다.
- 시험 세트를 고정한 뒤에는 다시 나누지 않는다. 다시 나누면 검수를 처음부터 해야 해서 `--force` 없이는 실행이 막혀 있다.

### ④ 팀원 검수

- `bert_data/review/review_이름.csv`를 엑셀로 연다.
- [라벨 가이드](LABEL_GUIDE.md)를 보고 `human_label` 칸에 NORMAL, SUSPECT, UNCERTAIN 중 하나를 쓴다. **각자 따로** 한다.
- 저장할 때 형식은 CSV UTF-8로 유지한다.

### ⑤ 정답 확정

```powershell
.\.venv-bert\Scripts\python.exe scripts\bert\merge_review.py
```

- 판정이 갈린 건이 있으면 `bert_data/review/conflicts.csv`가 생긴다. 함께 논의해 `final_label`을 채우고 다시 실행한다.
- **정상 결과**: 검수자 일치도(kappa), 사람 정답 분포, `test_reviewed.csv` 저장 경로가 나온다.

### ⑥ Colab 학습·평가

1. `notebooks/bert_article_risk_training.ipynb`를 Colab에서 연다 (GitHub에서 열기 또는 업로드).
2. 런타임 → 런타임 유형 변경 → **T4 GPU**를 고른다.
3. 위에서부터 실행한다. 3번 셀에서 `bert_data/train_val.csv`와 `bert_data/test_reviewed.csv`를 올린다.
4. 마지막 셀이 다음 파일을 내려준다. 모델 zip, `evaluation_metrics.json`, `confusion_matrix.png`, `test_errors.csv`.
5. 출력이 남아 있는 노트북을 `.ipynb`로 내려받아 `notebooks/`에 덮어써서 올리면 학습 증빙이 된다.

평가 숫자는 노트북 8번 셀에 나온 값을 그대로 쓴다. 기대보다 낮아도 실제 값과 한계를 함께 적는다.

### ⑦ 뉴스룸에서 켜기 (로컬)

모델 zip을 `models\klue-bert-risk-날짜\`에 푼다. 그 폴더 안에 `config.json`과 `risk_config.json`이 바로 보여야 한다.

```powershell
$env:SEMANTIC_SEARCH_ENABLED = "1"
$env:ARTICLE_RISK_ENABLED = "1"
$env:ARTICLE_RISK_MODEL_PATH = "models\klue-bert-risk-20261208"   # 실제 폴더 이름으로
.\.venv-bert\Scripts\python.exe -m flask --app app.flask_app run --port 5001
```

- `/newsroom`에서 기사거리 추천을 실행한다.
- 상태 줄에 `BERT 제목 분류: N건 평가 · 낚시성 의심 M건`이 나오고, 후보 상세의 "연결된 정책·보도 검색 결과" 옆에 표시가 붙으면 정상이다.
- 모델을 못 읽으면 `미평가`로 표시되고 추천은 그대로 나온다.

필요한 패키지(`torch`, `transformers`)는 기존 `requirements-semantic.txt` 설치 과정에서 이미 들어간다. sentence-transformers가 transformers를 함께 설치한다.

### 운영(Railway) 반영 — 로컬 확인 뒤 팀과 상의해서

1. 모델을 Hugging Face에 비공개로 올린다(노트북 12번 셀).
2. Flask 서비스 변수에 다음을 넣는다.
   - `ARTICLE_RISK_MODEL_PATH=아이디/klue-bert-risk-날짜`
   - `HF_TOKEN`: 비공개 저장소일 때
3. 처음에는 `ARTICLE_RISK_ENABLED=0`으로 배포해서 기존 기능을 확인하고, 그다음 `1`로 바꾼다.
4. 문제가 생기면 `ARTICLE_RISK_ENABLED=0`만 바꾸면 된다. E5 검색에는 영향이 없다.
5. 두 모델이 CPU 메모리를 함께 쓴다. 켠 뒤에는 Railway 메모리 사용량과 응답 시간을 확인한다.

## 설정값

| 변수 | 기본 | 설명 |
|---|---|---|
| `ARTICLE_RISK_ENABLED` | `0` | `1`이면 분류 실행 |
| `ARTICLE_RISK_MODEL_PATH` | 없음 | 모델 폴더 경로 또는 HF 저장소 ID |
| `ARTICLE_RISK_THRESHOLD` | `risk_config.json` 값 | SUSPECT 판정 기준을 직접 바꿀 때만 |

## 관련 파일

| 파일 | 역할 |
|---|---|
| `newsroom/article_risk.py` | 모델 로딩, CPU 추론, 실패 시 미평가 처리 |
| `newsroom/article_risk_data.py` | 제목 정규화, 중복 그룹, 그룹 단위 분할, 누수 점검 |
| `scripts/bert/*.py` | ①~⑤ 데이터 준비 |
| `notebooks/bert_article_risk_training.ipynb` | ⑥ 학습·평가 |
| `tests/test_article_risk.py` | 모델 없이 도는 단위 테스트 |

## 보고서에 적을 것 (가이드 체크리스트)

- 학습 라벨은 GPT가 만들었고(`gpt_label.py`, 프롬프트 risk-v1), 평가 라벨은 사람이 확인했다(검수자 수, kappa).
- 데이터 출처: Google News RSS 제목 메타데이터, 수집 기간, 건수, 중복 제거 후 건수.
- 정확도, Precision, Recall, F1, macro-F1, 혼동행렬, 그리고 TF-IDF 비교 기준 점수.
- 오탐·미탐 사례 몇 건.
- 모델 파일 위치(HF 링크).
- 한계: 제목만 봐서 진위를 모른다. GPT 라벨 오류가 학습에 섞일 수 있다. 시험 표본이 100건 규모다.
