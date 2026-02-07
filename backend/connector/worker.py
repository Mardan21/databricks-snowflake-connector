"""
Background Worker - Async Job Processing with Redis Queue (RQ)

ARCHITECTURE: Why RQ over Celery?
- RQ: Simple, Redis-only, perfect for small-medium scale
- Celery: More features, but complex setup (broker + backend)
- For this use case: RQ is 80% of Celery with 20% of complexity

JOB LIFECYCLE:
1. API endpoint creates job: redis.enqueue(sync_job, ...)
2. Worker picks up job from Redis queue
3. Worker executes sync_job function
4. Updates database with results
5. Job completes or fails

DEPLOYMENT:
- Development: Run worker manually: python -m connector.worker
- Production: Run multiple workers: rq worker --with-scheduler
"""

import os
import sys
import logging
from datetime import datetime
from typing import List, Dict, Any, Optional

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Try to import Redis and RQ - they're optional for development
try:
    import redis
    from rq import Worker, Queue, Connection
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("Redis/RQ not available. Background jobs will run synchronously.")

from connector.database import get_db_context
from connector.models import SyncJob, Credential, User
from connector.resources import DatabricksResource, SnowflakeResource
from connector.encryption import get_encryption_service

# Redis connection (if available)
redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis_conn = None
sync_queue = None

if REDIS_AVAILABLE:
    try:
        redis_conn = redis.from_url(redis_url)
        # Test connection
        redis_conn.ping()
        sync_queue = Queue("sync", connection=redis_conn)
        logger.info(f"Connected to Redis at {redis_url}")
    except redis.ConnectionError:
        logger.warning(f"Could not connect to Redis at {redis_url}. Jobs will run synchronously.")
        redis_conn = None
        sync_queue = None


def get_user_resources(user_id: int, db) -> tuple:
    """
    Decrypt and instantiate user's Databricks and Snowflake resources.
    Uses the user's current selection (databricks_credential_id / snowflake_credential_id) when set.
    """
    encryption = get_encryption_service()
    user = db.query(User).filter(User.id == user_id).first()

    # Get Databricks credentials (selected id or first)
    db_query = db.query(Credential).filter(
        Credential.user_id == user_id,
        Credential.platform == "databricks"
    )
    if user and user.databricks_credential_id:
        db_query = db_query.filter(Credential.id == user.databricks_credential_id)
    db_cred = db_query.first()
    if not db_cred:
        raise ValueError("Databricks credentials not found for user")
    db_creds = encryption.decrypt_dict(db_cred.encrypted_data)
    databricks = DatabricksResource(
        host=db_creds["host"],
        token=db_creds["token"],
        catalog=db_creds["catalog"]
    )
    db_cred.last_used_at = datetime.utcnow()

    # Get Snowflake credentials (selected id or first)
    sf_query = db.query(Credential).filter(
        Credential.user_id == user_id,
        Credential.platform == "snowflake"
    )
    if user and user.snowflake_credential_id:
        sf_query = sf_query.filter(Credential.id == user.snowflake_credential_id)
    sf_cred = sf_query.first()
    if not sf_cred:
        raise ValueError("Snowflake credentials not found for user")
    
    sf_creds = encryption.decrypt_dict(sf_cred.encrypted_data)
    snowflake = SnowflakeResource(
        account=sf_creds["account"],
        user=sf_creds["user"],
        password=sf_creds.get("password", ""),
        token=sf_creds.get("token", ""),
        database=sf_creds["database"],
        schema_name=sf_creds["schema_name"],
        warehouse=sf_creds["warehouse"]
    )
    
    sf_cred.last_used_at = datetime.utcnow()
    
    db.commit()
    
    return databricks, snowflake


