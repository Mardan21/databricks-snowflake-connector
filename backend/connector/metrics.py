"""
Prometheus Metrics for Observability

WHY METRICS:
- Track application health and performance
- Alert on anomalies (e.g., sync failure rate > 10%)
- Capacity planning (e.g., avg sync duration increasing)
- Business metrics (e.g., total rows synced)

METRICS TYPES:
- Counter: Values that only increase (total requests, total errors)
- Gauge: Values that can go up or down (active users, queue length)
- Histogram: Distribution of values (request duration, rows per sync)
- Summary: Similar to histogram but calculates percentiles client-side

DEPLOYMENT:
- Expose /metrics endpoint
- Prometheus scrapes this endpoint every 15s
- Grafana visualizes the data

USAGE:
    from connector.metrics import (
        sync_jobs_total, sync_duration_seconds, sync_rows_total
    )
    
    # Increment counter
    sync_jobs_total.labels(status="success").inc()
    
    # Record histogram
    with sync_duration_seconds.time():
        do_sync()
    
    # Add to counter
    sync_rows_total.labels(user_id=user_id).inc(rows_synced)
"""

from prometheus_client import Counter, Histogram, Gauge, Info, REGISTRY
from prometheus_client.exposition import generate_latest
from fastapi import Response

# =============================================================================
# APPLICATION INFO
# =============================================================================

app_info = Info(
    'connector_app',
    'Application information'
)
app_info.info({
    'version': '1.0.0',
    'name': 'databricks-snowflake-connector'
})

# =============================================================================
# SYNC METRICS
# =============================================================================

sync_jobs_total = Counter(
    'connector_sync_jobs_total',
    'Total number of sync jobs executed',
    ['status']  # Labels: success, partial, failed
)

sync_jobs_in_progress = Gauge(
    'connector_sync_jobs_in_progress',
    'Number of sync jobs currently running'
)

sync_duration_seconds = Histogram(
    'connector_sync_duration_seconds',
    'Time taken to complete sync jobs',
    buckets=[1, 5, 10, 30, 60, 120, 300, 600, 1800, 3600]  # 1s to 1h
)

sync_tables_total = Counter(
    'connector_sync_tables_total',
    'Total number of tables synced',
    ['status']  # success, failed
)

sync_rows_total = Counter(
    'connector_sync_rows_total',
    'Total number of rows synced'
)

# =============================================================================
# AUTHENTICATION METRICS
# =============================================================================

auth_login_total = Counter(
    'connector_auth_login_total',
    'Total login attempts',
    ['status']  # success, failed
)

auth_register_total = Counter(
    'connector_auth_register_total',
    'Total registration attempts',
    ['status']  # success, failed
)

active_sessions = Gauge(
    'connector_active_sessions',
    'Number of active user sessions'
)

# =============================================================================
# API METRICS
# =============================================================================

http_requests_total = Counter(
    'connector_http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status_code']
)

http_request_duration_seconds = Histogram(
    'connector_http_request_duration_seconds',
    'HTTP request duration',
    ['method', 'endpoint'],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0]
)

# =============================================================================
# DATABASE METRICS
# =============================================================================

db_connections_active = Gauge(
    'connector_db_connections_active',
    'Number of active database connections'
)

db_query_duration_seconds = Histogram(
    'connector_db_query_duration_seconds',
    'Database query duration',
    ['query_type'],  # select, insert, update, delete
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0]
)

# =============================================================================
# EXTERNAL SERVICE METRICS
# =============================================================================

external_api_requests_total = Counter(
    'connector_external_api_requests_total',
    'Total requests to external APIs',
    ['service', 'endpoint', 'status']  # databricks/snowflake, endpoint, success/error
)

external_api_duration_seconds = Histogram(
    'connector_external_api_duration_seconds',
    'External API request duration',
    ['service'],  # databricks, snowflake
    buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0]
)

# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

def get_metrics() -> bytes:
    """
    Generate Prometheus metrics output
    
    Returns:
        Prometheus text format metrics
    
    USAGE in FastAPI:
        @app.get("/metrics")
        async def metrics():
            return Response(
                content=get_metrics(),
                media_type="text/plain"
            )
    """
    return generate_latest(REGISTRY)


def metrics_endpoint():
    """
    FastAPI endpoint for Prometheus metrics
    
    USAGE:
        from connector.metrics import metrics_endpoint
        
        @app.get("/metrics")
        async def metrics():
            return metrics_endpoint()
    """
    return Response(
        content=get_metrics(),
        media_type="text/plain; version=0.0.4; charset=utf-8"
    )


class MetricsMiddleware:
    """
    FastAPI middleware for automatic HTTP metrics collection
    
    Collects:
    - Request count by method, endpoint, status code
    - Request duration by method, endpoint
    
    USAGE:
        from connector.metrics import MetricsMiddleware
        
        @app.middleware("http")
        async def add_metrics(request, call_next):
            return await MetricsMiddleware()(request, call_next)
    """
    
    async def __call__(self, request, call_next):
        import time
        
        # Start timer
        start_time = time.perf_counter()
        
        # Get endpoint (normalize path parameters)
        path = request.url.path
        # Normalize dynamic path segments (e.g., /api/v1/jobs/123 -> /api/v1/jobs/{id})
        if "/jobs/" in path and path.count("/") > 3:
            path = "/api/v1/jobs/{job_id}"
        elif "/credentials/" in path and path.count("/") > 3:
            path = "/api/v1/credentials/{id}"
        
        # Process request
        response = await call_next(request)
        
        # Calculate duration
        duration = time.perf_counter() - start_time
        
        # Record metrics
        http_requests_total.labels(
            method=request.method,
            endpoint=path,
            status_code=response.status_code
        ).inc()
        
        http_request_duration_seconds.labels(
            method=request.method,
            endpoint=path
        ).observe(duration)
        
        return response


# =============================================================================
# SYNC JOB METRICS HELPERS
# =============================================================================

def record_sync_started():
    """Record that a sync job has started"""
    sync_jobs_in_progress.inc()


def record_sync_completed(status: str, duration_seconds: float, tables_succeeded: int, tables_failed: int, rows_synced: int):
    """
    Record sync job completion metrics
    
    Args:
        status: Job status (success, partial, failed)
        duration_seconds: Total job duration
        tables_succeeded: Number of tables synced successfully
        tables_failed: Number of tables that failed
        rows_synced: Total rows synced
    """
    sync_jobs_in_progress.dec()
    sync_jobs_total.labels(status=status).inc()
    sync_duration_seconds.observe(duration_seconds)
    sync_tables_total.labels(status="success").inc(tables_succeeded)
    sync_tables_total.labels(status="failed").inc(tables_failed)
    sync_rows_total.inc(rows_synced)
