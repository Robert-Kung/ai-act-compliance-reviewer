"""Compliance Auditor Agent — Two-Pass Audit (Micro + Topology) with validate_references.

Pass 1 — Micro-Audit (parallel per-feature):
  Each call receives one feature + its specific legal chunks.
  Closed-book: only cites text present in <Retrieved_Context>.
  Returns needs_more_context: true when legal basis is insufficient.

Pass 2 — Topology Auditor (sequential):
  Receives compressed feature summaries + system intended_purpose.
  Detects emergent cross-feature risks not visible at feature level.
"""

import asyncio
import json
import re
from pathlib import Path

import structlog

from app.constants import MAX_CHUNK_CHARS, MAX_CONCURRENT_LLM_CALLS, MAX_LEGAL_CHARS
from app.models.report import ComplianceGap, LegalReference
from app.services import get_default_model, get_llm_client
from app.services.llm_utils import _parse_llm_json, language_directive
from app.services.orchestrator import LegalChunk, SystemFeature
from app.services.retry import call_with_retry

_log = structlog.get_logger()

_PROMPTS_DIR = Path(__file__).parent.parent / "prompts"

# Lane D: per-feature obligation context budget. Chunk-text fallback is capped
# to keep one Article's fallback paragraph from dominating the LLM input.
_OBLIGATION_CHUNK_FALLBACK_CHARS = 500


def _lookup_obligations(article_id: str, actor: str) -> list:
    """Look up obligation entries for (article_id, actor) via metadata_store.

    Lazily imports `app.rag.metadata_store` so this module loads even before
    Lane C lands. Returns [] on any error and logs a warning.
    """
    try:
        from app.rag import metadata_store  # type: ignore[attr-defined]
    except Exception:
        return []
    try:
        return list(metadata_store.obligations(article_id, actor) or [])
    except Exception as exc:
        _log.warning(
            "obligations_lookup_failed",
            article_id=article_id,
            actor=actor,
            error=type(exc).__name__,
        )
        return []


def _obligation_entry_id(entry: object) -> str:
    """Tolerant id extractor — works for both dicts and pydantic-like objects."""
    if isinstance(entry, dict):
        return str(entry.get("id", ""))
    return str(getattr(entry, "id", "") or "")


def _known_obligation_ids() -> set[str]:
    """Return the full set of obligation entry ids from metadata_store.

    Used to reject LLM-fabricated obligation_ids (plausible but non-existent).
    Returns an empty set if metadata_store is unavailable, in which case we
    skip validation to avoid blocking the audit entirely.
    """
    try:
        from app.rag import metadata_store  # type: ignore[attr-defined]
    except Exception:
        return set()
    ids: set[str] = set()
    for entries in metadata_store._OBLIGATIONS_INDEX.values():  # noqa: SLF001
        for e in entries:
            eid = _obligation_entry_id(e)
            if eid:
                ids.add(eid)
    return ids


_KNOWN_OBLIGATION_IDS_CACHE: set[str] | None = None


def _validate_obligation_ids(raw: object) -> list[str]:
    """Filter LLM-emitted obligation_ids against the known set from obligations.json.

    Unknown ids are dropped with a structlog.warning. If the known set is empty
    (metadata_store unavailable), accept everything to fail-open rather than
    blocking the audit.
    """
    global _KNOWN_OBLIGATION_IDS_CACHE
    if _KNOWN_OBLIGATION_IDS_CACHE is None:
        _KNOWN_OBLIGATION_IDS_CACHE = _known_obligation_ids()
    known = _KNOWN_OBLIGATION_IDS_CACHE
    candidates = [
        str(oid) for oid in (raw or []) if isinstance(oid, (str, int))
    ]
    if not known:
        return candidates
    valid: list[str] = []
    for oid in candidates:
        if oid in known:
            valid.append(oid)
        else:
            _log.warning("obligation_id_unknown", obligation_id=oid)
    return valid


def _obligation_entry_summary(entry: object) -> str:
    if isinstance(entry, dict):
        return str(entry.get("summary", ""))
    return str(getattr(entry, "summary", "") or "")


