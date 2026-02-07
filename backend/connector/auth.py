"""
Authentication & Authorization

ARCHITECTURE: JWT with Refresh Tokens
- Access Token: Short-lived (15 min), included in requests
- Refresh Token: Long-lived (30 days), used to get new access tokens
- Tokens stored in httpOnly cookies (XSS protection)

WHY THIS APPROACH:
- Access tokens expire quickly = limited damage if stolen
- Refresh tokens can be revoked server-side = logout from all devices
- httpOnly cookies = JavaScript can't access = XSS attacks can't steal tokens

ALTERNATIVE (localStorage): VULNERABLE TO XSS
- If attacker injects <script>, they can read localStorage
- httpOnly cookies are immune to JavaScript access
"""

import os
import hashlib
from datetime import datetime, timedelta
from typing import Optional, Tuple
from jose import JWTError, jwt
import bcrypt
from fastapi import Depends, HTTPException, status, Request, Response
from sqlalchemy.orm import Session

from .models import User, RefreshToken
from .database import get_db

# Configuration
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production-use-a-long-random-string")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 15  # Short-lived
REFRESH_TOKEN_EXPIRE_DAYS = 30     # Long-lived


def hash_password(password: str) -> str:
    """
    Hash a password for storage
    
    SECURITY: Uses bcrypt with salt
    - Salt = random data added to password before hashing
    - Even if two users have same password, hashes are different
    - Attacker can't use rainbow tables (pre-computed hash tables)
    
    LEARNING: Never store plain passwords! If database leaks,
    users' passwords for OTHER sites might be exposed (people reuse passwords).
    
    NOTE: Using bcrypt directly instead of passlib for Python 3.13 compatibility.
    """
    password_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt(rounds=12)  # Cost factor 12 (higher = more secure but slower)
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verify a password against its hash
    
    USAGE:
    if verify_password(user_input, user.password_hash):
        # Password correct, log them in
    else:
        # Wrong password
    """
    try:
        password_bytes = plain_password.encode('utf-8')
        hashed_bytes = hashed_password.encode('utf-8')
        return bcrypt.checkpw(password_bytes, hashed_bytes)
    except Exception:
        return False


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """
    Create a JWT access token
    
    JWT STRUCTURE:
    {
      "sub": "123",         # subject = user ID (MUST be string per RFC 7519)
      "exp": 1234567890,    # expiration timestamp
      "type": "access"      # token type
    }
    
    JWT is BASE64-encoded and SIGNED (not encrypted!)
    Anyone can decode and read it, but can't modify it without invalidating signature.
    
    IMPORTANT: The 'sub' claim MUST be a string. python-jose validates this on decode.
    """
    to_encode = data.copy()
    
    # Ensure 'sub' is a string (RFC 7519 requirement, python-jose validates on decode)
    if "sub" in to_encode and not isinstance(to_encode["sub"], str):
        to_encode["sub"] = str(to_encode["sub"])
    
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({
        "exp": expire,
        "type": "access"
    })
    
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def create_refresh_token(
    user_id: int,
    db: Session,
    user_agent: Optional[str] = None,
    ip_address: Optional[str] = None
) -> Tuple[str, RefreshToken]:
    """
    Create a refresh token and store in database
    
    SECURITY FLOW:
    1. Generate random token
    2. Hash it before storing (like passwords!)
    3. Return plain token to client (store in httpOnly cookie)
    4. Store hash in database
    
    WHY HASH: If database leaks, attacker can't use stolen token hashes
    (they need the original token, which client has in cookie).
    
    Returns:
        Tuple of (plain_token, db_record)
    """
    # Generate refresh token
    # NOTE: 'sub' MUST be a string per RFC 7519 (python-jose validates on decode)
    token_data = {
        "sub": str(user_id),
        "type": "refresh",
        "exp": datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    }
    plain_token = jwt.encode(token_data, SECRET_KEY, algorithm=ALGORITHM)
    
    # Hash the token for storage
    token_hash = hashlib.sha256(plain_token.encode()).hexdigest()
    
    # Store in database
    refresh_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        user_agent=user_agent,
        ip_address=ip_address,
        expires_at=datetime.utcnow() + timedelta(days=REFRESH_TOKEN_EXPIRE_DAYS)
    )
    db.add(refresh_token)
    db.commit()
    
    return plain_token, refresh_token


def verify_refresh_token(token: str, db: Session) -> Optional[int]:
    """
    Verify refresh token and return user ID
    
    SECURITY CHECKS:
    1. Token not expired
    2. Token not revoked
    3. Token exists in database (hash matches)
    
    Returns:
        user_id if valid, None if invalid
    """
    try:
        # Decode JWT (verifies signature)
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        # NOTE: 'sub' is stored as string per RFC 7519, convert back to int
        user_id_str = payload.get("sub")
        token_type: str = payload.get("type")
        
        if not user_id_str or token_type != "refresh":
            return None
        
        user_id = int(user_id_str)
        
        # Hash the token to look up in database
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        
        # Check database
        db_token = db.query(RefreshToken).filter(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > datetime.utcnow()
        ).first()
        
        if not db_token:
            return None
        
        # Update last_used timestamp
        db_token.last_used_at = datetime.utcnow()
        db.commit()
        
        return user_id
        
    except JWTError:
        return None


def get_current_user(
    request: Request,
    db: Session = Depends(get_db)
) -> User:
    """
    FastAPI dependency: Extract and validate current user from request
    
    TOKEN PRIORITY:
    1. Check Authorization header (for API clients)
    2. Check cookie (for web browser)
    
    USAGE in endpoints:
    @api.get("/profile")
    async def get_profile(current_user: User = Depends(get_current_user)):
        return {"email": current_user.email}
    
    If no valid token, raises 401 Unauthorized.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    
    # Try to get token from Authorization header
    auth_header = request.headers.get("Authorization")
    token = None
    
    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ")[1]
    else:
        # Fall back to cookie
        token = request.cookies.get("access_token")
    
    if not token:
        raise credentials_exception
    
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        # NOTE: 'sub' is stored as string per RFC 7519, convert back to int
        user_id_str = payload.get("sub")
        token_type: str = payload.get("type")
        
        if user_id_str is None or token_type != "access":
            raise credentials_exception
        
        user_id = int(user_id_str)
            
    except (JWTError, ValueError):
        raise credentials_exception
    
    # Fetch user from database
    user = db.query(User).filter(User.id == user_id, User.is_active == True).first()
    
    if user is None:
        raise credentials_exception
    
    return user


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db)
) -> Optional[User]:
    """
    Same as get_current_user but returns None instead of raising exception.
    Useful for endpoints that work for both authenticated and anonymous users.
    """
    try:
        return get_current_user(request, db)
    except HTTPException:
        return None


