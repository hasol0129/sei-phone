# 세이의 폰

> 캐릭터의 휴대폰을 들여다보며 톡·피드·타임라인으로 교류하는 웹앱.
> LLM 없이 서버 알고리즘만으로 캐릭터가 기억하고, 기분이 바뀌고, 먼저 연락한다.
> (서비스 화면에는 엔진 얘기가 안 나온다. 엔진 상태는 `/?debug=1` 에서만 보인다.)
> 모든 상호작용은 나중에 모델 학습에 쓸 수 있는 형식(JSON Lines)으로 기록된다.

| 홈 | 톡 | 피드 | 타임라인 | 메모 |
|---|---|---|---|---|
| ![홈](docs/screen-home.png) | ![톡](docs/screen-talk.png) | ![피드](docs/screen-feed.png) | ![타임라인](docs/screen-timeline.png) | ![메모](docs/screen-memo.png) |

설계 문서(평가 항목별 정리): [docs/DESIGN.md](docs/DESIGN.md)

## 왜 만들었나

AI 캐릭터 채팅 서비스는 보통 LLM이 실시간으로 대답한다. 그런데 서비스를 잘 굴리려면 모델 말고도 필요한 게 많다.

- 캐릭터가 **언제** 답장하는지 (훈련 중엔 늦고, 새벽엔 읽씹)
- 유저에 대해 **무엇을 기억**하는지, 그걸 **언제 꺼내는지**
- 관계가 쌓이면 **어떤 이벤트**가 열리는지 (선톡, 게시물, 초대)
- 이 모든 상호작용을 **어떤 형식으로 쌓아야** 나중에 모델 학습에 쓸 수 있는지

이 프로젝트는 그 '모델 바깥의 뼈대'를 먼저 만든 것이다. 대사는 미리 써둔 데이터에서 고르고, 고르는 규칙과 캐릭터 상태 관리는 서버가 맡는다. 자유 입력 대화만 나중에 모델로 바꾸면 되도록 설계했다.

## 주요 기능

| 앱 | 하는 일 |
|---|---|
| 톡 | 내가 꺼낼 화제 3개 중 골라 말 걸기 → 세이 답장 → 답장 3개 중 고르기. 답장 지연, 입력 중 표시, 글자 수에 따른 말풍선 간격 |
| 피드 | 조건을 채우면 캐릭터가 사진 게시물을 올림. 좋아요(하트) 동작 |
| 타임라인 | 캐릭터 혼잣말, 팀원·구단·팬 계정 반응. 추천/팔로잉 탭, 좋아요 |
| 메모 | 캐릭터가 유저에 대해 알게 된 것, 할 일 |
| 홈 | 위젯, 앱 뱃지, 다른 앱 보고 있을 때 새 톡 알림 배너 |
| 잠긴 앱 | 카메라·전화 등은 누르면 아이콘이 흔들리고 상단 아일랜드에 '세이가 잠가둔 기능' 표시 |
| 디버그 (`?debug=1`) | 호감도, 기분, 기억, 발동 규칙, 시간 이동 |

## 아키텍처

![아키텍처](docs/architecture-diagram.png)

세 곳이 나뉘어 일한다.
- **CLIENT (static/)** — 바닐라 JS. 서버가 주는 `view` 데이터를 그리기만 한다. 2초 폴링.
- **SERVER (FastAPI)** — 캐릭터 상태의 주인. 모든 API가 '불러오기 → 실행 → 저장 → view' 순서로 돌고, 유저별 Lock으로 한 줄씩 처리한다.
- **DATA** — 콘텐츠 JSON(장면 38·규칙 13·스케줄, 코드 수정 없이 추가), SQLite(유저별 상태 문서 1개), 학습 로그 `data/turn_logs.jsonl`.

자세한 설계와 결정 이유는 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## 파이프라인

![파이프라인](docs/pipeline-diagram.png)

| 단계 | API · 함수 | 누가 |
|---|---|---|
| 시간 흐름 | `GET /api/view` → `tick` | 서버 |
| 화제 고르기 | `pick_openers` (3개) | 유저 |
| 말 걸기 | `POST /api/talk/start` | 서버 |
| 답장 고르기 | `POST /api/talk/choose` → 효과 적용 | 유저 |
| 대사 고르기 | `pick_line` | 서버 |
| 도착 시간 | `reply_delay` | 서버 |
| 기록 | `logger.write` → `turn_logs.jsonl` | 서버 |

