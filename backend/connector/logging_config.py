"""
Structured Logging Configuration

WHY STRUCTURED LOGS:
- Plain logs: "User john logged in at 2pm"
- Structured: {"event": "login", "user_id": 123, "timestamp": "2024-01-01T14:00:00Z"}

BENEFITS:
- Easy to query: "Show all failed syncs for user 123"
- Works with log aggregation (DataDog, Splunk, CloudWatch)
- JSON format = machine-parseable

DEPLOYMENT:
- Development: Pretty print to console
- Production: JSON to stdout (collected by log shipper)
"""

import os
import sys
import logging
from typing import Any

import structlog

# Determine if we're in development or production
IS_PRODUCTION = os.getenv("ENVIRONMENT") == "production"


def setup_logging(level: str = "INFO"):
    """
    Configure structlog for structured JSON output
    
    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    
    USAGE:
    Call this once at application startup:
    
        from connector.logging_config import setup_logging, get_logger
        setup_logging()
        
        logger = get_logger(__name__)
        logger.info("sync_started", user_id=123, tables=["table1"])
    """
    # Set log level
    log_level = getattr(logging, level.upper(), logging.INFO)
    
    # Configure standard logging
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )
    
    # Shared processors for all output formats
    shared_processors = [
        # Add log level to event dict
        structlog.stdlib.add_log_level,
        # Add logger name
        structlog.stdlib.add_logger_name,
        # Add timestamp
        structlog.processors.TimeStamper(fmt="iso"),
        # Add caller info (file, function, line)
        structlog.processors.CallsiteParameterAdder(
            {
                structlog.processors.CallsiteParameter.FUNC_NAME,
                structlog.processors.CallsiteParameter.LINENO,
            }
        ),
        # Process stack info
        structlog.processors.StackInfoRenderer(),
        # Format exceptions
        structlog.processors.format_exc_info,
        # Decode bytes to strings
        structlog.processors.UnicodeDecoder(),
    ]
    
    if IS_PRODUCTION:
        # Production: JSON output for log aggregation
        processors = shared_processors + [
            structlog.processors.JSONRenderer()
        ]
    else:
        # Development: Pretty console output
        processors = shared_processors + [
            structlog.dev.ConsoleRenderer(colors=True)
        ]
    
    structlog.configure(
        processors=processors,
        context_class=dict,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str = None) -> structlog.stdlib.BoundLogger:
    """
    Get a logger instance
    
    Args:
        name: Logger name (usually __name__)
    
    Returns:
        Configured structlog logger
    
    USAGE:
        logger = get_logger(__name__)
        
        # Simple message
        logger.info("Application started")
        
        # With context
        logger.info("sync_started", user_id=123, tables=["table1", "table2"])
        
        # Error with exception
        try:
            do_something()
        except Exception as e:
            logger.error("sync_failed", error=str(e), exc_info=True)
    """
    return structlog.get_logger(name)


class LoggingMiddleware:
    """
    FastAPI middleware for request/response logging
    
    Logs:
    - Request method, path, client IP
    - Response status code
    - Request duration
    
    USAGE:
        from connector.logging_config import LoggingMiddleware
        app.middleware("http")(LoggingMiddleware())
    """
    
    def __init__(self):
        self.logger = get_logger("http")
    
    async def __call__(self, request, call_next):
        import time
        
        # Start timer
        start_time = time.perf_counter()
        
        # Get client IP
        client_host = request.client.host if request.client else "unknown"
        
        # Process request
        response = await call_next(request)
        
        # Calculate duration
        duration_ms = (time.perf_counter() - start_time) * 1000
        
        # Log request
        self.logger.info(
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=round(duration_ms, 2),
            client_ip=client_host,
        )
        
        return response


# Initialize logging when module is imported
# (lazy initialization to avoid issues with imports)
_initialized = False


def ensure_logging_initialized():
    """Ensure logging is initialized (call this at app startup)"""
    global _initialized
    if not _initialized:
        setup_logging(os.getenv("LOG_LEVEL", "INFO"))
        _initialized = True


# Create a default logger for this module
logger = get_logger(__name__)
