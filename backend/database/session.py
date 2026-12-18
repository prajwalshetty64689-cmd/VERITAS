"""SQLAlchemy database session and engine setup."""

from typing import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


settings = get_settings()
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db() -> None:
    """Create tables and enable pgvector extension when connected to PostgreSQL."""
    # Import models so SQLAlchemy registers all tables on Base.metadata
    from database import models  # noqa: F401

    if settings.is_postgres:
        with engine.begin() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))

    Base.metadata.create_all(bind=engine)

    # Ensure newly added chat_messages columns exist on pre-existing local SQLite DBs
    if settings.database_url.startswith("sqlite"):
        with engine.begin() as conn:
            cols = {row[1] for row in conn.execute(text("PRAGMA table_info(chat_messages)")).fetchall()}
            if cols:
                if "visual_results" not in cols:
                    conn.execute(text("ALTER TABLE chat_messages ADD COLUMN visual_results JSON"))
                if "attached_image_url" not in cols:
                    conn.execute(text("ALTER TABLE chat_messages ADD COLUMN attached_image_url TEXT"))
                if "voice_assessment" not in cols:
                    conn.execute(text("ALTER TABLE chat_messages ADD COLUMN voice_assessment JSON"))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
