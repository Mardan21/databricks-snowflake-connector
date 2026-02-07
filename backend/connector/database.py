"""
Database Connection Management

ARCHITECTURE DECISION: Connection Pooling
- Web apps should NEVER create new DB connection per request (slow!)
- Connection pool maintains reusable connections
- Async support for FastAPI's async endpoints

LEARNING: The "sessionmaker" pattern is SQLAlchemy's way of
creating database sessions (transactions). Each request gets
a session, makes queries, then closes it (returned to pool).
"""

import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from typing import Generator

# Database URL from environment
# Format: postgresql://user:password@host:port/database
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql://postgres:postgres@localhost:5432/connector_db"
)

# Create engine with connection pooling
# pool_pre_ping=True: Test connections before using (detect dead connections)
# pool_size=20: Max 20 connections in pool (tune based on load)
# max_overflow=10: Allow 10 extra connections under load
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=20,
    max_overflow=10,
    echo=False  # Set True for SQL query logging (debugging only!)
)

# Session factory - creates new sessions for each request
SessionLocal = sessionmaker(
    autocommit=False,  # Explicit commits (safer, allows rollback)
    autoflush=False,   # Don't auto-flush on query (predictable behavior)
    bind=engine
)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency for database sessions
    
    PATTERN: Dependency Injection
    - FastAPI calls this function for each request
    - Function yields a session
    - After request completes (or fails), session closes
    - This ensures connections are always returned to pool
    
    USAGE in endpoints:
    @api.get("/users")
    async def list_users(db: Session = Depends(get_db)):
        users = db.query(User).all()
        return users
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def get_db_context():
    """
    Context manager for non-FastAPI code (background jobs)
    
    USAGE in background workers:
    with get_db_context() as db:
        user = db.query(User).first()
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()  # Auto-commit on success
    except Exception:
        db.rollback()  # Rollback on error
        raise
    finally:
        db.close()


def init_db():
    """
    Initialize database tables.
    
    USAGE: Call this once at application startup if not using migrations.
    For production, use Alembic migrations instead.
    """
    from .models import Base
    Base.metadata.create_all(bind=engine)
