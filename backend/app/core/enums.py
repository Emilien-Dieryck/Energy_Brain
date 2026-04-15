"""
Enumerations for PHASE 4 reliability features
"""
from enum import Enum


class MessageStatus(str, Enum):
    """Status of a reliable message"""
    PENDING = "pending"          # Created, waiting to send
    SENT = "sent"                # Sent to agent, waiting for ACK
    ACKED = "acked"              # Agent received (ACK received)
    DELIVERED = "delivered"      # Agent executed successfully
    FAILED = "failed"            # Max retries exceeded
    CANCELLED = "cancelled"      # User/system cancelled


class AgentStatus(str, Enum):
    """Overall status of an agent"""
    UNKNOWN = "unknown"          # Never connected
    ONLINE = "online"            # Connected and healthy
    ONLINE_DEGRADED = "online_degraded"  # Connected but some issues
    OFFLINE = "offline"          # Not connected
    DISCONNECTED = "disconnected"  # Was connected, now isn't


class QueueStatus(str, Enum):
    """Status of queued command"""
    QUEUED = "queued"            # Waiting to send
    SENT = "sent"                # Sent, waiting for execution
    EXECUTED = "executed"        # Agent executed
    FAILED = "failed"            # Max retries exceeded
    CANCELLED = "cancelled"      # User cancelled


class ConnectionQuality(float):
    """Connection quality score 0.0-1.0"""
    EXCELLENT = 0.95   # 95-100%
    GOOD = 0.8         # 80-94%
    FAIR = 0.6         # 60-79%
    POOR = 0.4         # 40-59%
    CRITICAL = 0.0     # Below 40%


class LogLevel(str, Enum):
    """Log levels for JSON logging"""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
