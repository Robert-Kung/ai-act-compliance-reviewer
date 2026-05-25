"""EU AI Act ingestion pipeline — OJ XHTML parser + hierarchical chunking.

Source: EUR-Lex Official Journal XHTML (OJ:L_202401689)
  - 13 Chapters (cpt_I … cpt_XIII)
  - 226 Articles  (art_1 … art_113 + GPAI arts)
  - Paragraph divs with ids NNN.NNN  (e.g. 050.001)
  - 13 Annexes    (anx_I … anx_XIII)
  - 180 Recitals  (rct_1 … rct_180)

Graph schema (Neo4j):
  Nodes : Chapter | Article | Paragraph | Definition | Annex | Concept | Actor
  Edges : CONTAINS | REFERENCES | REFERENCED_BY | DEFINES |
          IMPOSES_OBLIGATION_ON | REGULATES
"""

import re
import unicodedata
import warnings
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

warnings.filterwarnings("ignore")
from bs4 import BeautifulSoup  # noqa: E402

# ── Known EU AI Act actors ────────────────────────────────────────────────────
_ACTOR_PATTERNS: list[tuple[str, str]] = [
    (r"\bprovider[s]?\b", "Provider"),
    (r"\bdeployer[s]?\b", "Deployer"),
    (r"\bimporter[s]?\b", "Importer"),
    (r"\bdistributor[s]?\b", "Distributor"),
    (r"\bauthorised representative[s]?\b", "Authorised Representative"),
    (r"\bnotified bod(?:y|ies)\b", "Notified Body"),
    (r"\bmarket surveillance authorit(?:y|ies)\b", "Market Surveillance Authority"),
    (r"\bAI Office\b", "AI Office"),
    (r"\bEuropean Commission\b", "European Commission"),
    (r"\buser[s]?\b", "User"),
]

# ── Known EU AI Act concepts ──────────────────────────────────────────────────
_CONCEPT_PATTERNS: list[tuple[str, str]] = [
    (r"\bhigh-risk AI system[s]?\b", "High-Risk AI System"),
    (r"\bprohibited AI (?:practice|system)[s]?\b", "Prohibited AI Practice"),
    (r"\bgeneral-purpose AI (?:model|system)[s]?\b", "General-Purpose AI Model"),
    (r"\bGPAI model[s]?\b", "General-Purpose AI Model"),
    (r"\bsystemic risk[s]?\b", "Systemic Risk"),
    (r"\bbiometric (?:identification|categorisation)[s]?\b", "Biometric Identification"),
    (r"\bremote biometric identification\b", "Remote Biometric Identification"),
    (r"\bemotional recognition[s]?\b", "Emotion Recognition"),
    (r"\bconformity assessment\b", "Conformity Assessment"),
    (r"\brisk management system[s]?\b", "Risk Management System"),
    (r"\btransparency obligation[s]?\b", "Transparency Obligation"),
    (r"\bhuman oversight\b", "Human Oversight"),
    (r"\baccuracy, robustness\b", "Accuracy and Robustness"),
    (r"\bfundamental rights?\b", "Fundamental Rights"),
    (r"\bCE marking\b", "CE Marking"),
    (r"\bpost-market monitoring\b", "Post-Market Monitoring"),
]


def _clean(text: str) -> str:
    """Normalise non-breaking spaces and strip excess whitespace.

    Raises ValueError if surrogate codepoints (0xD800-0xDFFF) are present —
    these indicate upstream encoding corruption and must not be persisted.
    """
    for ch in text:
        cp = ord(ch)
        if 0xD800 <= cp <= 0xDFFF:
            raise ValueError(
                f"surrogate codepoint U+{cp:04X} detected in input text; "
                "refusing to persist corrupted unicode"
            )
    text = unicodedata.normalize("NFKD", text)
    return re.sub(r"\s+", " ", text).strip()


# ── Data classes ─────────────────────────────────────────────────────────────

@dataclass
class LegalChunkMetadata:
    chunk_id: str
    chapter_id: Optional[str] = None
    article_id: Optional[str] = None
    paragraph_id: Optional[str] = None
    parent_id: Optional[str] = None
    title: str = ""
    level: str = "article"  # chapter | article | paragraph | definition | annex | annex_subpoint
    term: Optional[str] = None  # for definitions only


