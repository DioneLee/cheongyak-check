// index.html 의 AI_SPEC 블록(SUB_PROMPT · NOTICE_SCHEMA) → scripts/ai_spec.json (detail.py 가 읽음 · Python 은 JS 를 못 돌려서)
// 블록을 고치면: node scripts/ai_spec.mjs   (test_detail.py 가 JSON 이 블록과 같은지 확인)
import { readFileSync, writeFileSync } from 'node:fs';
const at = p => new URL(p, import.meta.url), h = readFileSync(at('../index.html'), 'utf8'), b = h.split('// ==== AI_SPEC 시작')[1]?.split('// ==== AI_SPEC 끝')[0];
if (!b) throw new Error('index.html 에 AI_SPEC 블록이 없음');
const s = new Function(`${b.slice(b.indexOf('\n'))}\nreturn { prompt: SUB_PROMPT, schema: NOTICE_SCHEMA };`)();
writeFileSync(at('ai_spec.json'), JSON.stringify({ _: 'index.html AI_SPEC 블록(SUB_PROMPT·NOTICE_SCHEMA)에서 만든 파일 — 손으로 고치지 말 것 · 블록을 고치면 node scripts/ai_spec.mjs', ...s }, null, 1) + '\n');
