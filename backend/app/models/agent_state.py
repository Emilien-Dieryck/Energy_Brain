"""
AgentState model for tracking agent health and status
"""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import (
    Column, String, UUID as SQLAUuid, Integer, DateTime, Float, 
    ForeignKey, Boolean, Enum as SQLEnum, Index
)
from sqlalchemy.orm import relationship
from app.db.database import Base
from app.core.enums import AgentStatus
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc)


class AgentState(Base):
    """
    Current state and health of an agent connection.
    
    Updated when:
    - Agent connects/disconnects
    - Heartbeat received
    - Message sent/acked/failed
    - Error occurs
    
    Used for:
    - Health monitoring
    - Connection status queries
    - Routing decisions (prefer healthy agents)
    - Alerting on degradation
    
    Attributes:
        agent_id: FK to agents table
        status: Current agent status (online, offline, degraded, unknown)
        is_connected: Currently has active websocket?
        connection_quality: Score 0.0-1.0 based on uptime + latency
        last_heartbeat_at: When last heartbeat received
        heartbeat_interval_s: Expected heartbeat interval (usually 60s)
        missed_heartbeats: Count of missed heartbeats (resets on receipt)
        message_count: Total messages received
        ack_count: Total ACKs sent
        error_count: Total errors encountered
        last_error: Last error message
        last_error_at: When last error occurred
        device_count: Number of devices discovered
        last_device_sync_at: When device list was last updated
        connected_at: Time of current connection
        disconnected_at: Time of last disconnection
        reconnect_attempts: Count of reconnection tries
        ping_ms: Current ping latency
        latency_p50: Median latency
        latency_p95: 95th percentile latency
        latency_p99: 99th percentile latency
    """
    __tablename__ = "agent_states"
    
    id = Column(SQLAUuid, primary_key=True, default=uuid4)
    agent_id = Column(Integer, ForeignKey("agents.id"), unique=True, nullable=False, index=True)
    
    # Connection status
    status = Column(
        SQLEnum(
            AgentStatus,
            name="agentstatus",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=AgentStatus.UNKNOWN,
        index=True
    )
    is_connected = Column(Boolean, default=False, nullable=False)
    connection_quality = Column(Float, default=0.0, nullable=False)  # 0.0-1.0
    
    # Heartbeat tracking
    last_heartbeat_at = Column(DateTime, nullable=True)
    heartbeat_interval_s = Column(Integer, default=60, nullable=False)
    missed_heartbeats = Column(Integer, default=0, nullable=False)
    
    # Message metrics
    message_count = Column(Integer, default=0, nullable=False)
    ack_count = Column(Integer, default=0, nullable=False)
    error_count = Column(Integer, default=0, nullable=False)
    last_error = Column(String(500), nullable=True)
    last_error_at = Column(DateTime, nullable=True)
    
    # Device info
    device_count = Column(Integer, nullable=True)
    last_device_sync_at = Column(DateTime, nullable=True)
    
    # Connection timeline
    connected_at = Column(DateTime, nullable=True)
    disconnected_at = Column(DateTime, nullable=True)
    reconnect_attempts = Column(Integer, default=0, nullable=False)
    
    # Network metrics
    ping_ms = Column(Integer, nullable=True)  # Current ping
    latency_p50 = Column(Integer, nullable=True)  # Median
    latency_p95 = Column(Integer, nullable=True)  # 95th percentile
    latency_p99 = Column(Integer, nullable=True)  # 99th percentile
    
    # Uptime tracking
    uptime_seconds = Column(Integer, default=0, nullable=False)
    downtime_seconds = Column(Integer, default=0, nullable=False)
    
    # Relationships
    agent = relationship("Agent", foreign_keys=[agent_id])
    
    # Indexes
    __table_args__ = (
        Index("idx_agent_status", agent_id, status),
        Index("idx_last_heartbeat", last_heartbeat_at),
        Index("idx_connection_quality", connection_quality),
    )
    
    def __repr__(self):
        return f"<AgentState {self.agent_id} ({self.status})>"
    
    @property
    def is_healthy(self) -> bool:
        """Agent is online and healthy"""
        return self.status == AgentStatus.ONLINE and self.is_connected
    
    @property
    def is_degraded(self) -> bool:
        """Agent is connected but has issues"""
        return self.status == AgentStatus.ONLINE_DEGRADED
    
    @property
    def uptime_percent(self) -> float:
        """Calculate uptime percentage"""
        total = self.uptime_seconds + self.downtime_seconds
        if total == 0:
            return 0.0
        return (self.uptime_seconds / total) * 100
    
    def mark_connected(self):
        """Mark agent as connected"""
        self.status = AgentStatus.ONLINE
        self.is_connected = True
        self.connected_at = utcnow()
        self.disconnected_at = None
        self.missed_heartbeats = 0
        self.reconnect_attempts = 0
    
    def mark_disconnected(self):
        """Mark agent as disconnected"""
        self.status = AgentStatus.OFFLINE
        self.is_connected = False
        self.disconnected_at = utcnow()
    
    def record_heartbeat(self):
        """Record a heartbeat received"""
        self.last_heartbeat_at = utcnow()
        self.missed_heartbeats = 0
        self.status = AgentStatus.ONLINE
    
    def record_error(self, error_message: str):
        """Record an error"""
        self.error_count += 1
        self.last_error = error_message[:500]
        self.last_error_at = utcnow()
    
    def record_latency(self, latency_ms: int):
        """Record a latency measurement"""
        self.ping_ms = latency_ms
        # Simple moving average for percentiles (in production, use proper histogram)
        if self.latency_p50 is None:
            self.latency_p50 = latency_ms
            self.latency_p95 = latency_ms
            self.latency_p99 = latency_ms
        else:
            # Weighted average (favor recent)
            self.latency_p50 = int(self.latency_p50 * 0.7 + latency_ms * 0.3)
            self.latency_p95 = int(self.latency_p95 * 0.7 + latency_ms * 0.3)
            self.latency_p99 = int(self.latency_p99 * 0.7 + latency_ms * 0.3)
