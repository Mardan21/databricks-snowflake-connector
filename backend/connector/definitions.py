"""
Definitions Module - Dagster Entry Point & FastAPI Application

This is the main entry point that combines:
1. Dagster for pipeline orchestration
2. FastAPI for REST API endpoints

API ENDPOINTS:
- /api/v1/auth/* - Authentication (register, login, logout, refresh)
- /api/v1/credentials/* - Credential management
- /api/v1/sync - Sync operations
- /api/v1/jobs/* - Job status and history
- Legacy endpoints for backwards compatibility
"""

# CRITICAL: Load .env BEFORE any imports that depend on environment variables
# This must be at the very top to ensure DATABASE_URL, JWT_SECRET_KEY, etc. are available
from dotenv import load_dotenv
load_dotenv()

import os
import uuid
import hashlib
from datetime import datetime
from dagster import Definitions, EnvVar

from .resources import DatabricksResource, SnowflakeResource
from .jobs import (
    sync_single_table_job,
    list_tables_job,
    connection_test_job,
    fetch_databricks_tables,
    read_databricks_table,
    write_to_snowflake,
    test_connections
)


# =============================================================================
# RESOURCE CONFIGURATION
# =============================================================================
# Resources are configured here with credentials from environment variables.
# EnvVar is a Dagster helper that reads from the environment at runtime.

databricks_resource = DatabricksResource(
    host=os.getenv("DATABRICKS_HOST", ""),
    token=os.getenv("DATABRICKS_TOKEN", ""),
    catalog=os.getenv("DATABRICKS_CATALOG", "")
)

snowflake_resource = SnowflakeResource(
    account=os.getenv("SNOWFLAKE_ACCOUNT", ""),
    user=os.getenv("SNOWFLAKE_USER", ""),
    password=os.getenv("SNOWFLAKE_PASSWORD", ""),
    token=os.getenv("SNOWFLAKE_TOKEN", ""),
    database=os.getenv("SNOWFLAKE_DATABASE", ""),
    schema_name=os.getenv("SNOWFLAKE_SCHEMA", ""),
    warehouse=os.getenv("SNOWFLAKE_WAREHOUSE", "")
)


# =============================================================================
# DAGSTER DEFINITIONS
# =============================================================================
# This is the main Dagster entry point. It bundles all resources, jobs,
# and operations together into a single deployable unit.

defs = Definitions(
    # Resources: Connection objects available to all jobs
    resources={
        "databricks": databricks_resource,
        "snowflake": snowflake_resource,
    },
    
    # Jobs: Executable pipelines
    jobs=[
        sync_single_table_job,
        list_tables_job,
        connection_test_job,
    ],
)


# =============================================================================
# API ENDPOINTS (for Next.js frontend)
# =============================================================================
# We also expose a simple REST API for the frontend to use.
# This runs alongside Dagster and provides endpoints for:
# - Listing tables
# - Triggering syncs
# - Checking sync status

from fastapi import FastAPI, HTTPException, Depends, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, field_validator
from typing import List, Optional
from sqlalchemy.orm import Session
import uvicorn

# Import new modules for authentication and database
from .database import get_db
from .models import User, Credential, SyncJob, RefreshToken
from .auth import (
    hash_password, verify_password, create_access_token, create_refresh_token,
    verify_refresh_token, get_current_user, set_auth_cookies, clear_auth_cookies
)
from .encryption import get_encryption_service
from .worker import enqueue_sync_job
from .logging_config import ensure_logging_initialized, get_logger
from .metrics import metrics_endpoint

# Initialize logging
ensure_logging_initialized()
logger = get_logger(__name__)