@dataclass
class LegalChunk:
    metadata: LegalChunkMetadata
    text: str
    references: list[str] = field(default_factory=list)
    actors: list[str] = field(default_factory=list)
    concepts: list[str] = field(default_factory=list)


# ── Parser helpers ────────────────────────────────────────────────────────────

def _extract_references(text: str) -> list[str]:
    refs: set[str] = set()
    # "Article 6", "Article 6(1)", "Articles 6 to 9"
    for m in re.finditer(r"Article[s]?\s+([\u00a0\d]+)(?:\((\d+)\))?", text, re.IGNORECASE):
        num = m.group(1).replace("\u00a0", "").strip()
        if num.isdigit():
            refs.add(f"art-{num}")
    # Range: "Articles 6 to 9"
    for m in re.finditer(
        r"Articles?\s+([\u00a0\d]+)\s+to\s+([\u00a0\d]+)", text, re.IGNORECASE
    ):
        start = int(m.group(1).replace("\u00a0", ""))
        end = int(m.group(2).replace("\u00a0", ""))
        for n in range(start, min(end + 1, start + 15)):
            refs.add(f"art-{n}")
    # Annex references
    for m in re.finditer(r"Annex\s+([IVXLCDM]+)", text, re.IGNORECASE):
        refs.add(f"annex-{m.group(1).upper()}")
    return list(refs)


def _extract_actors(text: str) -> list[str]:
    found: set[str] = set()
    for pattern, label in _ACTOR_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            found.add(label)
    return sorted(found)


def _extract_concepts(text: str) -> list[str]:
    found: set[str] = set()
    for pattern, label in _CONCEPT_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            found.add(label)
    return sorted(found)


# ── Main pipeline ─────────────────────────────────────────────────────────────

