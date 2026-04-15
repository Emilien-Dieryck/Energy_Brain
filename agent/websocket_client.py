"""
WebSocket client for connecting to the backend.
Handles connection, reconnection, and message receiving.
"""

import asyncio
import json
import logging
from typing import Callable, Optional, Dict, Any
from datetime import datetime, timezone

try:
    import websockets  # type: ignore[import-not-found]
    from websockets.client import WebSocketClientProtocol  # type: ignore[import-not-found]
    from websockets.exceptions import WebSocketException  # type: ignore[import-not-found]
except ImportError:
    raise ImportError("websockets library is required. Install with: pip install websockets")

from config import config

logger = logging.getLogger(__name__)


class WebSocketClient:
    """
    Async WebSocket client for agent-backend communication.
    
    Handles:
    - Connection and authentication
    - Automatic reconnection with exponential backoff
    - Message sending and receiving
    - Heartbeat and health checks
    """

    def __init__(
        self,
        agent_id: int,
        agent_name: str,
        mac_address: str,
        access_token: str,
        message_handler: Callable,
        ws_url: Optional[str] = None
    ):
        self.agent_id = agent_id
        self.agent_name = agent_name
        self.mac_address = mac_address
        self.access_token = access_token
        self.message_handler = message_handler
        self.ws_url = ws_url or config.BACKEND_WS_URL
        
        self.connection: Optional[WebSocketClientProtocol] = None
        self.is_connected = False
        self.reconnect_count = 0
        self._stop_event = asyncio.Event()
        
        logger.info(f"WebSocketClient initialized: agent_id={agent_id}, name={agent_name}")

    async def connect(self) -> bool:
        """
        Connect to the WebSocket server with authentication.
        
        Returns: True if connected successfully, False otherwise
        """
        try:
            # Build WebSocket URL with JWT token
            ws_url_with_token = f"{self.ws_url}?token={self.access_token}"
            
            logger.info(f"Connecting to {self.ws_url}...")
            
            # Connect with timeout
            try:
                connection = await asyncio.wait_for(
                    websockets.connect(ws_url_with_token),
                    timeout=config.CONNECTION_TIMEOUT
                )
            except asyncio.TimeoutError:
                logger.error("WebSocket connection timeout")
                return False

            self.connection = connection

            # Send initial status message
            status_message = {
                "type": "status",
                "agent_id": self.agent_id,
                "agent_name": self.agent_name,
                "mac_address": self.mac_address,
                "is_online": True,
                "discovered_devices": []
            }
            
            await connection.send(json.dumps(status_message))
            logger.info("Sent initial status message to backend")
            
            # Wait for confirmation
            ack = await connection.recv()
            ack_data = json.loads(ack)
            
            if ack_data.get("type") == "ack" and ack_data.get("success"):
                self.is_connected = True
                self.reconnect_count = 0
                logger.info("✅ Connected and authenticated to backend")
                return True
            else:
                logger.error(f"Failed to authenticate: {ack_data}")
                return False

        except WebSocketException as e:
            logger.error(f"WebSocket error: {e}")
            return False
        except Exception as e:
            logger.error(f"Connection error: {e}")
            return False

    async def disconnect(self):
        """Gracefully disconnect from the server."""
        if self.connection:
            try:
                await self.connection.close()
                logger.info("Disconnected from backend")
            except Exception as e:
                logger.error(f"Error disconnecting: {e}")
            finally:
                self.connection = None
                self.is_connected = False

    async def send_message(self, message: Dict[str, Any]) -> bool:
        """
        Send a message to the backend.
        
        Returns: True if sent successfully, False otherwise
        """
        if not self.is_connected or not self.connection:
            logger.warning("Not connected. Message not sent.")
            return False
        
        try:
            await self.connection.send(json.dumps(message))
            logger.debug(f"Message sent: {message.get('type')}")
            return True
        except WebSocketException as e:
            logger.error(f"Error sending message: {e}")
            self.is_connected = False
            return False

    async def send_telemetry(self, device_id: int, telemetry_data: Dict[str, Any]) -> bool:
        """
        Send device telemetry to the backend.
        
        Example:
            await client.send_telemetry(1, {
                "power": 12.5,
                "status": True,
                "voltage": 230.0
            })
        """
        message = {
            "type": "telemetry",
            "device_id": device_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **telemetry_data
        }
        return await self.send_message(message)

    async def send_heartbeat(self) -> bool:
        """Send a heartbeat to keep the connection alive."""
        message = {
            "type": "heartbeat",
            "agent_id": self.agent_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        return await self.send_message(message)

    async def send_error(self, error_code: str, error_message: str, request_id: Optional[str] = None):
        """Report an error to the backend."""
        message = {
            "type": "error",
            "error_code": error_code,
            "error_message": error_message,
            "failed_request_id": request_id,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        await self.send_message(message)

    async def send_ack(self, request_id: str, success: bool, error: Optional[str] = None):
        """Send an acknowledgment for a received command."""
        message = {
            "type": "ack",
            "message_id": request_id,
            "acknowledged_request_id": request_id,
            "success": success,
            "error": error,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        await self.send_message(message)

    async def listen(self):
        """
        Listen for incoming messages from the backend.
        Should run in a separate asyncio task.
        """
        while not self._stop_event.is_set():
            if not self.is_connected or not self.connection:
                await asyncio.sleep(1)
                continue
            
            try:
                message = await self.connection.recv()
                data = json.loads(message)
                
                logger.debug(f"Received message: {data.get('type')}")
                
                # Pass to handler
                await self.message_handler(data)

            except asyncio.CancelledError:
                break
            except WebSocketException as e:
                logger.error(f"Connection lost: {e}")
                self.is_connected = False
                break
            except json.JSONDecodeError as e:
                logger.error(f"Invalid JSON received: {e}")
            except Exception as e:
                logger.error(f"Error receiving message: {e}")
                self.is_connected = False
                break

    async def reconnect(self):
        """
        Attempt to reconnect with exponential backoff.
        Should run in a separate asyncio task.
        """
        while not self._stop_event.is_set():
            if self.is_connected:
                await asyncio.sleep(5)
                continue
            
            self.reconnect_count += 1
            delay = min(
                config.RECONNECT_DELAY * (2 ** self.reconnect_count),
                300  # max 5 minutes
            )
            
            logger.info(f"Reconnecting... (attempt {self.reconnect_count}, delay={delay}s)")
            await asyncio.sleep(delay)
            
            if await self.connect():
                logger.info("✅ Reconnected successfully")
            
            if self.reconnect_count >= config.RECONNECT_ATTEMPTS:
                logger.critical("Max reconnect attempts reached. Giving up.")
                break

    async def stop(self):
        """Stop the client and close connection."""
        logger.info("Stopping WebSocket client...")
        self._stop_event.set()
        await self.disconnect()
