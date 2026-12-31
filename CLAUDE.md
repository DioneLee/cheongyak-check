# 청약 체크 — 프로젝트 규칙

- 새 세션은 `docs/work/HANDOFF.md` 부터 읽는다. 왜 이렇게 됐는지는 `docs/work/변경기록.md`, 설계는 `docs/design/분리설계.md`
- 작업이 끝나면 `변경기록.md` 에 요청 → 한 일 → 확인 결과를, `HANDOFF.md` 의 지금 상태·남은 일을 고친다 (대화에만 있는 결정·확인 결과를 남기기)
- 역할: 코딩·판정 무결성·PWA·자동 검사 = Claude Code / UI·디자인 토큰·아이콘 = 안티그래비티
- 판정·계산 코드는 SUITABLE HOME(../sjcu)과 같아야 한다 → 고치면 `python scripts/verify/check.py` 의 판정 동등성까지 통과
- SUITABLE HOME 저장 키 `newlywed-home-v1` 은 읽기만 (check.py 정적 검사가 막음). 테스트는 임시 Chrome 프로필 + localhost 에서만
- API 키를 코드·로그에 넣지 않는다 (공공데이터 키는 GitHub Secrets `DATA_GO_KR_KEY`). 예외: 네이버 지도 Client ID 는 `index.html` 의 `NAVER_ID` 한 곳 (공개 값 · 네이버 콘솔에 등록한 주소에서만 동작 · 2026-11-15 사용자 결정). Client Secret 은 절대 넣지 않는다 (check.py 가 확인)
- 회원가입·서버 저장은 넣지 않는다. 예외 하나: 맞춤 알림(2026-12-02 사용자 결정, `docs/design/맞춤알림.md`) — 사용자가 봇에서 '알림 켜기'를 누른 경우에만 KV 에 대화 ID + 알림 코드(유형·출생연도·월 소득 10만 원 버림·가구원 수)만 · /stop 이면 삭제 (`alerts_check.mjs` 가 확인). 방문 수는 쿠키 없는 Cloudflare Web Analytics 만 — 그 밖의 분석·추적 도구 금지 (check.py 가 확인)
- 인라인 `<script>` 를 고치면 `python scripts/csp.py --write`. 새 외부 주소는 `csp.py` 의 `SCRIPT_HOSTS`/`CONNECT` 목록에 (check.py 가 해시 확인)
- `terms.html` 을 바꾸면 index.html 의 `TERMS_V` 도 바꾼다 → 사용자가 다시 확인 (check.py 가 확인)
- 판정 문구는 단정하지 않는다: "… 보여요" + 예비 판정 줄 (판정 자체는 `elig()` 그대로)
- 피드 흐름: Actions 하루 약 4번 `feed.mjs` → `detail.mjs`(상세) → `enrich.mjs`(일정·기준) → `danji.mjs`(단지) → `notify.py`(텔레그램) → `feed/` 커밋 → `indexnow.py` · 수집은 Python 으로 옮기는 중(`docs/design/Python이전.md`, 옮긴 것: notify·indexnow·pages·compare_report)
- 배포 전 점검은 `.claude/skills/release-check` ("배포 전 점검")
- index.html·아이콘·예시를 바꾸면 `sw.js` 의 VERSION 도 바꾼다 (check.py 가 알려 줌)
- `lib/` 를 바꾸면 VERSION 과 index.html 의 `lib/feed-tools.js?v=` 를 같은 값으로 (check.py 가 확인)
- 로컬에서는 실제 Gemini 를 부르지 않는다 (`scripts/detail.mjs` 가 막음 · 검사는 가짜 응답). 꼭 부르면 `DETAIL_ALLOW_REAL=1` + `_quota.json` 커밋
- 사용자 입력(생년월일·소득·자산·관심 공고)은 브라우저에만 (맞춤 알림 코드 예외는 위). Actions 는 공고 공개 정보만 계산
- 검사: `CHECK_PORT=8792 python3 scripts/verify/check.py` · `node scripts/verify/{tools,detail,feed,cron}_check.mjs` — 검사는 저장소 파일에 쓰지 않게 (임시 폴더)
- `git add -A` 전에 `git status -s` 확인 (`.playwright-mcp/` 같은 임시 파일)
- **push 전에 항상 `git pull --rebase origin main`** (Actions 가 공고 피드 커밋을 올림)
- 커밋에 Claude 서명 줄 없음 · 커밋/push 는 확인받고 (예외: 매시간 공고 점검은 승인 없이 반영하고 보고서에 남김 · 2026-12-31 사용자 결정 · `docs/work/점검_절차.md`)

## 앱 (Android · iOS, `app/` — Capacitor 8)

- 앱 작업은 `docs/work/HANDOFF_app.md` 부터 읽는다 (설계 `docs/design/앱.md` · 스토어 초안 `docs/store/스토어.md`)
- 앱 ID 는 `app/capacitor.config.json` 의 `appId` **한 곳**에서만 바꾼다 → `node app/sync-web.mjs` 가 Android·iOS 프로젝트에 반영 (`app_bridge_check` 가 확인)
- 앱 화면은 웹 파일의 복사본(`app/www`, 저장소에 안 올림). 웹을 고치면 `sync-web` → 빌드. 앱 전용 동작은 `app/bridge.js` 에만 두고, 웹 `index.html` 의 앱 분기는 `IS_APP`/`SITE` 뿐 — **웹 동작을 바꾸지 않는다** (판정·계산 그대로)
- 업로드 키·인증서·비밀번호는 저장소 밖(`~/.cheongyak-app/keys`)에. 비밀번호는 keytool·jarsigner 가 직접 묻게 하고 어디에도 쓰지 않는다 (.gitignore 가 `*.jks` 등을 막음)
- 앱 검사: `node scripts/verify/app_bridge_check.mjs` · 에뮬레이터 화면 안 JS 는 `node scripts/verify/app_cdp.mjs "<식>"`
- 커밋 전: `git status -s` · Gemini 키 문자열(check.py 정적 검사가 찾는 것)·storePassword·keyPassword·.jks 가 커밋에 없는지 · **push 전 `git pull --rebase origin main`**