def set_auth_cookies(response: Response, access_token: str, refresh_token: str):
    """
    Set authentication cookies on response
    
    COOKIE SETTINGS:
    - httponly=True: JavaScript can't access (XSS protection)
    - secure=True: Only sent over HTTPS (production)
    - samesite="lax": CSRF protection
    - max_age: Cookie expiration
    
    LEARNING: httpOnly cookies are the most secure way to store auth tokens
    in browser. They can't be stolen by XSS attacks.
    """
    is_production = os.getenv("ENVIRONMENT") == "production"
    
    # Access token cookie (short-lived)
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=is_production,  # HTTPS only in production
        samesite="lax",
        path="/",  # CRITICAL: Cookie sent to ALL paths, not just the login endpoint
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60  # seconds
    )
    
    # Refresh token cookie (long-lived)
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=is_production,
        samesite="lax",
        path="/",  # CRITICAL: Cookie sent to ALL paths
        max_age=REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60 * 60  # seconds
    )


def clear_auth_cookies(response: Response):
    """
    Clear authentication cookies (logout)
    """
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/")


def revoke_user_tokens(user_id: int, db: Session) -> int:
    """
    Revoke all refresh tokens for a user (logout from all devices)
    
    Returns:
        Number of tokens revoked
    """
    now = datetime.utcnow()
    tokens = db.query(RefreshToken).filter(
        RefreshToken.user_id == user_id,
        RefreshToken.revoked_at.is_(None)
    ).all()
    
    for token in tokens:
        token.revoked_at = now
    
    db.commit()
    return len(tokens)
