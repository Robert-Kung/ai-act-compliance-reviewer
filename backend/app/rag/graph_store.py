"""Graph store operations — Neo4j driver wrapper."""

from app.config import get_settings


async def get_neo4j_driver():
    """Get Neo4j async driver instance."""
    from neo4j import AsyncGraphDatabase

    settings = get_settings()
    return AsyncGraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password),
    )


async def query_related_nodes(node_id: str, hops: int = 2) -> list[dict]:
    """
    Query Neo4j for nodes related to the given node within N hops.

    Returns nodes connected via REFERENCES, DEFINES, APPLIES_TO edges.
    """
    driver = await get_neo4j_driver()
    query = f"""
    MATCH (n {{id: $node_id}})-[:REFERENCES|DEFINES|APPLIES_TO*1..{hops}]-(related)
    RETURN DISTINCT related.id AS id, related.title AS title, related.text AS text
    LIMIT 20
    """
    async with driver.session() as session:
        result = await session.run(query, node_id=node_id)
        records = [record.data() async for record in result]

    await driver.close()
    return records
