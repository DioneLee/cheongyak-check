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
| 2 | `pages` · `compare_report` | |
| 3 | `feed` · `net` · `url` · `sources/elyes` | |
| 4 | `enrich` (`lib/feed-tools.js` 의 ics·calName 을 Python 에도 → 두 판 결과 비교 검사) | |
| 5 | `danji` | |
| 6 | `detail` (Gemini·Claude 예산) | |

- 규칙: Python 기본 라이브러리만 (Actions 에 설치 없음) · 검사는 `python -m pytest scripts/verify/test_*.py -q` · 비교 검사(`test_same_as_node`)는 Node 판을 지울 때 같이 지운다
