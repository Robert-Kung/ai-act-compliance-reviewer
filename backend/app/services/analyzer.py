"""System Analyzer Agent — stateless per-chunk feature extractor.

Receives a single enriched chunk, outputs SystemFeature[] for AI components found.
The Map-Reduce coordination happens in orchestrator.analyze_system().
"""

import json
from pathlib import Path

import structlog

from app.constants import _ANNEX_III_DOMAINS
from app.services import get_default_model, get_llm_client
from app.services.llm_utils import _parse_llm_json
from app.services.orchestrator import SystemFeature
from app.services.retry import call_with_retry

_log = structlog.get_logger()

_TAXONOMY_PATH = Path(__file__).parent.parent / "config" / "legal_taxonomy.json"
_PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "analyzer.md"
_VALID_DOMAINS: set[str] = set()
_VALID_CAPABILITIES: set[str] = set()

# Lane D (rag-data-and-graph-alignment): canonical enums for graph-traversal hints.
# Keep in lockstep with Neo4j Concept node names (see ingestion._CONCEPT_PATTERNS)
# and the actor set used by metadata_store.obligations(article_id, actor).
LEGAL_CONCEPTS_ENUM: tuple[str, ...] = (
    "High-Risk AI System",
    "Biometric Identification",
    "Remote Biometric Identification",
    "Emotion Recognition",
    "Risk Management System",
    "Human Oversight",
    "Transparency Obligation",
    "Fundamental Rights",
    "Prohibited AI Practice",
    "Accuracy and Robustness",
    "Post-Market Monitoring",
    "General-Purpose AI Model",
    "Systemic Risk",
    "Conformity Assessment",
    "CE Marking",
)
TRIGGERED_ACTORS_ENUM: tuple[str, ...] = ("provider", "deployer", "user", "authority")

_LEGAL_CONCEPTS_LOOKUP = {c.lower(): c for c in LEGAL_CONCEPTS_ENUM}
_TRIGGERED_ACTORS_LOOKUP = {a.lower(): a for a in TRIGGERED_ACTORS_ENUM}


def _normalize_enum_list(raw: object, lookup: dict[str, str]) -> list[str]:
    """Case-insensitive match a raw list against a canonical enum lookup.

    Strips + lowercases each value, matches against the lookup, and returns
    canonical values for hits. Unknown values are silently dropped (D15 — we
    trust the prompt enum more than the LLM's spelling). Preserves first-seen
    order without duplicates.
    """
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for v in raw:
        if not isinstance(v, str):
            continue
        canonical = lookup.get(v.strip().lower())
        if canonical is not None and canonical not in seen:
            out.append(canonical)
            seen.add(canonical)
    return out

_SYSTEM_PROMPT_TEMPLATE_HARDCODED = (
    "PROMPT FILE MISSING: analyzer.md failed to load. "
    "Extract AI components and return ONLY a JSON array. "
    "<TAXONOMY_CONFIG>\n{taxonomy_block}\n</TAXONOMY_CONFIG>"
)


def _load_prompt_template() -> str:
    try:
        text = _PROMPT_PATH.read_text(encoding="utf-8")
        _log.info("prompt_loaded", path=str(_PROMPT_PATH), agent="analyzer")
        return text
    except Exception:
        _log.warning("prompt_fallback", agent="analyzer")
        return _SYSTEM_PROMPT_TEMPLATE_HARDCODED


def _load_taxonomy() -> tuple[set[str], set[str], str]:
    """Load taxonomy config; returns (valid_domains, valid_capabilities, injected_block)."""
    global _VALID_DOMAINS, _VALID_CAPABILITIES
    try:
        data = json.loads(_TAXONOMY_PATH.read_text())
        domains = set(data.get("risk_domains", {}).keys())
        caps = set(data.get("capabilities", {}).keys())
        _VALID_DOMAINS = domains
        _VALID_CAPABILITIES = caps
        # Build compact taxonomy block for prompt injection
        domain_lines = "\n".join(
            f"  - {k}: {v['label']}" for k, v in data["risk_domains"].items()
        )
        cap_lines = "\n".join(
            f"  - {k}: {v['description']}" for k, v in data["capabilities"].items()
        )
        block = f"Risk domains (risk_domain field):\n{domain_lines}\n\nCapabilities (capabilities array):\n{cap_lines}"
        return domains, caps, block
    except Exception:
        _VALID_DOMAINS = {"biometrics", "critical_infrastructure", "education", "employment",
                          "essential_services", "law_enforcement", "migration_border",
                          "justice_democracy", "general_purpose"}
        _VALID_CAPABILITIES = {"human_interaction", "synthetic_generation", "emotion_recognition"}
        return _VALID_DOMAINS, _VALID_CAPABILITIES, ""


_VALID_DOMAINS, _VALID_CAPABILITIES, _TAXONOMY_BLOCK = _load_taxonomy()
SYSTEM_PROMPT_TEMPLATE = _load_prompt_template()


