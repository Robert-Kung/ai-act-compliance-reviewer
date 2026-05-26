"""Metadata store — module-level singleton for Lane C rule layer.

Loads + caches the three Lane B JSON files at import time:
  - risk_domain_to_articles.json (rule layer source)
  - obligations.json             (Lane D auditor source)
  - legal_ontology_v2.json       (with v1 fallback per tasks.md 2.3.3)

All public APIs are sync; the underlying data is small (< 1 MB) and read-only.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict

import structlog

_log = structlog.get_logger(__name__)

_CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"

_RISK_DOMAIN_PATH = _CONFIG_DIR / "risk_domain_to_articles.json"
_OBLIGATIONS_PATH = _CONFIG_DIR / "obligations.json"
_ONTOLOGY_V2_PATH = _CONFIG_DIR / "legal_ontology_v2.json"
_ONTOLOGY_V1_PATH = _CONFIG_DIR / "legal_ontology.json"


class ObligationEntry(TypedDict, total=False):
    """One row of obligations.json (Lane D-consumed, exposed here for typing)."""

    id: str
    article_id: str
    actor: str
    summary: str
    source_paragraph: str
    category: str
    # Free-form extras kept by lane B drafters
    needs_human_review: bool


class OntologyEntry(TypedDict, total=False):
    """One row of legal_ontology.json (v1 list or v2 dict shape)."""

    tech_term: str
    legal_terms: list[str]
    applicable_articles: list[str]
    annex_iii_subpoints: list[str]
    confidence: float


def _safe_load(path: Path) -> dict | list:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        _log.warning("metadata_file_missing", path=str(path))
        return {}
    except json.JSONDecodeError as exc:
        _log.error("metadata_file_corrupt", path=str(path), error=str(exc))
        return {}


# ── Load + index at import time ───────────────────────────────────────────────


_RISK_DOMAIN_DATA: dict = _safe_load(_RISK_DOMAIN_PATH) if _RISK_DOMAIN_PATH.exists() else {}
_OBLIGATIONS_DATA: dict = _safe_load(_OBLIGATIONS_PATH) if _OBLIGATIONS_PATH.exists() else {}
_ONTOLOGY_V2_DATA: dict = _safe_load(_ONTOLOGY_V2_PATH) if _ONTOLOGY_V2_PATH.exists() else {}
_ONTOLOGY_V1_DATA: dict = _safe_load(_ONTOLOGY_V1_PATH) if _ONTOLOGY_V1_PATH.exists() else {}


def _index_obligations(raw: dict) -> dict[tuple[str, str], list[ObligationEntry]]:
    """Build (article_id, actor) → [entries] index.

    Lane B's obligations.json layout: { "_meta": {...}, "entries": [ {...}, ... ] }.
    We tolerate a list at root, or under "entries" / "obligations".
    """
    rows = None
    if isinstance(raw, dict):
        rows = raw.get("entries") or raw.get("obligations")
    else:
        rows = raw
    if not isinstance(rows, list):
        return {}
    index: dict[tuple[str, str], list[ObligationEntry]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        art = row.get("article_id")
        actor = row.get("actor")
        if not art or not actor:
            continue
        index.setdefault((art, actor), []).append(row)  # type: ignore[arg-type]
    return index


def _index_ontology_v2(raw: dict) -> dict[str, OntologyEntry]:
    """Build tech_term → entry index from v2 (list-shaped)."""
    entries = raw.get("tech_to_legal") if isinstance(raw, dict) else None
    if not isinstance(entries, list):
        return {}
    return {
        e["tech_term"].lower(): e  # type: ignore[assignment]
        for e in entries
        if isinstance(e, dict) and e.get("tech_term")
    }


def _index_ontology_v1(raw: dict) -> dict[str, OntologyEntry]:
    """Build tech_term → entry index from v1 (dict-shaped: tech_term → [legal_terms])."""
    entries = raw.get("tech_to_legal") if isinstance(raw, dict) else None
    if not isinstance(entries, dict):
        return {}
    out: dict[str, OntologyEntry] = {}
    for term, legal in entries.items():
        if not isinstance(legal, list):
            continue
        out[term.lower()] = {
            "tech_term": term,
            "legal_terms": [str(x) for x in legal],
            "applicable_articles": [],
            "annex_iii_subpoints": [],
            "confidence": 0.5,
        }
    return out


_OBLIGATIONS_INDEX: dict[tuple[str, str], list[ObligationEntry]] = _index_obligations(_OBLIGATIONS_DATA)
_ONTOLOGY_V2_INDEX: dict[str, OntologyEntry] = _index_ontology_v2(_ONTOLOGY_V2_DATA)
_ONTOLOGY_V1_INDEX: dict[str, OntologyEntry] = _index_ontology_v1(_ONTOLOGY_V1_DATA)


# ── Public API ────────────────────────────────────────────────────────────────


def required_articles(risk_domain: str) -> set[str]:
    """Return the union of `required_articles[]` + `annex_subpoints[]` for the domain.

    Empty set + structlog.warning if the domain is unknown (F1).
    """
    entry = _RISK_DOMAIN_DATA.get(risk_domain) if isinstance(_RISK_DOMAIN_DATA, dict) else None
    if not isinstance(entry, dict):
        _log.warning("metadata_unknown_risk_domain", risk_domain=risk_domain)
        return set()
    ids: set[str] = set()
    for v in entry.get("required_articles", []) or []:
        if isinstance(v, str) and v:
            ids.add(v)
    for v in entry.get("annex_subpoints", []) or []:
        if isinstance(v, str) and v:
            ids.add(v)
    return ids


def concepts_for_domain(risk_domain: str) -> set[str]:
    """Return the concept names associated with a risk_domain (empty if unknown)."""
    entry = _RISK_DOMAIN_DATA.get(risk_domain) if isinstance(_RISK_DOMAIN_DATA, dict) else None
    if not isinstance(entry, dict):
        return set()
    return {c for c in entry.get("concepts", []) or [] if isinstance(c, str) and c}


def obligations(article_id: str, actor: str) -> list[ObligationEntry]:
    """Return obligation entries for (article_id, actor). Empty list + warn if missing."""
    rows = _OBLIGATIONS_INDEX.get((article_id, actor))
    if not rows:
        _log.warning("obligations_missing", article_id=article_id, actor=actor)
        return []
    return list(rows)


def ontology_lookup(tech_term: str) -> OntologyEntry | None:
    """Look up a tech_term in v2; fall back to v1 if absent."""
    if not tech_term:
        return None
    key = tech_term.lower()
    if key in _ONTOLOGY_V2_INDEX:
        return _ONTOLOGY_V2_INDEX[key]
    if key in _ONTOLOGY_V1_INDEX:
        _log.info("ontology_v1_fallback", tech_term=tech_term)
        return _ONTOLOGY_V1_INDEX[key]
    return None


def all_known_risk_domains() -> set[str]:
    """Return the set of risk_domain keys present in the metadata (sans `_meta`)."""
    if not isinstance(_RISK_DOMAIN_DATA, dict):
        return set()
    return {k for k in _RISK_DOMAIN_DATA.keys() if not k.startswith("_")}
