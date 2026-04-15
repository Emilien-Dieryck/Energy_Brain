from app.core.redis_client import redis_client


def _attempts_key(identifier: str) -> str:
    return f"auth:attempts:{identifier}"


def _lock_key(identifier: str) -> str:
    return f"auth:lock:{identifier}"


def is_locked(identifier: str):
    ttl = redis_client.ttl(_lock_key(identifier))
    if ttl and ttl > 0:
        return True, ttl
    return False, 0


def register_failure(identifier: str, max_attempts: int, lockout_minutes: int):
    attempts_key = _attempts_key(identifier)
    lock_key = _lock_key(identifier)
    lockout_seconds = lockout_minutes * 60

    count = redis_client.incr(attempts_key)
    if count == 1:
        redis_client.expire(attempts_key, lockout_seconds)

    if count >= max_attempts:
        redis_client.set(lock_key, "1", ex=lockout_seconds)
        redis_client.delete(attempts_key)

    return {"count": count}


def clear_attempts(identifier: str):
    redis_client.delete(_attempts_key(identifier))
    redis_client.delete(_lock_key(identifier))
