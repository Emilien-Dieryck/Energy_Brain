from sqlalchemy import Column, Integer, Float, Boolean, DateTime, ForeignKey
from datetime import datetime
from app.db.database import Base

class DeviceData(Base):
    __tablename__ = "device_data"

    id = Column(Integer, primary_key=True, index=True)
    device_id = Column(Integer, ForeignKey("devices.id"))
    power = Column(Float)
    status = Column(Boolean)
    timestamp = Column(DateTime, default=datetime.utcnow)