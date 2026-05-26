"""Graph store operations — Neo4j driver + enriched EU AI Act schema.

Node labels : Chapter | Article | Paragraph | Definition | Annex | Concept | Actor
Relationship types:
  (:Chapter)-[:CONTAINS]->(:Article)
  (:Article)-[:CONTAINS]->(:Paragraph)
  (:Article)-[:DEFINES]->(:Definition)
  (:Article)-[:REFERENCES]->(:Article)
  (:Article)-[:REFERENCES]->(:Annex)
  (:Annex)-[:REFERENCED_BY]->(:Article)
  (:Article)-[:REGULATES]->(:Concept)
  (:Article)-[:IMPOSES_OBLIGATION_ON]->(:Actor)
"""

from __future__ import annotations

import structlog

from app.config import get_settings

_log = structlog.get_logger(__name__)


def _check_surrogates(**props: str | None) -> None:
    """Reject any string property containing surrogate codepoints (0xD800-0xDFFF).

    Surrogates leak in when bytes are decoded with `errors='surrogateescape'`
    upstream. Writing them to Neo4j produces silently corrupted UTF-8 and
    breaks downstream readers, so we raise loudly instead.
    """
    for name, value in props.items():
        if value is None:
            continue
        for ch in value:
            cp = ord(ch)
            if 0xD800 <= cp <= 0xDFFF:
                _log.error(
                    "surrogate_escape_detected",
                    property=name,
                    codepoint=f"U+{cp:04X}",
                )
                raise ValueError(
                    f"surrogate codepoint U+{cp:04X} in property '{name}'; "
                    "refusing to write to Neo4j"
                )


class GraphStore:
    """Module-level Neo4j driver singleton.

    Usage:
        store = GraphStore()
        async with store.driver.session() as session:
            ...
        # At FastAPI shutdown:
        await GraphStore().close()
    """

    _instance: GraphStore | None = None
    _driver = None

    def __new__(cls) -> GraphStore:
        if cls._instance is None:
            from neo4j import AsyncGraphDatabase

            settings = get_settings()
            cls._driver = AsyncGraphDatabase.driver(
                settings.neo4j_uri,
                auth=(settings.neo4j_user, settings.neo4j_password),
            )
            cls._instance = super().__new__(cls)
        return cls._instance

    @property
    def driver(self):
        return self._driver

    async def close(self) -> None:
        if GraphStore._driver is not None:
            await GraphStore._driver.close()
            GraphStore._driver = None
            GraphStore._instance = None


# ── Schema / Constraints ──────────────────────────────────────────────────────

async def ensure_schema() -> None:
    """Create uniqueness constraints and indexes for all node types."""
    constraints = [
        "CREATE CONSTRAINT chapter_id IF NOT EXISTS FOR (n:Chapter)      REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT article_id IF NOT EXISTS FOR (n:Article)      REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT paragraph_id IF NOT EXISTS FOR (n:Paragraph)  REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT definition_id IF NOT EXISTS FOR (n:Definition) REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT annex_id IF NOT EXISTS FOR (n:Annex)          REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (n:Concept)    REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT actor_name IF NOT EXISTS FOR (n:Actor)        REQUIRE n.name IS UNIQUE",
    ]
    driver = GraphStore().driver
    async with driver.session() as session:
        for stmt in constraints:
            await session.run(stmt)


# ── Node upserts ──────────────────────────────────────────────────────────────

async def upsert_chapter(chapter_id: str, title: str) -> None:
    _check_surrogates(chapter_id=chapter_id, title=title)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Chapter {id: $id}) SET n.title = $title",
            id=chapter_id, title=title,
        )


async def upsert_article(article_id: str, title: str, text: str) -> None:
    _check_surrogates(article_id=article_id, title=title, text=text)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Article {id: $id}) SET n.title = $title, n.text = $text",
            id=article_id, title=title, text=text[:4000],
        )


async def upsert_paragraph(paragraph_id: str, article_id: str, text: str) -> None:
    _check_surrogates(paragraph_id=paragraph_id, article_id=article_id, text=text)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Paragraph {id: $id}) SET n.article_id = $article_id, n.text = $text",
            id=paragraph_id, article_id=article_id, text=text[:2000],
        )


async def upsert_concept(name: str) -> None:
    _check_surrogates(name=name)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Concept {name: $name})",
            name=name,
        )


async def upsert_actor(name: str) -> None:
    _check_surrogates(name=name)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Actor {name: $name})",
            name=name,
        )


async def upsert_definition(def_id: str, term: str, meaning: str, article_id: str) -> None:
    _check_surrogates(def_id=def_id, term=term, meaning=meaning, article_id=article_id)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Definition {id: $id}) SET n.term = $term, n.meaning = $meaning, n.article_id = $article_id",
            id=def_id, term=term, meaning=meaning[:2000], article_id=article_id,
        )


async def upsert_annex(annex_id: str, title: str, text: str, parent_id: str | None = None) -> None:
    _check_surrogates(annex_id=annex_id, title=title, text=text, parent_id=parent_id)
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Annex {id: $id}) SET n.title = $title, n.text = $text, n.parent_id = $parent_id",
            id=annex_id, title=title, text=text[:4000], parent_id=parent_id,
        )


# ── Edge creation ─────────────────────────────────────────────────────────────

