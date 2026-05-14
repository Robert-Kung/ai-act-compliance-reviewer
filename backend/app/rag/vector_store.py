"""Vector store operations — Qdrant client wrapper."""

from app.config import get_settings


async def get_qdrant_client():
    """Get Qdrant client instance."""
    from qdrant_client import AsyncQdrantClient

    settings = get_settings()
    return AsyncQdrantClient(host=settings.qdrant_host, port=settings.qdrant_port)


async def embed_text(text: str) -> list[float]:
    """
    Generate embedding for a text string using the configured embedding provider.

    Supports:
    - Local BGE-M3 server (OpenAI-compatible API)
    - OpenAI text-embedding-3-small (fallback)
    """
    settings = get_settings()

    if settings.embedding_provider == "local":
        import httpx

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{settings.embedding_server_base_url}/v1/embeddings",
                json={"input": text, "model": settings.embedding_model},
            )
            resp.raise_for_status()
            return resp.json()["data"][0]["embedding"]
    else:
        from openai import AsyncOpenAI

        client = AsyncOpenAI(api_key=settings.openai_api_key)
        resp = await client.embeddings.create(
            input=text, model=settings.openai_embedding_model
        )
        return resp.data[0].embedding
