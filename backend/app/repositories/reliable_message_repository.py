"""
Repository for ReliableMessage operations
CRUD operations + special queries for reliability layer
"""
from typing import List, Optional
from uuid import UUID
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session
from sqlalchemy import desc, asc, or_

from app.models.reliable_message import ReliableMessage
from app.core.enums import MessageStatus


def utcnow():
    return datetime.now(timezone.utc)


class ReliableMessageRepository:
    
    def __init__(self, db: Session):
        self.db = db
    
    async def create(
        self,
        message_id: str,
        user_id: int,
        agent_id: int,
        device_id: int,
        message_type: str,
        payload: dict,
        correlation_id: UUID = None,
        request_id: UUID = None,
        timeout_ms: int = 30000,
        requires_ack: bool = True,
        metadata: dict = None
    ) -> ReliableMessage:
        """Create a new reliable message"""
        msg = ReliableMessage(
            message_id=message_id,
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            type=message_type,
            payload=payload,
            metadata_json=metadata or {},
            status=MessageStatus.PENDING,
            timeout_ms=timeout_ms,
            requires_ack=requires_ack,
            correlation_id=correlation_id,
            request_id=request_id,
            created_at=utcnow()
        )
        self.db.add(msg)
        await self.db.flush()
        return msg
    
    async def get_by_id(self, message_id: str) -> Optional[ReliableMessage]:
        """Get message by ID"""
        return self.db.query(ReliableMessage).filter(
            ReliableMessage.message_id == message_id
        ).first()
    
    async def get_by_uuid(self, id: UUID) -> Optional[ReliableMessage]:
        """Get message by UUID"""
        return self.db.query(ReliableMessage).filter(
            ReliableMessage.id == id
        ).first()
    
    async def mark_sent(self, message_id: str) -> ReliableMessage:
        """Mark message as sent (attempted delivery)"""
        msg = await self.get_by_id(message_id)
        if msg:
            msg.status = MessageStatus.SENT
            msg.last_sent_at = utcnow()
        return msg
    
    async def mark_acked(self, message_id: str) -> ReliableMessage:
        """Mark message as ACKed (agent received it)"""
        msg = await self.get_by_id(message_id)
        if msg:
            if msg.status in [MessageStatus.ACKED, MessageStatus.DELIVERED]:
                return msg
            msg.status = MessageStatus.ACKED
            msg.acked_at = utcnow()
            msg.retry_count = 0  # Reset retries on ACK
        return msg
    
    async def mark_delivered(self, message_id: str) -> ReliableMessage:
        """Mark message as delivered (agent executed it)"""
        msg = await self.get_by_id(message_id)
        if msg:
            msg.status = MessageStatus.DELIVERED
            msg.delivered_at = utcnow()
        return msg
    
    async def mark_failed(self, message_id: str) -> ReliableMessage:
        """Mark message as failed (max retries exceeded)"""
        msg = await self.get_by_id(message_id)
        if msg:
            msg.status = MessageStatus.FAILED
            msg.failed_at = utcnow()
        return msg
    
    async def schedule_retry(self, message_id: str, backoff_seconds: int):
        """Schedule retry with exponential backoff"""
        msg = await self.get_by_id(message_id)
        if msg:
            msg.retry_count += 1
            msg.next_retry_at = utcnow() + timedelta(seconds=backoff_seconds)
        return msg
    
    async def get_pending_for_retry(self) -> List[ReliableMessage]:
        """Get messages that should be retried now"""
        now = utcnow()
        return self.db.query(ReliableMessage).filter(
            ReliableMessage.status.in_([MessageStatus.PENDING, MessageStatus.SENT]),
            ReliableMessage.retry_count < ReliableMessage.max_retries,
            or_(
                ReliableMessage.next_retry_at.is_(None),
                ReliableMessage.next_retry_at <= now
            )
        ).order_by(asc(ReliableMessage.next_retry_at)).all()
    
    async def get_failed_messages(self, user_id: UUID = None, agent_id: UUID = None) -> List[ReliableMessage]:
        """Get failed messages (for debugging/alerts)"""
        query = self.db.query(ReliableMessage).filter(
            ReliableMessage.status == MessageStatus.FAILED
        )
        
        if user_id:
            query = query.filter(ReliableMessage.user_id == user_id)
        if agent_id:
            query = query.filter(ReliableMessage.agent_id == agent_id)
        
        return query.order_by(desc(ReliableMessage.failed_at)).all()
    
    async def get_by_correlation_id(self, correlation_id: UUID) -> List[ReliableMessage]:
        """Get all messages with same correlation ID (request trace)"""
        return self.db.query(ReliableMessage).filter(
            ReliableMessage.correlation_id == correlation_id
        ).order_by(asc(ReliableMessage.created_at)).all()
    
    async def cleanup_old_messages(self, days: int = 7) -> int:
        """Delete old completed messages (older than N days)"""
        cutoff = utcnow() - timedelta(days=days)
        deleted = self.db.query(ReliableMessage).filter(
            ReliableMessage.created_at < cutoff,
            ReliableMessage.status.in_([
                MessageStatus.DELIVERED,
                MessageStatus.FAILED,
                MessageStatus.CANCELLED
            ])
        ).delete()
        return deleted
    
    async def get_stats_for_agent(self, agent_id: UUID) -> dict:
        """Get reliability statistics for an agent"""
        messages = self.db.query(ReliableMessage).filter(
            ReliableMessage.agent_id == agent_id
        ).all()
        
        if not messages:
            return {
                "total": 0,
                "pending": 0,
                "sent": 0,
                "acked": 0,
                "delivered": 0,
                "failed": 0,
                "success_rate": 0.0,
                "avg_retry_count": 0.0,
            }
        
        total = len(messages)
        pending = sum(1 for m in messages if m.status == MessageStatus.PENDING)
        sent = sum(1 for m in messages if m.status == MessageStatus.SENT)
        acked = sum(1 for m in messages if m.status == MessageStatus.ACKED)
        delivered = sum(1 for m in messages if m.status == MessageStatus.DELIVERED)
        failed = sum(1 for m in messages if m.status == MessageStatus.FAILED)
        
        success = delivered + acked
        success_rate = (success / total) if total > 0 else 0.0
        avg_retry = sum(m.retry_count for m in messages) / total if total > 0 else 0.0
        
        return {
            "total": total,
            "pending": pending,
            "sent": sent,
            "acked": acked,
            "delivered": delivered,
            "failed": failed,
            "success_rate": success_rate,
            "avg_retry_count": avg_retry,
        }
