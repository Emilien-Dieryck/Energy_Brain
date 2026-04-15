"""
Device controller for managing local IoT devices (Shelly, etc.).
Handles device discovery and command execution on the local network.
"""

import asyncio
import logging
from typing import List, Dict, Optional, Any
import httpx

from config import config

logger = logging.getLogger(__name__)


class Device:
    """Represents a local IoT device."""
    
    def __init__(self, device_id: int, device_ip: str, name: str = None, device_type: str = "shelly"):
        self.device_id = device_id
        self.device_ip = device_ip
        self.name = name or f"Device_{device_id}"
        self.device_type = device_type
        self.is_online = False
        self.last_seen = None
    
    def __repr__(self):
        return f"<Device(id={self.device_id}, ip={self.device_ip}, online={self.is_online})>"


class ShellyDevice:
    """Helper class for Shelly-specific operations."""
    
    @staticmethod
    async def turn_on(device_ip: str, timeout: int = config.SHELLY_REQUEST_TIMEOUT) -> bool:
        """Send turn-on command to Shelly device."""
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    f"http://{device_ip}/relay/0/on",
                    follow_redirects=True
                )
                response.raise_for_status()
                logger.info(f"Device {device_ip} turned ON")
                return True
        except Exception as e:
            logger.error(f"Error turning on {device_ip}: {e}")
            return False

    @staticmethod
    async def turn_off(device_ip: str, timeout: int = config.SHELLY_REQUEST_TIMEOUT) -> bool:
        """Send turn-off command to Shelly device."""
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    f"http://{device_ip}/relay/0/off",
                    follow_redirects=True
                )
                response.raise_for_status()
                logger.info(f"Device {device_ip} turned OFF")
                return True
        except Exception as e:
            logger.error(f"Error turning off {device_ip}: {e}")
            return False

    @staticmethod
    async def toggle(device_ip: str, timeout: int = config.SHELLY_REQUEST_TIMEOUT) -> bool:
        """Toggle Shelly device."""
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    f"http://{device_ip}/relay/0/toggle",
                    follow_redirects=True
                )
                response.raise_for_status()
                logger.info(f"Device {device_ip} toggled")
                return True
        except Exception as e:
            logger.error(f"Error toggling {device_ip}: {e}")
            return False

    @staticmethod
    async def get_status(device_ip: str, timeout: int = config.SHELLY_REQUEST_TIMEOUT) -> Optional[Dict[str, Any]]:
        """Get status from Shelly device."""
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                response = await client.get(
                    f"http://{device_ip}/status",
                    follow_redirects=True
                )
                response.raise_for_status()
                data = response.json()
                
                # Extract common Shelly fields
                return {
                    "power": data.get("meters", [{}])[0].get("power"),
                    "status": data.get("relays", [{}])[0].get("ison", False),
                    "voltage": data.get("meters", [{}])[0].get("voltage"),
                    "current": data.get("meters", [{}])[0].get("current"),
                    "temperature": data.get("tmp", {}).get("tC"),
                }
        except Exception as e:
            logger.error(f"Error getting status from {device_ip}: {e}")
            return None


class DeviceController:
    """
    Manages local IoT devices.
    Handles device discovery, status monitoring, and command execution.
    """

    def __init__(self):
        self.devices: Dict[int, Device] = {}  # device_id -> Device
        self.shelly = ShellyDevice()
        logger.info("DeviceController initialized")

    def register_device(self, device_id: int, device_ip: str, name: str = None) -> Device:
        """Register a known device."""
        device = Device(device_id, device_ip, name)
        self.devices[device_id] = device
        logger.info(f"Registered device: {device}")
        return device

    def get_device(self, device_id: int) -> Optional[Device]:
        """Get a registered device by ID."""
        return self.devices.get(device_id)

    async def check_device_online(self, device_id: int) -> bool:
        """Check if a device is online by pinging it."""
        device = self.get_device(device_id)
        if not device:
            return False
        
        try:
            async with httpx.AsyncClient(timeout=2) as client:
                response = await client.get(
                    f"http://{device.device_ip}/",
                    follow_redirects=True
                )
                device.is_online = response.status_code == 200
                return device.is_online
        except Exception:
            device.is_online = False
            return False

    async def execute_command(
        self,
        device_id: int,
        action: str,
        request_id: str = None
    ) -> Dict[str, Any]:
        """
        Execute a control action on a device.
        
        Args:
            device_id: ID of the device
            action: "turn_on", "turn_off", "toggle", "get_status"
            request_id: Optional request ID for tracking
        
        Returns:
            {"success": bool, "message": str, "request_id": str}
        """
        device = self.get_device(device_id)
        if not device:
            logger.error(f"Device {device_id} not registered")
            return {
                "success": False,
                "message": "Device not found",
                "request_id": request_id
            }

        logger.info(f"Executing {action} on {device}")

        success = False
        message = ""

        try:
            if action == "turn_on":
                success = await self.shelly.turn_on(device.device_ip)
                message = "Device turned ON" if success else "Failed to turn on device"
            
            elif action == "turn_off":
                success = await self.shelly.turn_off(device.device_ip)
                message = "Device turned OFF" if success else "Failed to turn off device"
            
            elif action == "toggle":
                success = await self.shelly.toggle(device.device_ip)
                message = "Device toggled" if success else "Failed to toggle device"
            
            elif action == "get_status":
                status = await self.shelly.get_status(device.device_ip)
                if status:
                    success = True
                    message = f"Status retrieved: {status}"
                else:
                    message = "Failed to get status"
            
            else:
                message = f"Unknown action: {action}"

        except Exception as e:
            logger.error(f"Error executing command: {e}")
            message = str(e)

        return {
            "success": success,
            "message": message,
            "request_id": request_id
        }

    async def get_all_devices_status(self) -> List[Dict[str, Any]]:
        """Get status of all registered devices."""
        tasks = [
            self.check_device_online(device_id)
            for device_id in self.devices.keys()
        ]
        
        if tasks:
            await asyncio.gather(*tasks)

        return [
            {
                "device_id": device.device_id,
                "name": device.name,
                "ip": device.device_ip,
                "is_online": device.is_online,
            }
            for device in self.devices.values()
        ]
