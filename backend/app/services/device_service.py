import requests
from time import sleep
from fastapi import HTTPException, status
from app.core.config import settings
from app.repositories.device_repository import DeviceRepository
from app.utils.circuit_breaker import CircuitBreaker

device_breaker = CircuitBreaker(
    failure_threshold=settings.shelly_circuit_failure_threshold,
    recovery_seconds=settings.shelly_circuit_recovery_seconds,
)

class DeviceService:
    def __init__(self, db):
        self.repo = DeviceRepository(db)

    def create_device(self, name, ip, user_id):
        return self.repo.create(name, ip, user_id)

    def get_devices(self, user_id):
        return self.repo.get_all_by_user(user_id)

    def _get_owned_device(self, device_id, user_id):
        device = self.repo.get_by_id(device_id)
        if device is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Device not found")

        if device.user_id != user_id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")

        return device

    def _send_shelly_command(self, device_ip, action):
        circuit_key = f"shelly:{device_ip}"
        if not device_breaker.allow_request(circuit_key):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Device temporarily unavailable",
            )

        last_error = None
        for attempt in range(settings.shelly_retry_attempts):
            try:
                response = requests.get(
                    f"http://{device_ip}/relay/0/{action}",
                    timeout=settings.shelly_timeout_seconds,
                )
                response.raise_for_status()
                device_breaker.record_success(circuit_key)
                return
            except requests.RequestException as exc:
                last_error = exc
                if attempt < settings.shelly_retry_attempts - 1:
                    sleep(0.2 * (attempt + 1))

        device_breaker.record_failure(circuit_key)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Unable to reach device: {last_error}",
        )

    def turn_on(self, device_id, user_id):
        device = self._get_owned_device(device_id, user_id)
        self._send_shelly_command(device.ip, "on")
        return {"status": "ON"}

    def turn_off(self, device_id, user_id):
        device = self._get_owned_device(device_id, user_id)
        self._send_shelly_command(device.ip, "off")
        return {"status": "OFF"}