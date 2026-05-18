#!/usr/bin/env python3
"""
EU AI Act knowledge ingestion script.

Usage:
    cd backend
    source .venv/bin/activate
    python scripts/ingest_knowledge.py [--dry-run] [--vectors-only] [--graph-only]

Requirements:
    - Qdrant running at QDRANT_HOST:QDRANT_PORT
    - Neo4j running at NEO4J_URI
    - Source file: backend/data/eu_ai_act/eu_ai_act_oj.xhtml

Environment variables (via .env or shell):
    QDRANT_HOST, QDRANT_PORT
    NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD
    EMBEDDING_PROVIDER  (local | openai)
    EMBEDDING_SERVER_BASE_URL   (if local)
    OPENAI_API_KEY              (if openai)
"""

import argparse
import asyncio
import sys
import time
from pathlib import Path

# Make sure the backend/ package is importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.rag.ingestion import EUAIActIngestionPipeline

SOURCE_FILE = Path(__file__).parent.parent / "data" / "eu_ai_act" / "eu_ai_act_oj.xhtml"


async def main(dry_run: bool, vectors_only: bool, graph_only: bool) -> None:
    print(f"[ingest] Source: {SOURCE_FILE}")
    if not SOURCE_FILE.exists():
        print(f"[ERROR] Source file not found: {SOURCE_FILE}")
        print("        Download it with:")
        print("        curl -sL 'https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=OJ:L_202401689'")
        print("        -o backend/data/eu_ai_act/eu_ai_act_oj.xhtml")
        sys.exit(1)

    pipeline = EUAIActIngestionPipeline(SOURCE_FILE)

    t0 = time.time()
    print("[ingest] Parsing OJ XHTML …")
    chunks = pipeline.parse()

    levels = {}
    for c in chunks:
        levels[c.metadata.level] = levels.get(c.metadata.level, 0) + 1
    print(f"[ingest] Parsed {len(chunks)} chunks in {time.time()-t0:.1f}s")
    for lvl, cnt in sorted(levels.items()):
        print(f"         {lvl:12s}: {cnt}")

    if dry_run:
        print("[ingest] Dry-run mode — skipping storage.")
        _show_sample(chunks)
        return

    if not graph_only:
        print("\n[ingest] Storing vectors in Qdrant …")
        t1 = time.time()
        stored = await pipeline.store_vectors(chunks)
        print(f"[ingest] Stored {stored} vectors in {time.time()-t1:.1f}s")

    if not vectors_only:
        print("\n[ingest] Building Neo4j graph …")
        t2 = time.time()
        edges = await pipeline.store_graph(chunks)
        print(f"[ingest] Created {edges} edges in {time.time()-t2:.1f}s")

    print(f"\n[ingest] Done in {time.time()-t0:.1f}s total.")


def _show_sample(chunks):
    """Print a few sample chunks for inspection."""
    print("\n=== Sample chunks ===")
    shown = 0
    for c in chunks:
        if c.metadata.level == "article" and shown < 3:
            print(f"\n[{c.metadata.chunk_id}] {c.metadata.title}")
            print(f"  text[:200]: {c.text[:200]}")
            print(f"  refs   : {c.references[:5]}")
            print(f"  actors : {c.actors}")
            print(f"  concepts: {c.concepts}")
            shown += 1
    print("\n=== Sample paragraph ===")
    for c in chunks:
        if c.metadata.level == "paragraph":
            print(f"\n[{c.metadata.chunk_id}] parent={c.metadata.article_id}")
            print(f"  text[:200]: {c.text[:200]}")
            print(f"  actors : {c.actors}")
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ingest EU AI Act into Qdrant + Neo4j")
    parser.add_argument("--dry-run", action="store_true", help="Parse only, skip storage")
    parser.add_argument("--vectors-only", action="store_true", help="Only store vectors (Qdrant)")
    parser.add_argument("--graph-only", action="store_true", help="Only build graph (Neo4j)")
    args = parser.parse_args()

    asyncio.run(main(args.dry_run, args.vectors_only, args.graph_only))
