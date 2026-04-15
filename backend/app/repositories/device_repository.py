from app.models import Device

class DeviceRepository:
    def __init__(self, db):
        self.db = db

    def create(self, name, ip, user_id):
        device = Device(name=name, ip=ip, user_id=user_id)
        self.db.add(device)
        self.db.commit()
        self.db.refresh(device)
        return device

    def get_all_by_user(self, user_id):
        return self.db.query(Device).filter(Device.user_id == user_id).all()

    def get_by_id(self, device_id):
        return self.db.get(Device, device_id)

    def get_by_id_and_user(self, device_id, user_id):
        return (
            self.db.query(Device)
            .filter(Device.id == device_id, Device.user_id == user_id)
            .first()
        )