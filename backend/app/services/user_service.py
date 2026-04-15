import logging
from redis.exceptions import RedisError
from fastapi import HTTPException, status
from app.core.config import settings
from app.core.redis_client import redis_client
from app.repositories.refresh_token_repository import RefreshTokenRepository
from app.repositories.user_repository import UserRepository
from app.security.auth import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.security.login_guard import clear_attempts, is_locked, register_failure

logger = logging.getLogger("app.auth")

class UserService:
    def __init__(self, db):
        self.repo = UserRepository(db)
        self.refresh_repo = RefreshTokenRepository(db)

    def register(self, email, password):
        existing_user = self.repo.get_by_email(email)
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered",
            )

        hashed_password = hash_password(password)
        user = self.repo.create(email, hashed_password)
        access_token = create_access_token({"user_id": user.id})
        refresh_token, refresh_expires_at = create_refresh_token({"user_id": user.id})
        self.refresh_repo.create(refresh_token, int(user.id), refresh_expires_at)
        return {
            "user": {"id": user.id, "email": user.email},
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    def login(self, email, password, client_ip):
        identifier = f"{email.lower()}|{client_ip}"
        try:
            redis_client.ping()
            locked, retry_after = is_locked(identifier)
        except RedisError:
            logger.exception("redis_unavailable during login lockout check")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service temporarily unavailable",
            )

        if locked:
            logger.warning("login_locked email=%s ip=%s retry_after=%s", email, client_ip, retry_after)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many failed attempts. Retry in {retry_after} seconds.",
            )

        user = self.repo.get_by_email(email)
        if not user or not verify_password(password, user.password):
            try:
                state = register_failure(
                    identifier,
                    max_attempts=settings.login_max_attempts,
                    lockout_minutes=settings.login_lockout_minutes,
                )
            except RedisError:
                logger.exception("redis_unavailable during login failure registration")
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Authentication service temporarily unavailable",
                )
            logger.warning(
                "login_failed email=%s ip=%s attempts=%s",
                email,
                client_ip,
                state.get("count", 0),
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
            )

        try:
            clear_attempts(identifier)
        except RedisError:
            logger.exception("redis_unavailable during login success cleanup")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Authentication service temporarily unavailable",
            )

        logger.info("login_success email=%s ip=%s user_id=%s", email, client_ip, user.id)

        access_token = create_access_token({"user_id": user.id})
        refresh_token, refresh_expires_at = create_refresh_token({"user_id": user.id})
        self.refresh_repo.create(refresh_token, int(user.id), refresh_expires_at)
        return {
            "user": {"id": user.id, "email": user.email},
            "access_token": access_token,
            "refresh_token": refresh_token,
            "token_type": "bearer",
        }

    def refresh_session(self, refresh_token):
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )

        user = self.repo.get_by_id(user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )

        stored_token = self.refresh_repo.get_active_by_token(refresh_token)
        if stored_token is None or stored_token.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token",
            )

        self.refresh_repo.revoke(stored_token)

        access_token = create_access_token({"user_id": user.id})
        new_refresh_token, refresh_expires_at = create_refresh_token({"user_id": user.id})
        self.refresh_repo.create(new_refresh_token, int(user.id), refresh_expires_at)
        return {
            "user": {"id": user.id, "email": user.email},
            "access_token": access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
        }

    def revoke_refresh_token(self, refresh_token):
        payload = decode_token(refresh_token, expected_type="refresh")
        user_id = payload.get("user_id")
        if user_id is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token payload",
            )

        revoked = self.refresh_repo.revoke_by_token(refresh_token)
        if not revoked:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Refresh token not found",
            )

        logger.info("refresh_token_revoked user_id=%s", user_id)
        return {"status": "revoked"}