api = FastAPI(
    title="Databricks-Snowflake Connector API",
    description="""
## Multi-Tenant Data Sync Platform

This API enables users to sync data from Databricks to Snowflake with:
- **Secure Authentication** - JWT tokens with httpOnly cookies
- **Encrypted Credentials** - User credentials stored encrypted at rest
- **Async Jobs** - Background processing for large data syncs
- **Full Observability** - Prometheus metrics at /metrics

### API Versions
- `/api/v1/*` - Authenticated endpoints (requires login)
- `/api/*` - Legacy endpoints (uses environment credentials)

### Quick Start
1. Register: `POST /api/v1/auth/register`
2. Login: `POST /api/v1/auth/login`
3. Add credentials: `POST /api/v1/credentials/databricks`, `POST /api/v1/credentials/snowflake`
4. Sync data: `POST /api/v1/sync`
5. Check status: `GET /api/v1/jobs/{job_id}`
    """,
    version="1.0.0",
    docs_url="/docs",           # Swagger UI at /docs
    redoc_url="/redoc",         # ReDoc at /redoc
    openapi_tags=[
        {"name": "health", "description": "Health check and metrics endpoints"},
        {"name": "auth", "description": "Authentication: register, login, logout"},
        {"name": "credentials", "description": "Manage Databricks/Snowflake credentials"},
        {"name": "sync", "description": "Data sync operations and job management"},
        {"name": "legacy", "description": "Legacy endpoints (no auth required)"},
    ]
)

# Enable CORS for Next.js frontend
api.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://localhost:3002", "http://127.0.0.1:3002"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TableInfo(BaseModel):
    """Response model for table information"""
    name: str
    schema_name: Optional[str] = None
    catalog: Optional[str] = None
    share: Optional[str] = None
    type: Optional[str] = None


class SyncRequest(BaseModel):
    """Request model for syncing tables"""
    tables: List[str]  # List of table names to sync


class SyncResponse(BaseModel):
    """Response model for sync operations"""
    success: bool
    message: str
    synced_tables: List[str] = []
    errors: List[str] = []


# =============================================================================
# NEW: Authentication Request/Response Models
# =============================================================================

class RegisterRequest(BaseModel):
    """Request model for user registration"""
    email: EmailStr
    password: str
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v):
        if len(v) < 8:
            raise ValueError('Password must be at least 8 characters')
        return v


class LoginRequest(BaseModel):
    """Request model for user login"""
    email: EmailStr
    password: str


class DatabricksCredentialsRequest(BaseModel):
    """Request model for saving Databricks credentials"""
    name: str
    host: str
    token: str
    catalog: str


class SnowflakeCredentialsRequest(BaseModel):
    """Request model for saving Snowflake credentials"""
    name: str
    account: str
    user: str
    password: Optional[str] = None
    token: Optional[str] = None
    database: str
    schema_name: str
    warehouse: str


class CredentialSelectionUpdate(BaseModel):
    """Request model for updating current credential selection"""
    databricks_credential_id: Optional[int] = None
    snowflake_credential_id: Optional[int] = None


class JobStatusResponse(BaseModel):
    """Response model for job status"""
    job_id: str
    status: str
    tables_requested: List[str]
    tables_succeeded: List[str] = []
    tables_failed: List[str] = []
    total_rows_synced: int = 0
    duration_seconds: Optional[int] = None
    error_message: Optional[str] = None
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


# =============================================================================
# HEALTH CHECK
# =============================================================================

@api.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "databricks-snowflake-connector"}


@api.get("/metrics")
async def prometheus_metrics():
    """Prometheus metrics endpoint for observability"""
    return metrics_endpoint()


