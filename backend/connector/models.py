"""
Database Models - SQLAlchemy ORM Definitions

ARCHITECTURE DECISION: Why we structure models this way
- Each model maps to a database table
- Relationships are explicit (ForeignKey constraints)
- Timestamps track create/update for audit trail
- JSON fields store flexible data (credentials, configs)

LEARNING: SQLAlchemy uses declarative base pattern where class
definitions automatically generate table schemas.
"""

from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Text, Boolean, ForeignKey, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class User(Base):
    """
    User accounts - the tenant in our multi-tenant architecture
    
    SECURITY NOTES:
    - password_hash: NEVER store plain passwords! Use bcrypt with salt.
    - email: Unique constraint prevents duplicate accounts
    - is_active: Soft delete mechanism (never delete users, deactivate them)
    - email_verified: Required for password reset flows
    """
    __tablename__ = "users"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    
    # User status
    is_active = Column(Boolean, default=True, nullable=False)
    is_admin = Column(Boolean, default=False, nullable=False)
    email_verified = Column(Boolean, default=False, nullable=False)
    
    # Timestamps - CRITICAL for debugging and audit trails
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login_at = Column(DateTime, nullable=True)
    
    # Current credential selection (Option B: which account to use for dashboard/sync)
    # Stored as integers; ownership validated in API (no FK to avoid circular dependency with credentials.user_id)
    databricks_credential_id = Column(Integer, nullable=True)
    snowflake_credential_id = Column(Integer, nullable=True)
    
    # Relationships - SQLAlchemy magic for joins
    credentials = relationship("Credential", back_populates="user", cascade="all, delete-orphan")
    shares = relationship("Share", back_populates="user", cascade="all, delete-orphan")
    sync_jobs = relationship("SyncJob", back_populates="user")
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    
    def __repr__(self):
        return f"<User(id={self.id}, email={self.email})>"


class Credential(Base):
    """
    Encrypted credentials storage - MOST SECURITY-CRITICAL TABLE
    
    ENCRYPTION STRATEGY:
    - encrypted_data: JSON blob encrypted with AWS KMS or Fernet
    - Never log or expose this field!
    - Each platform (Databricks/Snowflake) gets separate row
    
    EXAMPLE encrypted_data payload (BEFORE encryption):
    {
        "host": "https://workspace.databricks.com",
        "token": "dapi_...",
        "catalog": "samples"
    }
    
    WHY SEPARATE ROWS: User might have multiple Databricks workspaces
    """
    __tablename__ = "credentials"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    platform = Column(String(50), nullable=False)  # "databricks" or "snowflake"
    name = Column(String(255), nullable=True)  # User-friendly name: "Production DB", "Dev Snowflake"
    
    # Encrypted JSON blob containing credentials
    encrypted_data = Column(Text, nullable=False)
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_used_at = Column(DateTime, nullable=True)  # Track usage for cleanup
    
    # Relationships
    user = relationship("User", back_populates="credentials")
    
    def __repr__(self):
        return f"<Credential(id={self.id}, user_id={self.user_id}, platform={self.platform})>"


class Share(Base):
    """
    Share configurations - defines which tables to sync on schedule
    
    ARCHITECTURE: This is essentially a "saved sync configuration"
    - User creates share: "Daily Sales Sync"
    - Defines source tables: ["sales.orders", "sales.customers"]
    - Sets schedule: "0 2 * * *" (every day at 2am)
    - Backend runs this automatically via cron job
    
    STATUS VALUES:
    - "active": Will be executed on schedule
    - "paused": User paused, skip execution
    - "error": Last execution failed, needs attention
    """
    __tablename__ = "shares"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    # Configuration
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    
    # Which credentials to use (user might have multiple)
    databricks_credential_id = Column(Integer, ForeignKey("credentials.id"), nullable=True)
    snowflake_credential_id = Column(Integer, ForeignKey("credentials.id"), nullable=True)
    
    # Source tables - stored as JSON array: ["schema.table1", "schema.table2"]
    source_tables = Column(JSON, nullable=False)
    
    # Sync configuration
    row_limit = Column(Integer, default=100000)  # Safety limit per table
    schedule = Column(String(100), nullable=True)  # Cron expression: "0 2 * * *"
    
    # Status tracking
    status = Column(String(50), default="active")  # active, paused, error
    last_run_at = Column(DateTime, nullable=True)
    next_run_at = Column(DateTime, nullable=True)  # Pre-calculated for efficiency
    
    # Metadata
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="shares")
    sync_jobs = relationship("SyncJob", back_populates="share")
    
    def __repr__(self):
        return f"<Share(id={self.id}, name={self.name}, user_id={self.user_id})>"


class SyncJob(Base):
    """
    Sync execution history - audit trail for every sync operation
    
    OBSERVABILITY: This is your debugging goldmine
    - Every sync attempt logged here (success or failure)
    - Stores timing metrics (duration)
    - Captures error messages for debugging
    - Links to share (if scheduled) or user (if manual)
    
    STATUS LIFECYCLE:
    1. "pending": Job created, waiting in queue
    2. "running": Worker picked up job, executing
    3. "success": All tables synced successfully
    4. "partial": Some tables failed, some succeeded
    5. "failed": All tables failed or job crashed
    """
    __tablename__ = "sync_jobs"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    share_id = Column(Integer, ForeignKey("shares.id", ondelete="SET NULL"), nullable=True)  # NULL = manual sync
    
    # Job metadata
    job_id = Column(String(255), unique=True, nullable=False, index=True)  # UUID from RQ
    status = Column(String(50), default="pending", index=True)  # For filtering by status
    
    # What was synced
    tables_requested = Column(JSON, nullable=False)  # ["table1", "table2"]
    tables_succeeded = Column(JSON, default=list)    # ["table1"]
    tables_failed = Column(JSON, default=list)       # ["table2"]
    
    # Metrics
    total_rows_synced = Column(Integer, default=0)
    duration_seconds = Column(Integer, nullable=True)
    
    # Error tracking
    error_message = Column(Text, nullable=True)
    error_details = Column(JSON, nullable=True)  # Stack traces, etc.
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow, index=True)  # Index for time-range queries
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    
    # Relationships
    user = relationship("User", back_populates="sync_jobs")
    share = relationship("Share", back_populates="sync_jobs")
    
    def __repr__(self):
        return f"<SyncJob(id={self.id}, job_id={self.job_id}, status={self.status})>"


class RefreshToken(Base):
    """
    Refresh tokens for secure authentication
    
    WHY REFRESH TOKENS:
    - Access tokens are short-lived (15 min) - if stolen, limited damage
    - Refresh tokens are long-lived (30 days) - used to get new access tokens
    - Stored in httpOnly cookies - JavaScript can't access (XSS protection)
    - Can be revoked server-side (logout on all devices)
    
    SECURITY: This table allows us to implement "logout from all devices"
    by deleting all tokens for a user.
    """
    __tablename__ = "refresh_tokens"
    
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    
    token_hash = Column(String(255), unique=True, nullable=False, index=True)  # Hash the token!
    
    # Device tracking for "active sessions" UI
    user_agent = Column(String(500), nullable=True)
    ip_address = Column(String(50), nullable=True)
    
    # Token lifecycle
    expires_at = Column(DateTime, nullable=False, index=True)
    revoked_at = Column(DateTime, nullable=True)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    last_used_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    user = relationship("User", back_populates="refresh_tokens")
    
    def __repr__(self):
        return f"<RefreshToken(id={self.id}, user_id={self.user_id})>"
