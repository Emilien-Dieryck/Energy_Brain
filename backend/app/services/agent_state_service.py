"""
AgentStateService - Tracks agent health and status
"""
import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.agent_state import AgentState
from app.repositories.agent_state_repository import AgentStateRepository
from app.core.enums import AgentStatus
from app.utils.phase4_metrics import increment, observe

logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc)


class AgentStateService:
    """
    Service for tracking agent connection status, health, and metrics.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.repository = AgentStateRepository(db)
        self.heartbeat_timeout_s = 180  # 3x normal 60s heartbeat
    
    async def on_agent_connected(self, agent_id: int):
        """Handle agent connection"""
        state = await self.repository.mark_connected(agent_id)
        self.db.commit()
        
        logger.info(
            "Agent connected",
            extra={
                "agent_id": agent_id,
                "status": state.status
            }
        )
        increment("agents.connected")
    
    async def on_agent_disconnected(self, agent_id: int):
        """Handle agent disconnection"""
        state = await self.repository.mark_disconnected(agent_id)
        self.db.commit()
        
        logger.warning(
            "Agent disconnected",
            extra={
                "agent_id": agent_id,
                "status": state.status
            }
        )
        increment("agents.disconnected")
    
    async def on_heartbeat(self, agent_id: int):
        """Handle heartbeat from agent"""
        state = await self.repository.record_heartbeat(agent_id)
        self.db.commit()
        
        logger.debug(
            "Heartbeat received",
            extra={
                "agent_id": agent_id,
                "status": state.status
            }
        )
        increment("agents.heartbeat")

    async def update_last_seen(self, user_id: UUID, agent_id: UUID):
        """Compatibility wrapper used by the Phase 4 websocket route."""
        logger.debug(
            "Updating last seen timestamp",
            extra={
                "user_id": user_id,
                "agent_id": agent_id,
            },
        )
        await self.on_heartbeat(agent_id)
    
    async def on_error(self, agent_id: int, error_message: str):
        """Record error from agent"""
        state = await self.repository.record_error(agent_id, error_message)
        self.db.commit()
        
        logger.error(
            f"Agent error: {error_message}",
            extra={
                "agent_id": agent_id,
                "error_count": state.error_count
            }
        )
        increment("agents.errors")
    
    async def on_message_received(self, agent_id: int):
        """Record message received from agent"""
        state = await self.repository.increment_message_count(agent_id)
        self.db.commit()
    
    async def on_ack_sent(self, agent_id: int):
        """Record ACK sent to agent"""
        state = await self.repository.increment_ack_count(agent_id)
        self.db.commit()
    
    async def record_latency(self, agent_id: int, latency_ms: int):
        """Record network latency measurement"""
        state = await self.repository.record_latency(agent_id, latency_ms)
        self.db.commit()
        observe("agents.latency_ms", float(latency_ms))
    
    async def update_device_count(self, agent_id: int, device_count: int):
        """Update discovered device count"""
        state = await self.repository.update_device_count(agent_id, device_count)
        self.db.commit()
        increment("agents.device_sync")
    
    async def check_heartbeats(self):
        """
        Background task: Check heartbeat health of all agents.
        
        Sets status based on missed heartbeats:
        - 0-2 missed: ONLINE
        - 3-4 missed: ONLINE_DEGRADED
        - 5+ missed: OFFLINE
        """
        # Get all agent states
        from app.models.agent_state import AgentState as AgentStateModel
        all_states = self.db.query(AgentStateModel).all()
        
        for state in all_states:
            if not state.is_connected:
                state.status = AgentStatus.OFFLINE
                continue
            
            # Check time since last heartbeat
            if state.last_heartbeat_at:
                elapsed = utcnow() - state.last_heartbeat_at
                elapsed_s = elapsed.total_seconds()
            else:
                elapsed_s = 999999  # Very old
            
            # Heartbeat interval is usually 60s, so 3x = 180s
            expected_interval = state.heartbeat_interval_s
            
            if elapsed_s > (expected_interval * 2):
                # Missed heartbeat
                state.missed_heartbeats += 1
                
                if state.missed_heartbeats > 5:
                    state.status = AgentStatus.OFFLINE
                    logger.warning(
                        "Agent marked OFFLINE (5+ missed heartbeats)",
                        extra={
                            "agent_id": state.agent_id,
                            "missed_heartbeats": state.missed_heartbeats
                        }
                    )
                    increment("agents.offline")
                elif state.missed_heartbeats > 2:
                    state.status = AgentStatus.ONLINE_DEGRADED
                    logger.warning(
                        "Agent degraded (3-5 missed heartbeats)",
                        extra={
                            "agent_id": state.agent_id,
                            "missed_heartbeats": state.missed_heartbeats
                        }
                    )
                    increment("agents.degraded")
                else:
                    state.status = AgentStatus.ONLINE
            else:
                # Heartbeat received on time
                state.missed_heartbeats = 0
                state.status = AgentStatus.ONLINE
        
        self.db.commit()
    
    async def calculate_connection_quality(self, agent_id: UUID) -> float:
        """
        Calculate connection quality score (0.0-1.0).
        
        Factors:
        - Uptime percentage (weight: 40%)
        - Message success rate (weight: 30%)
        - Latency percentile (weight: 20%)
        - Error rate (weight: 10%)
        """
        state = await self.repository.get_by_agent_id(agent_id)
        
        if not state:
            return 0.0
        
        # Uptime: (uptime_sec / total) * 0.4
        total_time = state.uptime_seconds + state.downtime_seconds
        uptime_score = (state.uptime_seconds / total_time * 0.4) if total_time > 0 else 0.2
        
        # Success rate: (ack_count / message_count) * 0.3
        success_score = (state.ack_count / state.message_count * 0.3) if state.message_count > 0 else 0.2
        
        # Latency: lower is better
        # P99 > 500ms = 0, P99 < 100ms = score
        latency_score = 0.15
        if state.latency_p99:
            latency_score = max(0, 1 - (state.latency_p99 / 500)) * 0.2
        
        # Error rate: lower is better
        error_score = max(0, 1 - (state.error_count / 100)) * 0.1
        
        quality = uptime_score + success_score + latency_score + error_score
        state.connection_quality = min(1.0, max(0.0, quality))
        
        self.db.commit()
        return state.connection_quality
    
    async def get_status(self, agent_id: UUID) -> Optional[Dict[str, Any]]:
        """Get current status of an agent"""
        state = await self.repository.get_by_agent_id(agent_id)
        
        if not state:
            return None
        
        return {
            "agent_id": str(agent_id),
            "status": state.status.value,
            "is_connected": state.is_connected,
            "connection_quality": state.connection_quality,
            "last_heartbeat": state.last_heartbeat_at.isoformat() if state.last_heartbeat_at else None,
            "missed_heartbeats": state.missed_heartbeats,
            "message_count": state.message_count,
            "ack_count": state.ack_count,
            "error_count": state.error_count,
            "last_error": state.last_error,
            "device_count": state.device_count,
            "ping_ms": state.ping_ms,
            "uptime_percent": state.uptime_percent,
            "connected_at": state.connected_at.isoformat() if state.connected_at else None,
            "disconnected_at": state.disconnected_at.isoformat() if state.disconnected_at else None,
        }
    
    async def get_user_agents_status(self, user_id: UUID) -> List[Dict[str, Any]]:
        """Get status of all agents for a user"""
        states = await self.repository.get_all_for_user(user_id)
        
        return [
            {
                "agent_id": str(state.agent_id),
                "status": state.status.value,
                "is_connected": state.is_connected,
                "last_heartbeat": state.last_heartbeat_at.isoformat() if state.last_heartbeat_at else None,
            }
            for state in states
        ]
