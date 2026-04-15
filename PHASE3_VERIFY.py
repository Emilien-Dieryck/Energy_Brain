#!/usr/bin/env python3
"""
PHASE 3 COMPLETION VERIFICATION
Checks all required files are in place
"""

import os
import sys
from pathlib import Path

def check_file(path, description=""):
    """Check if file exists"""
    exists = os.path.exists(path)
    status = "✅" if exists else "❌"
    print(f"{status} {path}")
    if not exists and description:
        print(f"   -> {description}")
    return exists

def main():
    base = Path(__file__).parent
    backend = base / "backend"
    agent = base / "agent"
    
    print("\n" + "="*70)
    print("PHASE 3 IMPLEMENTATION VERIFICATION")
    print("="*70 + "\n")
    
    all_ok = True
    
    # Backend model
    print("📦 BACKEND MODELS:")
    all_ok &= check_file(backend / "app" / "models" / "agent.py", "Agent entity")
    print()
    
    # Backend agents module
    print("🔌 BACKEND WEBSOCKET (app/agents/):")
    all_ok &= check_file(backend / "app" / "agents" / "__init__.py")
    all_ok &= check_file(backend / "app" / "agents" / "websocket_manager.py", "Connection registry")
    all_ok &= check_file(backend / "app" / "agents" / "agent_service.py", "Business logic")
    all_ok &= check_file(backend / "app" / "agents" / "schemas.py", "Message validation")
    print()
    
    # Backend API
    print("🛣️  BACKEND API:")
    all_ok &= check_file(backend / "app" / "api" / "agent_routes.py", "WebSocket endpoint")
    print()
    
    # Backend repositories
    print("💾 BACKEND REPOSITORIES:")
    all_ok &= check_file(backend / "app" / "repositories" / "agent_repository.py", "DB access")
    print()
    
    # Backend main
    print("⚙️  BACKEND MAIN:")
    all_ok &= check_file(backend / "app" / "main.py", "Routes registration")
    all_ok &= check_file(backend / "app" / "api" / "device_routes.py", "Device routing (updated)")
    print()
    
    # Backend database
    print("🗄️ BACKEND DATABASE:")
    all_ok &= check_file(backend / "alembic" / "versions" / "0002_add_agents_table.py", "Migration")
    print()
    
    # Backend config
    print("⚙️ BACKEND CONFIGURATION:")
    all_ok &= check_file(backend / "requirements.txt", "Dependencies (updated)")
    all_ok &= check_file(backend / ".env.example", "Config template")
    print()
    
    # Agent files
    print("🤖 AGENT COMPONENTS:")
    all_ok &= check_file(agent / "config.py", "Configuration manager")
    all_ok &= check_file(agent / "websocket_client.py", "WebSocket client")
    all_ok &= check_file(agent / "device_controller.py", "Device management")
    all_ok &= check_file(agent / "main.py", "Main orchestrator")
    print()
    
    # Agent config
    print("⚙️ AGENT CONFIGURATION:")
    all_ok &= check_file(agent / "requirements.txt", "Dependencies")
    all_ok &= check_file(agent / ".env.example", "Config template")
    all_ok &= check_file(agent / "README.md", "Agent documentation")
    print()
    
    # Documentation
    print("📚 DOCUMENTATION:")
    all_ok &= check_file(base / "PHASE3.md", "Complete technical reference")
    all_ok &= check_file(base / "PHASE3_SUMMARY.md", "Quick summary")
    all_ok &= check_file(base / "GETTING_STARTED.md", "Complete system guide")
    print()
    
    # Root config
    print("🐳 DEPLOYMENT:")
    all_ok &= check_file(base / "docker-compose.yml", "Full stack Docker")
    all_ok &= check_file(base / "quickstart.sh", "Setup script")
    all_ok &= check_file(base / "verify_phase3.py", "Verification script")
    print()
    
    # Summary
    print("="*70)
    if all_ok:
        print("✅ ALL COMPONENTS PRESENT - PHASE 3 COMPLETE")
        print("\n🚀 NEXT STEPS:")
        print("1. cd backend")
        print("2. pip install -r requirements.txt")
        print("3. alembic upgrade head")
        print("4. cp .env.example .env  (and edit SECRET_KEY, DATABASE_URL)")
        print("5. uvicorn app.main:app --host 0.0.0.0 --port 8000")
        print("")
        print("6. In another terminal:")
        print("   cd agent")
        print("   pip install -r requirements.txt")
        print("   cp .env.example .env  (and edit ACCESS_TOKEN, BACKEND_WS_URL)")
        print("   python main.py")
        return 0
    else:
        print("❌ SOME FILES ARE MISSING")
        print("Please check the errors above")
        return 1

if __name__ == "__main__":
    sys.exit(main())
