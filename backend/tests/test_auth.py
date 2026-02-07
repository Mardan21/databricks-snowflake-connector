"""
Unit Tests for Authentication System

Tests:
- Password hashing and verification
- JWT token creation and validation
- User registration
- User login
- Token refresh
- Logout
"""

import pytest
from datetime import datetime, timedelta
from connector.auth import (
    hash_password,
    verify_password,
    create_access_token,
    create_refresh_token,
    verify_refresh_token,
    SECRET_KEY,
    ALGORITHM
)
from connector.models import User, RefreshToken
from jose import jwt


class TestPasswordHashing:
    """Tests for password hashing functions"""
    
    def test_hash_password_returns_hash(self):
        """Hash should be different from original password"""
        password = "secure_password_123"
        hashed = hash_password(password)
        
        assert hashed != password
        assert len(hashed) > 0
    
    def test_hash_password_is_unique(self):
        """Same password should produce different hashes (due to salt)"""
        password = "secure_password_123"
        hash1 = hash_password(password)
        hash2 = hash_password(password)
        
        # Hashes should be different (bcrypt uses random salt)
        assert hash1 != hash2
    
    def test_verify_password_correct(self):
        """Correct password should verify successfully"""
        password = "secure_password_123"
        hashed = hash_password(password)
        
        assert verify_password(password, hashed) is True
    
    def test_verify_password_incorrect(self):
        """Incorrect password should fail verification"""
        password = "secure_password_123"
        wrong_password = "wrong_password"
        hashed = hash_password(password)
        
        assert verify_password(wrong_password, hashed) is False
    
    def test_verify_password_empty(self):
        """Empty password should fail verification"""
        password = "secure_password_123"
        hashed = hash_password(password)
        
        assert verify_password("", hashed) is False


class TestJWTTokens:
    """Tests for JWT token creation"""
    
    def test_create_access_token(self):
        """Access token should contain correct payload"""
        user_id = 123
        token = create_access_token(data={"sub": user_id})
        
        # Decode and verify
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        assert payload["sub"] == user_id
        assert payload["type"] == "access"
        assert "exp" in payload
    
    def test_access_token_expiration(self):
        """Access token should expire in the future"""
        token = create_access_token(data={"sub": 123})
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        exp_time = datetime.fromtimestamp(payload["exp"])
        now = datetime.utcnow()
        
        # Token should expire in the future (within 15-20 minutes)
        assert exp_time > now
        assert exp_time < now + timedelta(minutes=20)
    
    def test_access_token_custom_expiration(self):
        """Access token should accept custom expiration"""
        token = create_access_token(
            data={"sub": 123},
            expires_delta=timedelta(hours=1)
        )
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        
        exp_time = datetime.fromtimestamp(payload["exp"])
        now = datetime.utcnow()
        
        # Should expire in about 1 hour
        assert exp_time > now + timedelta(minutes=55)
        assert exp_time < now + timedelta(minutes=65)


class TestRefreshTokens:
    """Tests for refresh token creation and verification"""
    
    def test_create_refresh_token(self, db_session, test_user):
        """Refresh token should be created and stored in database"""
        plain_token, db_token = create_refresh_token(
            user_id=test_user.id,
            db=db_session,
            user_agent="Test Browser",
            ip_address="127.0.0.1"
        )
        
        # Token should exist
        assert plain_token is not None
        assert db_token is not None
        
        # Database record should be created
        assert db_token.user_id == test_user.id
        assert db_token.user_agent == "Test Browser"
        assert db_token.ip_address == "127.0.0.1"
        assert db_token.revoked_at is None
    
    def test_verify_refresh_token_valid(self, db_session, test_user):
        """Valid refresh token should return user ID"""
        plain_token, _ = create_refresh_token(
            user_id=test_user.id,
            db=db_session
        )
        
        user_id = verify_refresh_token(plain_token, db_session)
        
        assert user_id == test_user.id
    
    def test_verify_refresh_token_invalid(self, db_session):
        """Invalid refresh token should return None"""
        user_id = verify_refresh_token("invalid_token", db_session)
        
        assert user_id is None
    
    def test_verify_refresh_token_revoked(self, db_session, test_user):
        """Revoked refresh token should return None"""
        plain_token, db_token = create_refresh_token(
            user_id=test_user.id,
            db=db_session
        )
        
        # Revoke the token
        db_token.revoked_at = datetime.utcnow()
        db_session.commit()
        
        user_id = verify_refresh_token(plain_token, db_session)
        
        assert user_id is None


class TestRegistration:
    """Tests for user registration endpoint"""
    
    def test_register_success(self, client):
        """Valid registration should create user"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "new@example.com",
                "password": "securepassword123"
            }
        )
        
        assert response.status_code == 201
        data = response.json()
        assert data["message"] == "User created successfully"
        assert data["email"] == "new@example.com"
        assert "user_id" in data
    
    def test_register_duplicate_email(self, client, test_user):
        """Duplicate email should be rejected"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": test_user.email,  # Already exists
                "password": "securepassword123"
            }
        )
        
        assert response.status_code == 400
        assert "already registered" in response.json()["detail"].lower()
    
    def test_register_invalid_email(self, client):
        """Invalid email format should be rejected"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "not-an-email",
                "password": "securepassword123"
            }
        )
        
        assert response.status_code == 422  # Validation error
    
    def test_register_short_password(self, client):
        """Password too short should be rejected"""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "email": "new@example.com",
                "password": "short"  # Less than 8 characters
            }
        )
        
        assert response.status_code == 422  # Validation error


class TestLogin:
    """Tests for user login endpoint"""
    
    def test_login_success(self, client, test_user):
        """Valid login should return user and set cookies"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "test@example.com",
                "password": "testpassword123"
            }
        )
        
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Login successful"
        assert data["user"]["email"] == "test@example.com"
        
        # Cookies should be set
        assert "access_token" in response.cookies
        assert "refresh_token" in response.cookies
    
    def test_login_wrong_password(self, client, test_user):
        """Wrong password should be rejected"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "test@example.com",
                "password": "wrongpassword"
            }
        )
        
        assert response.status_code == 401
        assert "Invalid email or password" in response.json()["detail"]
    
    def test_login_nonexistent_user(self, client):
        """Non-existent user should be rejected"""
        response = client.post(
            "/api/v1/auth/login",
            json={
                "email": "nonexistent@example.com",
                "password": "anypassword"
            }
        )
        
        assert response.status_code == 401


class TestCurrentUser:
    """Tests for getting current user info"""
    
    def test_get_current_user_authenticated(self, client, auth_headers):
        """Authenticated user should get their info"""
        response = client.get("/api/v1/auth/me", headers=auth_headers)
        
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "test@example.com"
        assert "id" in data
    
    def test_get_current_user_unauthenticated(self, client):
        """Unauthenticated request should be rejected"""
        response = client.get("/api/v1/auth/me")
        
        assert response.status_code == 401