async def link_chapter_article(chapter_id: str, article_id: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (c:Chapter {id: $cid}), (a:Article {id: $aid})
            MERGE (c)-[:CONTAINS]->(a)
            """,
            cid=chapter_id, aid=article_id,
        )


async def link_article_paragraph(article_id: str, paragraph_id: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (p:Paragraph {id: $pid})
            MERGE (a)-[:CONTAINS]->(p)
            """,
            aid=article_id, pid=paragraph_id,
        )


async def link_article_reference(from_id: str, to_id: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $from_id}), (b:Article {id: $to_id})
            MERGE (a)-[:REFERENCES]->(b)
            """,
            from_id=from_id, to_id=to_id,
        )


async def link_article_concept(article_id: str, concept_name: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (c:Concept {name: $name})
            MERGE (a)-[:REGULATES]->(c)
            """,
            aid=article_id, name=concept_name,
        )


async def link_article_actor(article_id: str, actor_name: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (ac:Actor {name: $name})
            MERGE (a)-[:IMPOSES_OBLIGATION_ON]->(ac)
            """,
            aid=article_id, name=actor_name,
        )


async def link_article_defines(article_id: str, definition_id: str) -> None:
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (d:Definition {id: $did})
            MERGE (a)-[:DEFINES]->(d)
            """,
            aid=article_id, did=definition_id,
        )


async def link_annex_referenced_by(annex_id: str, article_id: str) -> None:
    """Bidirectional: Article REFERENCES Annex, Annex REFERENCED_BY Article."""
    driver = GraphStore().driver
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (anx:Annex {id: $anx_id})
            MERGE (a)-[:REFERENCES]->(anx)
            MERGE (anx)-[:REFERENCED_BY]->(a)
            """,
            aid=article_id, anx_id=annex_id,
        )


# ── Query helpers ─────────────────────────────────────────────────────────────

async def query_related_nodes(node_id: str, hops: int = 2) -> list[dict]:
    """Return nodes reachable within N hops via any defined relationship."""
    if not (1 <= hops <= 5):
        raise ValueError(f"hops must be 1-5, got {hops}")
    driver = GraphStore().driver
    query = f"""
    MATCH (n {{id: $node_id}})-[:CONTAINS|REFERENCES|REFERENCED_BY|DEFINES|REGULATES|IMPOSES_OBLIGATION_ON*1..{hops}]-(related)
    RETURN DISTINCT
      coalesce(related.id, related.name) AS id,
      coalesce(related.title, related.name, related.id) AS title,
      related.text AS text
    LIMIT 20
    """
    async with driver.session() as session:
        result = await session.run(query, node_id=node_id)
        return [record.data() async for record in result]


async def query_articles_by_concept(
    concept_name: str, *, ids_only: bool = False
) -> list[dict] | list[str]:
    """Return articles regulating a given concept.

    Lane C (D16): `ids_only=True` returns `list[str]` of article ids — text comes
    from Qdrant paragraph chunks, not Neo4j's truncated 4000-char Article.text.
    Default keeps the legacy dict shape so existing callers do not break.
    """
    driver = GraphStore().driver
    async with driver.session() as session:
        if ids_only:
            result = await session.run(
                """
                MATCH (a:Article)-[:REGULATES]->(c:Concept {name: $name})
                RETURN a.id AS id
                """,
                name=concept_name,
            )
            return [record["id"] async for record in result if record["id"]]
        result = await session.run(
            """
            MATCH (a:Article)-[:REGULATES]->(c:Concept {name: $name})
            RETURN a.id AS id, a.title AS title, a.text AS text
            """,
            name=concept_name,
        )
        return [record.data() async for record in result]


async def query_articles_by_actor(
    actor_name: str, *, ids_only: bool = False
) -> list[dict] | list[str]:
    """Return articles imposing obligations on a given actor.

    Lane C: `ids_only=True` returns `list[str]` of article ids (see above).
    """
    driver = GraphStore().driver
    async with driver.session() as session:
        if ids_only:
            result = await session.run(
                """
                MATCH (a:Article)-[:IMPOSES_OBLIGATION_ON]->(ac:Actor {name: $name})
                RETURN a.id AS id
                """,
                name=actor_name,
            )
            return [record["id"] async for record in result if record["id"]]
        result = await session.run(
            """
            MATCH (a:Article)-[:IMPOSES_OBLIGATION_ON]->(ac:Actor {name: $name})
            RETURN a.id AS id, a.title AS title, a.text AS text
            """,
            name=actor_name,
        )
        return [record.data() async for record in result]


async def expand_articles_via_references(
    article_ids: set[str], hops: int = 1
) -> list[str]:
    """REFERENCES traversal restricted to Article + Annex labels.

    Used by Lane C `graph_retriever.expand_from_articles`. Concept / Actor are
    explicitly excluded — they are traversal hubs, not text sources (D12).
    """
    if not article_ids:
        return []
    if not (1 <= hops <= 3):
        raise ValueError(f"hops must be 1-3, got {hops}")
    driver = GraphStore().driver
    query = f"""
    MATCH (seed)
    WHERE seed.id IN $ids AND (seed:Article OR seed:Annex)
    MATCH (seed)-[:REFERENCES|REFERENCED_BY*1..{hops}]-(related)
    WHERE (related:Article OR related:Annex) AND related.id IS NOT NULL
    RETURN DISTINCT related.id AS id
    """
    async with driver.session() as session:
        result = await session.run(query, ids=list(article_ids))
        return [record["id"] async for record in result if record["id"]]
