"""
ReliableMessageService - Core service for guaranteed message delivery
Implements retry logic, timeout handling, and message tracking
"""
import logging
from typing import Optional, Dict, Any
from uuid import UUID, uuid4
from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.models.reliable_message import ReliableMessage
from app.repositories.reliable_message_repository import ReliableMessageRepository
from app.agents.websocket_manager import WebSocketManager
from app.core.enums import MessageStatus
from app.utils.phase4_metrics import increment, record_failure, record_latency, record_retry

logger = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc)


class ReliableMessageService:
    """
    Service for guaranteed message delivery with retry logic.
    
    Guarantees:
    1. Message is persisted before sending
    2. Automatic retry with exponential backoff
    3. ACK tracking for confirmation
    4. Timeout detection and recovery
    5. Failed message tracking for debugging
    """
    
    def __init__(
        self,
        db: Session,
        websocket_manager: WebSocketManager,
        max_retries: int = 5,
        base_backoff_seconds: int = 1
    ):
        self.db = db
        self.repository = ReliableMessageRepository(db)
        self.websocket_manager = websocket_manager
        self.max_retries = max_retries
        self.base_backoff_seconds = base_backoff_seconds
    
    async def send_command(
        self,
        user_id: int,
        agent_id: int,
        device_id: int,
        action: str,
        metadata: Dict[str, Any] = None,
        requires_ack: bool = True,
        timeout_ms: int = 10000,
        correlation_id: UUID = None,
        request_id: UUID = None
    ) -> UUID:
        """
        Send a device command with guaranteed delivery.
        
        Flow:
        1. Create ReliableMessage in DB (PENDING)
        2. Try to send via WebSocket if agent online
        3. If sent: status -> SENT, else: stays PENDING
        4. Background job retries PENDING messages
        5. When agent ACKs: status -> ACKED
        6. When agent executes: status -> DELIVERED
        
        Args:
            user_id: Owner of command
            agent_id: Target agent
            device_id: Target device
            action: Command action (on, off, toggle, etc)
            metadata: Additional context (source, priority, etc)
            requires_ack: Whether to wait for ACK (default True)
            timeout_ms: Message timeout in milliseconds
            correlation_id: Request correlation ID (for tracing)
            request_id: HTTP request ID
        
        Returns:
            message_id (UUID): Identifier for tracking message
        """
        # Generate IDs
        message_id = str(uuid4())
        correlation_id = correlation_id or uuid4()
        
        logger.info(
            "Creating reliable message",
            extra={
                "message_id": message_id,
                "user_id": user_id,
                "agent_id": agent_id,
                "device_id": device_id,
                "correlation_id": correlation_id
            }
        )
        
        # 1. Persist message to DB first
        message = await self.repository.create(
            message_id=message_id,
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            message_type="COMMAND",
            payload={
                "device_id": str(device_id),
                "action": action
            },
            metadata=metadata or {},
            requires_ack=requires_ack,
            timeout_ms=timeout_ms,
            correlation_id=correlation_id,
            request_id=request_id
        )
        self.db.commit()
        increment("reliable_messages.created")
        
        # 2. Try to send immediately if agent is connected
        try:
            is_connected = await self.websocket_manager.is_agent_connected(user_id, agent_id)
            
            if is_connected:
                # Send message structure to agent
                ws_message = {
                    "type": "COMMAND",
                    "message_id": message_id,
                    "device_id": str(device_id),
                    "action": action,
                    "requires_ack": requires_ack,
                    "timeout_ms": timeout_ms,
                    "timestamp": utcnow().isoformat()
                }
                
                if metadata:
                    ws_message["metadata"] = metadata
                
                await self.websocket_manager.send_command(
                    user_id,
                    agent_id,
                    message_id,
                    action,
                    device_id,
                    metadata=metadata
                )
                
                # Update status
                message.status = MessageStatus.SENT
                message.last_sent_at = utcnow()
                self.db.commit()
                increment("reliable_messages.sent")
                
                logger.info(
                    "Message sent to agent",
                    extra={
                        "message_id": message_id,
                        "agent_id": agent_id,
                        "correlation_id": correlation_id
                    }
                )
                record_latency(int((utcnow() - message.created_at).total_seconds() * 1000), message_id=message_id, agent_id=agent_id)
        except Exception as e:
            # Failed to send - will be retried by background job
            logger.warning(
                f"Failed to send message immediately: {e}",
                extra={
                    "message_id": message_id,
                    "agent_id": agent_id,
                    "correlation_id": correlation_id
                }
            )
            message.status = MessageStatus.PENDING
            self.db.commit()
            record_failure("send_failed", message_id=message_id, agent_id=agent_id, error=str(e))
        
        return UUID(message_id)
    
    async def handle_ack(self, message_id: str, agent_id: UUID):
        """
        Handle ACK from agent (message received).
        
        Updates message status to ACKED, resets retry counter.
        """
        message = await self.repository.get_by_id(message_id)
        
        if not message:
            logger.warning(
                f"ACK for unknown message",
                extra={"message_id": message_id, "agent_id": agent_id}
            )
            return
        
        if message.status in [MessageStatus.ACKED, MessageStatus.DELIVERED]:
            return

        await self.repository.mark_acked(message_id)
        self.db.commit()
        increment("reliable_messages.acked")
        
        logger.info(
            "Message ACKed",
            extra={
                "message_id": message_id,
                "agent_id": agent_id,
                "correlation_id": message.correlation_id
            }
        )
    
    async def handle_delivery(self, message_id: str, agent_id: UUID):
        """
        Handle delivery confirmation from agent (execution completed).
        """
        message = await self.repository.get_by_id(message_id)
        
        if not message:
            logger.warning(
                f"Delivery for unknown message",
                extra={"message_id": message_id, "agent_id": agent_id}
            )
            return
        
        await self.repository.mark_delivered(message_id)
        self.db.commit()
        increment("reliable_messages.delivered")
        
        logger.info(
            "Message delivered",
            extra={
                "message_id": message_id,
                "agent_id": agent_id,
                "correlation_id": message.correlation_id,
                "latency_ms": int((utcnow() - message.created_at).total_seconds() * 1000)
            }
        )
        record_latency(int((utcnow() - message.created_at).total_seconds() * 1000), message_id=message_id, agent_id=agent_id)
    
    async def retry_pending_messages(self):
        """
        Background task: Retry messages that are pending or sent but not ACKed.
        
        Implements exponential backoff:
        Attempt 1: 1s
        Attempt 2: 2s
        Attempt 3: 4s
        Attempt 4: 8s
        Attempt 5: 16s
        Max: 5 attempts
        """
        pending = await self.repository.get_pending_for_retry()
        increment("reliable_messages.retry_scan")
        
        for message in pending:
            agent_id = message.agent_id
            
            # Check if agent is connected
            try:
                is_connected = await self.websocket_manager.is_agent_connected(
                    message.user_id,
                    agent_id
                )
            except Exception:
                is_connected = False
            
            if not is_connected:
                # Don't retry if agent is offline - wait for reconnect
                continue
            
            # Check if message has timed out
            if message.is_expired(utcnow()):
                logger.error(
                    "Message timeout - marking as failed",
                    extra={
                        "message_id": message.message_id,
                        "agent_id": agent_id,
                        "correlation_id": message.correlation_id,
                        "retry_count": message.retry_count
                    }
                )
                await self.repository.mark_failed(message.message_id)
                self.db.commit()
                record_failure("timeout", message_id=message.message_id, agent_id=agent_id, correlation_id=message.correlation_id)
                continue
            
            # Calculate exponential backoff
            backoff_s = self.base_backoff_seconds * (2 ** message.retry_count)
            
            # Retry
            try:
                logger.info(
                    f"Retrying message (attempt {message.retry_count + 1}/{self.max_retries})",
                    extra={
                        "message_id": message.message_id,
                        "agent_id": agent_id,
                        "correlation_id": message.correlation_id,
                        "backoff_seconds": backoff_s
                    }
                )
                
                await self.websocket_manager.send_command(
                    message.user_id,
                    agent_id,
                    message.message_id,
                    message.payload.get("action"),
                    message.device_id,
                    metadata=message.metadata_json
                )
                
                # Update retry info
                await self.repository.schedule_retry(message.message_id, backoff_s)
                message.last_sent_at = utcnow()
                self.db.commit()
                record_retry(backoff_s, message_id=message.message_id, agent_id=agent_id, correlation_id=message.correlation_id)
                
            except Exception as e:
                logger.error(
                    f"Retry failed: {e}",
                    extra={
                        "message_id": message.message_id,
                        "agent_id": agent_id,
                        "retry_count": message.retry_count
                    }
                )
                
                # Schedule next retry
                await self.repository.schedule_retry(message.message_id, backoff_s)
                self.db.commit()
                record_failure("retry_failed", message_id=message.message_id, agent_id=agent_id, error=str(e))
    
    async def cleanup_old_messages(self, days: int = 7):
        """
        Cleanup old delivered/failed messages (DB maintenance).
        """
        deleted = await self.repository.cleanup_old_messages(days)
        
        if deleted > 0:
            logger.info(
                f"Cleaned up {deleted} old messages",
                extra={"days": days}
            )
        increment("reliable_messages.cleaned", deleted)
    
    async def get_message_stats(self, agent_id: UUID = None, user_id: UUID = None) -> Dict[str, Any]:
        """
        Get reliability statistics.
        """
        if agent_id:
            return await self.repository.get_stats_for_agent(agent_id)
        
        return {
            "message": "Stats not yet implemented for user level"
        }

    async def get_metrics(self) -> Dict[str, Any]:
        return await self.get_message_stats()
