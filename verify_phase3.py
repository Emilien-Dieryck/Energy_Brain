#!/usr/bin/env python3
"""
Quick verification script to test Phase 3 components.
Run this after installation to verify everything is working.
"""

import sys
import os

def check_file_exists(path):
    """Check if a file exists."""
    exists = os.path.exists(path)
    status = "✅" if exists else "❌"
    print(f"{status} {path}")
    return exists

def main():
    base = os.path.dirname(os.path.abspath(__file__))
    
    print("\n" + "="*60)
    print("PHASE 3: COMPONENT VERIFICATION")
    print("="*60)
    
    all_ok = True
    
    # Backend components
    print("\n📦 BACKEND COMPONENTS:")
    backend_files = [
        "app/models/agent.py",
        "app/agents/__init__.py",
        "app/agents/websocket_manager.py",
        "app/agents/agent_service.py",
        "app/agents/schemas.py",
        "app/api/agent_routes.py",
        "app/repositories/agent_repository.py",
        "alembic/versions/0002_add_agents_table.py",
    ]
    
    for file in backend_files:
        path = os.path.join(base, "backend", file)
        if not check_file_exists(path):
            all_ok = False
    
    # Agent components
    print("\n🤖 AGENT COMPONENTS:")
    agent_files = [
        "config.py",
        "websocket_client.py",
        "device_controller.py",
        "main.py",
        "requirements.txt",
        ".env.example",
        "README.md",
    ]
    
    for file in agent_files:
        path = os.path.join(base, "agent", file)
        if not check_file_exists(path):
            all_ok = False
    
    # Documentation
    print("\n📚 DOCUMENTATION:")
    docs = [
        "PHASE3.md"
    ]
    
    for doc in docs:
        path = os.path.join(base, doc)
        if not check_file_exists(path):
            all_ok = False
    
    print("\n" + "="*60)
    
    if all_ok:
        print("✅ ALL COMPONENTS PRESENT - READY FOR TESTING")
    else:
        print("❌ SOME COMPONENTS MISSING")
        sys.exit(1)
    
    print("="*60)
    
    # Print next steps
    print("\n🚀 NEXT STEPS:")
    print("1. Backend setup:")
    print("   cd backend")
    print("   pip install -r requirements.txt")
    print("   alembic upgrade head")
    print("   uvicorn app.main:app --host 0.0.0.0 --port 8000")
    print("")
    print("2. Agent setup:")
    print("   cd agent")
    print("   pip install -r requirements.txt")
    print("   cp .env.example .env")
    print("   # Edit .env with your backend URL and JWT token")
    print("   python main.py")
    print("\n" + "="*60)

if __name__ == "__main__":
    main()
