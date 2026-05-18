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

from app.config import get_settings


async def get_neo4j_driver():
    """Return a Neo4j async driver (caller is responsible for closing it)."""
    from neo4j import AsyncGraphDatabase

    settings = get_settings()
    return AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


# ── Schema / Constraints ──────────────────────────────────────────────────────

async def ensure_schema() -> None:
    """Create uniqueness constraints and indexes for all node types."""
    driver = await get_neo4j_driver()
    constraints = [
        "CREATE CONSTRAINT chapter_id IF NOT EXISTS FOR (n:Chapter)      REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT article_id IF NOT EXISTS FOR (n:Article)      REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT paragraph_id IF NOT EXISTS FOR (n:Paragraph)  REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT definition_id IF NOT EXISTS FOR (n:Definition) REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT annex_id IF NOT EXISTS FOR (n:Annex)          REQUIRE n.id IS UNIQUE",
        "CREATE CONSTRAINT concept_name IF NOT EXISTS FOR (n:Concept)    REQUIRE n.name IS UNIQUE",
        "CREATE CONSTRAINT actor_name IF NOT EXISTS FOR (n:Actor)        REQUIRE n.name IS UNIQUE",
    ]
    async with driver.session() as session:
        for stmt in constraints:
            await session.run(stmt)
    await driver.close()


# ── Node upserts ──────────────────────────────────────────────────────────────

async def upsert_chapter(chapter_id: str, title: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Chapter {id: $id}) SET n.title = $title",
            id=chapter_id, title=title,
        )
    await driver.close()


async def upsert_article(article_id: str, title: str, text: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Article {id: $id}) SET n.title = $title, n.text = $text",
            id=article_id, title=title, text=text[:4000],
        )
    await driver.close()


async def upsert_paragraph(paragraph_id: str, article_id: str, text: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Paragraph {id: $id}) SET n.article_id = $article_id, n.text = $text",
            id=paragraph_id, article_id=article_id, text=text[:2000],
        )
    await driver.close()


async def upsert_concept(name: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Concept {name: $name})",
            name=name,
        )
    await driver.close()


async def upsert_actor(name: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Actor {name: $name})",
            name=name,
        )
    await driver.close()


async def upsert_definition(def_id: str, term: str, meaning: str, article_id: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Definition {id: $id}) SET n.term = $term, n.meaning = $meaning, n.article_id = $article_id",
            id=def_id, term=term, meaning=meaning[:2000], article_id=article_id,
        )
    await driver.close()


async def upsert_annex(annex_id: str, title: str, text: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            "MERGE (n:Annex {id: $id}) SET n.title = $title, n.text = $text",
            id=annex_id, title=title, text=text[:4000],
        )
    await driver.close()


# ── Edge creation ─────────────────────────────────────────────────────────────

async def link_chapter_article(chapter_id: str, article_id: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (c:Chapter {id: $cid}), (a:Article {id: $aid})
            MERGE (c)-[:CONTAINS]->(a)
            """,
            cid=chapter_id, aid=article_id,
        )
    await driver.close()


async def link_article_paragraph(article_id: str, paragraph_id: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (p:Paragraph {id: $pid})
            MERGE (a)-[:CONTAINS]->(p)
            """,
            aid=article_id, pid=paragraph_id,
        )
    await driver.close()


async def link_article_reference(from_id: str, to_id: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $from_id}), (b:Article {id: $to_id})
            MERGE (a)-[:REFERENCES]->(b)
            """,
            from_id=from_id, to_id=to_id,
        )
    await driver.close()


async def link_article_concept(article_id: str, concept_name: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (c:Concept {name: $name})
            MERGE (a)-[:REGULATES]->(c)
            """,
            aid=article_id, name=concept_name,
        )
    await driver.close()


async def link_article_actor(article_id: str, actor_name: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (ac:Actor {name: $name})
            MERGE (a)-[:IMPOSES_OBLIGATION_ON]->(ac)
            """,
            aid=article_id, name=actor_name,
        )
    await driver.close()


async def link_article_defines(article_id: str, definition_id: str) -> None:
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (d:Definition {id: $did})
            MERGE (a)-[:DEFINES]->(d)
            """,
            aid=article_id, did=definition_id,
        )
    await driver.close()


async def link_annex_referenced_by(annex_id: str, article_id: str) -> None:
    """Bidirectional: Article REFERENCES Annex, Annex REFERENCED_BY Article."""
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        await session.run(
            """
            MATCH (a:Article {id: $aid}), (anx:Annex {id: $anx_id})
            MERGE (a)-[:REFERENCES]->(anx)
            MERGE (anx)-[:REFERENCED_BY]->(a)
            """,
            aid=article_id, anx_id=annex_id,
        )
    await driver.close()


# ── Query helpers ─────────────────────────────────────────────────────────────

async def query_related_nodes(node_id: str, hops: int = 2) -> list[dict]:
    """Return nodes reachable within N hops via any defined relationship."""
    driver = await get_neo4j_driver()
    query = f"""
    MATCH (n {{id: $node_id}})-[:CONTAINS|REFERENCES|REGULATES|IMPOSES_OBLIGATION_ON*1..{hops}]-(related)
    RETURN DISTINCT
      coalesce(related.id, related.name) AS id,
      coalesce(related.title, related.name, related.id) AS title,
      related.text AS text
    LIMIT 20
    """
    async with driver.session() as session:
        result = await session.run(query, node_id=node_id)
        records = [record.data() async for record in result]
    await driver.close()
    return records


async def query_articles_by_concept(concept_name: str) -> list[dict]:
    """Return all articles that regulate a given concept."""
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (a:Article)-[:REGULATES]->(c:Concept {name: $name})
            RETURN a.id AS id, a.title AS title, a.text AS text
            """,
            name=concept_name,
        )
        records = [record.data() async for record in result]
    await driver.close()
    return records


async def query_articles_by_actor(actor_name: str) -> list[dict]:
    """Return all articles that impose obligations on a given actor."""
    driver = await get_neo4j_driver()
    async with driver.session() as session:
        result = await session.run(
            """
            MATCH (a:Article)-[:IMPOSES_OBLIGATION_ON]->(ac:Actor {name: $name})
            RETURN a.id AS id, a.title AS title, a.text AS text
            """,
            name=actor_name,
        )
        records = [record.data() async for record in result]
    await driver.close()
    return records