class EUAIActIngestionPipeline:
    """
    Parse the EU AI Act OJ XHTML and build hierarchical LegalChunks.

    Hierarchy: Chapter → Article → Paragraph
    Graph nodes: Chapter | Article | Paragraph | Concept | Actor
    """

    def __init__(self, source_path: Path):
        self.source_path = source_path
        self.chunks: list[LegalChunk] = []

    # ── Parsing ──────────────────────────────────────────────────────────────

    def _load_soup(self) -> BeautifulSoup:
        html = self.source_path.read_text(encoding="utf-8")
        return BeautifulSoup(html, "lxml")

    def _chapter_title(self, soup: BeautifulSoup, cpt_id: str) -> str:
        """Extract clean chapter title from its .tit_1 sub-element."""
        tit = soup.find(id=f"{cpt_id}.tit_1")
        if tit:
            return _clean(tit.get_text())
        # Fallback: first non-blank line after 'CHAPTER X'
        el = soup.find(id=cpt_id)
        if el:
            lines = [l.strip() for l in el.get_text().splitlines() if l.strip()]
            return lines[1] if len(lines) > 1 else lines[0]
        return cpt_id

    def _article_title(self, art_el: BeautifulSoup) -> str:
        tit = art_el.find(class_="oj-sti-art")
        if tit:
            return _clean(tit.get_text())
        return ""

    def _paragraph_chunks(
        self, art_el: BeautifulSoup, article_id: str, chapter_id: str
    ) -> list[LegalChunk]:
        """Extract paragraph-level chunks from an article element.

        Para divs have ids like '050.001', '006.002', etc.
        """
        chunks: list[LegalChunk] = []
        para_divs = art_el.find_all("div", id=re.compile(r"^\d{3}\.\d{3}$"))
        for div in para_divs:
            raw = _clean(div.get_text())
            # Strip leading "N.   " paragraph number
            text = re.sub(r"^\d+\.\s+", "", raw)
            if not text:
                continue
            para_id = div.get("id", "")
            # Derive human paragraph number from last 3 digits  (e.g. '001' → 1)
            para_num = int(para_id.split(".")[-1]) if "." in para_id else 0
            chunk_id = f"{article_id}-p{para_num}"
            chunks.append(
                LegalChunk(
                    metadata=LegalChunkMetadata(
                        chunk_id=chunk_id,
                        chapter_id=chapter_id,
                        article_id=article_id,
                        paragraph_id=chunk_id,
                        parent_id=article_id,
                        title=f"Paragraph {para_num}",
                        level="paragraph",
                    ),
                    text=text,
                    references=_extract_references(text),
                    actors=_extract_actors(text),
                    concepts=_extract_concepts(text),
                )
            )
        return chunks

    def _definition_chunks(
        self, art_el: BeautifulSoup, article_id: str, chapter_id: str
    ) -> list[LegalChunk]:
        """Extract definitions from Art.3-style articles (table-based numbered defs).

        Each definition is a <table> with rows: (N) 'term' means ...
        """
        chunks: list[LegalChunk] = []
        tables = art_el.find_all("table")
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                tds = row.find_all("td")
                if len(tds) < 2:
                    continue
                num_text = _clean(tds[0].get_text()).strip("() ")
                def_text = _clean(tds[1].get_text())
                if not def_text:
                    continue
                # Extract the term: text between quotes (various styles)
                term_match = re.search(r"[\u2018\u2019\u201c\u201d''\u0060\"]+([^'\u2019\u201d\"]+)[\u2018\u2019\u201c\u201d''\u0060\"]+\s+means", def_text)
                term = term_match.group(1).strip() if term_match else f"definition-{num_text}"
                chunk_id = f"{article_id}-def-{num_text}"
                chunks.append(
                    LegalChunk(
                        metadata=LegalChunkMetadata(
                            chunk_id=chunk_id,
                            chapter_id=chapter_id,
                            article_id=article_id,
                            parent_id=article_id,
                            title=f"Definition ({num_text}): {term}",
                            level="definition",
                            term=term,
                        ),
                        text=def_text,
                        references=_extract_references(def_text),
                        actors=_extract_actors(def_text),
                        concepts=_extract_concepts(def_text),
                    )
                )
        return chunks

    def _annex_subpoint_chunks(
        self, anx_el: BeautifulSoup, annex_id: str, annex_num: str
    ) -> list[LegalChunk]:
        """Split annex top-level numbered items (1., 2., ...) into sub-point chunks.

        Each direct-child <table> of the annex div whose first <td> matches
        `^\\d+\\.$` becomes one sub-point. Title = first heading line of the
        body (up to first colon/period); text = full body including nested
        (a)(b)(c) items.

        chunk_id rule (D5): annex-{roman_lower}-{N}
        """
        chunks: list[LegalChunk] = []
        roman_lower = annex_num.lower()
        for table in anx_el.find_all("table", recursive=False):
            first_row = table.find("tr")
            if not first_row:
                continue
            tds = first_row.find_all("td", recursive=False)
            if len(tds) < 2:
                continue
            num_text = _clean(tds[0].get_text()).strip()
            m = re.match(r"^(\d+)\.$", num_text)
            if not m:
                continue
            sub_num = int(m.group(1))
            body_text = _clean(tds[1].get_text())
            if not body_text:
                continue
            heading_match = re.match(r"^(.+?)[：:.]", body_text)
            heading = heading_match.group(1).strip() if heading_match else body_text[:120].strip()
            sub_id = f"annex-{roman_lower}-{sub_num}"
            chunks.append(
                LegalChunk(
                    metadata=LegalChunkMetadata(
                        chunk_id=sub_id,
                        parent_id=annex_id,
                        title=heading,
                        level="annex_subpoint",
                    ),
                    text=body_text,
                    references=_extract_references(body_text),
                    actors=_extract_actors(body_text),
                    concepts=_extract_concepts(body_text),
                )
            )
        return chunks

    def _table_list_chunks(
        self, art_el: BeautifulSoup, article_id: str, chapter_id: str
    ) -> list[LegalChunk]:
        """Extract list-type obligations from articles like Art.16, 66.

        Each <table> = one lettered item (a), (b), (c), etc.
        These are grouped as paragraph-level chunks under the article.
        """
        chunks: list[LegalChunk] = []
        tables = art_el.find_all("table")
        for idx, table in enumerate(tables, 1):
            rows = table.find_all("tr")
            for row in rows:
                tds = row.find_all("td")
                if len(tds) < 2:
                    continue
                point_label = _clean(tds[0].get_text()).strip("() ")
                point_text = _clean(tds[1].get_text())
                if not point_text:
                    continue
                chunk_id = f"{article_id}-pt-{point_label or idx}"
                chunks.append(
                    LegalChunk(
                        metadata=LegalChunkMetadata(
                            chunk_id=chunk_id,
                            chapter_id=chapter_id,
                            article_id=article_id,
                            paragraph_id=chunk_id,
                            parent_id=article_id,
                            title=f"Point ({point_label})",
                            level="paragraph",
                        ),
                        text=point_text,
                        references=_extract_references(point_text),
                        actors=_extract_actors(point_text),
                        concepts=_extract_concepts(point_text),
                    )
                )
        return chunks

    def parse(self) -> list[LegalChunk]:
        """
        Full parse pass.

        Returns flat list of LegalChunks at article + paragraph level,
        plus annex-level chunks.
        """
        soup = self._load_soup()
        chunks: list[LegalChunk] = []

        # ── Chapters ──────────────────────────────────────────────────────────
        roman = re.compile(r"^cpt_[IVXivx]+$")
        chapter_ids = [
            el.get("id")
            for el in soup.find_all(id=roman)
            if el.get("id") and "." not in el.get("id", "")
        ]

        for cpt_id in chapter_ids:
            chapter_title = self._chapter_title(soup, cpt_id)
            chapter_num = cpt_id.replace("cpt_", "").upper()

            # Chunk: chapter summary (just the title, used for graph node creation)
            chunks.append(
                LegalChunk(
                    metadata=LegalChunkMetadata(
                        chunk_id=cpt_id,
                        chapter_id=cpt_id,
                        title=f"Chapter {chapter_num} — {chapter_title}",
                        level="chapter",
                    ),
                    text=chapter_title,
                    references=[],
                    actors=[],
                    concepts=[],
                )
            )

            # ── Articles within this chapter ──────────────────────────────────
            cpt_el = soup.find(id=cpt_id)
            if cpt_el is None:
                continue

            art_els = cpt_el.find_all("div", id=re.compile(r"^art_\d+$"))
            for art_el in art_els:
                art_id = art_el.get("id", "")           # e.g. "art_50"
                art_num_str = art_id.replace("art_", "")
                article_id = f"art-{art_num_str}"
                art_title = self._article_title(art_el)
                art_text = _clean(art_el.get_text())

                # Article-level chunk
                chunks.append(
                    LegalChunk(
                        metadata=LegalChunkMetadata(
                            chunk_id=article_id,
                            chapter_id=cpt_id,
                            article_id=article_id,
                            title=f"Article {art_num_str}" + (f" — {art_title}" if art_title else ""),
                            level="article",
                        ),
                        text=art_text,
                        references=_extract_references(art_text),
                        actors=_extract_actors(art_text),
                        concepts=_extract_concepts(art_text),
                    )
                )

                # Sub-chunking strategy based on article type
                para_divs = art_el.find_all("div", id=re.compile(r"^\d{3}\.\d{3}$"))
                tables = art_el.find_all("table")

                if para_divs:
                    # Standard articles with numbered paragraphs
                    chunks.extend(self._paragraph_chunks(art_el, article_id, cpt_id))
                elif art_num_str == "3" and len(tables) > 10:
                    # Art.3: Definitions (79 table items)
                    chunks.extend(self._definition_chunks(art_el, article_id, cpt_id))
                elif len(tables) >= 3:
                    # List-type articles (Art.16, 66, 113, etc.)
                    chunks.extend(self._table_list_chunks(art_el, article_id, cpt_id))
                # else: short single-paragraph — article-level chunk is sufficient

        # ── Annexes ───────────────────────────────────────────────────────────
        for anx_el in soup.find_all(id=re.compile(r"^anx_[IVXivx]+$")):
            anx_id = anx_el.get("id", "")
            anx_num = anx_id.replace("anx_", "").upper()
            anx_text = _clean(anx_el.get_text())
            # Derive short title from first non-blank line after "ANNEX X"
            lines = [l.strip() for l in anx_el.get_text().splitlines() if l.strip()]
            anx_title = lines[1] if len(lines) > 1 else anx_num
            chunk_id = f"annex-{anx_num}"
            chunks.append(
                LegalChunk(
                    metadata=LegalChunkMetadata(
                        chunk_id=chunk_id,
                        title=f"Annex {anx_num} — {_clean(anx_title)}",
                        level="annex",
                    ),
                    text=anx_text,
                    references=_extract_references(anx_text),
                    actors=_extract_actors(anx_text),
                    concepts=_extract_concepts(anx_text),
                )
            )
            chunks.extend(self._annex_subpoint_chunks(anx_el, chunk_id, anx_num))

        self.chunks = chunks
        return chunks

    # ── Storage helpers ───────────────────────────────────────────────────────

    async def store_vectors(self, chunks: list[LegalChunk]) -> int:
        """Embed chunks and upsert to Qdrant with dense + sparse vectors.

        Embeds all chunks in parallel (Semaphore(10)) then upserts in batches
        of QDRANT_UPSERT_BATCH_SIZE to avoid 756 serial HTTP round-trips.
        """
        import asyncio
        import uuid

        from qdrant_client.models import PointStruct, SparseVector

        from app.constants import QDRANT_UPSERT_BATCH_SIZE
        from app.rag.vector_store import (
            build_sparse_vector,
            embed_text,
            ensure_collection,
            get_qdrant_client,
        )

        active = [c for c in chunks if c.text.strip()]
        if not active:
            return 0

        # Auto-detect embedding dimension from model
        _sample = await embed_text("test")
        await ensure_collection(vector_size=len(_sample))
        client = await get_qdrant_client()

        # Batch embed with bounded concurrency
        sem = asyncio.Semaphore(10)

        async def _embed(chunk: LegalChunk) -> list[float]:
            async with sem:
                return await embed_text(chunk.text[:8000])

        embeddings = await asyncio.gather(
            *[_embed(c) for c in active],
            return_exceptions=True,
        )

        # Build PointStructs, skipping any failed embeds
        import logging as _log
        _logger = _log.getLogger(__name__)
        points: list[PointStruct] = []
        for chunk, emb in zip(active, embeddings):
            if isinstance(emb, Exception):
                _logger.warning("embed_failed chunk_id=%s error=%s", chunk.metadata.chunk_id, emb)
                continue
            indices, values = build_sparse_vector(chunk.text)
            points.append(
                PointStruct(
                    id=str(uuid.uuid5(uuid.NAMESPACE_DNS, chunk.metadata.chunk_id)),
                    vector={
                        "dense": emb,
                        "bm25": SparseVector(indices=indices, values=values),
                    },
                    payload={
                        "chunk_id": chunk.metadata.chunk_id,
                        "article_id": chunk.metadata.article_id,
                        "chapter_id": chunk.metadata.chapter_id,
                        "paragraph_id": chunk.metadata.paragraph_id,
                        "title": chunk.metadata.title,
                        "level": chunk.metadata.level,
                        "text": chunk.text[:2000],
                        "actors": chunk.actors,
                        "concepts": chunk.concepts,
                        "term": chunk.metadata.term,
                    },
                )
            )

        # Batch upsert
        for i in range(0, len(points), QDRANT_UPSERT_BATCH_SIZE):
            batch = points[i : i + QDRANT_UPSERT_BATCH_SIZE]
            await client.upsert(collection_name="eu_ai_act_chunks", points=batch)

        return len(points)

    async def store_graph(self, chunks: list[LegalChunk]) -> int:
        """Create Neo4j nodes + edges from chunks. Returns edge count.

        Uses a single GraphStore session + explicit transaction for the entire
        batch — avoids hundreds of per-operation driver.close() cycles.
        """
        if not chunks:
            return 0

        from app.rag.graph_store import GraphStore, ensure_schema

        await ensure_schema()

        by_id: dict[str, LegalChunk] = {c.metadata.chunk_id: c for c in chunks}
        annex_ids: set[str] = {
            c.metadata.chunk_id for c in chunks if c.metadata.level == "annex"
        }
        edges = 0

        driver = GraphStore().driver
        async with driver.session() as session:
            async with await session.begin_transaction() as tx:
                for chunk in chunks:
                    lvl = chunk.metadata.level
                    if lvl == "chapter":
                        await tx.run(
                            "MERGE (n:Chapter {id: $id}) SET n.title = $title",
                            id=chunk.metadata.chunk_id,
                            title=chunk.metadata.title,
                        )

                    elif lvl == "article":
                        await tx.run(
                            "MERGE (n:Article {id: $id}) SET n.title = $title, n.text = $text",
                            id=chunk.metadata.chunk_id,
                            title=chunk.metadata.title,
                            text=chunk.text[:4000],
                        )
                        if chunk.metadata.chapter_id:
                            await tx.run(
                                "MATCH (c:Chapter {id: $cid}), (a:Article {id: $aid}) MERGE (c)-[:CONTAINS]->(a)",
                                cid=chunk.metadata.chapter_id,
                                aid=chunk.metadata.chunk_id,
                            )
                            edges += 1
                        for ref_id in chunk.references:
                            if ref_id == chunk.metadata.chunk_id:
                                continue
                            if ref_id in by_id and ref_id not in annex_ids:
                                await tx.run(
                                    "MATCH (a:Article {id: $from_id}), (b:Article {id: $to_id}) MERGE (a)-[:REFERENCES]->(b)",
                                    from_id=chunk.metadata.chunk_id,
                                    to_id=ref_id,
                                )
                                edges += 1
                            elif ref_id in annex_ids:
                                await tx.run(
                                    """
                                    MATCH (a:Article {id: $aid}), (anx:Annex {id: $anx_id})
                                    MERGE (a)-[:REFERENCES]->(anx)
                                    MERGE (anx)-[:REFERENCED_BY]->(a)
                                    """,
                                    aid=chunk.metadata.chunk_id,
                                    anx_id=ref_id,
                                )
                                edges += 1
                        for concept in chunk.concepts:
                            await tx.run(
                                "MERGE (n:Concept {name: $name})",
                                name=concept,
                            )
                            await tx.run(
                                "MATCH (a:Article {id: $aid}), (c:Concept {name: $name}) MERGE (a)-[:REGULATES]->(c)",
                                aid=chunk.metadata.chunk_id,
                                name=concept,
                            )
                            edges += 1
                        for actor in chunk.actors:
                            await tx.run(
                                "MERGE (n:Actor {name: $name})",
                                name=actor,
                            )
                            await tx.run(
                                "MATCH (a:Article {id: $aid}), (ac:Actor {name: $name}) MERGE (a)-[:IMPOSES_OBLIGATION_ON]->(ac)",
                                aid=chunk.metadata.chunk_id,
                                name=actor,
                            )
                            edges += 1

                    elif lvl == "paragraph":
                        await tx.run(
                            "MERGE (n:Paragraph {id: $id}) SET n.article_id = $article_id, n.text = $text",
                            id=chunk.metadata.chunk_id,
                            article_id=chunk.metadata.article_id or "",
                            text=chunk.text[:2000],
                        )
                        if chunk.metadata.article_id:
                            await tx.run(
                                "MATCH (a:Article {id: $aid}), (p:Paragraph {id: $pid}) MERGE (a)-[:CONTAINS]->(p)",
                                aid=chunk.metadata.article_id,
                                pid=chunk.metadata.chunk_id,
                            )
                            edges += 1

                    elif lvl == "definition":
                        await tx.run(
                            "MERGE (n:Definition {id: $id}) SET n.term = $term, n.meaning = $meaning, n.article_id = $article_id",
                            id=chunk.metadata.chunk_id,
                            term=chunk.metadata.term or "",
                            meaning=chunk.text[:2000],
                            article_id=chunk.metadata.article_id or "",
                        )
                        if chunk.metadata.article_id:
                            await tx.run(
                                "MATCH (a:Article {id: $aid}), (d:Definition {id: $did}) MERGE (a)-[:DEFINES]->(d)",
                                aid=chunk.metadata.article_id,
                                did=chunk.metadata.chunk_id,
                            )
                            edges += 1

                    elif lvl == "annex":
                        await tx.run(
                            "MERGE (n:Annex {id: $id}) SET n.title = $title, n.text = $text, n.parent_id = null",
                            id=chunk.metadata.chunk_id,
                            title=chunk.metadata.title,
                            text=chunk.text[:4000],
                        )

                    elif lvl == "annex_subpoint":
                        await tx.run(
                            "MERGE (n:Annex {id: $id}) SET n.title = $title, n.text = $text, n.parent_id = $parent_id",
                            id=chunk.metadata.chunk_id,
                            title=chunk.metadata.title,
                            text=chunk.text[:4000],
                            parent_id=chunk.metadata.parent_id,
                        )
                        if chunk.metadata.parent_id:
                            await tx.run(
                                """
                                MATCH (parent:Annex {id: $parent_id}), (child:Annex {id: $child_id})
                                MERGE (parent)-[:CONTAINS]->(child)
                                """,
                                parent_id=chunk.metadata.parent_id,
                                child_id=chunk.metadata.chunk_id,
                            )
                            edges += 1

                await tx.commit()

        return edges

    async def run(self) -> list[LegalChunk]:
        """Execute the full ingestion pipeline: parse → return chunks."""
        self.chunks = self.parse()
        return self.chunks
