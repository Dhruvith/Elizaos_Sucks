"""Database connection management."""

import logging
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import declarative_base

from ..config.settings import get_settings

logger = logging.getLogger(__name__)

# Global engine and session factory
_engine = None
_session_factory = None


async def init_database() -> None:
    """Initialize database connection."""
    global _engine, _session_factory
    
    settings = get_settings()
    
    # Convert postgresql:// to postgresql+asyncpg:// for async support
    database_url = settings.database_url
    if database_url.startswith("postgresql://"):
        database_url = database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
    
    _engine = create_async_engine(
        database_url,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        echo=settings.debug,
        future=True
    )
    
    _session_factory = async_sessionmaker(
        _engine,
        class_=AsyncSession,
        expire_on_commit=False
    )
    
    logger.info("Database connection initialized")


async def get_database() -> AsyncGenerator[AsyncSession, None]:
    """Get database session."""
    if _session_factory is None:
        await init_database()
    
    async with _session_factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def close_database() -> None:
    """Close database connection."""
    global _engine
    if _engine:
        await _engine.dispose()
        logger.info("Database connection closed")
