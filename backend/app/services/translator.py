"""On-demand report translator.

Produces a machine-translated copy of a finished ``GapReport`` in a target
locale. Only the human-readable fields — each gap's ``title``/``description``/
``suggestion`` and the report's ``executive_summary`` — are translated. All
structural fields (``id``, ``severity``, ``tags``, ``confidence``,
``references`` incl. ``references.text``, ``node_id`` …) are preserved by
construction: the translated strings are mapped back onto a copy of the
original report by gap id, so the model never has the opportunity to drop or
mangle them.

A single LLM call translates the whole report (cross-gap term consistency for
free) with a fixed legal-term glossary in the prompt — see design Decision 4.
On any failure (LLM error, malformed JSON, model-validation failure) the
original report is returned untouched and ``translation_failed`` is logged; we
never return a partial or malformed report (design Risks / Requirement
"Translation Failure Does Not Corrupt The Report").
"""

from __future__ import annotations

import json

import structlog

from app.models.report import GapReport
from app.services import get_default_model, get_llm_client
from app.services.llm_utils import LANGUAGE_NAMES, _parse_llm_json
from app.services.retry import call_with_retry

_log = structlog.get_logger()

# Fixed EU AI Act legal-term glossary. Keeps high-stakes terminology consistent
# and authoritative across every gap in the translated copy. en → zh-Hant.
_GLOSSARY_ZH_HANT = {
    "high-risk": "高風險",
    "prohibited": "禁止",
    "conformity assessment": "符合性評估",
    "transparency": "透明度",
    "human oversight": "人為監督",
    "risk management system": "風險管理系統",
    "technical documentation": "技術文件",
    "provider": "提供者",
    "deployer": "部署者",
    "general-purpose AI": "通用型人工智慧",
    "fundamental rights": "基本權利",
    "data governance": "資料治理",
    "post-market monitoring": "上市後監控",
    "CE marking": "CE 標誌",
}

_GLOSSARIES = {"zh-Hant": _GLOSSARY_ZH_HANT}


def _glossary_block(target: str) -> str:
    glossary = _GLOSSARIES.get(target)
    if not glossary:
        return ""
    lines = "\n".join(f'- "{en}" → "{zh}"' for en, zh in glossary.items())
    return f"\n\nUse this fixed legal-term glossary consistently:\n{lines}"


def _build_payload(report: GapReport) -> dict:
    """Extract only the translatable fields, keyed by a positional index.

    Gap ``id`` values are NOT unique across a report (the auditor assigns
    per-feature-local ids like ``gap-01``), so we key by list position ``i``
    over the concatenation of gaps + emergent_risks — never by ``id``.
    """
    all_gaps = list(report.gaps) + list(report.emergent_risks)
    items = [
        {"i": idx, "title": g.title, "description": g.description, "suggestion": g.suggestion}
        for idx, g in enumerate(all_gaps)
    ]
    return {"executive_summary": report.executive_summary or "", "items": items}


def _apply_translations(report: GapReport, translated: dict, target: str) -> GapReport:
    """Map translated strings back onto a copy of the report by position.

    Structural fields are copied verbatim from the original — only the four
    human-readable fields are replaced. Any gap missing from the LLM output
    keeps its original text (no partial corruption at the field level). Keyed
    by positional index because gap ids are not unique (see _build_payload).
    """
    by_idx: dict[int, dict] = {}
    for item in translated.get("items", []):
        if isinstance(item, dict) and "i" in item:
            try:
                by_idx[int(item["i"])] = item
            except (TypeError, ValueError):
                continue

    def translate_at(gap, idx: int):
        t = by_idx.get(idx)
        if not t:
            return gap.model_copy()
        return gap.model_copy(
            update={
                "title": t.get("title") or gap.title,
                "description": t.get("description") or gap.description,
                "suggestion": t.get("suggestion") or gap.suggestion,
            }
        )

    n_gaps = len(report.gaps)
    return report.model_copy(
        update={
            "gaps": [translate_at(g, i) for i, g in enumerate(report.gaps)],
            "emergent_risks": [translate_at(g, n_gaps + j) for j, g in enumerate(report.emergent_risks)],
            "executive_summary": translated.get("executive_summary") or report.executive_summary,
            "language": target,
            "machine_translated": True,
            "source_language": report.language,
        }
    )


async def translate_report(report: GapReport, target: str) -> GapReport:
    """Translate a finished report to ``target`` locale.

    Returns a new machine-translated ``GapReport`` on success, or the original
    report unchanged on any failure (logged as ``translation_failed``).
    """
    target_name = LANGUAGE_NAMES.get(target, target)
    payload = _build_payload(report)

    system_prompt = (
        f"You are a professional legal translator. Translate the human-readable "
        f"compliance-report text in the user's JSON into {target_name}. "
        f"Return ONLY a JSON object with the SAME shape and the SAME i indices — "
        f'{{"executive_summary": "...", "items": [{{"i": 0, "title": "...", '
        f'"description": "...", "suggestion": "..."}}]}}. '
        f"Translate ONLY the title/description/suggestion/executive_summary values. "
        f"Keep every i index exactly as given. Do not add, drop, or reorder items."
        f"{_glossary_block(target)}"
    )

    try:
        client = get_llm_client()
        model = get_default_model()
        response = await call_with_retry(
            client.chat.completions.create,
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
            ],
            temperature=0.1,
        )
        content = response.choices[0].message.content or "{}"
        parsed = _parse_llm_json(content)
        if parsed is None or not isinstance(parsed, dict):
            raise ValueError("translator returned non-JSON or non-object output")

        translated_report = _apply_translations(report, parsed, target)
        # Validate the assembled copy against the model (round-trip) — guards
        # against any field-level corruption before it leaves the service.
        GapReport.model_validate(translated_report.model_dump())
        return translated_report
    except Exception as exc:
        _log.warning(
            "translation_failed",
            job_id=report.job_id,
            target=target,
            source=report.language,
            error=type(exc).__name__,
            detail=str(exc)[:200],
        )
        return report
