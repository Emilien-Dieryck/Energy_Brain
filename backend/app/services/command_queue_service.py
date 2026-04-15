"""
CommandQueueService - Manages command queue for offline agents
"""
import asyncio
import logging
from typing import Dict, Any, List, Optional
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.command_queue import CommandQueue
from app.repositories.command_queue_repository import CommandQueueRepository
from app.core.enums import QueueStatus
from app.utils.phase4_metrics import increment, record_queue_depth

logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc)


class CommandQueueService:
    """
    Service for queuing commands when agent is offline.
    
    Lifecycle:
    1. User sends device command
    2. If agent OFFLINE: queue command (status=QUEUED)
    3. Background job monitors queue
    4. When agent comes ONLINE: process queued commands
    5. Send commands in FIFO order
    6. Track success/failure
    """
    
    def __init__(self, db: Session, reliable_message_service=None):
        self.db = db
        self.repository = CommandQueueRepository(db)
        self.reliable_message_service = reliable_message_service
        self.queue_expiry_hours = 24  # Commands older than 24h are expired
    
    async def queue_command(
        self,
        user_id: int,
        agent_id: int,
        device_id: int,
        action: str,
        payload: Dict[str, Any] = None,
        correlation_id: UUID = None
    ) -> UUID:
        """
        Queue a command for later delivery (agent is offline).
        
        Creates a CommandQueue entry with QUEUED status.
        Background job will process it when agent reconnects.
        """
        item = await self.repository.create(
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            action=action,
            payload=payload,
            correlation_id=correlation_id
        )
        self.db.commit()
        increment("command_queue.created")
        
        logger.info(
            "Command queued (agent offline)",
            extra={
                "queue_id": str(item.id),
                "agent_id": str(agent_id),
                "device_id": str(device_id),
                "action": action,
                "correlation_id": str(correlation_id) if correlation_id else None
            }
        )
        
        return item.id
    
    async def process_queue_for_agent(self, agent_id: UUID, batch_size: int = 25, throttle_seconds: float = 0.05):
        """
        Process queue when agent comes online.
        
        Sends all QUEUED commands in FIFO order.
        Tracks success via reliable message service.
        """
        queued_items = await self.repository.get_queued_for_agent(agent_id)
        record_queue_depth(len(queued_items), agent_id=agent_id)
        
        if not queued_items:
            return
        
        logger.info(
            f"Processing {len(queued_items)} queued commands for agent",
            extra={"agent_id": str(agent_id)}
        )
        
        for index, item in enumerate(queued_items):
            try:
                if item.is_expired:
                    await self.repository.mark_cancelled(item.id)
                    logger.warning(
                        "Queue item expired before flush",
                        extra={
                            "queue_id": str(item.id),
                            "agent_id": str(agent_id),
                            "age_hours": item.age_seconds // 3600,
                        }
                    )
                    increment("command_queue.expired")
                    continue

                # Send via reliable message service if available
                if self.reliable_message_service:
                    msg_id = await self.reliable_message_service.send_command(
                        user_id=item.user_id,
                        agent_id=item.agent_id,
                        device_id=item.device_id,
                        action=item.action,
                        metadata=item.payload,
                        correlation_id=item.correlation_id
                    )
                    
                    # Mark as sent in queue
                    await self.repository.mark_sent(item.id)
                    
                    logger.info(
                        "Queue item sent",
                        extra={
                            "queue_id": str(item.id),
                            "message_id": str(msg_id),
                            "agent_id": str(agent_id),
                            "device_id": str(item.device_id)
                        }
                    )
                    increment("command_queue.flushed")
                
            except Exception as e:
                logger.error(
                    f"Failed to process queue item: {e}",
                    extra={
                        "queue_id": str(item.id),
                        "agent_id": str(agent_id),
                        "error": str(e)
                    }
                )
                
                # Increment retry counter
                item.retry_count += 1
                
                if item.retry_count >= item.max_retries:
                    await self.repository.mark_failed(item.id)
                    logger.error(
                        "Queue item failed after max retries",
                        extra={
                            "queue_id": str(item.id),
                            "agent_id": str(agent_id)
                        }
                    )

            if batch_size > 0 and (index + 1) % batch_size == 0:
                await asyncio.sleep(throttle_seconds)
        
        self.db.commit()
    
    async def get_queue_status(self, agent_id: UUID) -> Dict[str, Any]:
        """Get queue status for an agent"""
        stats = await self.repository.get_stats_for_agent(agent_id)
        return stats
    
    async def get_user_queue(
        self,
        user_id: UUID,
        status: QueueStatus = None
    ) -> List[Dict[str, Any]]:
        """Get queued commands for a user"""
        items = await self.repository.get_for_user(user_id, status)
        
        return [
            {
                "id": str(item.id),
                "agent_id": str(item.agent_id),
                "device_id": str(item.device_id),
                "action": item.action,
                "status": item.status.value,
                "created_at": item.created_at.isoformat(),
                "age_seconds": item.age_seconds,
                "wait_time_seconds": item.wait_time_seconds,
            }
            for item in items
        ]
    
    async def cancel_queued_command(self, queue_id: UUID) -> bool:
        """Cancel a queued command"""
        item = await self.repository.get_by_id(queue_id)
        
        if not item:
            return False
        
        if item.status != QueueStatus.QUEUED:
            logger.warning(
                "Cannot cancel non-queued command",
                extra={"queue_id": str(queue_id), "status": item.status.value}
            )
            return False
        
        await self.repository.mark_cancelled(queue_id)
        self.db.commit()
        
        logger.info(
            "Queue command cancelled",
            extra={"queue_id": str(queue_id)}
        )
        
        return True
    
    async def cleanup_expired_items(self):
        """
        Cleanup task: Remove expired queued items (older than queue_expiry_hours).
        """
        expired = await self.repository.get_expired_items()
        
        for item in expired:
            await self.repository.mark_cancelled(item.id)
            logger.warning(
                "Queue item expired and cancelled",
                extra={
                    "queue_id": str(item.id),
                    "agent_id": str(item.agent_id),
                    "age_hours": item.age_seconds // 3600
                }
            )
            increment("command_queue.expired")
        
        self.db.commit()
    
    async def cleanup_old_items(self, days: int = 7):
        """
        Database maintenance: Delete old completed queue items.
        """
        deleted = await self.repository.cleanup_old_items(days)
        
        if deleted > 0:
            logger.info(
                f"Cleaned up {deleted} old queue items",
                extra={"days": days}
            )
        increment("command_queue.cleaned", deleted)
    
    async def get_device_queue(
        self,
        device_id: UUID
    ) -> List[Dict[str, Any]]:
        """Get all queued commands for a specific device"""
        items = await self.repository.get_for_device(device_id)
        
        return [
            {
                "id": str(item.id),
                "agent_id": str(item.agent_id),
                "action": item.action,
                "status": item.status.value,
                "created_at": item.created_at.isoformat(),
            }
            for item in items
        ]
