import ipaddress
import re
from pydantic import BaseModel, field_validator

_HOSTNAME_REGEX = re.compile(
    r"^(?=.{1,253}$)(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))*$"
)


class DeviceCreate(BaseModel):
    name: str
    ip: str

    @field_validator("ip")
    @classmethod
    def validate_ip_or_hostname(cls, value: str):
        host = value.strip()
        if not host:
            raise ValueError("ip cannot be empty")

        try:
            ipaddress.ip_address(host)
            return host
        except ValueError:
            if _HOSTNAME_REGEX.match(host):
                return host

        raise ValueError("ip must be a valid IP address or hostname")
