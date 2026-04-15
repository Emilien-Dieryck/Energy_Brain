import asyncio
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
import app.models  # noqa: F401

from app.agents.websocket_manager import ws_manager
from app.api.agent_routes import router as agent_router
from app.api.device_routes import router as device_router
from app.api.user_routes import router as user_router
from app.core.redis_client import redis_client
from app.db.database import SessionLocal
from app.services.agent_state_service import AgentStateService
from app.services.command_queue_service import CommandQueueService
from app.services.reliable_message_service import ReliableMessageService
from app.utils.phase4_metrics import snapshot
from app.utils.json_logging import setup_json_logging

app = FastAPI(title="SmartEnergy API")
logger = logging.getLogger("app.main")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

setup_json_logging()
app.state.phase4_tasks = []

app.include_router(user_router)
app.include_router(device_router)
app.include_router(agent_router)


@app.on_event("startup")
def startup_checks():
    redis_client.ping()

    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    finally:
        db.close()


async def _run_periodic(worker, interval_seconds: int, task_name: str):
    while True:
        db = SessionLocal()
        try:
            await worker(db)
        except Exception:
            logger.exception("Phase 4 background worker failed", extra={"task": task_name})
        finally:
            db.close()

        await asyncio.sleep(interval_seconds)


async def _retry_worker(db):
    service = ReliableMessageService(db, ws_manager)
    await service.retry_pending_messages()


async def _cleanup_worker(db):
    reliable_service = ReliableMessageService(db, ws_manager)
    queue_service = CommandQueueService(db, reliable_service)
    await reliable_service.cleanup_old_messages(days=7)
    await queue_service.cleanup_expired_items()
    await queue_service.cleanup_old_items(days=7)


async def _heartbeat_worker(db):
    service = AgentStateService(db)
    await service.check_heartbeats()


@app.on_event("startup")
async def startup_phase4_workers():
    app.state.phase4_tasks = [
        asyncio.create_task(_run_periodic(_retry_worker, 10, "message-retry-loop")),
        asyncio.create_task(_run_periodic(_cleanup_worker, 3600, "cleanup-loop")),
        asyncio.create_task(_run_periodic(_heartbeat_worker, 30, "heartbeat-monitor")),
    ]


@app.on_event("shutdown")
async def shutdown_phase4_workers():
    for task in getattr(app.state, "phase4_tasks", []):
        task.cancel()

    if getattr(app.state, "phase4_tasks", None):
        await asyncio.gather(*app.state.phase4_tasks, return_exceptions=True)


@app.get("/")
def root():
    return {"status": "running"}


@app.get("/metrics")
def get_metrics():
    return snapshot()