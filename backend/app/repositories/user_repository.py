from app.models import User

class UserRepository:
    def __init__(self, db):
        self.db = db

    def create(self, email, hashed_password):
        user = User(email=email, password=hashed_password)
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def get_all(self):
        return self.db.query(User).all()

    def get_by_email(self, email):
        return self.db.query(User).filter(User.email == email).first()

    def get_by_id(self, user_id):
        return self.db.get(User, user_id)