@api.get("/api/tables", response_model=List[TableInfo])
async def list_tables():
    """
    List all available tables from Databricks
    
    This endpoint queries Databricks Delta Sharing first, then falls back to
    Unity Catalog if no tables found in shares.
    """
    try:
        # First try Delta Sharing
        tables = databricks_resource.list_tables_in_share(databricks_resource.catalog)
        
        if tables:
            return [
                TableInfo(
                    name=t.get("name", "unknown"),
                    schema_name=t.get("schema", None),
                    share=databricks_resource.catalog,
                    type="delta_share"
                )
                for t in tables
            ]
        
        # Fall back to Unity Catalog
        catalog_name = databricks_resource.catalog
        schemas = databricks_resource.list_schemas(catalog_name)
        
        all_tables = []
        for schema in schemas:
            schema_name = schema.get("name", "")
            # Skip information_schema and other system schemas
            if schema_name.startswith("information_schema"):
                continue
            
            tables = databricks_resource.list_tables(catalog_name, schema_name)
            for t in tables:
                all_tables.append(
                    TableInfo(
                        name=t.get("name", "unknown"),
                        schema_name=schema_name,
                        catalog=catalog_name,
                        type="unity_catalog"
                    )
                )
        
        return all_tables
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api.get("/api/snowflake/tables", response_model=List[TableInfo])
async def list_snowflake_tables():
    """
    List all tables currently in Snowflake
    
    This shows what tables have already been synced.
    """
    try:
        tables = snowflake_resource.list_tables()
        
        return [
            TableInfo(
                name=t.get("name", "unknown"),
                schema_name=snowflake_resource.schema_name,
                catalog=snowflake_resource.database,
                type="snowflake"
            )
            for t in tables if "error" not in t
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api.post("/api/sync", response_model=SyncResponse)
async def sync_tables(request: SyncRequest):
    """
    Sync selected tables from Databricks to Snowflake
    
    This endpoint triggers the sync operation for each selected table.
    Tables are read from Databricks and written to Snowflake.
    """
    synced = []
    errors = []
    
    # Pre-check: Verify warehouse is running before attempting sync
    wh_status = databricks_resource.get_warehouse_status()
    if not wh_status.get("can_execute"):
        return SyncResponse(
            success=False,
            message="Databricks SQL Warehouse is not running",
            synced_tables=[],
            errors=[
                f"Warehouse status: {wh_status.get('status')}",
                f"Health: {wh_status.get('health_message') or wh_status.get('error') or 'Unknown'}",
                "Please start the SQL Warehouse in the Databricks console and try again."
            ]
        )
    
    for table_name in request.tables:
        try:
            # For Delta Sharing tables, we need to parse the name
            # Format is typically: share.schema.table
            parts = table_name.split(".")
            if len(parts) >= 2:
                schema_name = parts[-2]
                table = parts[-1]
            else:
                schema_name = "default"
                table = table_name
            
            # Read from Databricks
            df = databricks_resource.read_table_sample(
                catalog=databricks_resource.catalog,
                schema=schema_name,
                table=table,
                limit=10000
            )
            
            if "error" in df.columns:
                errors.append(f"Failed to read {table_name}: {df['error'].iloc[0]}")
                continue
            
            # Write to Snowflake
            result = snowflake_resource.write_dataframe(
                df=df,
                table_name=table.upper(),
                if_exists="replace"
            )
            
            if result.get("success"):
                synced.append(table_name)
            else:
                errors.append(f"Failed to write {table_name}: {result.get('error')}")
                
        except Exception as e:
            errors.append(f"Error syncing {table_name}: {str(e)}")
    
    return SyncResponse(
        success=len(errors) == 0,
        message=f"Synced {len(synced)}/{len(request.tables)} tables",
        synced_tables=synced,
        errors=errors
    )


@api.get("/api/connection/test")
async def test_connection():
    """
    Test connections to both Databricks and Snowflake
    """
    results = {
        "databricks": {"connected": False},
        "snowflake": {"connected": False},
        "warehouse": {"ready": False}
    }
    
    # Test Databricks
    try:
        shares = databricks_resource.list_shares()
        results["databricks"] = {
            "connected": True,
            "shares_found": len(shares),
            "shares": [s.get("name") for s in shares[:5]]  # First 5 share names
        }
        
        # Also check warehouse status - this is critical for sync to work
        wh_status = databricks_resource.get_warehouse_status()
        results["warehouse"] = {
            "ready": wh_status.get("can_execute", False),
            "status": wh_status.get("status"),
            "name": wh_status.get("name"),
            "health": wh_status.get("health"),
            "message": wh_status.get("health_message") or wh_status.get("error")
        }
    except Exception as e:
        results["databricks"]["error"] = str(e)
    
    # Test Snowflake
    sf_result = snowflake_resource.test_connection()
    results["snowflake"] = sf_result
    
    return results


# =============================================================================
# NEW: AUTHENTICATION ENDPOINTS (v1 API)
# =============================================================================

@api.post("/api/v1/auth/register", status_code=201)
async def register(
    request: RegisterRequest,
    db: Session = Depends(get_db)
):
    """
    Register a new user account
    
    SECURITY FLOW:
    1. Check if email already exists (prevent duplicates)
    2. Hash password with bcrypt
    3. Create user record
    4. Return success (do NOT auto-login - require email verification in production)
    """
    # Check for existing user
    existing = db.query(User).filter(User.email == request.email).first()
    if existing:
        raise HTTPException(
            status_code=400,
            detail="Email already registered"
        )
    
    # Create user
    user = User(
        email=request.email,
        password_hash=hash_password(request.password),
        is_active=True,
        email_verified=False
    )
    
    db.add(user)
    db.commit()
    db.refresh(user)
    
    return {
        "message": "User created successfully",
        "user_id": user.id,
        "email": user.email
    }


@api.post("/api/v1/auth/login")
async def login(
    request: LoginRequest,
    response: Response,
    http_request: Request,
    db: Session = Depends(get_db)
):
    """
    Login user and return tokens
    
    AUTHENTICATION FLOW:
    1. Look up user by email
    2. Verify password hash
    3. Generate access token (15 min)
    4. Generate refresh token (30 days)
    5. Set both as httpOnly cookies
    6. Return user info
    """
    # Find user
    user = db.query(User).filter(User.email == request.email).first()
    
    # Timing-safe comparison (don't reveal if email exists)
    if not user or not verify_password(request.password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password"
        )
    
    # Check if account is active
    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail="Account is deactivated"
        )
    
    # Update last login timestamp
    user.last_login_at = datetime.utcnow()
    db.commit()
    
    # Create tokens
    # NOTE: 'sub' must be a string per RFC 7519 (python-jose validates on decode)
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token_plain, _ = create_refresh_token(
        user_id=user.id,
        db=db,
        user_agent=http_request.headers.get("user-agent") if http_request else None,
        ip_address=http_request.client.host if http_request and http_request.client else None
    )
    
    # Set cookies
    set_auth_cookies(response, access_token, refresh_token_plain)
    
    return {
        "message": "Login successful",
        "user": {
            "id": user.id,
            "email": user.email,
            "created_at": user.created_at.isoformat()
        }
    }


