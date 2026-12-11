from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.auth import RefreshToken


class RefreshTokenRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, token_record: RefreshToken) -> RefreshToken:
        self.db.add(token_record)
        self.db.flush()
        return token_record

    def get_by_jti(self, jti: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.jti == jti)
        return self.db.execute(stmt).scalar_one_or_none()

    def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        return self.db.execute(stmt).scalar_one_or_none()

    def claim_active_token(self, jti: str, token_hash: str, now: datetime) -> int:
        """
        数据库级原子抢占旧 Refresh Token：
        UPDATE refresh_tokens SET revoked_at = :now
        WHERE jti = :jti AND token_hash = :hash AND revoked_at IS NULL AND expires_at > :now
        仅当 rowcount == 1 时才获得消费权，杜绝并发刷新产生多个有效会话。
        """
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.jti == jti,
                RefreshToken.token_hash == token_hash,
                RefreshToken.revoked_at.is_(None),
                RefreshToken.expires_at > now,
            )
            .values(revoked_at=now)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def set_replaced_by(self, jti: str, new_jti: str) -> int:
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.jti == jti)
            .values(replaced_by_jti=new_jti)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def revoke_family(self, family_id: str, revoked_at: datetime | None = None) -> int:
        now = revoked_at or datetime.now(timezone.utc)
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)

    def revoke_all_for_user(self, user_id: int, revoked_at: datetime | None = None) -> int:
        now = revoked_at or datetime.now(timezone.utc)
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=now)
            .execution_options(synchronize_session=False)
        )
        result = self.db.execute(stmt)
        return int(result.rowcount or 0)
