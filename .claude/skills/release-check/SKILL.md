---
name: release-check
description: 청약 체크 배포 전 점검. 사용자가 "배포 전 점검", "릴리스 점검", "push 전에 확인" 이라고 하면 사용. 작업 폴더 상태 → 전체 검사 → 버전·약관·CSP 확인 → 변경기록·HANDOFF 갱신 초안 → 결과 표. 커밋·push 는 하지 않는다.
---

# 배포 전 점검 (청약 체크)

저장소 루트(`cheongyak-check`)에서 순서대로. 검사는 저장소 파일에 쓰지 않는다(임시 폴더). 고치기·커밋·push 는 이 스킬에서 하지 않는다.

1. **작업 폴더**: `git status -s` · `git log --oneline -3`
   - 바뀐 파일 목록을 표에 적는다. `.playwright-mcp/` 같은 임시 파일이 있으면 "커밋에서 뺄 것"으로 표시
   - `git fetch -q origin main && git log --oneline HEAD..origin/main` → 있으면 "push 전 `git pull --rebase origin main` 필요"
2. **전체 검사** (환경변수 `PYTHONUTF8=1 PYTHONIOENCODING=utf-8`)
   - `CHECK_PORT=8792 python scripts/verify/check.py` → 마지막 합계 줄과 NG 줄만
   - `for f in scripts/verify/*_check.mjs; do node "$f"; done` → 파일마다 통과/실패 수
   - `python scripts/verify/csp_check.py` (브라우저 CSP 차단 0건)
   - 오래 걸리거나 알려진 흔들림(`map_check.py` 건물 표시 51/52 등, HANDOFF 참고)은 "흔들림"으로 따로 적고 실패와 섞지 않는다
3. **버전·약관·CSP** (check.py 정적 검사 결과에서 확인, 따로 고치지 않음)
   - `sw.js` VERSION 과 index.html `lib/feed-tools.js?v=` 가 같은지 · index.html·lib·아이콘이 바뀌었는데 VERSION 그대로인지
   - `terms.html` 이 바뀌었으면 `TERMS_V` 도 바뀌었는지
   - `python scripts/csp.py` → "CSP 해시 같음" 인지 (다르면 `--write` 필요라고만 적기)
   - Gemini 키 문자열(check.py 정적 검사가 찾는 것)이 저장소에 없는지 — 이 파일에도 그 글자를 그대로 쓰지 않는다 (검사에 걸림)
4. **문서 초안** (파일에 쓰지 말고 대화에 초안으로)
   - `docs/work/변경기록.md` 맨 위 형식대로: 날짜 · 요청 → 한 일 → 확인 결과
   - `docs/work/HANDOFF.md` 의 지금 상태·검사 줄에서 바꿀 줄 (이전 → 이후)
5. **결과 표**로 보고

   | 항목 | 결과 | 근거(명령 출력 한 줄) |
   |---|---|---|
   | 작업 폴더 | … | … |
   | check.py | N/N | … |
   | *_check.mjs | 파일별 | … |
   | csp_check | … | … |
   | sw VERSION · ?v= | … | … |
   | TERMS_V | … | … |
   | CSP 해시 | … | … |

   - NG 가 하나라도 있으면 "배포 보류"와 고칠 방법(한 줄)
6. 마지막에 **물어본다**: "문서 초안을 파일에 반영하고 커밋할까요? (커밋 메시지 초안: …)" — 답을 받기 전에는 커밋·push 하지 않는다
