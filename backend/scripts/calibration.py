#!/usr/bin/env python3
"""
RAG calibration: 10-query recall test covering 8 Annex III domains.

Measures top-20 recall at min_score=0.005 for required articles.
Outputs a hit/miss report and confirms recall >= 90%.

Usage:
    cd backend
    source .venv/bin/activate
    python scripts/calibration.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from app.rag.hybrid_retriever import hybrid_search

# 10 representative queries — one per Annex III domain (8) + 2 key cross-cutting articles
CALIBRATION_QUERIES: list[dict] = [
    {
        "domain": "biometrics",
        "query": "real-time biometric identification public spaces prohibition",
        "required": ["art-5", "art-10", "art-13", "annex-III"],
    },
    {
        "domain": "critical_infrastructure",
        "query": "safety component critical infrastructure risk management AI",
        "required": ["art-9", "art-13", "art-14", "art-15", "annex-III"],
    },
    {
        "domain": "education",
        "query": "AI system educational vocational training transparency human oversight",
        "required": ["art-13", "art-14", "art-15", "annex-III"],
    },
    {
        "domain": "employment",
        "query": "automated recruitment hiring workers management decision AI",
        "required": ["art-13", "art-14", "annex-III"],
    },
    {
        "domain": "essential_services",
        "query": "creditworthiness insurance benefits essential services AI accuracy",
        "required": ["art-13", "art-14", "art-15", "annex-III"],
    },
    {
        "domain": "law_enforcement",
        "query": "law enforcement criminal risk assessment prediction AI prohibited",
        "required": ["art-5", "art-9", "art-13", "art-14", "annex-III"],
    },
    {
        "domain": "migration_border",
        "query": "migration asylum border control biometric surveillance prohibition",
        "required": ["art-5", "art-13", "art-14", "annex-III"],
    },
    {
        "domain": "justice_democracy",
        "query": "judicial administration democratic processes automated decision AI",
        "required": ["art-13", "art-14", "annex-III"],
    },
    {
        "domain": "transparency_obligations",
        "query": "Article 50 transparency obligation providers deployers AI systems",
        "required": ["art-50"],
    },
    {
        "domain": "gpai_systemic_risk",
        "query": "general-purpose AI model systemic risk obligations providers",
        "required": ["art-51", "art-55"],
    },
]


def _chunk_matches(chunk_id: str, required_id: str) -> bool:
    """Check if a retrieved chunk_id satisfies a required_id.

    Annex III is ingested as a single 'annex-III' chunk; required_articles.json
    uses 'annex-iii-N' sub-point IDs that don't exist as separate vectors.
    We match 'annex-iii-*' → 'annex-III'.
    """
    if required_id.lower().startswith("annex-iii"):
        return chunk_id.lower() in ("annex-iii", "annex-III".lower())
    return chunk_id == required_id


async def run_calibration() -> None:
    total_required = 0
    total_hits = 0

    print("=" * 72)
    print("RAG CALIBRATION REPORT — top-20 recall at min_score=0.005")
    print("=" * 72)

    for spec in CALIBRATION_QUERIES:
        domain = spec["domain"]
        query = spec["query"]
        required: list[str] = spec["required"]

        results = await hybrid_search(query, top_k=20, min_score=0.005)
        retrieved_ids = {r.get("node_id", "") for r in results}

        hits: list[str] = []
        misses: list[str] = []
        for req_id in required:
            matched = any(_chunk_matches(rid, req_id) for rid in retrieved_ids)
            if matched:
                hits.append(req_id)
            else:
                misses.append(req_id)

        total_required += len(required)
        total_hits += len(hits)
        recall_pct = len(hits) / len(required) * 100 if required else 100.0
        status = "PASS" if recall_pct >= 90 else "FAIL"

        print(f"\n[{status}] {domain}")
        print(f"  query   : {query[:65]}")
        print(f"  required: {required}")
        print(f"  hits    : {hits}")
        if misses:
            print(f"  MISSED  : {misses}")
        print(f"  recall  : {len(hits)}/{len(required)} = {recall_pct:.0f}%")

        if results:
            top3 = [r.get("node_id", "?") for r in results[:3]]
            print(f"  top-3   : {top3}")

    overall_recall = total_hits / total_required * 100 if total_required else 0.0
    overall_status = "PASS" if overall_recall >= 90 else "FAIL"

    print("\n" + "=" * 72)
    print(f"OVERALL [{overall_status}]: {total_hits}/{total_required} required articles hit = {overall_recall:.1f}%")
    print("Target: ≥ 90%")
    print("=" * 72)

    if overall_recall < 90:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_calibration())
