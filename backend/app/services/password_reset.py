"""Password reset tokens (no email — user completes via login reset link)."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from ..models import PasswordResetToken, User

RESET_HOURS = 2


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_reset_token(db: Session, *, user: User) -> str:
    """Invalidate prior unused tokens for this user; return plaintext token once."""
    db.query(PasswordResetToken).filter(
        PasswordResetToken.user_id == user.id,
        PasswordResetToken.used_at.is_(None),
    ).delete(synchronize_session=False)
    raw = secrets.token_urlsafe(32)
    row = PasswordResetToken(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=_hash(raw),
        expires_at=datetime.utcnow() + timedelta(hours=RESET_HOURS),
    )
    db.add(row)
    db.commit()
    return raw


def consume_reset_token(db: Session, *, token: str) -> User | None:
    h = _hash(token.strip())
    row = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == h, PasswordResetToken.used_at.is_(None))
        .first()
    )
    if not row or row.expires_at < datetime.utcnow():
        return None
    user = db.get(User, row.user_id)
    if not user:
        return None
    row.used_at = datetime.utcnow()
    db.commit()
    return user