async def run_analyzer_on_chunk(
    enriched_text: str,
    chunk,  # DocumentChunk — imported lazily to avoid circular import
) -> list[SystemFeature]:
    """Analyze one enriched document chunk and extract AI system features.

    Args:
        enriched_text: The chunk text prefixed with [Document: ...] [Section: ...] context.
        chunk: The original DocumentChunk for provenance metadata.

    Returns:
        List of SystemFeature dicts for AI components found in this chunk.
    """
    client = get_llm_client()
    model = get_default_model()

    prompt = SYSTEM_PROMPT_TEMPLATE.format(taxonomy_block=_TAXONOMY_BLOCK)

    response = await call_with_retry(
        client.chat.completions.create,
        model=model,
        messages=[
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": (
                    "Extract AI features from this document section. "
                    "Return ONLY a JSON array:\n\n"
                    "<doc>\n" + enriched_text[:8000] + "\n</doc>"
                ),
            },
        ],
        temperature=0.1,
    )

    content = response.choices[0].message.content or "[]"
    parsed = _parse_llm_json(content)
    if parsed is None:
        return []
    raw_features = parsed if isinstance(parsed, list) else parsed.get("features", [])

    features: list[SystemFeature] = []
    for f in raw_features:
        # Validate and sanitize risk_domain
        rd = f.get("risk_domain", "general_purpose")
        if rd not in _VALID_DOMAINS:
            rd = "general_purpose"
        # Validate capabilities
        caps = [c for c in f.get("capabilities", []) if c in _VALID_CAPABILITIES]
        # Attach provenance from the chunk; carry intended_purpose via risk_indicators[0] sentinel
        intended_purpose_val = str(f.get("intended_purpose", ""))[:500]
        # Lane D: enum-validate graph-traversal hints (silently drop unknowns).
        legal_concepts = _normalize_enum_list(f.get("legal_concepts", []), _LEGAL_CONCEPTS_LOOKUP)
        triggered_actors = _normalize_enum_list(f.get("triggered_actors", []), _TRIGGERED_ACTORS_LOOKUP)
        # Preserve original-language name; default to translated name if model omitted it.
        name_val = str(f.get("name", ""))[:200]
        original_name_val = str(f.get("original_name", name_val))[:200] or name_val
        feature = SystemFeature(
            name=name_val,
            description=str(f.get("description", ""))[:500],
            risk_domain=rd,
            capabilities=caps,
            annex_iii_ref=str(f.get("annex_iii_ref", ""))[:20],
            article_50_applies=bool(caps),
            risk_indicators=[str(r)[:200] for r in f.get("risk_indicators", [])],
            source_section=chunk.source_section,
            header_path=chunk.header_path,
            raw_text_hash=chunk.raw_text_hash,
            original_name=original_name_val,
            legal_concepts=legal_concepts,
            triggered_actors=triggered_actors,
        )
        # Attach intended_purpose as a non-TypedDict attribute (for reduce phase extraction)
        feature["_intended_purpose"] = intended_purpose_val  # type: ignore[literal-required]
        features.append(feature)

    return features



def reduce_features(
    all_features: list[SystemFeature],
) -> tuple[list[SystemFeature], str]:
    """Merge + dedup features from all chunks. Returns (deduped_sorted_list, intended_purpose).

    Dedup key: (name.lower(), risk_domain).
    On collision: merge capabilities (union), keep first occurrence's provenance.
    Priority sort: Annex III domains → general_purpose with capabilities → general_purpose without.
    """
    # Extract intended_purpose (last non-empty value wins across chunks)
    intended_purpose = ""

    seen: dict[tuple[str, str], SystemFeature] = {}
    for feat in all_features:
        key = (feat["name"].lower().strip(), feat["risk_domain"])
        if key not in seen:
            seen[key] = dict(feat)  # type: ignore[assignment]
        else:
            # Merge capabilities union
            existing_caps = set(seen[key]["capabilities"])
            new_caps = set(feat["capabilities"])
            seen[key]["capabilities"] = list(existing_caps | new_caps)
            seen[key]["article_50_applies"] = bool(seen[key]["capabilities"])
            # Merge risk_indicators union
            existing_ri = set(seen[key]["risk_indicators"])
            seen[key]["risk_indicators"] = list(existing_ri | set(feat["risk_indicators"]))
            # Lane D: union legal_concepts / triggered_actors, preserving canonical case
            # and first-seen order (the lookup already canonicalised the values).
            for field, enum_order in (
                ("legal_concepts", LEGAL_CONCEPTS_ENUM),
                ("triggered_actors", TRIGGERED_ACTORS_ENUM),
            ):
                existing = list(seen[key].get(field, []) or [])
                incoming = list(feat.get(field, []) or [])
                seen_vals: set[str] = set(existing)
                for v in incoming:
                    if v not in seen_vals:
                        existing.append(v)
                        seen_vals.add(v)
                seen[key][field] = existing  # type: ignore[literal-required]

    # Extract intended_purpose carried via _intended_purpose sentinel key
    for feat in all_features:
        ip = feat.get("_intended_purpose", "")  # type: ignore[literal-required]
        if ip and isinstance(ip, str):
            intended_purpose = ip

    # Validate: remap unknown risk_domain to general_purpose with warning
    deduped = []
    for feat in seen.values():
        if feat["risk_domain"] not in _VALID_DOMAINS:
            _log.warning("invalid_risk_domain_remapped", domain=feat["risk_domain"], feature=feat["name"])
            feat["risk_domain"] = "general_purpose"
            feat["annex_iii_ref"] = ""
        deduped.append(feat)

    # Priority sort
    def sort_key(f: SystemFeature) -> int:
        if f["risk_domain"] in _ANNEX_III_DOMAINS:
            return 0
        if f["capabilities"]:
            return 1
        return 2

    deduped.sort(key=sort_key)
    return deduped, intended_purpose