def _build_obligations_context(
    feature: SystemFeature,
    retrieval_results: list[LegalChunk],
) -> str:
    """Build the <Obligations> block for the micro-audit prompt.

    For each unique `article_id` cited by the retrieved chunks, look up the
    obligation entries for every actor in `feature.triggered_actors`.
    Soft-degrade per OQ3: if an article has no obligations.json entries for
    any actor, emit the first paragraph of the matching chunk text (capped)
    plus a `structlog.warning("obligations_missing", …)`.

    Article ordering follows the first-seen order in `retrieval_results` so
    the LLM sees the highest-ranked article first. Within an article, actor
    ordering follows `feature.triggered_actors`.
    """
    actors = list(feature.get("triggered_actors") or []) or list(TRIGGERED_ACTORS_ENUM_FALLBACK)

    # Build ordered (article_id, first_chunk_text) pairs to preserve retrieval rank.
    seen_articles: dict[str, str] = {}
    for chunk in retrieval_results:
        article_id = _article_id_for_chunk(chunk)
        if not article_id or article_id in seen_articles:
            continue
        seen_articles[article_id] = chunk.get("text", "") or ""

    lines: list[str] = []
    for article_id, chunk_text in seen_articles.items():
        matched_any = False
        for actor in actors:
            entries = _lookup_obligations(article_id, actor)
            for entry in entries:
                summary = _obligation_entry_summary(entry)
                if not summary:
                    continue
                eid = _obligation_entry_id(entry)
                prefix = f"[{eid}] " if eid else ""
                lines.append(f"{prefix}{article_id} / {actor}: {summary}")
                matched_any = True
        if not matched_any:
            # Soft-degrade: use first paragraph of chunk text as the obligation surrogate.
            _log.warning("obligations_missing", article_id=article_id)
            fallback = (chunk_text.split("\n\n", 1)[0] if chunk_text else "").strip()
            if fallback:
                lines.append(
                    f"{article_id} / (no_obligation_entry): "
                    f"{fallback[:_OBLIGATION_CHUNK_FALLBACK_CHARS]}"
                )
    return "\n".join(lines)


# Local copy to avoid a cyclical import with app.services.analyzer at module load.
TRIGGERED_ACTORS_ENUM_FALLBACK: tuple[str, ...] = ("provider", "deployer", "user", "authority")


_ARTICLE_PREFIX_RE = re.compile(r"^(art-\d+)(?:-|$)")


def _article_id_for_chunk(chunk: LegalChunk) -> str:
    """Best-effort extraction of an obligations-keyable article id from a chunk.

    Strategy:
      1. Prefer the Qdrant payload's `article_id` (set by vector_reranker /
         hybrid_retriever for Article paragraph chunks).
      2. Fall back to regex-stripping the chunk_id suffix. Ingestion emits
         `art-{N}-p{n}` / `-pt-{label}` / `-def-{n}` for sub-elements; we
         capture the `art-{N}` prefix to match the obligations.json key.
      3. For Annex / Definition / standalone Article chunks where the chunk_id
         already IS the obligations key (e.g. `annex-iii-1`), return it verbatim.
    """
    article_id = (chunk.get("article_id") or "").strip()
    if article_id:
        return article_id
    node_id = (chunk.get("node_id") or "").strip()
    if not node_id:
        return ""
    m = _ARTICLE_PREFIX_RE.match(node_id)
    if m:
        return m.group(1)
    return node_id

_MICRO_AUDIT_HARDCODED = (
    "PROMPT FILE MISSING: micro_audit.md failed to load. "
    'Only cite text in <Retrieved_Context>. Return ONLY {"gaps": [], "needs_more_context": false}'
)

_TOPOLOGY_HARDCODED = (
    "PROMPT FILE MISSING: topology_audit.md failed to load. "
    'Identify emergent cross-component risks. Return ONLY {"emergent_gaps": []}'
)


def _load_prompt(filename: str, agent: str, hardcoded: str) -> str:
    path = _PROMPTS_DIR / filename
    try:
        text = path.read_text(encoding="utf-8")
        _log.info("prompt_loaded", path=str(path), agent=agent)
        return text
    except Exception:
        _log.warning("prompt_fallback", agent=agent)
        return hardcoded


MICRO_AUDIT_SYSTEM_PROMPT = _load_prompt("micro_audit.md", "micro_audit", _MICRO_AUDIT_HARDCODED)
TOPOLOGY_SYSTEM_PROMPT = _load_prompt("topology_audit.md", "topology_audit", _TOPOLOGY_HARDCODED)


def _build_legal_reference(r: dict) -> LegalReference | None:
    """Build a LegalReference from a raw dict, filtering to known fields. Returns None on failure."""
    if not isinstance(r, dict):
        return None
    try:
        return LegalReference(**{k: v for k, v in r.items() if k in LegalReference.model_fields})
    except Exception:
        return None


class HallucinationError(ValueError):
    """Raised when a gap references a node_id not found in retrieved chunks."""
    pass


def validate_references(
    gaps: list[ComplianceGap],
    retrieved_chunks: list[LegalChunk],
) -> list[ComplianceGap]:
    """Verify every gap reference node_id exists in retrieved chunks.

    Sets ref.verified = True for valid references.
    Raises HallucinationError for node_ids not in retrieved chunks.
    The caller is responsible for catching HallucinationError and discarding affected gaps.
    """
    valid_ids = {c["node_id"] for c in retrieved_chunks}
    for gap in gaps:
        all_verified = True
        for ref in gap.references:
            if ref.node_id in valid_ids:
                ref.verified = True
            else:
                ref.verified = False
                all_verified = False
                raise HallucinationError(
                    f"Fabricated reference in gap '{gap.id}': node_id '{ref.node_id}' "
                    f"not found in retrieved chunks. Valid IDs: {sorted(valid_ids)[:10]}..."
                )
        gap.verified_references = all_verified
    return gaps


