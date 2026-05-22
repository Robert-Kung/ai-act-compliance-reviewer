# Design: Multi-Agent Quality Enhancement (P1+P2)

**Change:** `multi-agent-quality`
**Reviewed:** 2026-05-22 (plan-eng-review)
**Status:** Ready to implement

---

## Context

Four agents (analyzer, auditor x2, synthesizer) each inline the same JSON-parse pattern and define `_ANNEX_III_DOMAINS` independently. Magic numbers (`5`, `400`, `6000`, `20`, `80`) are scattered without names. This creates silent regression risk on refactoring and makes tuning opaque.

**Current state:**
- `re.search + json.loads` pattern duplicated in 4 files
- `_ANNEX_III_DOMAINS` set defined 3 times (analyzer, synthesizer, retriever)
- `LegalReference` construction pattern duplicated in auditor (micro + topology)
- `asyncio.Semaphore(5)` — 3 occurrences across 2 different resource pools (LLM + DB)
- `app/constants.py` exists with one constant (`QDRANT_UPSERT_BATCH_SIZE`)

---

## Goals / Non-Goals

**Goals:**
- Extract shared JSON-parse helper into `app/services/llm_utils.py`
- Consolidate `_ANNEX_III_DOMAINS` into `app/constants.py`
- Extract `_build_legal_reference` helper within `auditor.py`
- Replace magic numbers with named constants in `app/constants.py`
- Add 12 unit tests for new pure functions + call-site None guards

**Non-Goals:**
- LangGraph architecture changes
- DB-backed prompt storage or hot-reload (tracked in TODOS.md)
- Admin UI
- Red-team prompt hardening
- Changes to external API behavior

---

## Decisions

| # | Decision | Choice | Rationale |
|---|---|---|---|
| D1 | `_parse_llm_json` return on failure | `None` | Pure function; each caller handles its own fallback (synthesizer returns `content[:300]`, agents return `[]`) |
| D2 | Constants file location | Extend `app/constants.py` | File already exists; `app/config/` is a JSON-data directory, not a Python package |
| D3 | `_build_legal_reference` placement | Private helper within `auditor.py` | Depends on `LegalReference` model; private to auditor; not in `llm_utils.py` |
| D4 | Semaphore constants | Two constants: `MAX_CONCURRENT_LLM_CALLS` (orchestrator/auditor) + `MAX_CONCURRENT_RETRIEVAL_CALLS` (retriever) | Different resource pools (LLM API vs Qdrant/Neo4j); must be independently tunable |
| D5 | Include retriever in Semaphore fix | Yes | Proposal missed `retriever.py:103`; AC already stated "retriever 一致" |
| D6 | Synthesizer call site | Use `_parse_llm_json`; handle `None` inline with `content[:300]` fallback | Synthesizer's fallback is caller logic, not parse logic |
| D7 | Test import in `test_retriever_phase3.py` | Update to import from `app.constants` | Moving `_ANNEX_III_DOMAINS` removes it from retriever; test would break without update |

---

## Risks / Trade-offs

| Risk | Mitigation |
|---|---|
| `_parse_llm_json` returns `None` → caller crashes on `.get()` | Each call site adds `if parsed is None: return []` guard; tested in T5 |
| `test_retriever_phase3.py` import breaks | Update import as part of T2 |
| Synthesizer `content[:300]` falls back on pre-strip text after refactor | Synthesizer keeps direct `content` reference before passing to helper; or extracts inline |
| `Literal` import in `auditor.py:16` already unused | Remove as part of T3 |

---

## Data Flow (unchanged by this refactor)

```
Document → Analyzer → Retriever → Auditor → Synthesizer → GapReport
                                     ↑
                       _parse_llm_json() [shared helper]
                       _build_legal_reference() [auditor-private]
                       _ANNEX_III_DOMAINS [app.constants]
```

---

## Migration Plan

No data migration needed. Pure code refactoring:
1. Create `llm_utils.py` with helpers
2. Update callers one file at a time
3. Update `constants.py`
4. Run tests (`python -m pytest`) after each file to catch regressions early

Rollback: revert affected files; no DB or infra changes.

---

## Open Questions

None — all decisions resolved in plan-eng-review.
