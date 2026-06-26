"""
MediGuard — Database Connection & Management

Handles SQLite database initialization, session management,
and provides encrypted database operations.
"""

import os
import logging
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from backend.database.models import Base

logger = logging.getLogger("mediguard.database")


class Database:
    """
    Database connection manager for MediGuard.
    
    Uses SQLite with WAL mode for concurrent read/write access.
    All sensitive data is encrypted at the application layer before storage.
    """

    def __init__(self, database_url: str = None):
        """
        Initialize the database connection.
        
        Args:
            database_url: SQLAlchemy database URL.
                          Defaults to sqlite:///./mediguard.db
        """
        if database_url is None:
            db_dir = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
            db_path = os.path.join(db_dir, "mediguard.db")
            database_url = f"sqlite:///{db_path}"

        self._engine = create_engine(
            database_url,
            echo=False,  # Set True for SQL debugging
            connect_args={"check_same_thread": False},  # Required for FastAPI
        )

        # Enable WAL mode for better concurrent access
        @event.listens_for(self._engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        self._SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self._engine,
        )

    def create_tables(self):
        """Create all database tables if they don't exist."""
        Base.metadata.create_all(bind=self._engine)
        logger.info("Database tables created/verified")

    def get_session(self) -> Session:
        """Get a new database session."""
        return self._SessionLocal()

    def close(self):
        """Close all database connections."""
        self._engine.dispose()


# Module-level singleton
_db_instance: Database = None


def get_database(database_url: str = None) -> Database:
    """Get or create the database singleton."""
    global _db_instance
    if _db_instance is None:
        _db_instance = Database(database_url)
        _db_instance.create_tables()
    return _db_instance


def get_session() -> Session:
    """Convenience function to get a database session."""
    return get_database().get_session()
