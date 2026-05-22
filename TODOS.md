# TODOS

## P0 — File-Based Prompt Externalization

**What:** Move each agent's system prompt out of Python source code and into standalone markdown files under `backend/app/prompts/` (e.g., `analyzer.md`, `micro_audit.md`, `topology_audit.md`, `synthesizer.md`). Backend reads files at startup with fallback to hardcoded defaults.

**Why:** Prompts are strategic decisions that change infrequently. Keeping them in Python source couples behavior to code — any prompt tweak requires a code commit and redeploy. File-based prompts let the prompt be edited without touching Python, and decouples prompt iteration from code releases.

**Context:** Originally scoped as a DB-backed CRUD API with hot-reload. Revised during plan-eng-review (2026-05-22) to file-based approach — hot-reload was deemed unnecessary for infrequently-changed strategic prompts. The DB/admin-API approach is explicitly deferred.

**Implementation notes:**
- Follow the existing `_load_taxonomy()` pattern in `analyzer.py` — read file at module load time, fallback to hardcoded string on any exception.
- **Analyzer prompt is a template string** with `{taxonomy_block}` variable — load with `Path(...).read_text()` then call `.format(taxonomy_block=_TAXONOMY_BLOCK)` at use site. The other three prompts are static strings.
- Prompt files must be included in the Docker image (covered by `COPY . /app`) or mounted as a volume for external editing.
- Add startup log `INFO prompt_loaded path=... agent=...` and `WARNING prompt_fallback agent=...` for observability.

**Pros:** Zero infra (no DB table, no admin API, no auth problem). Prompts are readable text files, decoupled from Python source.
**Cons:** Requires process restart to pick up changes (not true hot-reload). Files must be in the Docker image.

**Depends on:** P1+P2 shipping first (shared helpers and constants in place).
