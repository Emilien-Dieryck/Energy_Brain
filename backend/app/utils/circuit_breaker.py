from datetime import datetime, timedelta, timezone
from threading import Lock


class CircuitBreaker:
    def __init__(self, failure_threshold: int, recovery_seconds: int):
        self.failure_threshold = failure_threshold
        self.recovery_seconds = recovery_seconds
        self._state = {}
        self._lock = Lock()

    def allow_request(self, key: str) -> bool:
        now = datetime.now(timezone.utc)
        with self._lock:
            data = self._state.get(key)
            if not data:
                return True

            opened_until = data.get("opened_until")
            if opened_until and opened_until > now:
                return False

            return True

    def record_success(self, key: str):
        with self._lock:
            self._state.pop(key, None)

    def record_failure(self, key: str):
        now = datetime.now(timezone.utc)
        with self._lock:
            data = self._state.get(key, {"failures": 0, "opened_until": None})
            data["failures"] += 1

            if data["failures"] >= self.failure_threshold:
                data["opened_until"] = now + timedelta(seconds=self.recovery_seconds)
                data["failures"] = 0

            self._state[key] = data