자세히:

```
[말 걸기]  지금 시간대·관계에 맞는 화제 3개 뽑기 (안 본 이야기 우선, 잡담은 쿨다운)
           → 유저가 고른 화제의 첫마디 + 그 화제에 맞는 세이 대답 (앞뒤가 항상 맞음)
[답장 선택] 효과 적용 (호감도, 기분, 기억, 플래그)
           → 즉석 반응 한 마디(reply) + 다음 장면(next / 조건 분기)
           → 대사 고르기 (조건 맞는 후보 중 비중 랜덤, 최근 12개 제외, {기억} 채우기,
              호감도 높을 때만 한 마디 더 하는 조건부 말풍선)
           → 도착 시간 계산 (스케줄 × 호감도 × 기분, 기분 -3 이하면 삐져서 2.5배 느림,
              말풍선 간격은 글자 수 비례)
[시간 흐름] 요청 올 때 몰아서 계산: 기분 회복, 6시간 읽씹이면 대화 종료(+친하면 '…답 안 함?'),
           이벤트 규칙 (게시물, 타임라인, 메모, 선톡: 아침 인사·기억 회상·밤 톡·경기 초대·경기 후)
[기록]     모든 턴을 학습 로그 한 줄로
```

## 실행

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload
# http://localhost:8000
```

데모 때 답장 지연을 줄이려면 환경변수로 배율을 준다.

```bash
SEI_DELAY_SCALE=0.1 uvicorn app.main:app --reload
# Windows PowerShell: $env:SEI_DELAY_SCALE="0.1"; uvicorn app.main:app --reload
```

`http://localhost:8000/?debug=1` 로 열면 오른쪽 디버그 패널의 `+1시간 / +3시간 / +12시간`으로 가상 시계를 돌리면 밤 선톡, 아침 인사, 기분 회복을 바로 볼 수 있다.

## 배포 (내 PC 안 켜도 되는 웹사이트)

Render 무료 웹 서비스로 올린다. `render.yaml` 이 들어 있어서 설정을 손으로 칠 필요가 없다.

1. 이 폴더를 GitHub 레포로 올린다
2. render.com 가입 → **New + → Blueprint** → 레포 선택 → Apply
3. 몇 분 뒤 `https://sei-phone-xxxx.onrender.com` 주소가 생긴다

