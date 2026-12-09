from collections.abc import AsyncGenerator

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from cocrew.core.config import settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str) -> AsyncEngine:
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    eng = create_async_engine(url, echo=False, future=True, connect_args=connect_args)
    if url.startswith("sqlite"):

        @event.listens_for(eng.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return eng


engine: AsyncEngine = _make_engine(settings.database_url)
async_session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    engine, expire_on_commit=False, class_=AsyncSession
)


def configure_database(database_url: str) -> None:
    """Reconfigure engine and session factory (used by test fixtures)."""
    global engine, async_session_factory
    engine = _make_engine(database_url)
    async_session_factory = async_sessionmaker(
        engine, expire_on_commit=False, class_=AsyncSession
    )


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session


async def init_db() -> None:
    from cocrew.models.db import Channel  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with async_session_factory() as session:
        existing = await session.scalar(select(Channel).where(Channel.slug == "general"))
        if existing is None:
            session.add(
                Channel(
                    slug="general",
                    name="general",
                    description="General workspace channel for humans and AI teammates",
                    is_dm=False,
                )
            )
            await session.commit()
