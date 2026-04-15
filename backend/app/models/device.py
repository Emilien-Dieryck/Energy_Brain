from sqlalchemy import Column, Integer, String, ForeignKey
from app.db.database import Base

class Device(Base):
    __tablename__ = "devices"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String)
    ip = Column(String)
    user_id = Column(Integer, ForeignKey("users.id"))