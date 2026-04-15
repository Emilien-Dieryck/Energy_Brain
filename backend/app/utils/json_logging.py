"""
Structured JSON logging setup for observability
"""
import json
import logging
import sys
from typing import Any, Dict, Optional
from uuid import UUID
from datetime import datetime
from contextvars import ContextVar
from pythonjsonlogger import jsonlogger

# Context variables for correlation tracking
correlation_id_var: ContextVar[Optional[UUID]] = ContextVar("correlation_id", default=None)
request_id_var: ContextVar[Optional[UUID]] = ContextVar("request_id", default=None)
user_id_var: ContextVar[Optional[UUID]] = ContextVar("user_id", default=None)


class ContextFilter(logging.Filter):
    """Add context variables to log records"""
    
    def filter(self, record: logging.LogRecord) -> bool:
        """Add correlation IDs and user info to every log"""
        if correlation_id := correlation_id_var.get():
            record.correlation_id = str(correlation_id)
        
        if request_id := request_id_var.get():
            record.request_id = str(request_id)
        
        if user_id := user_id_var.get():
            record.user_id = str(user_id)
        
        return True


class CustomJsonFormatter(jsonlogger.JsonFormatter):
    """Custom JSON formatter for structured logging"""
    
    def add_fields(self, log_record: Dict, record: logging.LogRecord, message_dict: Dict) -> None:
        """Add custom fields to log record"""
        super().add_fields(log_record, record, message_dict)
        
        # Add timestamp in ISO format
        log_record["timestamp"] = datetime.utcnow().isoformat() + "Z"
        
        # Add logger name
        log_record["logger"] = record.name
        
        # Add module and function info
        log_record["module"] = record.module
        log_record["function"] = record.funcName
        log_record["line"] = record.lineno
        
        # Add level
        log_record["level"] = record.levelname
        
        # Add context if present
        if hasattr(record, "correlation_id"):
            log_record["correlation_id"] = record.correlation_id
        
        if hasattr(record, "request_id"):
            log_record["request_id"] = record.request_id
        
        if hasattr(record, "user_id"):
            log_record["user_id"] = record.user_id
        
        # Add exception info if present
        if record.exc_info:
            log_record["exception"] = self.formatException(record.exc_info)
        
        # Remove extra fields that we don't want
        log_record.pop("asctime", None)


def setup_json_logging(level: str = "INFO") -> None:
    """
    Configure structured JSON logging for the application.
    
    All logs are emitted as JSON to stdout for aggregation.
    Example:
        {
            "timestamp": "2026-04-09T15:30:45.123456Z",
            "level": "INFO",
            "logger": "app.agents.websocket_manager",
            "message": "Agent connected",
            "correlation_id": "550e8400-e29b-41d4-a716-446655440000",
            "agent_id": "550e8400-e29b-41d4-a716-446655440001",
            "device_count": 3
        }
    """
    # Remove existing handlers
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)
    
    # Create JSON handler
    handler = logging.StreamHandler(sys.stdout)
    formatter = CustomJsonFormatter()
    handler.setFormatter(formatter)
    
    # Add context filter
    handler.addFilter(ContextFilter())
    
    # Configure root logger
    root_logger.addHandler(handler)
    root_logger.setLevel(level)
    
    # Suppress noisy loggers
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("websockets").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Get logger for a module"""
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    level: str,
    message: str,
    **extra_fields
) -> None:
    """
    Log an event with extras.
    
    Example:
        log_event(logger, "INFO", "Agent connected", agent_id=agent_id, device_count=3)
    """
    log_func = getattr(logger, level.lower(), logger.info)
    
    # Create extra dict for logging
    extra_dict = {}
    for key, value in extra_fields.items():
        if isinstance(value, UUID):
            extra_dict[key] = str(value)
        elif isinstance(value, (list, dict, int, float, bool, str, type(None))):
            extra_dict[key] = value
        else:
            extra_dict[key] = str(value)
    
    # Log with extra fields
    log_func(message, extra=extra_dict)


class RequestContext:
    """Context manager for request tracking"""
    
    def __init__(
        self,
        correlation_id: UUID = None,
        request_id: UUID = None,
        user_id: UUID = None
    ):
        self.correlation_id = correlation_id
        self.request_id = request_id
        self.user_id = user_id
    
    def __enter__(self):
        if self.correlation_id:
            correlation_id_var.set(self.correlation_id)
        if self.request_id:
            request_id_var.set(self.request_id)
        if self.user_id:
            user_id_var.set(self.user_id)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        # Reset context
        correlation_id_var.set(None)
        request_id_var.set(None)
        user_id_var.set(None)


# Common logging patterns
logger = get_logger(__name__)


def log_message_sent(
    message_id: str,
    agent_id: UUID,
    user_id: UUID,
    correlation_id: UUID = None
) -> None:
    """Log when a message is sent"""
    log_event(
        logger,
        "INFO",
        "Message sent to agent",
        message_id=message_id,
        agent_id=str(agent_id),
        user_id=str(user_id),
        correlation_id=str(correlation_id) if correlation_id else None
    )


def log_message_acked(
    message_id: str,
    agent_id: UUID,
    correlation_id: UUID = None
) -> None:
    """Log when a message is ACKed"""
    log_event(
        logger,
        "INFO",
        "Message ACKed",
        message_id=message_id,
        agent_id=str(agent_id),
        correlation_id=str(correlation_id) if correlation_id else None
    )


def log_command_queued(
    queue_id: UUID,
    agent_id: UUID,
    device_id: UUID,
    action: str,
    correlation_id: UUID = None
) -> None:
    """Log when command is queued"""
    log_event(
        logger,
        "INFO",
        "Command queued (agent offline)",
        queue_id=str(queue_id),
        agent_id=str(agent_id),
        device_id=str(device_id),
        action=action,
        correlation_id=str(correlation_id) if correlation_id else None
    )


def log_retry_attempt(
    message_id: str,
    attempt_number: int,
    max_attempts: int,
    backoff_seconds: int,
    agent_id: UUID = None
) -> None:
    """Log retry attempt"""
    log_event(
        logger,
        "WARNING",
        f"Retrying message (attempt {attempt_number}/{max_attempts})",
        message_id=message_id,
        attempt=attempt_number,
        max_attempts=max_attempts,
        backoff_seconds=backoff_seconds,
        agent_id=str(agent_id) if agent_id else None
    )


def log_agent_degraded(
    agent_id: UUID,
    reason: str,
    missed_heartbeats: int = None
) -> None:
    """Log agent degradation"""
    extra = {
        "agent_id": str(agent_id),
        "reason": reason
    }
    if missed_heartbeats is not None:
        extra["missed_heartbeats"] = missed_heartbeats
    
    log_event(logger, "WARNING", "Agent degraded", **extra)


def log_agent_offline(
    agent_id: UUID,
    reason: str
) -> None:
    """Log agent going offline"""
    log_event(
        logger,
        "WARNING",
        "Agent marked OFFLINE",
        agent_id=str(agent_id),
        reason=reason
    )
