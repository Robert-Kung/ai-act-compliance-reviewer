"""Configuration management using pydantic-settings."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # --- Application ---
    app_name: str = "AI Act Guardian"
    app_version: str = "0.1.0"
    debug: bool = False

    # --- LLM Provider Selection ---
    # "local" = vLLM/local OpenAI-compatible, "gemini" = Google, "openai" = OpenAI
    llm_provider: Literal["local", "gemini", "openai"] = "local"

    # --- vLLM / Local LLM (OpenAI-compatible) ---
    vllm_base_url: str = "http://llm-server:8000/v1"
    vllm_api_key: str = "not-needed"
    vllm_default_model: str = "gpt-oss-20b"

    # --- Google Gemini (fallback / heavy reasoning) ---
    gemini_api_key: str = ""
    gemini_model: str = "gemini-1.5-pro"

    # --- OpenAI (fallback) ---
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"

    # --- Embedding ---
    embedding_provider: Literal["local", "openai"] = "local"
    embedding_server_base_url: str = "http://embedding-server:8000"
    embedding_model: str = "text-embedding-nomic-embed-text-v2-moe"
    openai_embedding_model: str = "text-embedding-3-small"

    # --- Qdrant (Vector DB) ---
    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_collection: str = "eu_ai_act_chunks"

    # --- Neo4j (Graph DB) ---
    neo4j_uri: str = "bolt://neo4j:7687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "changeme"

    # --- PostgreSQL (Metadata DB) ---
    postgres_dsn: str = "postgresql+asyncpg://guardian:guardian@postgres:5432/guardian"

    # --- CORS ---
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


@lru_cache
def get_settings() -> Settings:
    """Cached settings singleton."""
    return Settings()
