"""
Pytest Configuration and Fixtures

This file contains shared fixtures used across all test files.

FIXTURES:
- client: FastAPI test client
- db_session: Test database session (uses SQLite in memory)
- test_user: Pre-created test user
- auth_headers: Headers with valid auth token
"""

import os
import sys
import pytest
from typing import Generator, Dict
from unittest.mock import patch

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set test environment variables BEFORE importing app
os.environ["ENVIRONMENT"] = "test"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-testing-only"
os.environ["ENCRYPTION_KEY"] = "0" * 32 + "A" * 11 + "="  # Valid Fernet key format

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import StaticPool

from connector.models import Base, User
from connector.database import get_db
from connector.auth import hash_password, create_access_token


# Test database URL (SQLite in memory for speed)
TEST_DATABASE_URL = "sqlite:///:memory:"


@pytest.fixture(scope="function")
def db_engine():
    """
    Create test database engine with SQLite in memory
    
    Using StaticPool to prevent connection issues with in-memory SQLite
    """
    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    
    # Create all tables
    Base.metadata.create_all(bind=engine)
    
    yield engine
    
    # Drop all tables after tests
    Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def db_session(db_engine) -> Generator[Session, None, None]:
    """
    Create test database session
    
    Each test gets a fresh session that's rolled back after the test
    """
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    session = SessionLocal()
    
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="function")
def client(db_session) -> Generator[TestClient, None, None]:
    """
    FastAPI test client with database dependency override
    """
    # Import here to avoid circular imports
    from connector.definitions import api
    
    def override_get_db():
        try:
            yield db_session
        finally:
            pass
    
    # Override the database dependency
    api.dependency_overrides[get_db] = override_get_db
    
    with TestClient(api) as test_client:
        yield test_client
    
    # Remove override after tests
    api.dependency_overrides.clear()


@pytest.fixture(scope="function")
def test_user(db_session) -> User:
    """
    Create a test user
    
    Returns:
        User object with email test@example.com
    """
    user = User(
        email="test@example.com",
        password_hash=hash_password("testpassword123"),
        is_active=True,
        email_verified=True
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture(scope="function")
def test_user_token(test_user) -> str:
    """
    Create access token for test user
    """
    return create_access_token(data={"sub": test_user.id})


@pytest.fixture(scope="function")
def auth_headers(test_user_token) -> Dict[str, str]:
    """
    Headers with valid auth token for authenticated requests
    """
    return {"Authorization": f"Bearer {test_user_token}"}


@pytest.fixture(scope="function")
def mock_encryption():
    """
    Mock encryption service to avoid key issues in tests
    """
    with patch("connector.encryption.get_encryption_service") as mock:
        mock_service = mock.return_value
        mock_service.encrypt.return_value = "encrypted_data"
        mock_service.decrypt.return_value = '{"test": "data"}'
        mock_service.encrypt_dict.return_value = "encrypted_dict"
        mock_service.decrypt_dict.return_value = {"test": "data"}
        yield mock_service
