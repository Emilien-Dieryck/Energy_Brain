"""
Repository for AgentState operations
"""
from typing import Optional
from uuid import UUID
from datetime import datetime, timezone
from sqlalchemy.orm import Session

from app.models.agent_state import AgentState
from app.core.enums import AgentStatus


def utcnow():
    return datetime.now(timezone.utc)


class AgentStateRepository:
    
    def __init__(self, db: Session):
        self.db = db
    
    async def get_or_create(self, agent_id: UUID) -> AgentState:
        """Get existing state or create new one"""
        state = self.db.query(AgentState).filter(
            AgentState.agent_id == agent_id
        ).first()
        
        if not state:
            state = AgentState(
                agent_id=agent_id,
                status=AgentStatus.UNKNOWN,
                is_connected=False,
                connection_quality=0.0
            )
            self.db.add(state)
            await self.db.flush()
        
        return state
    
    async def get_by_agent_id(self, agent_id: UUID) -> Optional[AgentState]:
        """Get state by agent ID"""
        return self.db.query(AgentState).filter(
            AgentState.agent_id == agent_id
        ).first()
    
    async def get_all_for_user(self, user_id: UUID) -> list:
        """Get states for all agents of a user"""
        from app.models.agent import Agent
        return self.db.query(AgentState).join(
            Agent, AgentState.agent_id == Agent.id
        ).filter(Agent.user_id == user_id).all()
    
    async def mark_connected(self, agent_id: UUID) -> AgentState:
        """Mark agent as connected"""
        state = await self.get_or_create(agent_id)
        state.status = AgentStatus.ONLINE
        state.is_connected = True
        state.connected_at = utcnow()
        state.disconnected_at = None
        state.missed_heartbeats = 0
        state.reconnect_attempts = 0
        return state
    
    async def mark_disconnected(self, agent_id: UUID) -> AgentState:
        """Mark agent as disconnected"""
        state = await self.get_or_create(agent_id)
        state.status = AgentStatus.OFFLINE
        state.is_connected = False
        state.disconnected_at = utcnow()
        return state
    
    async def record_heartbeat(self, agent_id: UUID) -> AgentState:
        """Record a heartbeat received"""
        state = await self.get_or_create(agent_id)
        state.last_heartbeat_at = utcnow()
        state.missed_heartbeats = 0
        if state.status != AgentStatus.ONLINE:
            state.status = AgentStatus.ONLINE
        return state
    
    async def record_error(self, agent_id: UUID, error_message: str) -> AgentState:
        """Record an error"""
        state = await self.get_or_create(agent_id)
        state.error_count += 1
        state.last_error = error_message[:500]
        state.last_error_at = utcnow()
        return state
    
    async def record_latency(self, agent_id: UUID, latency_ms: int) -> AgentState:
        """Record network latency"""
        state = await self.get_or_create(agent_id)
        state.ping_ms = latency_ms
        
        # Simple exponential moving average
        if state.latency_p50 is None:
            state.latency_p50 = latency_ms
            state.latency_p95 = latency_ms
            state.latency_p99 = latency_ms
        else:
            state.latency_p50 = int(state.latency_p50 * 0.7 + latency_ms * 0.3)
            state.latency_p95 = int(state.latency_p95 * 0.7 + latency_ms * 0.3)
            state.latency_p99 = int(state.latency_p99 * 0.7 + latency_ms * 0.3)
        
        return state
    
    async def increment_message_count(self, agent_id: UUID) -> AgentState:
        """Increment message count"""
        state = await self.get_or_create(agent_id)
        state.message_count += 1
        return state
    
    async def increment_ack_count(self, agent_id: UUID) -> AgentState:
        """Increment ACK count"""
        state = await self.get_or_create(agent_id)
        state.ack_count += 1
        return state
    
    async def update_device_count(self, agent_id: UUID, device_count: int) -> AgentState:
        """Update discovered device count"""
        state = await self.get_or_create(agent_id)
        state.device_count = device_count
        state.last_device_sync_at = utcnow()
        return state
    
    async def get_degraded_agents(self, user_id: UUID = None) -> list:
        """Get degraded or offline agents"""
        query = self.db.query(AgentState).filter(
            AgentState.status.in_([AgentStatus.ONLINE_DEGRADED, AgentStatus.OFFLINE])
        )
        
        if user_id:
            from app.models.agent import Agent
            query = query.join(
                Agent, AgentState.agent_id == Agent.id
            ).filter(Agent.user_id == user_id)
        
        return query.all()
    
    async def get_unhealthy_agents(self) -> list:
        """Get agents that need attention (offline > 1 hour)"""
        from datetime import timedelta
        cutoff = utcnow() - timedelta(hours=1)
        
        return self.db.query(AgentState).filter(
            AgentState.status == AgentStatus.OFFLINE,
            AgentState.disconnected_at < cutoff
        ).all()
