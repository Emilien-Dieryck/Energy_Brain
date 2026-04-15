import logging
from fastapi import APIRouter, Depends, Request
from app.schemas.user_schema import (
    AuthResponse,
    RefreshRequest,
    RevokeRequest,
    UserCreate,
    UserLogin,
)
from app.services.user_service import UserService
from app.db.database import SessionLocal

router = APIRouter(prefix="/users")
logger = logging.getLogger("app.auth")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

@router.post("/register", response_model=AuthResponse)
def register(user: UserCreate, db=Depends(get_db)):
    return UserService(db).register(user.email, user.password)


@router.post("/login", response_model=AuthResponse)
def login(user: UserLogin, request: Request, db=Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    logger.info("login_attempt email=%s ip=%s", user.email, client_ip)
    return UserService(db).login(user.email, user.password, client_ip)


@router.post("/refresh", response_model=AuthResponse)
def refresh(payload: RefreshRequest, db=Depends(get_db)):
    return UserService(db).refresh_session(payload.refresh_token)


@router.post("/revoke")
def revoke(payload: RevokeRequest, db=Depends(get_db)):
    return UserService(db).revoke_refresh_token(payload.refresh_token)