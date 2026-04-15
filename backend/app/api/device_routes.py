import logging
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status

from app.agents.websocket_manager import ws_manager
from app.db.database import SessionLocal
from app.schemas.device_schema import DeviceCreate
from app.security.auth import get_current_user
from app.security.rbac import get_normal_user
from app.services.agent_routing_service import AgentRoutingService
from app.services.command_queue_service import CommandQueueService
from app.services.device_service import DeviceService
from app.services.reliable_message_service import ReliableMessageService

logger = logging.getLogger("app.api.device_routes")

router = APIRouter(prefix="/devices")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/")
def create_device(payload: DeviceCreate, db=Depends(get_db), current_user=Depends(get_normal_user)):
    return DeviceService(db).create_device(payload.name, payload.ip, current_user.id)


@router.get("/")
def get_devices(db=Depends(get_db), current_user=Depends(get_normal_user)):
    return DeviceService(db).get_devices(current_user.id)


async def _send_or_queue(device_id: int, action: str, db, current_user):
    routing_service = AgentRoutingService(db)
    reliable_message_service = ReliableMessageService(db, ws_manager)
    queue_service = CommandQueueService(db, reliable_message_service)

    agent_id = await routing_service.find_best_agent(
        current_user.id,
        device_id,
        require_online=False,
    )

    if agent_id is None:
        connected_agents = await ws_manager.get_connected_agent_ids(current_user.id)
        if not connected_agents:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No agent available for this device")

        # Fallback for local end-to-end testing: if no mapping exists, route to a connected user agent.
        selected_agent = sorted(connected_agents)[0]
        agent_id = int(selected_agent) if selected_agent.isdigit() else selected_agent

    if await ws_manager.is_agent_connected(current_user.id, agent_id):
        message_id = await reliable_message_service.send_command(
            user_id=current_user.id,
            agent_id=agent_id,
            device_id=device_id,
            action=action,
            correlation_id=uuid4(),
        )
        logger.info(
            "Device command sent reliably",
            extra={"device_id": device_id, "agent_id": agent_id, "message_id": str(message_id), "action": action},
        )
        return {"status": "sent", "message_id": str(message_id), "agent_id": str(agent_id)}

    queue_id = await queue_service.queue_command(
        user_id=current_user.id,
        agent_id=agent_id,
        device_id=device_id,
        action=action,
        correlation_id=uuid4(),
    )
    logger.info(
        "Device command queued for offline agent",
        extra={"device_id": device_id, "agent_id": agent_id, "queue_id": str(queue_id), "action": action},
    )
    return {"status": "queued", "queue_id": str(queue_id), "agent_id": str(agent_id)}


@router.post("/{device_id}/on")
async def turn_on(device_id: int, db=Depends(get_db), current_user=Depends(get_normal_user)):
    return await _send_or_queue(device_id, "turn_on", db, current_user)


@router.post("/{device_id}/off")
async def turn_off(device_id: int, db=Depends(get_db), current_user=Depends(get_normal_user)):
    return await _send_or_queue(device_id, "turn_off", db, current_user)


@router.get("/{device_id}/status")
def get_device_status(device_id: int, db=Depends(get_db), current_user=Depends(get_normal_user)):
    """Get current status of a device."""
    device_service = DeviceService(db)
    device = device_service._get_owned_device(device_id, current_user.id)

    return {
        "id": device.id,
        "name": device.name,
        "ip": device.ip,
        "user_id": device.user_id
    }