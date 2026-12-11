# 수집 Python 이전 (2026-12-11, 사용자 결정)

수집·가공 스크립트(`scripts/*.mjs`)만 Python 으로 옮긴다. 화면(`index.html`·판정)·맞춤 알림 Worker 는 그대로. FastAPI 서버는 만들지 않음.

```mermaid
flowchart LR
  P[파일 하나 Python 으로] --> T[같은 입력 → Node·Python 결과 비교 pytest]
  T -->|같음| W[feed.yml 에서 그 단계만 python3 으로]
  T -->|다름| P
  W --> R[실제 피드 몇 번 로그 확인] --> D[Node 파일 삭제 · 비교 검사도 삭제] --> P
```

| 순서 | 파일 | 상태 |
|---|---|---|
| 1 | `notify` · `indexnow` | Python 으로 교체 (12/11) · Node 판은 실제 실행 확인 뒤 삭제 (`notify.mjs` 는 `pages.mjs` 가 SITE 를 가져다 써서 2단계에서) |
| 2 | `pages` · `compare_report` | Python 으로 교체 (12/11) · 실제 피드로 두 판이 만든 파일 바이트 단위 같음 · `jsfmt.py` 가 JS 형식(String·Math.round·toFixed·localeCompare·UTF-16 자르기)을 맞춤 · `n/` 은 html 만 지움 · Node 판 지울 때 대조.md 머리글의 `.mjs` 도 `.py` 로 |
| 3 | `net` · `url` · `sources/elyes` | Python 판 완성 (12/11, 미커밋) · `feed.py` 가 부름 |
| 4 | `enrich` (`lib/feed-tools.js` 의 ics·calName 을 Python 에도 → 두 판 결과 비교 검사) | Python 판 완성 (12/11, 미커밋) · Nominatim 은 `net.fetch` 로 (404 → '못 찾음', Node 와 같게) |
| 5 | `danji` | Python 판 완성 (12/11, 미커밋) · `--seed` CSV 가져오기는 한 번 쓰고 끝나 안 옮김 |
| 6 | `detail` (Gemini·Claude 예산) | Python 판 완성 (12/11, 미커밋) · Claude 는 공식 SDK (`requirements.txt` anthropic==0.122.0, Claude 부를 때만 import) · AI 설정은 `ai_spec.mjs` 가 index.html 에서 뽑은 `ai_spec.json` |
| 7 | `feed` (조립) | Python 판 완성 (12/11, 미커밋) · `feed.yml` 은 아직 Node — 아래 '비교만' 기간 뒤 교체 |

- 규칙: Python 기본 라이브러리만 (Actions 에 설치 없음 · 예외: Claude 호출만 `anthropic`) · 검사는 `python -m pytest scripts/verify/test_*.py -q` · 비교 검사(`test_same_as_node`)는 Node 판을 지울 때 같이 지운다

## 3~7단계: 한꺼번에 교체 전 '비교만' 기간 (12/11 사용자 결정 · 같은 날 검토 반영)

`feed.yml` 의 '공고 받기' 는 Node 그대로 두고, Node 가 실제로 받은 출처 응답을 녹화해 Python 판에 다시 돌려 결과를 비교한다.
사이트·공식 API·AI 에 새 요청이 없고(게시판 부담 그대로), Python 은 파일을 쓰지 않는다. 비교는 커밋·IndexNow 가 끝난 뒤 맨 끝 단계라 결과와 상관없이 피드는 이미 반영된다.

```mermaid
flowchart TD
  A["공고 받기: node --import record.mjs feed.mjs"] -->|"출처 응답만 녹화 · 응답은 바로 돌려주고 녹화는 뒤에서<br/>(키 모양·조각 지움 · PDF·AI 호스트 제외 · 녹화 실패는 무시)"| R[("RUNNER_TEMP/feed_rec.jsonl")]
  A --> N["Node 결과 feed/notices.json"]
  A --> PG["공고 페이지: pages.py · compare_report.py<br/>실패하면 ::warning:: 후 .mjs 로"]
  PG --> C["바뀌었으면 커밋"] --> I["IndexNow"]
  S["실행 전 danji.json 복사"] --> P
  I --> P["비교만 (5분 제한 · continue-on-error): compare_live.py<br/>녹화 재생 · 녹화에 없는 요청은 즉시 예외 · 시계는 녹화 시작 시각"]
  R --> P
  P -->|"Python 출처 읽기 → 단지 연결 → 합치기"| X{"출처 칸 14개 + 순서 비교"}
  N --> X
  X -->|같음| OK["로그: 일치 N건"]
  X -->|다름| W["::warning:: 다른 공고·칸 (요청 주소는 안 찍음 · 키 모양 ***)"]
```

- 비교 칸: id·org·title·region·kind·posted·from·to·url·time·startOnly·direct·closed·danji (상세·enrich·단지 갱신은 이 칸을 안 바꿈 — 그 부분은 `test_feed.py`·`test_detail.py`·`test_enrich.py`·`test_danji.py` 가 저장소 데이터로 비교)
- 검사 (`test_feed.py`): 녹화를 켜도·끄기만 해도·녹화 파일을 못 써도·응답이 읽는 도중 끊겨도 Node 결과 바이트 단위로 같음 · 가짜 키를 여러 모양으로 주소·본문·헤더에 넣어도 녹화·로그에 안 남음 · 녹화에 없는 요청은 실제 접속 0번 · 출처는 목록 순서로 모이고 하나가 실패해도 나머지 그대로
- Actions: `actions/setup-python@v7` 로 3.12 고정 (이 PC 3.12.10) · `TZ=UTC` 로도 검사 같음
- 동시 접근: `net.py` 가 사이트별 잠금으로 간격·robots 기록을 지킴. 출처 5개 중 같은 사이트는 LH·마이홈(`apis.data.go.kr`)뿐이고 둘 다 공식 API 라 간격 없이 부름(Node 와 같음). 단지 갱신(soco)은 출처 읽기가 끝난 뒤 순서대로
- 끝내는 조건: 아래 '남은 일' 의 교체 기준을 채우면 '공고 받기' 를 `python3 scripts/feed.py` 로 · Node 파일·record.mjs·compare_live.py·비교 검사·pages 대비책 삭제

## 남은 일 (12/11 검토에서 미룬 것)

- 비교 단계에 enrich 까지 같은 입력으로 돌려 notices.json 전체 비교 (AI 칸 제외)
- 교체 기준 정하기: 실제 갱신 N회 연속 불일치 0 · 그 안에 새 공고가 생긴 회차와 출처 실패 회차 포함
- KST 자정 전후 실행에서 시계 고정 때문에 생기는 가짜 불일치 확인 방법
- `localeCompare` 흉내(`jsfmt.locale_key`)의 한글·영문·숫자 섞인 제목 테스트 보강
- detail 교체 시점에 Actions 에서 `anthropic` 설치 (`pip install -r requirements.txt`)
- 연도 기본값 세 곳(`sources/elyes.py` 제목 날짜 · `enrich.py` 일정 · `feed.py` parse_due)은 Node 와 같게 실행 PC 의 현지 시각(Actions = UTC)을 씀 → KST 1월 1일 0~9시에만 작년으로 볼 수 있음. Node 를 지운 뒤 `Asia/Seoul` 로 바꿀지 결정
- 이 PC 에서 `check.py` 는 `PYTHONUTF8=1` 이 있어야 돎 (자식 `csp.py` 출력이 cp949 라 읽기 실패 → 출력 None) — 이번 이전과 무관한 원래 문제
