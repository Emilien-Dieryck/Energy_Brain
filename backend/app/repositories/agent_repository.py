from app.models.agent import Agent


class AgentRepository:
    """Repository for Agent database operations."""

    def __init__(self, db):
        self.db = db

    def create(self, user_id: int, name: str, mac_address: str):
        """Create a new agent."""
        agent = Agent(user_id=user_id, name=name, mac_address=mac_address)
        self.db.add(agent)
        self.db.commit()
        self.db.refresh(agent)
        return agent

    def get_by_id(self, agent_id: int):
        """Get agent by ID."""
        return self.db.get(Agent, agent_id)

    def get_by_mac_address(self, mac_address: str):
        """Get agent by MAC address."""
        return (
            self.db.query(Agent)
            .filter(Agent.mac_address == mac_address)
            .first()
        )

    def get_all_by_user(self, user_id: int):
        """Get all agents for a user."""
        return self.db.query(Agent).filter(Agent.user_id == user_id).all()

    def get_active_by_user(self, user_id: int):
        """Get all active agents for a user."""
        return (
            self.db.query(Agent)
            .filter(Agent.user_id == user_id, Agent.is_active == True)
            .all()
        )

    def update_active_status(self, agent_id: int, is_active: bool):
        """Update agent active status."""
        agent = self.get_by_id(agent_id)
        if agent:
            agent.is_active = is_active
            self.db.commit()
            self.db.refresh(agent)
        return agent

    def delete(self, agent_id: int):
        """Delete an agent."""
        agent = self.get_by_id(agent_id)
        if agent:
            self.db.delete(agent)
            self.db.commit()
        return agent
