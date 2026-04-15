"""
Agent main entry point.
Orchestrates WebSocket connection, device control, and telemetry.
"""

import asyncio
import logging
import sys
from typing import Dict, Any, Optional
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from config import config
from websocket_client import WebSocketClient
from device_controller import DeviceController

# Configure logging
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class Agent:
    """
    Main agent class that coordinates WebSocket communication and device control.
    """

    def __init__(self):
        self.config = config
        self.device_controller = DeviceController()
        self.ws_client: Optional[WebSocketClient] = None
        self.access_token: str = self.config.ACCESS_TOKEN
        self._running = False
        self._processed_command_ids = set()
        
        logger.info("=" * 60)
        logger.info("🤖 ENERGY BRAIN AGENT INITIALIZED")
        logger.info(f"   Agent: {config.AGENT_NAME}")
        logger.info(f"   Backend: {config.BACKEND_WS_URL}")
        logger.info(f"   MAC: {config.MAC_ADDRESS}")
        logger.info("=" * 60)

    def _build_http_base_url(self) -> str:
        if self.config.BACKEND_HTTP_URL:
            return self.config.BACKEND_HTTP_URL.rstrip("/")

        parsed = urlparse(self.config.BACKEND_WS_URL)
        scheme = "https" if parsed.scheme == "wss" else "http"
        return f"{scheme}://{parsed.netloc}"

    async def _resolve_access_token(self) -> str:
        if self.access_token:
            return self.access_token

        if not (self.config.USER_EMAIL and self.config.USER_PASSWORD):
            raise RuntimeError("Missing authentication config: provide ACCESS_TOKEN or USER_EMAIL/USER_PASSWORD")

        login_url = f"{self._build_http_base_url()}/users/login"
        logger.info(f"🔐 Fetching access token automatically via {login_url}")

        async with httpx.AsyncClient(timeout=self.config.CONNECTION_TIMEOUT) as client:
            response = await client.post(
                login_url,
                json={
                    "email": self.config.USER_EMAIL,
                    "password": self.config.USER_PASSWORD,
                },
            )

        response.raise_for_status()
        payload = response.json()
        token = payload.get("access_token")
        if not token:
            raise RuntimeError("Login succeeded but no access_token returned")

        self.access_token = token
        logger.info("✅ Access token acquired automatically")
        return token

    async def handle_message(self, message: Dict[str, Any]):
        """
        Handle incoming messages from the backend.
        
        Message types:
        - command: Device control command
        - status: Status request
        - Other: Unknown message types
        """
        msg_type = message.get("type")
        request_id = message.get("request_id") or message.get("message_id")

        try:
            if msg_type == "command":
                await self._handle_command(message)
            
            elif msg_type == "status":
                await self._handle_status_request(message)
            
            else:
                logger.warning(f"Unknown message type: {msg_type}")
                await self.ws_client.send_error(
                    "UNKNOWN_MESSAGE_TYPE",
                    f"Unknown message type: {msg_type}",
                    request_id
                )

        except Exception as e:
            logger.error(f"Error handling message: {e}")
            await self.ws_client.send_error(
                "MESSAGE_HANDLING_ERROR",
                str(e),
                request_id
            )

    async def _handle_command(self, message: Dict[str, Any]):
        """Handle device control commands from backend."""
        action = message.get("action")
        device_id = message.get("device_id")
        device_ip = message.get("device_ip")
        request_id = message.get("request_id")
        command_id = request_id or message.get("message_id")

        if command_id in self._processed_command_ids:
            logger.warning(f"Duplicate command ignored: {command_id}")
            await self.ws_client.send_ack(
                command_id,
                success=True,
                error=None,
            )
            return

        logger.info(f"📦 Command received: {action} on device {device_id}")

        # Register device if not already known
        if device_id not in self.device_controller.devices:
            self.device_controller.register_device(device_id, device_ip)

        # Execute command
        result = await self.device_controller.execute_command(device_id, action, request_id)

        # Send acknowledgment
        await self.ws_client.send_ack(
            command_id,
            success=result["success"],
            error=None if result["success"] else result["message"]
        )

        self._processed_command_ids.add(command_id)

        logger.info(f"✅ Command executed: {action} on device {device_id} - {result['message']}")

    async def _handle_status_request(self, message: Dict[str, Any]):
        """Handle status request from backend."""
        request_id = message.get("request_id")
        
        logger.info("📊 Status request from backend")
        
        devices_status = await self.device_controller.get_all_devices_status()
        
        status_message = {
            "type": "status",
            "agent_id": self.config.AGENT_ID,
            "agent_name": self.config.AGENT_NAME,
            "mac_address": self.config.MAC_ADDRESS,
            "is_online": True,
            "discovered_devices": devices_status,
            "request_id": request_id
        }
        
        await self.ws_client.send_message(status_message)

    async def send_telemetry(self):
        """
        Periodically send device telemetry to the backend.
        """
        while self._running:
            try:
                await asyncio.sleep(self.config.TELEMETRY_INTERVAL)

                if not self.ws_client.is_connected:
                    continue

                logger.debug("📡 Sending telemetry...")

                # Get status of all devices
                for device_id, device in self.device_controller.devices.items():
                    if not device.is_online:
                        # Skip offline devices
                        continue

                    status = await self.device_controller.shelly.get_status(device.device_ip)
                    if status:
                        await self.ws_client.send_telemetry(device_id, status)
                        logger.debug(f"   Telemetry sent for device {device_id}")

            except Exception as e:
                logger.error(f"Error sending telemetry: {e}")

    async def send_heartbeat(self):
        """
        Periodically send heartbeat to keep connection alive.
        """
        while self._running:
            try:
                await asyncio.sleep(self.config.HEARTBEAT_INTERVAL)

                if self.ws_client.is_connected:
                    await self.ws_client.send_heartbeat()

            except Exception as e:
                logger.error(f"Error sending heartbeat: {e}")

    async def run(self):
        """
        Main agent run loop.
        Orchestrates all components.
        """
        self._running = True

        try:
            # Validate configuration
            config.validate()

            access_token = await self._resolve_access_token()

            # Create WebSocket client
            self.ws_client = WebSocketClient(
                agent_id=self.config.AGENT_ID,
                agent_name=self.config.AGENT_NAME,
                mac_address=self.config.MAC_ADDRESS,
                access_token=access_token,
                message_handler=self.handle_message
            )

            # Wait for initial connection before starting listeners/background loops.
            initial_connect = await asyncio.wait_for(self.ws_client.connect(), timeout=10)

            if not initial_connect:
                logger.error("❌ Failed to connect to backend")
                raise RuntimeError("Failed to establish WebSocket connection")

            logger.info("✅ Agent started successfully")

            # Start background tasks
            tasks = [
                asyncio.create_task(self.send_heartbeat()),
                asyncio.create_task(self.send_telemetry()),
                asyncio.create_task(self.ws_client.listen()),
                asyncio.create_task(self.ws_client.reconnect()),
            ]

            # Run until interrupted
            await asyncio.gather(*tasks)

        except asyncio.TimeoutError:
            logger.error("❌ Connection timeout")
        except KeyboardInterrupt:
            logger.info("⏹️ Agent stopped by user")
        except Exception as e:
            logger.error(f"❌ Agent error: {e}")
            raise
        finally:
            self._running = False
            if self.ws_client:
                await self.ws_client.stop()
            logger.info("Agent shutdown complete")


async def main():
    """Entry point."""
    agent = Agent()
    
    try:
        await agent.run()
    except Exception as e:
        logger.critical(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[Agent stopped]")
        sys.exit(0)
