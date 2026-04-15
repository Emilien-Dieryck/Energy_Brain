"""In-memory WebSocket manager for the backend runtime.

The Phase 4 services depend on a small transport abstraction for tracking
connections and sending commands to connected agents.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, Tuple

from fastapi import WebSocket

logger = logging.getLogger(__name__)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: Dict[Tuple[str, str], WebSocket] = {}

    async def connect(self, websocket: WebSocket, user_id: Any, agent_id: Any, agent_name: str, mac_address: str):
        self._connections[(str(user_id), str(agent_id))] = websocket
        logger.info(
            "WebSocket connected",
            extra={
                "user_id": str(user_id),
                "agent_id": str(agent_id),
                "agent_name": agent_name,
                "mac_address": mac_address,
            },
        )

    async def disconnect(self, user_id: Any, agent_id: Any):
        self._connections.pop((str(user_id), str(agent_id)), None)
        logger.info("WebSocket disconnected", extra={"user_id": str(user_id), "agent_id": str(agent_id)})

    async def is_agent_connected(self, user_id: Any, agent_id: Any) -> bool:
        return (str(user_id), str(agent_id)) in self._connections

    async def get_connected_agent_ids(self, user_id: Any) -> list[str]:
        user_key = str(user_id)
        return [agent_id for uid, agent_id in self._connections.keys() if uid == user_key]

    async def send_command(
        self,
        user_id: Any,
        agent_id: Any,
        message_id: str,
        action: str,
        device_id: Any,
        metadata: Dict[str, Any] | None = None,
    ):
        websocket = self._connections.get((str(user_id), str(agent_id)))
        if websocket is None:
            raise RuntimeError(f"Agent {agent_id} is not connected")

        payload = {
            "type": "command",
            "message_id": message_id,
            "request_id": message_id,
            "device_id": str(device_id),
            "action": action,
            "timestamp": utcnow().isoformat(),
        }

        if metadata:
            payload["metadata"] = metadata

        await websocket.send_json(payload)
        return True


ws_manager = WebSocketManager()
