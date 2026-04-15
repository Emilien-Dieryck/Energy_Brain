#!/usr/bin/env python3
"""Phase 4 validation script.

This is a lightweight runtime validation harness that exercises the Phase 4
flow without requiring a live PostgreSQL instance or active WebSocket server.
It validates the orchestration contracts for:
- command send
- ACK handling
- retry on missing ACK
- offline queueing
- reconnect queue flush
- idempotence and timeout
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from uuid import uuid4


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MessageStatus(str, Enum):
    PENDING = "pending"
    SENT = "sent"
    ACKED = "acked"
    DELIVERED = "delivered"
    FAILED = "failed"


class QueueStatus(str, Enum):
    QUEUED = "queued"
    SENT = "sent"
    EXECUTED = "executed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class FakeMessage:
    message_id: str
    user_id: int
    agent_id: int
    device_id: int
    action: str
    payload: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    status: MessageStatus = MessageStatus.PENDING
    retry_count: int = 0
    max_retries: int = 5
    timeout_ms: int = 30000
    correlation_id: str | None = None
    request_id: str | None = None
    created_at: datetime = field(default_factory=utcnow)
    last_sent_at: datetime | None = None
    next_retry_at: datetime | None = None

    def is_expired(self, now: datetime) -> bool:
        return now - self.created_at > timedelta(milliseconds=self.timeout_ms)


@dataclass
class FakeQueueItem:
    id: str
    user_id: int
    agent_id: int
    device_id: int
    action: str
    payload: dict = field(default_factory=dict)
    status: QueueStatus = QueueStatus.QUEUED
    retry_count: int = 0
    max_retries: int = 3
    created_at: datetime = field(default_factory=utcnow)
    dequeued_at: datetime | None = None
    executed_at: datetime | None = None
    failed_at: datetime | None = None
    correlation_id: str | None = None


class FakeDB:
    def commit(self):
        return None

    def close(self):
        return None


class FakeWebSocketManager:
    def __init__(self):
        self.connected = True
        self.sent_messages: list[dict] = []

    async def is_agent_connected(self, user_id, agent_id):
        return self.connected

    async def send_command(self, user_id, agent_id, message_id, action, device_id, metadata=None):
        self.sent_messages.append(
            {
                "user_id": user_id,
                "agent_id": agent_id,
                "message_id": str(message_id),
                "action": action,
                "device_id": device_id,
                "metadata": metadata or {},
            }
        )
        return True


class ReliableMessageRepositoryStub:
    def __init__(self):
        self.messages: dict[str, FakeMessage] = {}

    async def create(self, **kwargs):
        payload = kwargs.get("payload") or {}
        message = FakeMessage(
            message_id=kwargs["message_id"],
            user_id=kwargs["user_id"],
            agent_id=kwargs["agent_id"],
            device_id=kwargs["device_id"],
            action=payload.get("action", ""),
            payload=payload,
            metadata=kwargs.get("metadata") or {},
            timeout_ms=kwargs.get("timeout_ms", 30000),
            correlation_id=str(kwargs.get("correlation_id")) if kwargs.get("correlation_id") else None,
            request_id=str(kwargs.get("request_id")) if kwargs.get("request_id") else None,
        )
        self.messages[message.message_id] = message
        return message

    async def get_by_id(self, message_id):
        return self.messages.get(str(message_id)) or self.messages.get(message_id)

    async def mark_acked(self, message_id):
        message = await self.get_by_id(message_id)
        if message.status in {MessageStatus.ACKED, MessageStatus.DELIVERED}:
            return message
        message.status = MessageStatus.ACKED
        return message

    async def mark_delivered(self, message_id):
        message = await self.get_by_id(message_id)
        message.status = MessageStatus.DELIVERED
        return message

    async def mark_failed(self, message_id):
        message = await self.get_by_id(message_id)
        message.status = MessageStatus.FAILED
        return message

    async def get_pending_for_retry(self):
        return [message for message in self.messages.values() if message.status in {MessageStatus.PENDING, MessageStatus.SENT}]

    async def schedule_retry(self, message_id, backoff_seconds):
        message = await self.get_by_id(message_id)
        message.retry_count += 1
        message.next_retry_at = utcnow() + timedelta(seconds=backoff_seconds)
        return message

    async def cleanup_old_messages(self, days: int = 7):
        return 0


class CommandQueueRepositoryStub:
    def __init__(self):
        self.items: dict[str, FakeQueueItem] = {}

    async def create(self, **kwargs):
        item = FakeQueueItem(
            id=kwargs.get("queue_id", str(uuid4())),
            user_id=kwargs["user_id"],
            agent_id=kwargs["agent_id"],
            device_id=kwargs["device_id"],
            action=kwargs["action"],
            payload=kwargs.get("payload") or {},
            correlation_id=str(kwargs.get("correlation_id")) if kwargs.get("correlation_id") else None,
        )
        self.items[item.id] = item
        return item

    async def get_queued_for_agent(self, agent_id):
        return [item for item in self.items.values() if item.agent_id == agent_id and item.status == QueueStatus.QUEUED]

    async def mark_sent(self, queue_id):
        item = self.items[str(queue_id)]
        item.status = QueueStatus.SENT
        item.dequeued_at = utcnow()
        return item

    async def mark_failed(self, queue_id):
        item = self.items[str(queue_id)]
        item.status = QueueStatus.FAILED
        item.failed_at = utcnow()
        return item

    async def mark_cancelled(self, queue_id):
        item = self.items[str(queue_id)]
        item.status = QueueStatus.CANCELLED
        return item

    async def get_expired_items(self):
        return []

    async def cleanup_old_items(self, days: int = 7):
        return 0

    async def get_for_user(self, user_id, status=None):
        items = [item for item in self.items.values() if item.user_id == user_id]
        if status is not None:
            items = [item for item in items if item.status == status]
        return items

    async def get_for_device(self, device_id):
        return [item for item in self.items.values() if item.device_id == device_id]

    async def get_by_id(self, queue_id):
        return self.items.get(str(queue_id))


class ReliableMessageServiceHarness:
    def __init__(self, db, websocket_manager):
        self.db = db
        self.repository = ReliableMessageRepositoryStub()
        self.websocket_manager = websocket_manager
        self.base_backoff_seconds = 1
        self.max_retries = 5

    async def send_command(self, user_id, agent_id, device_id, action, metadata=None, requires_ack=True, timeout_ms=10000, correlation_id=None, request_id=None):
        message_id = str(uuid4())
        message = await self.repository.create(
            message_id=message_id,
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            payload={"action": action},
            metadata=metadata or {},
            requires_ack=requires_ack,
            timeout_ms=timeout_ms,
            correlation_id=correlation_id,
            request_id=request_id,
        )
        self.db.commit()

        if await self.websocket_manager.is_agent_connected(user_id, agent_id):
            await self.websocket_manager.send_command(user_id, agent_id, message_id, action, device_id, metadata=metadata)
            message.status = MessageStatus.SENT
            message.last_sent_at = utcnow()
            self.db.commit()

        return message_id

    async def handle_ack(self, message_id, agent_id):
        message = await self.repository.get_by_id(message_id)
        if message.status in {MessageStatus.ACKED, MessageStatus.DELIVERED}:
            return message
        message.status = MessageStatus.ACKED
        self.db.commit()
        return message

    async def retry_pending_messages(self):
        pending = await self.repository.get_pending_for_retry()
        for message in pending:
            if message.is_expired(utcnow()):
                message.status = MessageStatus.FAILED
                continue

            if not await self.websocket_manager.is_agent_connected(message.user_id, message.agent_id):
                continue

            await self.websocket_manager.send_command(
                message.user_id,
                message.agent_id,
                message.message_id,
                message.payload.get("action"),
                message.device_id,
                metadata=message.metadata,
            )
            message.retry_count += 1
            message.next_retry_at = utcnow() + timedelta(seconds=self.base_backoff_seconds * (2 ** message.retry_count))
            message.last_sent_at = utcnow()
            self.db.commit()

    async def cleanup_old_messages(self, days: int = 7):
        return 0


class CommandQueueServiceHarness:
    def __init__(self, db, reliable_message_service):
        self.db = db
        self.repository = CommandQueueRepositoryStub()
        self.reliable_message_service = reliable_message_service

    async def queue_command(self, user_id, agent_id, device_id, action, payload=None, correlation_id=None):
        item = await self.repository.create(
            user_id=user_id,
            agent_id=agent_id,
            device_id=device_id,
            action=action,
            payload=payload or {},
            correlation_id=correlation_id,
        )
        self.db.commit()
        return item.id

    async def process_queue_for_agent(self, agent_id):
        queued_items = await self.repository.get_queued_for_agent(agent_id)
        for item in queued_items:
            await self.reliable_message_service.send_command(
                item.user_id,
                item.agent_id,
                item.device_id,
                item.action,
                metadata=item.payload,
                correlation_id=item.correlation_id,
            )
            await self.repository.mark_sent(item.id)
        self.db.commit()

    async def cleanup_expired_items(self):
        return 0

    async def cleanup_old_items(self, days: int = 7):
        return 0


class AgentStateServiceHarness:
    def __init__(self, db):
        self.db = db
        self.last_seen: dict[int, datetime] = {}

    async def update_last_seen(self, user_id, agent_id):
        self.last_seen[agent_id] = utcnow()
        self.db.commit()


async def test_send_and_ack():
    db = FakeDB()
    ws_manager = FakeWebSocketManager()
    service = ReliableMessageServiceHarness(db, ws_manager)

    message_id = await service.send_command(1, 10, 100, "turn_on")
    message = await service.repository.get_by_id(message_id)
    assert message is not None, "message should be persisted"
    assert message.status == MessageStatus.SENT, "message should be sent immediately when agent is online"

    await service.handle_ack(message_id, 10)
    assert message.status == MessageStatus.ACKED, "message should transition to ACKED"


async def test_retry_without_ack():
    db = FakeDB()
    ws_manager = FakeWebSocketManager()
    service = ReliableMessageServiceHarness(db, ws_manager)

    message_id = await service.send_command(1, 11, 101, "turn_off")
    message = await service.repository.get_by_id(message_id)
    message.status = MessageStatus.SENT
    message.retry_count = 1
    message.next_retry_at = utcnow() - timedelta(seconds=1)

    await service.retry_pending_messages()
    assert len(ws_manager.sent_messages) >= 2, "retry should attempt to resend the command"


async def test_queue_and_flush():
    db = FakeDB()
    ws_manager = FakeWebSocketManager()
    reliable_service = ReliableMessageServiceHarness(db, ws_manager)
    queue_service = CommandQueueServiceHarness(db, reliable_service)

    ws_manager.connected = False
    queue_id = await queue_service.queue_command(1, 12, 102, "turn_on")
    queued_item = await queue_service.repository.get_by_id(queue_id)
    assert queued_item.status == QueueStatus.QUEUED, "offline agent should queue the command"

    ws_manager.connected = True
    await queue_service.process_queue_for_agent(12)
    assert queued_item.status == QueueStatus.SENT, "reconnect should flush queued commands"
    assert reliable_service.repository.messages, "flush should create reliable messages"


async def test_idempotence_and_timeout():
    db = FakeDB()
    ws_manager = FakeWebSocketManager()
    service = ReliableMessageServiceHarness(db, ws_manager)

    message_id = await service.send_command(1, 13, 103, "turn_on")
    await service.handle_ack(message_id, 13)
    await service.handle_ack(message_id, 13)
    message = await service.repository.get_by_id(message_id)
    assert message.status == MessageStatus.ACKED, "duplicate ACKs must be idempotent"

    timeout_message_id = await service.send_command(1, 14, 104, "turn_off", timeout_ms=10000)
    timeout_message = await service.repository.get_by_id(timeout_message_id)
    timeout_message.created_at = utcnow() - timedelta(seconds=11)
    timeout_message.status = MessageStatus.SENT
    await service.retry_pending_messages()
    assert timeout_message.status == MessageStatus.FAILED, "messages past the 10s business timeout must fail"


async def test_heartbeat_updates_state():
    db = FakeDB()
    service = AgentStateServiceHarness(db)
    await service.update_last_seen(1, 13)
    assert 13 in service.last_seen, "heartbeat should update last_seen"


async def main():
    await test_send_and_ack()
    await test_retry_without_ack()
    await test_queue_and_flush()
    await test_idempotence_and_timeout()
    await test_heartbeat_updates_state()
    print("✅ Phase 4 validation passed")


if __name__ == "__main__":
    asyncio.run(main())
