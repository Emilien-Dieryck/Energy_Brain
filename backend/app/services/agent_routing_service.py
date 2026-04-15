"""
AgentRoutingService - Smart routing to select best agent for device control
"""
import logging
from typing import Dict, Any, List, Optional, Tuple
from uuid import UUID
from sqlalchemy.orm import Session

from app.models.device_agent import DeviceAgent
from app.repositories.device_agent_repository import DeviceAgentRepository
from app.repositories.agent_state_repository import AgentStateRepository
from app.core.enums import AgentStatus

logger = logging.getLogger(__name__)


class AgentRoutingService:
    """
    Service for intelligent agent routing.
    
    Selects the best agent to control a device based on:
    1. Agent is online (primary criterion)
    2. Is marked as primary (preference)
    3. Success rate (historical performance)
    4. Latency (network quality)
    5. Priority (explicit ordering)
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.device_agent_repo = DeviceAgentRepository(db)
        self.agent_state_repo = AgentStateRepository(db)
    
    async def find_best_agent(
        self,
        user_id: UUID,
        device_id: UUID,
        require_online: bool = True
    ) -> Optional[UUID]:
        """
        Find the best agent to control a device.
        
        Priority (in order):
        1. Agent is ONLINE + is_primary
        2. Agent is ONLINE + highest success_rate
        3. Agent is ONLINE + lowest latency
        4. Agent is ONLINE_DEGRADED (fallback)
        5. Agent offline but can queue (if require_online=False)
        
        Returns:
            agent_id: Best agent to use, or None if no suitable agent
        """
        # Get all agents that can control this device
        mappings = await self.device_agent_repo.get_agents_for_device(device_id)
        
        if not mappings:
            logger.info(
                "No agents can control device",
                extra={"device_id": str(device_id)}
            )
            return None
        
        # Filter to user's agents
        user_mappings = [m for m in mappings if m.user_id == user_id]
        
        if not user_mappings:
            logger.warning(
                "User has no agents for this device",
                extra={"user_id": str(user_id), "device_id": str(device_id)}
            )
            return None
        
        # Rank agents by routing score
        ranked = await self._rank_agents(user_mappings, require_online=require_online)
        
        if not ranked:
            logger.warning(
                "No suitable agent found",
                extra={"device_id": str(device_id), "require_online": require_online}
            )
            return None
        
        best_agent_id = ranked[0][1]  # (score, agent_id)
        
        logger.info(
            "Selected best agent",
            extra={
                "device_id": str(device_id),
                "agent_id": str(best_agent_id),
                "rank": 1
            }
        )
        
        return best_agent_id
    
    async def find_fallback_agents(
        self,
        user_id: UUID,
        device_id: UUID,
        primary_agent_id: UUID = None,
        count: int = 3
    ) -> List[Tuple[float, UUID]]:
        """
        Find fallback agents in case primary fails.
        
        Returns:
            List of (score, agent_id) tuples, ordered by quality
        """
        mappings = await self.device_agent_repo.get_agents_for_device(device_id)
        user_mappings = [
            m for m in mappings
            if m.user_id == user_id and (not primary_agent_id or m.agent_id != primary_agent_id)
        ]
        
        ranked = await self._rank_agents(user_mappings, require_online=False)
        return ranked[:count]
    
    async def _rank_agents(
        self,
        mappings: List[DeviceAgent],
        require_online: bool = True
    ) -> List[Tuple[float, UUID]]:
        """
        Rank agents by composite score.
        
        Score calculation:
        - Status: ONLINE=100, ONLINE_DEGRADED=50, OFFLINE=0-20 (if allow)
        - Primary flag: +10
        - Success rate: * 40 (0-40)
        - Latency: 0-20 (lower=better)
        - Priority: tiebreaker
        """
        scored = []
        
        for mapping in mappings:
            # Get agent state
            state = await self.agent_state_repo.get_by_agent_id(mapping.agent_id)
            
            # Base score by status
            if state and state.is_connected and state.status == AgentStatus.ONLINE:
                status_score = 100
            elif state and state.status == AgentStatus.ONLINE_DEGRADED:
                status_score = 50
            elif state and state.status == AgentStatus.OFFLINE:
                if require_online:
                    continue  # Skip offline agents
                status_score = 10
            else:
                if require_online:
                    continue
                status_score = 5
            
            # Primary bonus
            primary_score = 10 if mapping.is_primary else 0
            
            # Success rate (0-40)
            success_score = mapping.success_rate * 40 if mapping.success_rate else 20
            
            # Latency (lower is better, 0-20)
            latency_score = 0
            if mapping.latency_ms:
                # Linear: 0ms=20, 500ms=10, 1000ms=0
                latency_score = max(0, 20 - (mapping.latency_ms / 50))
            else:
                latency_score = 15  # Unknown = average
            
            # Priority tiebreaker (lower priority = higher score)
            priority_score = (100 - mapping.priority) if mapping.priority else 100
            
            # Total (weighted)
            total_score = (
                status_score +     # 0-100
                primary_score +    # 0-10
                success_score +    # 0-40
                latency_score      # 0-20
            )
            
            scored.append((total_score, mapping.agent_id, mapping.priority))
        
        # Sort by score (desc), then by priority (asc)
        scored.sort(key=lambda x: (-x[0], x[2]))
        
        return [(score, agent_id) for score, agent_id, _ in scored]
    
    async def register_device_agent(
        self,
        device_id: UUID,
        agent_id: UUID,
        user_id: UUID,
        is_primary: bool = False,
        priority: int = 0
    ):
        """Register an agent as capable of controlling a device"""
        mapping = await self.device_agent_repo.create(
            device_id=device_id,
            agent_id=agent_id,
            user_id=user_id,
            is_primary=is_primary,
            priority=priority
        )
        self.db.commit()
        
        logger.info(
            "Device-Agent mapping created",
            extra={
                "device_id": str(device_id),
                "agent_id": str(agent_id),
                "is_primary": is_primary
            }
        )
    
    async def record_command_result(
        self,
        device_id: UUID,
        agent_id: UUID,
        success: bool,
        latency_ms: int = None
    ):
        """Record success/failure of command execution for routing optimization"""
        await self.device_agent_repo.update_success_rate(
            device_id,
            agent_id,
            success,
            latency_ms
        )
        self.db.commit()
        
        level = "info" if success else "warning"
        logger.log(
            logging.INFO if success else logging.WARNING,
            f"Command result recorded",
            extra={
                "device_id": str(device_id),
                "agent_id": str(agent_id),
                "success": success,
                "latency_ms": latency_ms
            }
        )
    
    async def set_primary_agent(
        self,
        device_id: UUID,
        agent_id: UUID
    ):
        """Set an agent as primary for a device"""
        await self.device_agent_repo.set_primary(device_id, agent_id)
        self.db.commit()
        
        logger.info(
            "Primary agent set",
            extra={
                "device_id": str(device_id),
                "agent_id": str(agent_id)
            }
        )
    
    async def get_device_agents(
        self,
        device_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get all agents for a device with their scores"""
        mappings = await self.device_agent_repo.get_agents_for_device(device_id)
        
        result = []
        for mapping in mappings:
            state = await self.agent_state_repo.get_by_agent_id(mapping.agent_id)
            result.append({
                "agent_id": str(mapping.agent_id),
                "is_primary": mapping.is_primary,
                "success_rate": mapping.success_rate,
                "latency_ms": mapping.latency_ms,
                "status": state.status.value if state else "unknown",
                "is_connected": state.is_connected if state else False,
            })
        
        return result
