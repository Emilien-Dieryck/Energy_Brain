#!/bin/bash
# Quick start script for Energy Brain with Phase 3 (WebSocket Agent System)

set -e

echo "=========================================="
echo "🚀 ENERGY BRAIN - PHASE 3 QUICK START"
echo "=========================================="
echo ""

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print steps
print_step() {
    echo -e "${BLUE}▶ $1${NC}"
}

print_success() {
    echo -e "${GREEN}✅ $1${NC}"
}

# 1. Backend setup
print_step "Setting up backend..."
cd backend

if [ ! -d "venv" ]; then
    python3 -m venv venv
    print_success "Virtual environment created"
fi

source venv/bin/activate
pip install -r requirements.txt > /dev/null
print_success "Backend dependencies installed"

# Create .env if not exists
if [ ! -f ".env" ]; then
    cp .env.example .env
    print_success ".env created - EDIT IT BEFORE RUNNING!"
fi

# Run migrations
alembic upgrade head > /dev/null
print_success "Database migrations applied"

cd ..

# 2. Agent setup
print_step "Setting up agent..."
cd agent

if [ ! -d "venv" ]; then
    python3 -m venv venv
    print_success "Virtual environment created"
fi

# Note: Don't activate agent venv here, just set it up
print_success "Agent virtual environment ready"

# Create .env if not exists
if [ ! -f ".env" ]; then
    cp .env.example .env
    print_success ".env created - EDIT IT BEFORE RUNNING!"
fi

cd ..

# 3. Docker option
echo ""
print_step "Option: Run with Docker Compose"
echo "docker-compose up -d"
echo ""

# 4. Instructions
echo "=========================================="
echo "📋 NEXT STEPS:"
echo "=========================================="
echo ""
echo "1. Configure Backend:"
echo "   cd backend"
echo "   nano .env  # Edit DATABASE_URL, SECRET_KEY, etc."
echo ""
echo "2. Start Backend:"
echo "   source venv/bin/activate"
echo "   uvicorn app.main:app --host 0.0.0.0 --port 8000"
echo ""
echo "3. Get JWT Token:"
echo "   curl -X POST http://localhost:8000/users/register \\"
echo "     -H 'Content-Type: application/json' \\"
echo "     -d '{\"email\": \"user@example.com\", \"password\": \"pass123\"}'"
echo ""
echo "4. Configure & Start Agent:"
echo "   cd agent"
echo "   source venv/bin/activate"
echo "   nano .env  # Add ACCESS_TOKEN from step 3"
echo "   python main.py"
echo ""
echo "5. Test Device Control:"
echo "   curl -X POST http://localhost:8000/devices/1/on"
echo ""
echo "=========================================="
echo "📚 Documentation:"
echo "   - PHASE3.md - Complete architecture"
echo "   - GETTING_STARTED.md - Full system guide"
echo "   - backend/.env.example - Backend config"
echo "   - agent/README.md - Agent documentation"
echo ""
print_success "Setup complete!"
