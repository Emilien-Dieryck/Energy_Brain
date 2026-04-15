"""
DeviceAgent model for mapping devices to agents and smart routing
"""
from datetime import datetime
from uuid import UUID, uuid4
from sqlalchemy import (
    Column, String, UUID as SQLAUuid, Integer, DateTime, Float, 
    ForeignKey, Boolean, Index, UniqueConstraint
)
from sqlalchemy.orm import relationship
from app.db.database import Base
from datetime import datetime, timezone


def utcnow():
    return datetime.now(timezone.utc)


class DeviceAgent(Base):
    """
    Mapping between devices and agents they can control.
    
    Purpose:
    - User can have multiple agents
    - Each agent can control multiple devices
    - One device can be controlled by multiple agents (for redundancy)
    - Track routing preferences and performance
    
    Attributes:
        device_id: FK to devices
        agent_id: FK to agents that can control this device
        user_id: FK to owner user
        is_primary: Preferred agent for this device
        priority: Preference order (lower = higher priority)
        last_command_at: When command was last sent via this agent
        success_rate: Percentage of successful commands (0.0-1.0)
        latency_ms: Average latency for this agent-device pair
    
    Example:
    Device: Salon Lamp
    ├─ Agent 1 (Salon): primary, success_rate=0.98, latency=45ms
    └─ Agent 2 (Kitchen): backup, success_rate=0.92, latency=120ms
    
    When user sends command "Turn on Salon Lamp":
    → Route to Agent 1 (primary + best success rate)
    If Agent 1 times out:
    → Fallback to Agent 2 (backup agent)
    If both offline:
    → Queue command for both
    """
    __tablename__ = "device_agents"
    
    id = Column(SQLAUuid, primary_key=True, default=uuid4)
    
    # Foreign keys
    device_id = Column(Integer, ForeignKey("devices.id"), nullable=False, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    
    # Routing preferences
    is_primary = Column(Boolean, default=False, nullable=False)  # Preferred agent
    priority = Column(Integer, default=0, nullable=False)  # Lower = higher priority
    
    # Performance tracking
    last_command_at = Column(DateTime, nullable=True)
    success_rate = Column(Float, default=0.0, nullable=False)  # 0.0-1.0
    latency_ms = Column(Integer, nullable=True)  # Average latency
    
    # Relationships
    device = relationship("Device", foreign_keys=[device_id])
    agent = relationship("Agent", foreign_keys=[agent_id])
    user = relationship("User", foreign_keys=[user_id])
    
    # Constraints
    __table_args__ = (
        UniqueConstraint("device_id", "agent_id", name="unique_device_agent"),
        Index("idx_user_device", user_id, device_id),
        Index("idx_device_agents", device_id, is_primary),
        Index("idx_agent_devices", agent_id, device_id),
    )
    
    def __repr__(self):
        return f"<DeviceAgent device={self.device_id} agent={self.agent_id} primary={self.is_primary}>"
    
    @property
    def score(self) -> float:
        """
        Composite score for routing decisions.
        Higher = better choice for routing.
        
        Factors:
        - success_rate (weight: 60%)
        - latency_ms (weight: 30%, lower is better)
        - primary flag (weight: 10%)
        - priority (tiebreaker)
        """
        # Base success rate
        score = self.success_rate * 0.6
        
        # Latency penalty (assume 1000ms is worst case)
        if self.latency_ms:
            latency_score = max(0, 1 - (self.latency_ms / 1000))
            score += latency_score * 0.3
        else:
            score += 0.15  # Average if no data
        
        # Primary bonus
        if self.is_primary:
            score += 0.1
        
        return score
    
    def update_success(self, success: bool, latency_ms: int = None):
        """
        Update success rate based on outcome.
        Uses exponential moving average (favor recent).
        """
        # Exponential moving average: new_avg = 0.7 * old + 0.3 * new
        new_result = 1.0 if success else 0.0
        self.success_rate = self.success_rate * 0.7 + new_result * 0.3
        
        if latency_ms:
            if self.latency_ms:
                self.latency_ms = int(self.latency_ms * 0.7 + latency_ms * 0.3)
            else:
                self.latency_ms = latency_ms
        
        self.last_command_at = utcnow()