def sync_tables_job(job_id: int, user_id: int, tables: List[str], share_id: int = None):
    """
    Background job: Sync tables from Databricks to Snowflake
    
    This is the ACTUAL sync logic, running asynchronously.
    
    EXECUTION:
    1. Update job status to "running"
    2. Get user's credentials (decrypt)
    3. For each table:
       a. Read from Databricks
       b. Write to Snowflake
       c. Track success/failure
    4. Update job with final status
    
    ERROR HANDLING:
    - Individual table failures don't stop the job
    - All errors captured and stored in job record
    - Partial success is OK (some tables synced, some failed)
    """
    logger.info(f"[Job {job_id}] Starting sync for {len(tables)} tables")
    
    with get_db_context() as db:
        # Get job record
        job = db.query(SyncJob).filter(SyncJob.id == job_id).first()
        if not job:
            logger.error(f"Job {job_id} not found")
            return
        
        # Update status to running
        job.status = "running"
        job.started_at = datetime.utcnow()
        db.commit()
        
        synced = []
        failed = []
        total_rows = 0
        
        try:
            # Get user's resources (decrypt credentials)
            databricks, snowflake = get_user_resources(user_id, db)
            
            # Pre-check: Warehouse must be running
            wh_status = databricks.get_warehouse_status()
            if not wh_status.get("can_execute"):
                raise Exception(f"Databricks warehouse not running: {wh_status.get('status')}")
            
            # Sync each table
            for table_name in tables:
                try:
                    logger.info(f"[Job {job_id}] Syncing table: {table_name}")
                    
                    # Parse table name (catalog.schema.table or schema.table)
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
                    
                    # Read from Databricks
                    df = databricks.read_table_sample(
                        catalog=catalog_name,
                        schema=schema_name,
                        table=table,
                        limit=100000  # Increased from 10k
                    )
                    
                    if "error" in df.columns:
                        raise Exception(df["error"].iloc[0])
                    
                    # Write to Snowflake
                    result = snowflake.write_dataframe(
                        df=df,
                        table_name=table.upper(),
                        if_exists="replace"
                    )
                    
                    if result.get("success"):
                        synced.append(table_name)
                        total_rows += result.get("rows_written", 0)
                        logger.info(f"[Job {job_id}] OK {table_name}: {result.get('rows_written')} rows")
                    else:
                        failed.append(table_name)
                        logger.error(f"[Job {job_id}] FAIL {table_name}: {result.get('error')}")
                
                except Exception as e:
                    failed.append(table_name)
                    logger.error(f"[Job {job_id}] FAIL {table_name}: {str(e)}")
            
            # Update job with results
            job.status = "success" if len(failed) == 0 else ("partial" if len(synced) > 0 else "failed")
            job.tables_succeeded = synced
            job.tables_failed = failed
            job.total_rows_synced = total_rows
            job.completed_at = datetime.utcnow()
            job.duration_seconds = int((job.completed_at - job.started_at).total_seconds())
            
            logger.info(f"[Job {job_id}] Completed: {len(synced)}/{len(tables)} tables synced")
        
        except Exception as e:
            # Job-level error (not just table failure)
            logger.error(f"[Job {job_id}] Fatal error: {str(e)}", exc_info=True)
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = datetime.utcnow()
            if job.started_at:
                job.duration_seconds = int((job.completed_at - job.started_at).total_seconds())
        
        finally:
            db.commit()


def enqueue_sync_job(job_id: int, user_id: int, tables: List[str], share_id: int = None) -> bool:
    """
    Enqueue a sync job to Redis Queue
    
    Returns:
        True if enqueued to Redis, False if running synchronously
    """
    if sync_queue is not None:
        # Enqueue to Redis
        sync_queue.enqueue(
            sync_tables_job,
            job_id=job_id,
            user_id=user_id,
            tables=tables,
            share_id=share_id,
            job_timeout='1h'  # Max 1 hour per job
        )
        logger.info(f"Enqueued job {job_id} to Redis queue")
        return True
    else:
        # Run synchronously (fallback for development)
        logger.info(f"Running job {job_id} synchronously (Redis not available)")
        sync_tables_job(job_id, user_id, tables, share_id)
        return False


def start_worker():
    """
    Start RQ worker to process jobs
    
    USAGE:
    python -m connector.worker
    
    DEPLOYMENT:
    - Run multiple workers for parallelism
    - Use supervisor/systemd to keep workers running
    - Workers automatically restart on crash
    """
    if not REDIS_AVAILABLE:
        logger.error("Cannot start worker: Redis/RQ not installed")
        logger.info("Install with: pip install redis rq")
        sys.exit(1)
    
    if redis_conn is None:
        logger.error(f"Cannot start worker: Unable to connect to Redis at {redis_url}")
        sys.exit(1)
    
    with Connection(redis_conn):
        worker = Worker([sync_queue], connection=redis_conn)
        logger.info("Starting RQ worker...")
        logger.info(f"Listening on queue: sync")
        worker.work()


if __name__ == "__main__":
    start_worker()
