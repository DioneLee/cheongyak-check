# IndexNow 알림 (2026-12-03)

구글 색인 요청 할당량이 계속 차서, 공고 페이지가 새로 생기거나 바뀌거나 지워지면 IndexNow(빙·얀덱스 등)와 네이버 서치어드바이저에 자동으로 알린다.

```mermaid
flowchart TD
  A[공고 받기 → 공고 페이지 만들기] --> B[바뀌었으면 커밋]
  B -->|커밋 직전| L["git diff --cached --name-status -- n → RUNNER_TEMP/indexnow.txt<br/>(A 새·M 바뀜·D 지움)"]
  L --> P[push]
  P --> C{IndexNow 알림 단계 · continue-on-error}
  C -->|n/아이디.html 변경 없음 · 키 없음 · 키 파일과 다름| X[로그만 남기고 끝]
  C -->|있음| U["주소: / + /n/ + /n/아이디 (지운 것 포함) · 최대 100개"]
  U --> W{"키 파일 /{키}.txt 와 첫 새 주소가 200?<br/>(지운 페이지는 확인 안 함)"}
  W -->|아니오 · 15초 뒤 다시| W
  W -->|5분 넘음| S[로그: 사이트 반영 안 됨 → 건너뜀]
  W -->|예| I[POST api.indexnow.org/indexnow]
  I --> N[POST searchadvisor.naver.com/indexnow]
  N --> R[응답 코드만 로그]
```

- 키: GitHub 저장소 **Variables** `INDEXNOW_KEY` (비밀값 아님) · 저장소 루트 `{키}.txt` 내용과 같아야 보냄 · 코드에는 키 없음
- 본문: `{ host, key, keyLocation, urlList }`, 두 곳에 같은 본문 · 홈은 끝 슬래시 없이 (네이버가 `…pages.dev/` 를 422 로 거절, 2026-12-03 · 고친 뒤 수동 전송 두 곳 다 200)
- 검사: `python -m pytest scripts/verify/test_indexnow.py -q` (가짜 fetch · Node 판과 비교)
- 손으로 보내기: `INDEXNOW_KEY=<키> python scripts/indexnow.py <목록 파일>` (목록 줄 `M<tab>n/아이디.html`)
