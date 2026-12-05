"""
PMIS M6 Database Configuration and Session Management
====================================================
SIH25033: AI-Based Smart Allocation Engine for PM Internship Scheme
Provides SQLAlchemy engine configuration, connection pooling, and session scopes.
Supports both PostgreSQL (production) and SQLite (testing and local development).
"""

from __future__ import annotations
import os
from contextlib import contextmanager
from typing import Any, Dict, Generator, Optional

from sqlalchemy import create_engine, event, Engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker, Session


class Base(DeclarativeBase):
    """Declarative Base for ORM Models."""
    pass


DEFAULT_DB_URL = "sqlite:///pmis.db"


def normalize_database_url(url: str) -> str:
    """
    Normalizes database connection URL strings.
    Translates legacy or cloud-provider 'postgres://' URLs to standard SQLAlchemy 'postgresql://'.
    """
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


class DatabaseConfig:
    """Manages database connection URL and engine configuration."""

    def __init__(self, database_url: Optional[str] = None):
        raw_url = database_url or os.getenv("DATABASE_URL", DEFAULT_DB_URL)
        self.database_url = normalize_database_url(raw_url)
        self.is_sqlite = self.database_url.startswith("sqlite")
        self.is_postgresql = self.database_url.startswith("postgresql")

    def create_engine(self, echo: bool = False) -> Engine:
        """Creates and configures an SQLAlchemy engine with proper dialect hooks."""
        connect_args: Dict[str, Any] = {}
        engine_kwargs: Dict[str, Any] = {
            "pool_pre_ping": True,
            "echo": echo,
            "future": True,
        }
        if self.is_sqlite:
            # Enable SQLite multi-threading and lock timeout for concurrent worker/test access
            connect_args = {"check_same_thread": False, "timeout": 30}
        elif self.is_postgresql:
            connect_args = {"connect_timeout": int(os.getenv("PMIS_DB_CONNECT_TIMEOUT", "10"))}
            engine_kwargs["pool_size"] = int(os.getenv("PMIS_DB_POOL_SIZE", "5"))
            engine_kwargs["max_overflow"] = int(os.getenv("PMIS_DB_MAX_OVERFLOW", "10"))
            engine_kwargs["pool_recycle"] = int(os.getenv("PMIS_DB_POOL_RECYCLE", "300"))

        engine = create_engine(
            self.database_url,
            connect_args=connect_args,
            **engine_kwargs,
        )

        if self.is_sqlite:
            # SQLite does not enforce foreign keys by default. Enforce them explicitly on connect.
            @event.listens_for(engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON;")
                cursor.close()

        # Attach application-level snapshot immutability guard to the engine
        try:
            from src.workers.snapshot_validator import attach_snapshot_immutability_guard
            attach_snapshot_immutability_guard(engine)
        except ImportError:
            pass

        return engine


# Default Global Configuration and Session Factory
_default_config = DatabaseConfig()
_default_engine = _default_config.create_engine()
SessionFactory = sessionmaker(bind=_default_engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_engine(database_url: Optional[str] = None) -> Engine:
    """Returns a configured SQLAlchemy engine."""
    if database_url:
        config = DatabaseConfig(database_url)
        return config.create_engine()
    return _default_engine


def get_session_factory(engine: Optional[Engine] = None) -> sessionmaker:
    """Returns a sessionmaker bound to the given or default engine."""
    eng = engine or _default_engine
    return sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)


@contextmanager
def session_scope(session_factory: Optional[sessionmaker] = None) -> Generator[Session, None, None]:
    """
    Context manager providing transactional scope around a series of operations.
    Automatically commits on normal exit, rolls back on exception, and closes session.
    """
    factory = session_factory or SessionFactory
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