무료 플랜이라 알아둘 점 ([Render 문서](https://render.com/docs/free))
- 15분 동안 접속이 없으면 잠들고, 다음 접속 때 깨어나는 데 1분 정도 걸린다
- 디스크가 유지되지 않아서 재시작/재배포하면 SQLite(대화 진행)와 로그가 초기화된다
  → 포트폴리오 시연용으로는 충분. 오래 보관하려면 유료 디스크나 외부 DB(Postgres)로 바꾸면 된다

다른 곳(Fly.io, Railway, 내 서버)은 `Dockerfile` 로 올리면 된다.

## 이미지 바꾸기 (고화질)

`static/img/` 의 `avatar.jpg`, `hero.jpg`, `milk.jpg`, `night.jpg` 를 **같은 이름으로 덮어쓰면** 끝. 코드 수정 필요 없음.
avatar·hero·night는 고화질로 교체했고, milk는 아직 256px 미리보기다. 권장 크기: avatar 512×512, 나머지 1080×1350(세로 4:5).
PNG를 받았으면 파일 이름만 `.jpg` 로 바꿔도 브라우저가 알아서 읽는다.

AI 이미지 생성용 프롬프트 (Gemini 등):
- avatar: `anime style portrait of a sleepy teenage boy soccer player, messy silver-white hair, half-closed lavender eyes, navy training jacket, soft pastel background, clean line art, high detail, square`
- hero: `anime style, the same silver-haired boy lying on grass at a soccer field at sunset, holding a handheld game console above his face, jersey number 7, pastel pink and lavender sky, vertical 4:5, high detail`
- milk: `aesthetic photo of a strawberry milk carton on a locker room bench, soft pastel pink light, shallow depth of field, vertical 4:5`
- night: `empty soccer stadium at night under floodlights, soccer ball on the grass, cinematic, blue and purple tones, vertical 4:5`

## 테스트

```bash
pip install -r requirements-dev.txt
pytest -q
```

22개: 조건 검사, 대사 반복 방지, 조건부 말풍선, 기억 경과 시간, 화제 뽑기(시간대·쿨다운), 삐짐 지연, 새벽 읽씹,
읽씹 시 대화 종료, 콘텐츠 무결성(모든 선택지에 반응이 있는지 포함), API 흐름.

## 측정 결과

실사용자 대신 **봇 유저 시뮬레이션**으로 엔진이 의도대로 도는지 숫자로 확인했다.
(`python scripts/simulate.py --users 150 --days 3`, seed 7)

| 지표 | v1 | v2 |
|---|---|---|
| 선택했는데 세이가 아무 말 안 한 턴 | 59.8% | **0.0%** |
| 대사 반복률 | 13.5% | **9.1%** |

| v2 성향별 | 친절한 유저 | 랜덤 유저 | 무례한 유저 |
|---|---|---|---|
| 경기 초대 도달 | 86.0% | 8.0% | 0.0% |
| 엔딩(경기 관람) 도달 | 84.0% | 0.0% | 0.0% |
| 대사 반복률 | 2.3% | 12.7% | 20.6% |

- 유저 태도에 따라 관계 진행이 확실히 갈린다 → 호감도 설계가 의도대로 작동
- 무례한 유저는 저호감 잡담만 돌아서 반복률이 높다 → 저호감 구간 대사를 늘려야 한다는 근거

API 응답 시간 (`python scripts/bench_api.py --n 300`, DB 저장 포함, 로컬)

| 엔드포인트 | 평균 | p95 |
|---|---|---|
| GET /api/view | 5.1ms | 6.4ms |
| POST /api/talk/choose | 5.3ms | 7.0ms |

실제 로그 지표는 `python scripts/metrics.py data/turn_logs.jsonl`.

## 학습 로그 형식

```json
{"type": "turn", "user": "…", "ts": 1765100000.0, "slot": "free", "scene": "practice_talk",
 "state_before": {"affection": 18, "mood": 1, "memories": {"fav_game": "랭겜"}, "flags": ["met"]},
 "choices": ["3시간? 진짜 고생했다", "3시간이면 짧은 거 아냐?", "칭찬 받고 싶었구나"],
 "chosen": 0, "chosen_text": "3시간? 진짜 고생했다",
 "effects": {"affection": 12, "mood": 1, "flag": "praised"},
 "next_scene": "brag_good", "sei_reply": ["음. 나쁘지 않네", "너한테 들으니까 좀 좋음"],
 "state_after": {"affection": 30, "mood": 2, "memories": {"fav_game": "랭겜"}, "flags": ["met", "praised"]},
 "ms": 0.05}
```

'이 상태에서, 이 선택지 중, 이걸 골랐고, 캐릭터는 이렇게 반응했다'가 한 줄. 선호도 학습(어떤 답이 관계를 진전시키나)이나 캐릭터 응답 생성 모델의 지도 학습 데이터로 바로 쓸 수 있다.

## 폴더 구조

```
app/
  main.py            API, 유저별 락, static 서빙
  game.py            한 턴 진행 (엔진 부품 조립)
  db.py              SQLite 저장소
  engine/
    conditions.py    공통 조건 문법
    dialogue.py      장면·대사 선택, 기억 채우기, 효과 적용
    timing.py        하루 스케줄, 답장 지연
    rules.py         이벤트 규칙 엔진
    logger.py        학습 로그(JSON Lines)
content/             character / scenes / rules / schedule (JSON)
static/              가상 폰 화면 (HTML/CSS/JS, 이미지)
scripts/             simulate.py, metrics.py, bench_api.py
tests/
docs/              DESIGN.md(설계 문서), ARCHITECTURE.md, 화면 캡처
render.yaml        Render 배포 설정
Dockerfile
```

## 다음 단계

1. 자유 입력 대화만 LLM으로: 규칙 엔진이 상태·기억을 프롬프트로 넘기고, 모델 답변은 같은 로그 형식으로 기록
2. 쌓인 로그로 '다음 선택지 추천'이나 '캐릭터 말투' 미세조정 실험
3. 유저가 많아지면 messages/feed를 별도 테이블로 분리, 폴링 → SSE/WebSocket

## 참고

- 캐릭터와 이미지는 오리지널이다. 이미지는 AI 이미지 생성(Figma AI·Gemini)으로 만들었다.
- 캐릭터 말투는 '귀찮음 많은 천재형 스트라이커' 컨셉으로 직접 작성했다.
