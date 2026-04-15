import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException, status, Query
from app.db.database import SessionLocal
from app.security.auth import decode_token, get_current_user
from app.agents.websocket_manager import ws_manager
from app.repositories.agent_repository import AgentRepository
from app.services.agent_state_service import AgentStateService
from app.services.command_queue_service import CommandQueueService
from app.services.reliable_message_service import ReliableMessageService

logger = logging.getLogger("app.api.agent_routes")

router = APIRouter(prefix="/ws")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.websocket("/agent")
async def websocket_agent_endpoint(websocket: WebSocket, token: str = Query(...)):
    """
    WebSocket endpoint for agents to connect and communicate.
    
    Query Parameters:
    - token: JWT access token (required)
    
    Message Flow:
    1. Agent connects with JWT token
    2. Backend validates token and extracts user_id
    3. Agent must send initial status message with agent_id, agent_name, mac_address
    4. Backend maintains connection and routes messages
    """
    
    # Authenticate agent using JWT token
    try:
        payload = decode_token(token, expected_type="access")
        user_id = payload.get("user_id")
        if user_id is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Invalid token")
            return
    except HTTPException as e:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION, reason="Authentication failed")
        return

    await websocket.accept()

    # Agent metadata - filled by first message
    agent_id = None
    agent_name = None
    mac_address = None
    db = SessionLocal()
    agent_repo = AgentRepository(db)
    agent_state_service = AgentStateService(db)
    reliable_message_service = ReliableMessageService(db, ws_manager)
    command_queue_service = CommandQueueService(db, reliable_message_service)

    try:
        # Wait for initial status message from agent
        initial_msg = await websocket.receive_json()
        msg_type = (initial_msg.get("type") or "").lower()

        if msg_type != "status":
            await websocket.close(
                code=status.WS_1003_UNSUPPORTED_DATA,
                reason="First message must be STATUS message"
            )
            return

        agent_id = initial_msg.get("agent_id")
        agent_name = initial_msg.get("agent_name")
        mac_address = initial_msg.get("mac_address")

        if not all([agent_id, agent_name, mac_address]):
            await websocket.close(
                code=status.WS_1003_UNSUPPORTED_DATA,
                reason="Status message must include agent_id, agent_name, mac_address"
            )
            return

        # Resolve/create concrete DB agent identity from mac_address.
        existing_agent = agent_repo.get_by_mac_address(mac_address)
        if existing_agent:
            if existing_agent.user_id != user_id:
                await websocket.close(
                    code=status.WS_1008_POLICY_VIOLATION,
                    reason="Agent already bound to a different user",
                )
                return
            agent_id = existing_agent.id
            if existing_agent.name != agent_name:
                existing_agent.name = agent_name
                db.commit()
        else:
            created_agent = agent_repo.create(user_id=user_id, name=agent_name, mac_address=mac_address)
            agent_id = created_agent.id

        agent_repo.update_active_status(agent_id, True)

        # Register connection
        await ws_manager.connect(websocket, user_id, agent_id, agent_name, mac_address)
        await agent_state_service.on_agent_connected(agent_id)
        await command_queue_service.process_queue_for_agent(agent_id, batch_size=25, throttle_seconds=0.05)
        
        logger.info(f"Agent {agent_name} ({mac_address}) authenticated for user {user_id}")

        # Send confirmation
        await websocket.send_json({
            "type": "ack",
            "success": True,
            "message": "Connected successfully"
        })

        # Listen for messages
        while True:
            message = await websocket.receive_json()
            msg_type = (message.get("type") or "").lower()

            try:
                # Route message based on type
                if msg_type == "telemetry":
                    logger.info("Telemetry received", extra={"user_id": user_id, "agent_id": agent_id})

                elif msg_type == "status":
                    logger.info("Status update received", extra={"user_id": user_id, "agent_id": agent_id})

                elif msg_type == "heartbeat":
                    await agent_state_service.update_last_seen(user_id, agent_id)

                elif msg_type == "ack":
                    message_id = message.get("message_id") or message.get("acknowledged_request_id")
                    if message_id:
                        await reliable_message_service.handle_ack(message_id, agent_id)
                    else:
                        logger.warning("ACK received without message_id", extra={"agent_id": agent_id})

                    logger.debug(
                        f"Agent {agent_id} acknowledged: "
                        f"success={message.get('success')}, "
                        f"message_id={message_id}"
                    )

                elif msg_type == "error":
                    logger.error(
                        f"Agent {agent_id} reported error: "
                        f"{message.get('error_code') or message.get('error')} - {message.get('error_message')}"
                    )
                    await agent_state_service.on_error(agent_id, message.get("error_message") or message.get("error") or "Unknown error")
                
                else:
                    logger.warning(f"Unknown message type: {msg_type}")

            except Exception as e:
                logger.error(f"Error processing message from agent {agent_id}: {e}")
                await websocket.send_json({
                    "type": "error",
                    "error_code": "PROCESSING_ERROR",
                    "error_message": str(e)
                })

    except WebSocketDisconnect:
        if agent_id:
            agent_repo.update_active_status(agent_id, False)
            await agent_state_service.on_agent_disconnected(agent_id)
            await ws_manager.disconnect(user_id, agent_id)
            logger.info(f"Agent {agent_id} disconnected")
    
    except Exception as e:
        logger.error(f"WebSocket error for user {user_id}: {e}")
        if agent_id:
            agent_repo.update_active_status(agent_id, False)
            await agent_state_service.on_agent_disconnected(agent_id)
            await ws_manager.disconnect(user_id, agent_id)
    finally:
        db.close()


@router.get("/agents/status")
async def get_agents_status(db=Depends(get_db), current_user=Depends(get_current_user)):
    """
    Get status of all connected agents for a user.
    
    Returns:
    {
        agent_id: {
            "agent_name": str,
            "mac_address": str,
            "connected_at": str (ISO format),
            "is_connected": true
        }
    }
    """
    agent_state_service = AgentStateService(db)
    status = await agent_state_service.get_user_agents_status(current_user.id)
    
    return {
        "user_id": current_user.id,
        "agents": status,
        "total_connected": len(status)
    }
