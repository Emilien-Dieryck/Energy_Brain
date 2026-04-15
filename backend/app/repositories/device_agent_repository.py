"""
Repository for DeviceAgent operations (device-to-agent mapping)
"""
from typing import List, Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.device_agent import DeviceAgent


class DeviceAgentRepository:
    
    def __init__(self, db: Session):
        self.db = db
    
    async def create(
        self,
        device_id: UUID,
        agent_id: UUID,
        user_id: UUID,
        is_primary: bool = False,
        priority: int = 0
    ) -> DeviceAgent:
        """Create device-agent mapping"""
        mapping = DeviceAgent(
            device_id=device_id,
            agent_id=agent_id,
            user_id=user_id,
            is_primary=is_primary,
            priority=priority
        )
        self.db.add(mapping)
        await self.db.flush()
        return mapping
    
    async def get_agents_for_device(self, device_id: UUID) -> List[DeviceAgent]:
        """Get all agents that can control a device (ordered by score)"""
        return self.db.query(DeviceAgent).filter(
            DeviceAgent.device_id == device_id
        ).order_by(desc(DeviceAgent.is_primary)).all()
    
    async def get_devices_for_agent(self, agent_id: UUID) -> List[DeviceAgent]:
        """Get all devices an agent can control"""
        return self.db.query(DeviceAgent).filter(
            DeviceAgent.agent_id == agent_id
        ).all()
    
    async def get_for_user(self, user_id: UUID) -> List[DeviceAgent]:
        """Get all device-agent mappings for a user"""
        return self.db.query(DeviceAgent).filter(
            DeviceAgent.user_id == user_id
        ).all()
    
    async def get_mapping(
        self,
        device_id: UUID,
        agent_id: UUID
    ) -> Optional[DeviceAgent]:
        """Get specific device-agent mapping"""
        return self.db.query(DeviceAgent).filter(
            DeviceAgent.device_id == device_id,
            DeviceAgent.agent_id == agent_id
        ).first()
    
    async def get_primary_for_device(self, device_id: UUID) -> Optional[DeviceAgent]:
        """Get primary agent for a device"""
        return self.db.query(DeviceAgent).filter(
            DeviceAgent.device_id == device_id,
            DeviceAgent.is_primary == True
        ).first()
    
    async def set_primary(self, device_id: UUID, agent_id: UUID):
        """Set primary agent for device (unset others)"""
        # Unset all others
        self.db.query(DeviceAgent).filter(
            DeviceAgent.device_id == device_id,
            DeviceAgent.is_primary == True
        ).update({DeviceAgent.is_primary: False})
        
        # Set this one
        mapping = await self.get_mapping(device_id, agent_id)
        if mapping:
            mapping.is_primary = True
    
    async def update_success_rate(
        self,
        device_id: UUID,
        agent_id: UUID,
        success: bool,
        latency_ms: int = None
    ):
        """Update success rate for device-agent pair"""
        mapping = await self.get_mapping(device_id, agent_id)
        if mapping:
            mapping.update_success(success, latency_ms)
    
    async def get_agents_by_score(
        self,
        device_id: UUID,
        user_id: UUID = None
    ) -> List[tuple]:
        """Get agents for device ordered by score"""
        agents = await self.get_agents_for_device(device_id)
        
        if user_id:
            agents = [a for a in agents if a.user_id == user_id]
        
        # Sort by score (highest first)
        return sorted(agents, key=lambda a: a.score, reverse=True)
    
    async def delete_mapping(self, device_id: UUID, agent_id: UUID) -> bool:
        """Remove device-agent mapping"""
        count = self.db.query(DeviceAgent).filter(
            DeviceAgent.device_id == device_id,
            DeviceAgent.agent_id == agent_id
        ).delete()
        return count > 0
    
    async def get_stats_for_agent(self, agent_id: UUID) -> dict:
        """Get statistics for an agent"""
        mappings = await self.get_devices_for_agent(agent_id)
        
        if not mappings:
            return {
                "device_count": 0,
                "avg_success_rate": 0.0,
                "avg_latency_ms": 0
            }
        
        success_rates = [m.success_rate for m in mappings if m.success_rate]
        latencies = [m.latency_ms for m in mappings if m.latency_ms]
        
        avg_success = sum(success_rates) / len(success_rates) if success_rates else 0.0
        avg_latency = sum(latencies) / len(latencies) if latencies else 0
        
        return {
            "device_count": len(mappings),
            "avg_success_rate": avg_success,
            "avg_latency_ms": avg_latency
        }
    
    async def is_device_reachable_by_agent(
        self,
        device_id: UUID,
        agent_id: UUID
    ) -> bool:
        """Check if agent can control device"""
        mapping = await self.get_mapping(device_id, agent_id)
        return mapping is not None
