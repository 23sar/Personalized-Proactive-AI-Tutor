"""Database engine, session factory, and dialect-aware initialization."""

from collections.abc import Generator
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def _build_engine(database_url: str):
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, connect_args=connect_args, future=True)


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Base ORM class for all relational and knowledge-base tables."""


def is_postgres() -> bool:
    """Return True when connected to PostgreSQL."""
    return engine.dialect.name == "postgresql"


def init_db() -> None:
    """Initialize extensions (pgvector on Postgres) and create all tables."""
    # Import models so metadata is populated before create_all.
    from app.db import models  # noqa: F401

    if is_postgres():
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=engine)

    if is_postgres():
        with engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE INDEX IF NOT EXISTS ix_knowledge_chunks_tsv "
                    "ON knowledge_chunks USING gin (to_tsvector('english', content))"
                )
            )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
