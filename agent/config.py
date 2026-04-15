"""
Agent configuration.
Load from environment variables or .env file.
"""

import os
from typing import Optional

from dotenv import load_dotenv


load_dotenv()


class AgentConfig:
    # Backend WebSocket URL
    BACKEND_WS_URL: str = os.getenv(
        "BACKEND_WS_URL",
        "ws://localhost:8000/ws/agent"
    )
    
    # Agent identification
    AGENT_ID: int = int(os.getenv("AGENT_ID", "1"))
    AGENT_NAME: str = os.getenv("AGENT_NAME", "living-room-agent")
    MAC_ADDRESS: str = os.getenv("MAC_ADDRESS", "00:11:22:33:44:55")
    
    # JWT token for authentication (OR use USER_EMAIL+USER_PASSWORD)
    ACCESS_TOKEN: str = os.getenv("ACCESS_TOKEN", "")
    
    # System user credentials (defaults to system@brain.test if not overridden)
    # Only the system user can be used to launch the agent; it has no access to user data
    USER_EMAIL: str = os.getenv("USER_EMAIL", "system@brain.test")
    USER_PASSWORD: str = os.getenv("USER_PASSWORD", "system-user-dev-key-2026")

    # Optional explicit HTTP URL for login flow (if empty, derived from BACKEND_WS_URL)
    BACKEND_HTTP_URL: str = os.getenv("BACKEND_HTTP_URL", "")
    
    # Device discovery
    LAN_SUBNET: str = os.getenv("LAN_SUBNET", "192.168.1.0/24")
    DEVICE_SCAN_INTERVAL: int = int(os.getenv("DEVICE_SCAN_INTERVAL", "300"))  # 5 minutes
    DEVICE_SCAN_TIMEOUT: int = int(os.getenv("DEVICE_SCAN_TIMEOUT", "5"))  # seconds
    
    # Telemetry
    TELEMETRY_INTERVAL: int = int(os.getenv("TELEMETRY_INTERVAL", "30"))  # 30 seconds
    HEARTBEAT_INTERVAL: int = int(os.getenv("HEARTBEAT_INTERVAL", "60"))  # 60 seconds
    
    # Connection settings
    RECONNECT_ATTEMPTS: int = int(os.getenv("RECONNECT_ATTEMPTS", "5"))
    RECONNECT_DELAY: int = int(os.getenv("RECONNECT_DELAY", "5"))  # seconds
    CONNECTION_TIMEOUT: int = int(os.getenv("CONNECTION_TIMEOUT", "10"))  # seconds
    
    # Shelly device settings
    SHELLY_DEFAULT_PORT: int = int(os.getenv("SHELLY_DEFAULT_PORT", "80"))
    SHELLY_REQUEST_TIMEOUT: int = int(os.getenv("SHELLY_REQUEST_TIMEOUT", "5"))  # seconds
    
    # Logging
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    
    @classmethod
    def validate(cls) -> bool:
        """Validate required configuration."""
        has_access_token = bool(cls.ACCESS_TOKEN)
        has_credentials = bool(cls.USER_EMAIL and cls.USER_PASSWORD)
        
        if not has_access_token and not has_credentials:
            raise ValueError(
                "Configuration error:\n"
                "  • Set ACCESS_TOKEN, OR\n"
                "  • Set USER_EMAIL + USER_PASSWORD\n"
                "  • Default: Uses system@brain.test (system user)\n"
                "  • System user can ONLY authenticate; cannot access user data or control devices"
            )
        
        if not cls.AGENT_NAME:
            raise ValueError("AGENT_NAME environment variable is required")
        
        if not cls.MAC_ADDRESS:
            raise ValueError("MAC_ADDRESS environment variable is required")
        
        user_type = "personal" if cls.USER_EMAIL != "system@brain.test" else "system"
        import logging
        logger = logging.getLogger("app.config")
        logger.info(f"✓ Configuration valid. Using {user_type} user: {cls.USER_EMAIL}")
        
        return True


config = AgentConfig()
