# Tasks: Multi-Agent Quality Enhancement (P1+P2)

**Change:** `multi-agent-quality`
**Created:** 2026-05-22
**Source:** design.md + plan-eng-review decisions

---

## 1. Shared Helpers (P1)

- [x] 1.1 Create `backend/app/services/llm_utils.py` with `_parse_llm_json(content: str) -> Any | None` — strips markdown fences, calls `json.loads`, returns `None` on `JSONDecodeError`
- [x] 1.2 Update `analyzer.py` — replace inline parse pattern with `_parse_llm_json`; add `if parsed is None: return []` guard
- [x] 1.3 Update `auditor.py` micro-audit — replace inline parse pattern with `_parse_llm_json`; add `if parsed is None: return []` guard
- [x] 1.4 Update `auditor.py` topology-audit — replace inline parse pattern with `_parse_llm_json`; add `if parsed is None: return []` guard
- [x] 1.5 Update `synthesizer.py` — replace inline parse pattern with `_parse_llm_json`; handle `None` with `return content[:300]` fallback (keep `content` variable in scope before calling helper)
- [x] 1.6 Extract `_build_legal_reference(r: dict) -> LegalReference | None` as private helper in `auditor.py`; replace both duplicated inline patterns (micro + topology); remove unused `Literal` import from `auditor.py:16`

## 2. Domain Constants (P1)

- [x] 2.1 Add `_ANNEX_III_DOMAINS` set to `backend/app/constants.py`
- [x] 2.2 Remove `_ANNEX_III_DOMAINS` from `analyzer.py`; import from `app.constants`
- [x] 2.3 Remove `_ANNEX_III_DOMAINS` from `synthesizer.py`; import from `app.constants`
- [x] 2.4 Remove `_ANNEX_III_DOMAINS` from `retriever.py`; import from `app.constants`
- [x] 2.5 Update `tests/unit/test_retriever_phase3.py` — change import of `_ANNEX_III_DOMAINS` from `app.services.retriever` to `app.constants`

## 3. Named Constants (P2)

- [x] 3.1 Add to `backend/app/constants.py`: `MAX_CONCURRENT_LLM_CALLS = 5`, `MAX_CONCURRENT_RETRIEVAL_CALLS = 5`, `MAX_CHUNK_CHARS = 400`, `MAX_LEGAL_CHARS = 6_000`, `MAX_GAPS_IN_REPORT = 20`, `MAX_SUGGESTION_CHARS = 80`
- [x] 3.2 Update `orchestrator.py` — replace `asyncio.Semaphore(5)` with `asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)`; import from `app.constants`
- [x] 3.3 Update `auditor.py` — replace `asyncio.Semaphore(5)` with `asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)`; replace local `_MAX_CHUNK_CHARS = 400` and `_MAX_LEGAL_CHARS = 6_000` with `app.constants` imports
- [x] 3.4 Update `retriever.py` — replace `asyncio.Semaphore(5)` with `asyncio.Semaphore(MAX_CONCURRENT_RETRIEVAL_CALLS)`; import from `app.constants`
- [x] 3.5 Update `synthesizer.py` — replace `gaps[:20]` with `gaps[:MAX_GAPS_IN_REPORT]` and `g.suggestion[:80]` with `g.suggestion[:MAX_SUGGESTION_CHARS]`; import from `app.constants`

## 4. Tests

- [x] 4.1 Create `backend/tests/unit/test_llm_utils.py` — 5 tests for `_parse_llm_json` (plain JSON, fenced JSON, invalid, fenced invalid, empty string); 4 tests for `_build_legal_reference` (valid, extra fields, missing fields, non-dict)
- [x] 4.2 Add 3 call-site regression tests to verify None guards: analyzer returns `[]`, auditor returns `[]`, synthesizer returns string on None
- [x] 4.3 Run full test suite — verify all 136+ tests pass: `python -m pytest`
