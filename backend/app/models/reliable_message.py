"""
ReliableMessage model for guaranteed message delivery
Tracks message state: pending -> sent -> acked -> delivered/failed
"""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import (
    Column, String, UUID as SQLAUuid, Integer, DateTime, JSON, 
    ForeignKey, Index, Boolean, Enum as SQLEnum
)
from sqlalchemy.orm import relationship
from app.db.database import Base
from app.core.enums import MessageStatus
from app.core.config import settings
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc)


class ReliableMessage(Base):
    """
    Persistent message with guaranteed delivery.
    
    Flow:
    1. Created in PENDING status
    2. Sent to agent → SENT status
    3. Agent sends ACK → ACKED status
    4. Agent executes → DELIVERED status
    OR
    5. Timeout/max retries → FAILED status
    
    Attributes:
        message_id: Unique message identifier (string, indexed)
        user_id: Owner user (FK to users)
        agent_id: Target agent (FK to agents)
        device_id: Target device (FK to devices)
        type: Message type (COMMAND, STATUS, etc)
        payload: Message payload (JSON)
        metadata: Additional metadata (JSON)
        status: Current status (pending, sent, acked, delivered, failed)
        created_at: When message was created
        last_sent_at: Last attempt to send
        acked_at: When ACK received
        delivered_at: When execution confirmed
        failed_at: When marked as failed
        retry_count: Number of retry attempts
        max_retries: Maximum retry attempts (default 5)
        next_retry_at: When to retry next (exponential backoff)
        timeout_ms: Message timeout in milliseconds (default 30000)
        request_id: Link to HTTP request that triggered this
        correlation_id: Distributed trace ID for request correlation
        requires_ack: Whether ACK is required (default True)
    """
    __tablename__ = "reliable_messages"

    id = Column(SQLAUuid, primary_key=True, default=uuid4)
    message_id = Column(String(255), unique=True, index=True, nullable=False)
    
    # Foreign keys
    user_id = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    agent_id = Column(Integer, ForeignKey("agents.id"), index=True, nullable=True)
    device_id = Column(Integer, ForeignKey("devices.id"), nullable=True)
    
    # Message content
    type = Column(String(50), nullable=False)  # COMMAND, STATUS, TELEMETRY, etc
    payload = Column(JSON, nullable=False)
    metadata_json = Column("metadata", JSON, nullable=True)
    
    # Status tracking
    status = Column(
        SQLEnum(
            MessageStatus,
            name="messagestatus",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=MessageStatus.PENDING,
        index=True,
    )
    
    # Timestamps
    created_at = Column(DateTime, nullable=False, default=utcnow)
    last_sent_at = Column(DateTime, nullable=True)
    acked_at = Column(DateTime, nullable=True)
    delivered_at = Column(DateTime, nullable=True)
    failed_at = Column(DateTime, nullable=True)
    
    # Retry logic
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=5, nullable=False)
    next_retry_at = Column(DateTime, nullable=True)
    timeout_ms = Column(Integer, default=30000, nullable=False)
    
    # Correlation
    request_id = Column(SQLAUuid, nullable=True, index=True)
    correlation_id = Column(SQLAUuid, nullable=True, index=True)
    
    # Requirements
    requires_ack = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    agent = relationship("Agent", foreign_keys=[agent_id])
    device = relationship("Device", foreign_keys=[device_id])
    
    # Indexes for efficient queries
    __table_args__ = (
        Index("idx_pending_retry", status, next_retry_at),
        Index("idx_user_agent_pending", user_id, agent_id, status),
        Index("idx_correlation_trace", correlation_id),
        Index("idx_status_created", status, created_at),
    )
    
    def __repr__(self):
        return f"<ReliableMessage {self.message_id} ({self.status})>"
    
    def is_expired(self, now: datetime = None) -> bool:
        """Check if message has timed out"""
        if now is None:
            now = utcnow()
        
        elapsed_ms = (now - self.created_at).total_seconds() * 1000
        return elapsed_ms > self.timeout_ms
    
    def should_retry(self, now: datetime = None) -> bool:
        """Check if message should be retried"""
        if now is None:
            now = utcnow()
        
        # Conditions to retry:
        # 1. Status is PENDING or SENT
        # 2. Haven't exceeded max retries
        # 3. It's time to retry (next_retry_at is past)
        if self.status not in [MessageStatus.PENDING, MessageStatus.SENT]:
            return False
        
        if self.retry_count >= self.max_retries:
            return False
        
        if self.next_retry_at is None:
            return True  # Not yet tried, ready to send
        
        return now >= self.next_retry_at