@api.post("/api/v1/auth/refresh")
async def refresh_access_token(
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    """
    Refresh access token using refresh token
    
    FLOW:
    1. Extract refresh token from cookie
    2. Verify it's valid and not expired/revoked
    3. Generate new access token
    4. Set new access token cookie
    5. Return success
    """
    refresh_token = request.cookies.get("refresh_token")
    
    if not refresh_token:
        raise HTTPException(
            status_code=401,
            detail="No refresh token provided"
        )
    
    # Verify refresh token
    user_id = verify_refresh_token(refresh_token, db)
    
    if not user_id:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired refresh token"
        )
    
    # Generate new access token
    # NOTE: 'sub' must be a string per RFC 7519
    access_token = create_access_token(data={"sub": str(user_id)})
    
    # Update cookie
    is_production = os.getenv("ENVIRONMENT") == "production"
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=is_production,
        samesite="lax",
        max_age=15 * 60  # 15 minutes
    )
    
    return {"message": "Token refreshed"}


@api.post("/api/v1/auth/logout")
async def logout(
    response: Response,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Logout current user
    
    FLOW:
    1. Revoke refresh token in database
    2. Clear cookies
    3. Return success
    """
    # Revoke refresh token
    refresh_token = request.cookies.get("refresh_token")
    
    if refresh_token:
        token_hash = hashlib.sha256(refresh_token.encode()).hexdigest()
        db_token = db.query(RefreshToken).filter(
            RefreshToken.token_hash == token_hash,
            RefreshToken.user_id == current_user.id
        ).first()
        
        if db_token:
            db_token.revoked_at = datetime.utcnow()
            db.commit()
    
    # Clear cookies
    clear_auth_cookies(response)
    
    return {"message": "Logged out successfully"}


@api.get("/api/v1/auth/me")
async def get_current_user_info(
    current_user: User = Depends(get_current_user)
):
    """
    Get current user information
    
    USAGE: Frontend calls this on app load to check if user is logged in
    """
    return {
        "id": current_user.id,
        "email": current_user.email,
        "created_at": current_user.created_at.isoformat(),
        "last_login": current_user.last_login_at.isoformat() if current_user.last_login_at else None
    }


# =============================================================================
# NEW: CREDENTIAL MANAGEMENT ENDPOINTS
# =============================================================================


def get_user_credentials(user_id: int, platform: str, db: Session, credential_id: Optional[int] = None) -> Optional[dict]:
    """
    Load and decrypt a user's stored credentials for a platform.
    Uses the user's current selection (databricks_credential_id / snowflake_credential_id)
    when credential_id is not provided.
    
    Returns:
        Decrypted credential dict (e.g. {"host": "...", "token": "...", "catalog": "..."})
        or None if no credential found for that platform.
    """
    if credential_id is None:
        user = db.query(User).filter(User.id == user_id).first()
        if user and platform == "databricks" and user.databricks_credential_id:
            credential_id = user.databricks_credential_id
        elif user and platform == "snowflake" and user.snowflake_credential_id:
            credential_id = user.snowflake_credential_id
    query = db.query(Credential).filter(
        Credential.user_id == user_id,
        Credential.platform == platform
    )
    if credential_id is not None:
        query = query.filter(Credential.id == credential_id)
    cred = query.first()
    if not cred:
        return None
    encryption = get_encryption_service()
    return encryption.decrypt_dict(cred.encrypted_data)


@api.post("/api/v1/credentials/databricks")
async def save_databricks_credentials(
    request: DatabricksCredentialsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Save Databricks credentials for current user
    
    SECURITY: Credentials are encrypted before storage
    """
    encryption = get_encryption_service()
    
    # Prepare credentials for encryption
    creds_dict = {
        "host": request.host,
        "token": request.token,
        "catalog": request.catalog
    }
    
    # Encrypt
    encrypted_data = encryption.encrypt_dict(creds_dict)
    
    # Store in database
    credential = Credential(
        user_id=current_user.id,
        platform="databricks",
        name=request.name,
        encrypted_data=encrypted_data
    )
    
    db.add(credential)
    db.commit()
    db.refresh(credential)
    
    return {
        "message": "Databricks credentials saved",
        "credential_id": credential.id,
        "name": credential.name
    }


@api.post("/api/v1/credentials/snowflake")
async def save_snowflake_credentials(
    request: SnowflakeCredentialsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Save Snowflake credentials for current user
    
    SECURITY: Credentials are encrypted before storage
    """
    encryption = get_encryption_service()
    
    # Prepare credentials for encryption
    creds_dict = {
        "account": request.account,
        "user": request.user,
        "password": request.password,
        "token": request.token,
        "database": request.database,
        "schema_name": request.schema_name,
        "warehouse": request.warehouse
    }
    
    # Encrypt
    encrypted_data = encryption.encrypt_dict(creds_dict)
    
    # Store in database
    credential = Credential(
        user_id=current_user.id,
        platform="snowflake",
        name=request.name,
        encrypted_data=encrypted_data
    )
    
    db.add(credential)
    db.commit()
    db.refresh(credential)
    
    return {
        "message": "Snowflake credentials saved",
        "credential_id": credential.id,
        "name": credential.name
    }


@api.get("/api/v1/credentials")
async def list_credentials(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List user's saved credentials (metadata only, not actual credentials)
    
    SECURITY: Never return decrypted credentials!
    """
    credentials = db.query(Credential).filter(
        Credential.user_id == current_user.id
    ).all()
    
    return [
        {
            "id": cred.id,
            "platform": cred.platform,
            "name": cred.name,
            "created_at": cred.created_at.isoformat() if cred.created_at else None,
            "last_used_at": cred.last_used_at.isoformat() if cred.last_used_at else None
        }
        for cred in credentials
    ]


@api.delete("/api/v1/credentials/{credential_id}")
async def delete_credential(
    credential_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Delete a credential
    
    SECURITY: Verify credential belongs to current user
    """
    credential = db.query(Credential).filter(
        Credential.id == credential_id,
        Credential.user_id == current_user.id
    ).first()
    
    if not credential:
        raise HTTPException(status_code=404, detail="Credential not found")
    
    user = db.query(User).filter(User.id == current_user.id).first()
    if user:
        if user.databricks_credential_id == credential_id:
            user.databricks_credential_id = None
        if user.snowflake_credential_id == credential_id:
            user.snowflake_credential_id = None
    db.delete(credential)
    db.commit()
    
    return {"message": "Credential deleted"}


@api.get("/api/v1/credentials/selection")
async def get_credential_selection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get the user's current credential selection (which Databricks and Snowflake to use).
    """
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        return {"databricks_credential_id": None, "snowflake_credential_id": None}
    return {
        "databricks_credential_id": getattr(user, "databricks_credential_id", None),
        "snowflake_credential_id": getattr(user, "snowflake_credential_id", None),
    }


@api.put("/api/v1/credentials/selection")
async def set_credential_selection(
    request: CredentialSelectionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Set the user's current credential selection. Validates that credential ids belong to the user.
    """
    user = db.query(User).filter(User.id == current_user.id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if request.databricks_credential_id is not None:
        cred = db.query(Credential).filter(
            Credential.id == request.databricks_credential_id,
            Credential.user_id == current_user.id,
            Credential.platform == "databricks"
        ).first()
        if not cred:
            raise HTTPException(status_code=400, detail="Databricks credential not found or not yours")
    if request.snowflake_credential_id is not None:
        cred = db.query(Credential).filter(
            Credential.id == request.snowflake_credential_id,
            Credential.user_id == current_user.id,
            Credential.platform == "snowflake"
        ).first()
        if not cred:
            raise HTTPException(status_code=400, detail="Snowflake credential not found or not yours")
    user.databricks_credential_id = request.databricks_credential_id
    user.snowflake_credential_id = request.snowflake_credential_id
    db.commit()
    return {
        "databricks_credential_id": user.databricks_credential_id,
        "snowflake_credential_id": user.snowflake_credential_id,
    }


# =============================================================================
# NEW: USER-SPECIFIC TABLE/CONNECTION ENDPOINTS (v1 - use saved credentials)
# =============================================================================


@api.get("/api/v1/tables", response_model=List[TableInfo])
async def list_tables_v1(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List Databricks tables using the current user's saved credentials.
    """
    creds = get_user_credentials(current_user.id, "databricks", db)
    if not creds:
        raise HTTPException(
            status_code=404,
            detail="No Databricks credentials found. Add them in Settings."
        )
    resource = DatabricksResource(
        host=creds.get("host", ""),
        token=creds.get("token", ""),
        catalog=creds.get("catalog", "")
    )
    try:
        # 1) List all Unity Catalog catalogs first (includes Marketplace / Delta Shares Received catalogs like Amazon Bestsellers)
        catalogs = resource.list_catalogs()
        if isinstance(catalogs, list) and len(catalogs) > 0:
            all_tables = []
            for cat in catalogs:
                if not isinstance(cat, dict):
                    continue
                catalog_name = cat.get("name") or ""
                if not catalog_name:
                    continue
                try:
                    schemas = resource.list_schemas(catalog_name)
                except Exception:
                    schemas = []
                if not isinstance(schemas, list):
                    schemas = []
                for schema in schemas:
                    if not isinstance(schema, dict):
                        continue
                    schema_name = schema.get("name") or ""
                    if schema_name.startswith("information_schema"):
                        continue
                    try:
                        tables = resource.list_tables(catalog_name, schema_name)
                    except Exception:
                        tables = []
                    if not isinstance(tables, list):
                        tables = []
                    for t in tables:
                        if not isinstance(t, dict):
                            continue
                        all_tables.append(
                            TableInfo(
                                name=t.get("name") or "unknown",
                                schema_name=schema_name,
                                catalog=catalog_name,
                                type="unity_catalog"
                            )
                        )
            if all_tables:
                return all_tables
        # 2) Fallback: Delta Sharing share (when catalog in credentials is a share name and UC catalogs list was empty or failed)
        if resource.catalog:
            tables = resource.list_tables_in_share(resource.catalog)
        else:
            tables = []
        if tables and isinstance(tables, list):
            out = []
            for t in tables:
                if not isinstance(t, dict):
                    continue
                out.append(
                    TableInfo(
                        name=t.get("name") or "unknown",
                        schema_name=t.get("schema"),
                        share=resource.catalog,
                        type="delta_share"
                    )
                )
            if out:
                return out
        return []
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api.get("/api/v1/snowflake/tables", response_model=List[TableInfo])
async def list_snowflake_tables_v1(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List Snowflake tables using the current user's saved credentials.
    """
    creds = get_user_credentials(current_user.id, "snowflake", db)
    if not creds:
        raise HTTPException(
            status_code=404,
            detail="No Snowflake credentials found. Add them in Settings."
        )
    # Coerce None to "" so Pydantic accepts (stored creds may have null for optional token/password)
    resource = SnowflakeResource(
        account=creds.get("account") or "",
        user=creds.get("user") or "",
        password=creds.get("password") or "",
        token=creds.get("token") or "",
        database=creds.get("database") or "",
        schema_name=creds.get("schema_name") or "",
        warehouse=creds.get("warehouse") or ""
    )
    try:
        tables = resource.list_tables()
        return [
            TableInfo(
                name=t.get("name", "unknown"),
                schema_name=resource.schema_name,
                catalog=resource.database,
                type="snowflake"
            )
            for t in tables if "error" not in t
        ]
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@api.get("/api/v1/connection/test")
async def test_connection_v1(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Test Databricks and Snowflake connections using the current user's saved credentials.
    """
    results = {
        "databricks": {"connected": False},
        "snowflake": {"connected": False},
        "warehouse": {"ready": False}
    }

    # Test Databricks (if user has credentials)
    db_creds = get_user_credentials(current_user.id, "databricks", db)
    if db_creds:
        try:
            resource = DatabricksResource(
                host=db_creds.get("host", ""),
                token=db_creds.get("token", ""),
                catalog=db_creds.get("catalog", "")
            )
            shares = resource.list_shares()
            results["databricks"] = {
                "connected": True,
                "shares_found": len(shares),
                "shares": [s.get("name") for s in shares[:5]]
            }
            wh_status = resource.get_warehouse_status()
            results["warehouse"] = {
                "ready": wh_status.get("can_execute", False),
                "status": wh_status.get("status"),
                "name": wh_status.get("name"),
                "health": wh_status.get("health"),
                "message": wh_status.get("health_message") or wh_status.get("error")
            }
        except Exception as e:
            results["databricks"]["error"] = str(e)
    else:
        results["databricks"]["error"] = "No Databricks credentials saved"

    # Test Snowflake (if user has credentials)
    sf_creds = get_user_credentials(current_user.id, "snowflake", db)
    if sf_creds:
        try:
            resource = SnowflakeResource(
                account=sf_creds.get("account") or "",
                user=sf_creds.get("user") or "",
                password=sf_creds.get("password") or "",
                token=sf_creds.get("token") or "",
                database=sf_creds.get("database") or "",
                schema_name=sf_creds.get("schema_name") or "",
                warehouse=sf_creds.get("warehouse") or ""
            )
            sf_result = resource.test_connection()
            results["snowflake"] = sf_result
        except Exception as e:
            results["snowflake"] = {"connected": False, "error": str(e)}
    else:
        results["snowflake"]["error"] = "No Snowflake credentials saved"

    return results


# =============================================================================
# SYNC RUN (v1 - synchronous sync using user's saved credentials)
# =============================================================================

@api.post("/api/v1/sync/run", response_model=SyncResponse)
async def sync_run_v1(
    request: SyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Sync selected tables from Databricks to Snowflake using the current user's
    saved credentials. Same behavior as legacy /api/sync but uses Settings credentials
    so warehouse check and sync match the tables shown on the dashboard.
    """
    db_creds = get_user_credentials(current_user.id, "databricks", db)
    sf_creds = get_user_credentials(current_user.id, "snowflake", db)
    if not db_creds:
        raise HTTPException(
            status_code=400,
            detail="No Databricks credentials. Add them in Settings."
        )
    if not sf_creds:
        raise HTTPException(
            status_code=400,
            detail="No Snowflake credentials. Add them in Settings."
        )

    databricks = DatabricksResource(
        host=db_creds.get("host", ""),
        token=db_creds.get("token", ""),
        catalog=db_creds.get("catalog", "")
    )
    snowflake = SnowflakeResource(
        account=sf_creds.get("account") or "",
        user=sf_creds.get("user") or "",
        password=sf_creds.get("password") or "",
        token=sf_creds.get("token") or "",
        database=sf_creds.get("database") or "",
        schema_name=sf_creds.get("schema_name") or "",
        warehouse=sf_creds.get("warehouse") or ""
    )

    # Pre-check: warehouse must be running (user's workspace)
    wh_status = databricks.get_warehouse_status()
    if not wh_status.get("can_execute"):
        return SyncResponse(
            success=False,
            message="Databricks SQL Warehouse is not running",
            synced_tables=[],
            errors=[
                f"Warehouse status: {wh_status.get('status')}",
                f"Health: {wh_status.get('health_message') or wh_status.get('error') or 'Unknown'}",
                "Please start the SQL Warehouse in the Databricks console and try again."
            ]
        )

    synced = []
    errors = []
    for table_name in request.tables:
        try:
            parts = table_name.split(".")
            if len(parts) >= 3:
                catalog_name = parts[0]
                schema_name = parts[-2]
                table = parts[-1]
            elif len(parts) >= 2:
                catalog_name = databricks.catalog
                schema_name = parts[-2]
                table = parts[-1]
            else:
                catalog_name = databricks.catalog
                schema_name = "default"
                table = table_name

            df = databricks.read_table_sample(
                catalog=catalog_name,
                schema=schema_name,
                table=table,
                limit=10000
            )
            if "error" in df.columns:
                errors.append(f"Failed to read {table_name}: {df['error'].iloc[0]}")
                continue

            result = snowflake.write_dataframe(
                df=df,
                table_name=table.upper(),
                if_exists="replace"
            )
            if result.get("success"):
                synced.append(table_name)
            else:
                errors.append(f"Failed to write {table_name}: {result.get('error')}")
        except Exception as e:
            errors.append(f"Error syncing {table_name}: {str(e)}")

    return SyncResponse(
        success=len(errors) == 0,
        message=f"Synced {len(synced)}/{len(request.tables)} tables",
        synced_tables=synced,
        errors=errors
    )


# =============================================================================
# NEW: SYNC JOB ENDPOINTS (v1 API with authentication)
# =============================================================================

@api.post("/api/v1/sync")
async def create_sync_job_v1(
    request: SyncRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Create async sync job (returns immediately with job ID)
    
    The actual sync happens in a background worker.
    Frontend should poll /api/v1/jobs/{job_id} for status.
    """
    # Create job record
    job = SyncJob(
        user_id=current_user.id,
        job_id=str(uuid.uuid4()),
        status="pending",
        tables_requested=request.tables
    )
    
    db.add(job)
    db.commit()
    db.refresh(job)
    
    # Enqueue to background worker (or run synchronously if Redis not available)
    enqueue_sync_job(
        job_id=job.id,
        user_id=current_user.id,
        tables=request.tables
    )
    
    return {
        "job_id": job.job_id,
        "status": "pending",
        "message": "Sync job created. Poll /api/v1/jobs/{job_id} for status."
    }


@api.get("/api/v1/jobs/{job_id}")
async def get_job_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get status of a sync job
    """
    job = db.query(SyncJob).filter(
        SyncJob.job_id == job_id,
        SyncJob.user_id == current_user.id
    ).first()
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return {
        "job_id": job.job_id,
        "status": job.status,
        "tables_requested": job.tables_requested or [],
        "tables_succeeded": job.tables_succeeded or [],
        "tables_failed": job.tables_failed or [],
        "total_rows_synced": job.total_rows_synced or 0,
        "duration_seconds": job.duration_seconds,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None
    }


@api.get("/api/v1/jobs")
async def list_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    limit: int = 20,
    status: Optional[str] = None
):
    """
    List user's sync jobs (history)
    """
    query = db.query(SyncJob).filter(SyncJob.user_id == current_user.id)
    
    if status:
        query = query.filter(SyncJob.status == status)
    
    jobs = query.order_by(SyncJob.created_at.desc()).limit(limit).all()
    
    return [
        {
            "job_id": job.job_id,
            "status": job.status,
            "tables_count": len(job.tables_requested or []),
            "rows_synced": job.total_rows_synced or 0,
            "created_at": job.created_at.isoformat() if job.created_at else None
        }
        for job in jobs
    ]


def run_api():
    """Run the FastAPI server"""
    uvicorn.run(
        api, 
        host=os.getenv("API_HOST", "0.0.0.0"), 
        port=int(os.getenv("API_PORT", 3001))
    )


if __name__ == "__main__":
    run_api()