def _assign_confidence_tiers(gaps: list[ComplianceGap]) -> list[ComplianceGap]:
    """Assign confidence_tier and filter noise gaps."""
    tiered: list[ComplianceGap] = []
    for gap in gaps:
        if gap.confidence >= 0.80:
            gap.confidence_tier = "confirmed"
        elif gap.confidence >= 0.40:
            gap.confidence_tier = "potential"
        else:
            gap.confidence_tier = "noise"
        if gap.confidence_tier != "noise":
            tiered.append(gap)
    return tiered


def _compress_for_topology(
    gaps_per_feature: dict[str, list[ComplianceGap]],
    features: list[SystemFeature],
) -> str:
    """Compress per-feature audit results to a compact summary for Topology Auditor."""
    lines: list[str] = []
    for feat in features:
        feat_gaps = gaps_per_feature.get(feat["name"], [])
        summary_lines = []
        for g in feat_gaps[:3]:  # Max 3 gaps per feature in summary
            summary_lines.append(f"  - [{g.severity}] {g.title} (conf={g.confidence:.2f})")
        gap_summary = "\n".join(summary_lines) if summary_lines else "  - No gaps found"
        caps = ", ".join(feat.get("capabilities", [])) or "none"
        lines.append(
            f"Feature: {feat['name']}\n"
            f"  Domain: {feat['risk_domain']} | Capabilities: {caps}\n"
            f"  Annex III: {feat.get('annex_iii_ref', 'N/A')}\n"
            f"  Findings:\n{gap_summary}"
        )
    return "\n\n".join(lines)


async def _run_micro_audit(
    feature: SystemFeature,
    chunks: list[LegalChunk],
    language: str = "en",
) -> list[ComplianceGap]:
    """Run one Micro-Audit LLM call for a single feature + its chunks."""
    client = get_llm_client()
    model = get_default_model()

    legal_text = "\n\n".join(
        f"[{c['node_id']}] {c.get('article', '')}:\n{c['text'][:MAX_CHUNK_CHARS]}"
        for c in chunks
    )[:MAX_LEGAL_CHARS]

    feature_desc = (
        f"Name: {feature['name']}\n"
        f"Domain: {feature['risk_domain']}\n"
        f"Capabilities: {', '.join(feature.get('capabilities', []))}\n"
        f"Triggered Actors: {', '.join(feature.get('triggered_actors', []) or [])}\n"
        f"Annex III Ref: {feature.get('annex_iii_ref', '')}\n"
        f"Description: {feature.get('description', '')}\n"
        f"Risk Indicators: {', '.join(feature.get('risk_indicators', []))}"
    )

    # Lane D: pre-resolved obligation summaries (per actor × per article) — primary grounding.
    obligations_text = _build_obligations_context(feature, chunks)
    obligations_block = (
        f"<Obligations>\n{obligations_text}\n</Obligations>\n\n"
        if obligations_text else ""
    )

    response = await call_with_retry(
        client.chat.completions.create,
        model=model,
        messages=[
            {"role": "system", "content": MICRO_AUDIT_SYSTEM_PROMPT + language_directive(language)},
            {
                "role": "user",
                "content": (
                    f"<System_Feature>\n{feature_desc}\n</System_Feature>\n\n"
                    f"{obligations_block}"
                    f"<Retrieved_Context>\n{legal_text}\n</Retrieved_Context>\n\n"
                    "Perform gap analysis for this single feature. "
                    "Return ONLY JSON: {\"gaps\": [...], \"needs_more_context\": false}"
                ),
            },
        ],
        temperature=0.2,
    )

    content = response.choices[0].message.content or "{}"
    parsed = _parse_llm_json(content)
    if parsed is None:
        return []
    gaps_raw = parsed.get("gaps", [])
    needs_more = bool(parsed.get("needs_more_context", False))

    gaps: list[ComplianceGap] = []
    all_chunks_for_feature = chunks

    for g in gaps_raw:
        refs: list[LegalReference] = []
        for r in g.get("references", []):
            ref = _build_legal_reference(r)
            if ref is not None:
                refs.append(ref)
        obligation_ids = _validate_obligation_ids(g.get("obligation_ids"))
        gap = ComplianceGap(
            id=g.get("id", f"gap-{len(gaps)+1:02d}"),
            severity=g.get("severity", "medium"),
            title=g.get("title", ""),
            description=g.get("description", ""),
            suggestion=g.get("suggestion", ""),
            tags=g.get("tags", []),
            confidence=g.get("confidence", 0.5),
            references=refs,
            needs_more_context=False,
            obligation_ids=obligation_ids,
        )
        # validate_references — discard gaps with hallucinated citations
        try:
            validate_references([gap], all_chunks_for_feature)
        except HallucinationError:
            continue
        gaps.append(gap)

    if needs_more and not gaps:
        # Signal that this feature needs more context via a placeholder gap
        gaps.append(ComplianceGap(
            id=f"needs-more-{feature['name'][:20].lower().replace(' ', '-')}",
            severity="low",
            title=f"Insufficient legal context for {feature['name']}",
            description="Retrieved legal chunks insufficient to complete audit for this feature.",
            suggestion="Re-retrieve with more targeted queries.",
            needs_more_context=True,
            confidence=0.0,
        ))

    return gaps


