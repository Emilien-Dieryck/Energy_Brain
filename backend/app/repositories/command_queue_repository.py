"""
Repository for CommandQueue operations
"""
from typing import List, Optional
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc, asc

from app.models.command_queue import CommandQueue
from app.core.enums import QueueStatus


def utcnow():
    return datetime.now(timezone.utc)


class CommandQueueRepository:
    
    def __init__(self, db: Session):
        self.db = db
    
    async def create(
        self,
        user_id: int,
        agent_id: int,
        device_id: int,
        action: str,
        payload: dict = None,
        correlation_id: UUID = None
    ) -> CommandQueue:
        """Create a new queued command"""
        item = CommandQueue(
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            action=action,
            payload=payload,
            status=QueueStatus.QUEUED,
            correlation_id=correlation_id,
            created_at=utcnow()
        )
        self.db.add(item)
        await self.db.flush()
        return item
    
    async def get_by_id(self, item_id: UUID) -> Optional[CommandQueue]:
        """Get queue item by ID"""
        return self.db.query(CommandQueue).filter(
            CommandQueue.id == item_id
        ).first()
    
    async def get_queued_for_agent(self, agent_id: UUID) -> List[CommandQueue]:
        """Get all queued commands for agent (ordered by age)"""
        return self.db.query(CommandQueue).filter(
            CommandQueue.agent_id == agent_id,
            CommandQueue.status == QueueStatus.QUEUED
        ).order_by(asc(CommandQueue.created_at)).all()
    
    async def get_pending_for_agent(self, agent_id: UUID) -> List[CommandQueue]:
        """Get pending commands (queued or sent, not executed/failed)"""
        return self.db.query(CommandQueue).filter(
            CommandQueue.agent_id == agent_id,
            CommandQueue.status.in_([QueueStatus.QUEUED, QueueStatus.SENT])
        ).order_by(asc(CommandQueue.created_at)).all()
    
    async def get_for_device(self, device_id: UUID) -> List[CommandQueue]:
        """Get all queue items for a device"""
        return self.db.query(CommandQueue).filter(
            CommandQueue.device_id == device_id
        ).order_by(desc(CommandQueue.created_at)).all()
    
    async def get_for_user(self, user_id: UUID, status: QueueStatus = None) -> List[CommandQueue]:
        """Get queue items for a user"""
        query = self.db.query(CommandQueue).filter(
            CommandQueue.user_id == user_id
        )
        
        if status:
            query = query.filter(CommandQueue.status == status)
        
        return query.order_by(desc(CommandQueue.created_at)).all()
    
    async def mark_sent(self, item_id: UUID) -> CommandQueue:
        """Mark command as sent to agent"""
        item = await self.get_by_id(item_id)
        if item:
            item.status = QueueStatus.SENT
            item.dequeued_at = utcnow()
        return item
    
    async def mark_executed(self, item_id: UUID) -> CommandQueue:
        """Mark command as executed"""
        item = await self.get_by_id(item_id)
        if item:
            item.status = QueueStatus.EXECUTED
            item.executed_at = utcnow()
        return item
    
    async def mark_failed(self, item_id: UUID) -> CommandQueue:
        """Mark command as failed"""
        item = await self.get_by_id(item_id)
        if item:
            item.status = QueueStatus.FAILED
            item.failed_at = utcnow()
        return item
    
    async def mark_cancelled(self, item_id: UUID) -> CommandQueue:
        """Mark command as cancelled"""
        item = await self.get_by_id(item_id)
        if item:
            item.status = QueueStatus.CANCELLED
        return item
    
    async def increment_retry(self, item_id: UUID) -> CommandQueue:
        """Increment retry count"""
        item = await self.get_by_id(item_id)
        if item:
            item.retry_count += 1
        return item
    
    async def cleanup_old_items(self, days: int = 7) -> int:
        """Delete old completed queue items (older than N days)"""
        cutoff = utcnow() - timedelta(days=days)
        deleted = self.db.query(CommandQueue).filter(
            CommandQueue.created_at < cutoff,
            CommandQueue.status.in_([
                QueueStatus.EXECUTED,
                QueueStatus.FAILED,
                QueueStatus.CANCELLED
            ])
        ).delete()
        return deleted
    
    async def cleanup_failed_items(self, days: int = 1) -> int:
        """Delete failed items after N days"""
        cutoff = utcnow() - timedelta(days=days)
        deleted = self.db.query(CommandQueue).filter(
            CommandQueue.failed_at < cutoff,
            CommandQueue.status == QueueStatus.FAILED
        ).delete()
        return deleted
    
    async def get_stats_for_agent(self, agent_id: UUID) -> dict:
        """Get queue statistics for an agent"""
        items = self.db.query(CommandQueue).filter(
            CommandQueue.agent_id == agent_id
        ).all()
        
        if not items:
            return {
                "total": 0,
                "queued": 0,
                "sent": 0,
                "executed": 0,
                "failed": 0,
                "success_rate": 0.0,
                "avg_wait_seconds": 0
            }
        
        total = len(items)
        queued = sum(1 for i in items if i.status == QueueStatus.QUEUED)
        sent = sum(1 for i in items if i.status == QueueStatus.SENT)
        executed = sum(1 for i in items if i.status == QueueStatus.EXECUTED)
        failed = sum(1 for i in items if i.status == QueueStatus.FAILED)
        
        success_rate = (executed / (executed + failed)) if (executed + failed) > 0 else 0.0
        avg_wait = sum(i.wait_time_seconds for i in items) / total if total > 0 else 0
        
        return {
            "total": total,
            "queued": queued,
            "sent": sent,
            "executed": executed,
            "failed": failed,
            "success_rate": success_rate,
            "avg_wait_seconds": avg_wait
        }
    
    async def get_expired_items(self) -> List[CommandQueue]:
        """Get items that are too old (24h business timeout for queued commands)"""
        return self.db.query(CommandQueue).filter(
            CommandQueue.status == QueueStatus.QUEUED,
            CommandQueue.created_at < (utcnow() - timedelta(hours=24))
        ).all()
