from datetime import datetime, timezone
from app.models.refresh_token import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db):
        self.db = db

    def create(self, token: str, user_id: int, expires_at: datetime):
        refresh_token = RefreshToken(
            token=token,
            user_id=user_id,
            expires_at=expires_at,
            revoked=False,
        )
        self.db.add(refresh_token)
        self.db.commit()
        self.db.refresh(refresh_token)
        return refresh_token

    def get_active_by_token(self, token: str):
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        return (
            self.db.query(RefreshToken)
            .filter(
                RefreshToken.token == token,
                RefreshToken.revoked.is_(False),
                RefreshToken.expires_at > now,
            )
            .first()
        )

    def revoke(self, token_record: RefreshToken):
        token_record.revoked = True
        self.db.commit()

    def revoke_by_token(self, token: str):
        token_record = self.db.query(RefreshToken).filter(RefreshToken.token == token).first()
        if token_record is None:
            return False

        token_record.revoked = True
        self.db.commit()
        return True
