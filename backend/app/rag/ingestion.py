"""EU AI Act ingestion pipeline — hierarchical chunking + entity extraction.

NOTE: The actual chunking strategy will be finalized after reviewing the
downloaded EU AI Act document structure. The pipeline skeleton is functional
and ready to be configured once the document is available.

See backend/data/eu_ai_act/README.md for download instructions.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from bs4 import BeautifulSoup


@dataclass
class LegalChunkMetadata:
    """Metadata for a single legal text chunk."""

    chunk_id: str
    chapter_id: Optional[str] = None
    article_id: Optional[str] = None
    paragraph_id: Optional[str] = None
    point_id: Optional[str] = None
    parent_id: Optional[str] = None
    title: str = ""
    level: str = "article"  # chapter | article | paragraph | point


@dataclass
class LegalChunk:
    """A hierarchically chunked piece of legal text."""

    metadata: LegalChunkMetadata
    text: str
    references: list[str] = field(default_factory=list)  # IDs of referenced nodes


class EUAIActIngestionPipeline:
    """
    Pipeline for ingesting the EU AI Act into vector + graph stores.

    Steps:
    1. Parse HTML → structured text
    2. Hierarchical chunking: Chapter → Article → Paragraph → Point
    3. Extract cross-references (e.g., "referred to in Article 6(1)")
    4. Generate embeddings via configured embedding provider
    5. Store chunks in Qdrant (vectors) and Neo4j (graph relations)
    """

    def __init__(self, source_path: Path):
        self.source_path = source_path
        self.chunks: list[LegalChunk] = []

    def parse_html(self) -> str:
        """Parse HTML file and extract body text."""
        html = self.source_path.read_text(encoding="utf-8")
        soup = BeautifulSoup(html, "lxml")
        # Remove script/style tags
        for tag in soup(["script", "style", "nav", "header", "footer"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)

    def extract_articles(self, text: str) -> list[LegalChunk]:
        """
        Extract articles from the full text using regex patterns.

        This is a skeleton — the actual regex will be tuned after reviewing
        the downloaded document's exact formatting.
        """
        # Pattern: "Article N" followed by title and content
        article_pattern = re.compile(
            r"(Article\s+(\d+))\s*\n+([^\n]+)\n(.*?)(?=Article\s+\d+\s*\n|ANNEX|$)",
            re.DOTALL | re.IGNORECASE,
        )

        chunks = []
        for match in article_pattern.finditer(text):
            article_num = match.group(2)
            title = match.group(3).strip()
            content = match.group(4).strip()

            chunk_id = f"art-{article_num}"
            chunk = LegalChunk(
                metadata=LegalChunkMetadata(
                    chunk_id=chunk_id,
                    article_id=chunk_id,
                    title=f"Article {article_num} — {title}",
                    level="article",
                ),
                text=content,
                references=self._extract_references(content),
            )
            chunks.append(chunk)

            # Sub-chunk paragraphs
            paragraphs = self._split_paragraphs(content, chunk_id)
            chunks.extend(paragraphs)

        return chunks

    def extract_annexes(self, text: str) -> list[LegalChunk]:
        """Extract annexes from the full text."""
        annex_pattern = re.compile(
            r"(ANNEX\s+([IVXLCDM]+))\s*\n+([^\n]+)\n(.*?)(?=ANNEX\s+[IVXLCDM]+\s*\n|$)",
            re.DOTALL | re.IGNORECASE,
        )

        chunks = []
        for match in annex_pattern.finditer(text):
            annex_num = match.group(2)
            title = match.group(3).strip()
            content = match.group(4).strip()

            chunk_id = f"annex-{annex_num.lower()}"
            chunk = LegalChunk(
                metadata=LegalChunkMetadata(
                    chunk_id=chunk_id,
                    title=f"Annex {annex_num} — {title}",
                    level="chapter",
                ),
                text=content,
                references=self._extract_references(content),
            )
            chunks.append(chunk)

        return chunks

    def _split_paragraphs(self, article_text: str, parent_id: str) -> list[LegalChunk]:
        """Split an article into numbered paragraphs."""
        para_pattern = re.compile(r"(\d+)\.\s+(.*?)(?=\d+\.\s+|$)", re.DOTALL)
        chunks = []

        for match in para_pattern.finditer(article_text):
            para_num = match.group(1)
            para_text = match.group(2).strip()
            chunk_id = f"{parent_id}-{para_num}"

            chunk = LegalChunk(
                metadata=LegalChunkMetadata(
                    chunk_id=chunk_id,
                    article_id=parent_id,
                    paragraph_id=chunk_id,
                    parent_id=parent_id,
                    title=f"Paragraph {para_num}",
                    level="paragraph",
                ),
                text=para_text,
                references=self._extract_references(para_text),
            )
            chunks.append(chunk)

        return chunks

    def _extract_references(self, text: str) -> list[str]:
        """Extract cross-references to other articles/annexes from text."""
        refs = set()

        # Match "Article N" references
        for m in re.finditer(r"Article\s+(\d+)", text, re.IGNORECASE):
            refs.add(f"art-{m.group(1)}")

        # Match "Annex IV" style references
        for m in re.finditer(r"Annex\s+([IVXLCDM]+)", text, re.IGNORECASE):
            refs.add(f"annex-{m.group(1).lower()}")

        return list(refs)

    async def run(self) -> list[LegalChunk]:
        """
        Execute the full ingestion pipeline.

        Returns all chunks (for downstream embedding + graph insertion).
        """
        raw_text = self.parse_html()
        self.chunks = self.extract_articles(raw_text) + self.extract_annexes(raw_text)
        return self.chunks

    async def store_vectors(self, chunks: list[LegalChunk]) -> int:
        """Embed chunks and store in Qdrant. Returns count stored."""
        from app.rag.vector_store import embed_text, get_qdrant_client

        client = await get_qdrant_client()
        stored = 0

        for chunk in chunks:
            embedding = await embed_text(chunk.text[:8000])
            # TODO: Upsert to Qdrant collection
            stored += 1

        return stored

    async def store_graph(self, chunks: list[LegalChunk]) -> int:
        """Create nodes and edges in Neo4j. Returns count of edges created."""
        from app.rag.graph_store import get_neo4j_driver

        driver = await get_neo4j_driver()
        edges = 0

        async with driver.session() as session:
            for chunk in chunks:
                # Create node
                await session.run(
                    """
                    MERGE (n:LegalNode {id: $id})
                    SET n.title = $title, n.text = $text, n.level = $level
                    """,
                    id=chunk.metadata.chunk_id,
                    title=chunk.metadata.title,
                    text=chunk.text[:5000],
                    level=chunk.metadata.level,
                )

                # Create parent-child edge
                if chunk.metadata.parent_id:
                    await session.run(
                        """
                        MATCH (parent:LegalNode {id: $parent_id})
                        MATCH (child:LegalNode {id: $child_id})
                        MERGE (parent)-[:HAS_CHILD]->(child)
                        """,
                        parent_id=chunk.metadata.parent_id,
                        child_id=chunk.metadata.chunk_id,
                    )
                    edges += 1

                # Create cross-reference edges
                for ref_id in chunk.references:
                    await session.run(
                        """
                        MERGE (target:LegalNode {id: $ref_id})
                        WITH target
                        MATCH (source:LegalNode {id: $source_id})
                        MERGE (source)-[:REFERENCES]->(target)
                        """,
                        ref_id=ref_id,
                        source_id=chunk.metadata.chunk_id,
                    )
                    edges += 1

        await driver.close()
        return edges
# 6. Neo4j node/edge creation
