"""
CommandQueue model for queuing commands when agent is offline
"""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import (
    Column, String, UUID as SQLAUuid, Integer, DateTime, JSON, 
    ForeignKey, Index, Enum as SQLEnum
)
from sqlalchemy.orm import relationship
from app.db.database import Base
from app.core.enums import QueueStatus
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc)


class CommandQueue(Base):
    """
    Queue of commands waiting to be sent to agent.
    
    Lifecycle:
    1. User sends command via API
    2. If agent is ONLINE: send immediately via WebSocket
    3. If agent is OFFLINE: create CommandQueue entry (QUEUED status)
    4. Background job monitors queue
    5. When agent comes ONLINE: dequeue and send commands in order
    6. On successful send: status -> SENT
    7. On agent execution confirmation: status -> EXECUTED
    
    Benefits:
    - No command loss when agent offline
    - Commands execute in order (FIFO)
    - User can see queued commands
    - Automatic retry on reconnect
    - Old/stale commands can be cancelled
    
    Attributes:
        user_id: Command owner
        agent_id: Target agent
        device_id: Target device
        action: Command action (on, off, toggle, get_status)
        payload: Additional command data (JSON)
        status: Current status (queued, sent, executed, failed, cancelled)
        created_at: When command was queued
        dequeued_at: When sent to agent
        executed_at: When agent executed
        failed_at: When marked as failed
        retry_count: Number of retry attempts
        max_retries: Max retry attempts (default 3)
        correlation_id: Distributed trace ID
    """
    __tablename__ = "command_queues"
    
    id = Column(SQLAUuid, primary_key=True, default=uuid4)
    
    # Foreign keys
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"), nullable=False)
    
    # Command
    action = Column(String(50), nullable=False)  # on, off, toggle, get_status
    payload = Column(JSON, nullable=True)
    
    # Status
    status = Column(
        SQLEnum(
            QueueStatus,
            name="queuestatus",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=QueueStatus.QUEUED,
        index=True
    )
    
    # Timeline
    created_at = Column(DateTime, nullable=False, default=utcnow)
    dequeued_at = Column(DateTime, nullable=True)
    executed_at = Column(DateTime, nullable=True)
    failed_at = Column(DateTime, nullable=True)
    
    # Retry logic
    retry_count = Column(Integer, default=0, nullable=False)
    max_retries = Column(Integer, default=3, nullable=False)
    
    # Correlation
    correlation_id = Column(SQLAUuid, nullable=True, index=True)
    
    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    agent = relationship("Agent", foreign_keys=[agent_id])
    device = relationship("Device", foreign_keys=[device_id])
    
    # Indexes for efficient queue operations
    __table_args__ = (
        Index("idx_queue_agent_status", agent_id, status),
        Index("idx_queue_age", created_at),  # For cleanup of old items
        Index("idx_queue_user_agent", user_id, agent_id, status),
    )
    
    def __repr__(self):
        return f"<CommandQueue {self.id} agent={self.agent_id} action={self.action} ({self.status})>"
    
    @property
    def age_seconds(self) -> int:
        """Age of this queue item in seconds"""
        return int((utcnow() - self.created_at).total_seconds())
    
    @property
    def is_expired(self) -> bool:
        """Has this command been queued too long? (24h business rule)"""
        return self.age_seconds > 86400  # 24 hours
    
    @property
    def can_retry(self) -> bool:
        """Can this command be retried?"""
        if self.status not in [QueueStatus.QUEUED, QueueStatus.SENT]:
            return False
        return self.retry_count < self.max_retries
    
    @property
    def wait_time_seconds(self) -> int:
        """How long has this command been waiting?"""
        if self.dequeued_at:
            return int((self.dequeued_at - self.created_at).total_seconds())
        return self.age_seconds