async def _run_topology_audit(
    compressed_summary: str,
    intended_purpose: str,
    language: str = "en",
) -> list[ComplianceGap]:
    """Run Topology Auditor — detects emergent cross-feature risks."""
    client = get_llm_client()
    model = get_default_model()

    response = await call_with_retry(
        client.chat.completions.create,
        model=model,
        messages=[
            {"role": "system", "content": TOPOLOGY_SYSTEM_PROMPT + language_directive(language)},
            {
                "role": "user",
                "content": (
                    f"<System_Intended_Purpose>\n{intended_purpose}\n</System_Intended_Purpose>\n\n"
                    f"<Feature_Audit_Summary>\n{compressed_summary}\n</Feature_Audit_Summary>\n\n"
                    "Identify emergent cross-component compliance risks. "
                    "Return ONLY JSON: {\"emergent_gaps\": [...]}"
                ),
            },
        ],
        temperature=0.2,
    )

    content = response.choices[0].message.content or "{}"
    parsed = _parse_llm_json(content)
    if parsed is None:
        return []
    gaps_raw = parsed.get("emergent_gaps", [])

    gaps: list[ComplianceGap] = []
    for g in gaps_raw:
        refs: list[LegalReference] = []
        for r in g.get("references", []):
            ref = _build_legal_reference(r)
            if ref is not None:
                refs.append(ref)
        obligation_ids = _validate_obligation_ids(g.get("obligation_ids"))
        gaps.append(ComplianceGap(
            id=g.get("id", f"emergent-{len(gaps)+1:02d}"),
            severity=g.get("severity", "high"),
            title=g.get("title", ""),
            description=g.get("description", ""),
            suggestion=g.get("suggestion", ""),
            tags=g.get("tags", []),
            confidence=g.get("confidence", 0.7),
            references=refs,
            emergent_risk=True,
            obligation_ids=obligation_ids,
        ))

    return gaps


async def run_auditor(
    system_features: list[SystemFeature],
    retrieval_results: dict[str, list[LegalChunk]],
    intended_purpose: str = "",
    language: str = "en",
) -> list[ComplianceGap]:
    """Two-Pass Compliance Audit.

    Pass 1: Micro-Audit — parallel per-feature, each gets its own chunk subset.
    Pass 2: Topology Auditor — sequential, detects emergent cross-feature risks.

    Returns merged gap list (Micro gaps + emergent risks), noise filtered.
    """
    if not system_features:
        return []

    semaphore = asyncio.Semaphore(MAX_CONCURRENT_LLM_CALLS)

    async def micro_audit_with_semaphore(feature: SystemFeature) -> list[ComplianceGap]:
        async with semaphore:
            chunks = retrieval_results.get(feature["name"], [])
            return await _run_micro_audit(feature, chunks, language=language)

    micro_results = await asyncio.gather(
        *[micro_audit_with_semaphore(f) for f in system_features],
        return_exceptions=True,
    )

    # Collect per-feature gaps (skip failed calls)
    gaps_per_feature: dict[str, list[ComplianceGap]] = {}
    all_micro_gaps: list[ComplianceGap] = []
    for feature, result in zip(system_features, micro_results):
        if isinstance(result, Exception):
            continue
        gaps_per_feature[feature["name"]] = result
        all_micro_gaps.extend(result)

    # Pass 2: Topology Auditor
    emergent_gaps: list[ComplianceGap] = []
    if len(system_features) > 1:
        compressed = _compress_for_topology(gaps_per_feature, system_features)
        try:
            emergent_gaps = await _run_topology_audit(compressed, intended_purpose[:2000], language=language)
        except Exception as _exc:
            _log.warning("topology_audit_skipped", error=type(_exc).__name__, detail=str(_exc)[:200])
            emergent_gaps = []

    # Merge and assign confidence tiers (filter noise)
    all_gaps = all_micro_gaps + emergent_gaps
    return _assign_confidence_tiers(all_gaps)
