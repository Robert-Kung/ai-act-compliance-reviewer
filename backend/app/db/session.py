"""PostgreSQL async engine + session factory.

The engine is built lazily on first use so tests can override the DSN
(via env / settings) before the engine is created. `Base` is the declarative
base shared with Alembic (`migrations/env.py` imports `Base.metadata`).
"""

from __future__ import annotations

from typing import AsyncIterator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models. Alembic autogenerate targets this metadata."""


_engine: Optional[AsyncEngine] = None
_sessionmaker: Optional[async_sessionmaker[AsyncSession]] = None


def get_engine() -> AsyncEngine:
    """Return the process-wide async engine, building it on first use."""
    global _engine
    if _engine is None:
        settings = get_settings()
        # pool_pre_ping: transparently recycle connections dropped by a Postgres
        # restart / idle reap instead of failing the first query on a dead conn.
        _engine = create_async_engine(
            settings.postgres_dsn, echo=settings.debug, pool_pre_ping=True
        )
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    """Return the process-wide session factory, building it on first use."""
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(
            get_engine(), class_=AsyncSession, expire_on_commit=False
        )
    return _sessionmaker


async def dispose_engine() -> None:
    """Dispose the engine and reset the cached factory (lifespan shutdown / tests)."""
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency — yields an async DB session."""
    async with get_sessionmaker()() as session:
        yield session
