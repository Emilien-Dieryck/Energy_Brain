# 🤖 Energy Brain - Local Agent

A standalone Python agent that runs on user machines (PC, Raspberry Pi, NAS) and manages local IoT devices via the Energy Brain backend.

## 🏗️ Architecture

```
Your Device (PC/RPi)
    └── Agent
        ├── WebSocket (persistent connection to backend)
        ├── Device Controller (Shelly, etc.)
        └── Telemetry Sender

        
Backend (Cloud/Server)
    └── Receives commands
    └── Routes to correct agent
    └── Collects telemetry
```

The agent is **independent** from the backend. It's a separate program that:
- ✅ Connects to the backend via WebSocket
- ✅ Listens for device control commands
- ✅ Executes commands on local devices
- ✅ Sends telemetry back to the backend
- ✅ Auto-reconnects if connection drops

## 🚀 Installation

### 1. Prerequisites
- Python 3.8+
- Access token from the backend (from user login)

### 2. Setup

```bash
# Clone or navigate to agent directory
cd agent

# Create virtual environment
python -m venv venv

# Activate it
# Linux/Mac:
source venv/bin/activate
# Windows:
venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Configuration

Copy `.env.example` to `.env` and fill in:

```bash
cp .env.example .env
nano .env
```

**Required variables:**
- `BACKEND_WS_URL`: WebSocket URL to backend (e.g., `ws://192.168.1.100:8000/ws/agent`)
- `ACCESS_TOKEN`: JWT token from backend (`/users/login` endpoint)
- `AGENT_ID`: Unique ID for this agent (e.g., `1`)
- `AGENT_NAME`: Human-readable name (e.g., `living-room-agent`)
- `MAC_ADDRESS`: Device MAC address (for identification)

**Optional variables:**
- `TELEMETRY_INTERVAL`: How often to send device data (default: 30s)
- `HEARTBEAT_INTERVAL`: How often to ping backend (default: 60s)
- `LOG_LEVEL`: Logging level (default: `INFO`)

## 🔑 Getting an Access Token

1. Register/login on the backend:
   ```bash
   curl -X POST http://backend-url/users/register \
     -H "Content-Type: application/json" \
     -d '{"email": "user@example.com", "password": "password123"}'
   ```

2. The response includes `access_token` - copy this to your `.env` file.

## ▶️ Running the Agent

```bash
# Activate virtual environment
source venv/bin/activate  # or `venv\Scripts\activate` on Windows

# Run the agent
python main.py
```

You should see:
```
============================================================
🤖 ENERGY BRAIN AGENT INITIALIZED
   Agent: living-room-agent
   Backend: ws://localhost:8000/ws/agent
   MAC: 00:11:22:33:44:55
============================================================
```

## 🔄 How It Works

### 1. Connection & Authentication
- Agent connects to `ws://backend/ws/agent?token=YOUR_TOKEN`
- Sends initial status message with agent ID, name, MAC
- Backend authenticates and registers the connection

### 2. Command Handling
When you call the API: `POST /devices/1/on`
- Backend sends: `{ "type": "command", "action": "turn_on", "device_id": 1, "device_ip": "192.168.1.50" }`
- Agent receives command, executes it on local device
- Agent sends back: `{ "type": "ack", "success": true, "request_id": "..." }`

### 3. Telemetry
Agent periodically sends device status:
```json
{
  "type": "telemetry",
  "device_id": 1,
  "power": 12.5,
  "status": true,
  "voltage": 230.0
}
```

### 4. Heartbeat
Every 60 seconds:
```json
{
  "type": "heartbeat",
  "agent_id": 1
}
```

## 📝 Message Types

### From Backend to Agent
- **command**: Control a device
  ```json
  {
    "type": "command",
    "action": "turn_on|turn_off|toggle|get_status",
    "device_id": 1,
    "device_ip": "192.168.1.50",
    "request_id": "uuid here"
  }
  ```

### From Agent to Backend
- **telemetry**: Device status
  ```json
  {
    "type": "telemetry",
    "device_id": 1,
    "power": 12.5,
    "status": true,
    "voltage": 230.0
  }
  ```

- **status**: Agent status/device discovery
  ```json
  {
    "type": "status",
    "agent_id": 1,
    "agent_name": "living-room-agent",
    "is_online": true,
    "discovered_devices": [...]
  }
  ```

- **heartbeat**: Keep connection alive
  ```json
  {
    "type": "heartbeat",
    "agent_id": 1
  }
  ```

- **ack**: Acknowledge command
  ```json
  {
    "type": "ack",
    "acknowledged_request_id": "uuid here",
    "success": true
  }
  ```

- **error**: Report error
  ```json
  {
    "type": "error",
    "error_code": "DEVICE_UNREACHABLE",
    "error_message": "Failed to connect to device"
  }
  ```

## 🔌 Supported Devices

### Shelly Devices
Currently supports all Shelly devices with relays (Shelly 1, 1PM, Plus, Pro, etc.)

**Example device setup:**
```python
# In agent main.py, register your devices:
agent.device_controller.register_device(
    device_id=1,
    device_ip="192.168.1.50",
    name="Living Room Light"
)
```

## 🐛 Troubleshooting

### Connection fails with "Authentication failed"
- Check that `ACCESS_TOKEN` is correct and not expired
- Verify `BACKEND_WS_URL` is reachable
- Check firewall/port settings

### "Agent not connected" error from API
- Verify agent is running: `python main.py`
- Check WebSocket connection in agent logs
- Verify network connectivity between agent and backend

### Device commands timeout
- Check that device IP is correct
- Verify device is on the same network as agent
- Check device is online: `ping 192.168.1.50`

### WebSocket disconnects frequently
- Check network stability
- Increase `RECONNECT_DELAY` in `.env`
- Check backend logs for errors

## 📊 Logging

The agent logs to stdout. To debug:

```bash
# In .env, change to:
LOG_LEVEL=DEBUG

# Then run:
python main.py
```

## 🔒 Security

- ✅ JWT token-based authentication
- ✅ Commands validated on backend before sending
- ✅ Device ownership verification
- ✅ Only the agent that owns a device can control it
- ✅ No hardcoded credentials

## 🚀 Deployment Options

### Option 1: Manual
```bash
cd agent
python main.py
```

### Option 2: Systemd (Linux)
Create `/etc/systemd/system/energy-brain-agent.service`:
```ini
[Unit]
Description=Energy Brain Agent
After=network.target

[Service]
Type=simple
User=pi
WorkingDirectory=/home/pi/agent
ExecStart=/home/pi/agent/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Then:
```bash
sudo systemctl enable energy-brain-agent
sudo systemctl start energy-brain-agent
```

### Option 3: Docker
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY agent .
RUN pip install -r requirements.txt
CMD ["python", "main.py"]
```

```bash
docker run -d --name energy-brain-agent \
  --env-file .env \
  --network host \
  energy-brain-agent
```

## 📚 Next Steps

1. **Install agent** on your local device
2. **Configure** with your backend URL and token
3. **Run** the agent: `python main.py`
4. **Test** by calling API: `POST /devices/1/on`
5. **Monitor** agent logs to verify commands are working
