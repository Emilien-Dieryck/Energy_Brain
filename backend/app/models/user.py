from enum import Enum
from sqlalchemy import Column, Integer, String
from app.db.database import Base


class UserRole(str, Enum):
    """Rôles utilisateur pour contrôle d'accès"""
    NORMAL = "normal"      # Utilisateur régulier via app mobile
    SYSTEM = "system"      # User système pour agents (lecture/auth seule)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True)
    password = Column(String)
    role = Column(String, default=UserRole.NORMAL.value)  # Par défaut NORMAL