import secrets
import string
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import hash_password, require_admin
from ..database import get_db
from ..models import User
from ..schemas import (
    AdminCreateUserIn,
    AdminResetPasswordIn,
    AdminUpdateUserIn,
    UserOut,
)
from ..services import password_reset

router = APIRouter(prefix="/admin", tags=["admin"])


def _random_password(length: int = 12) -> str:
    special = "!@#$%&*"
    pool = string.ascii_letters + string.digits + special
    chars = [
        secrets.choice(string.ascii_uppercase),
        secrets.choice(string.ascii_lowercase),
        secrets.choice(string.digits),
        secrets.choice(special),
    ]
    while len(chars) < max(8, length):
        chars.append(secrets.choice(pool))
    secrets.SystemRandom().shuffle(chars)
    return "".join(chars)


def _admin_count(db: Session) -> int:
    return db.query(User).filter(User.role == "admin", User.status == "Active").count()


@router.get("/users", response_model=list[UserOut])
def list_users(
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(None, description="Search name or email"),
    role: str | None = Query(None),
    status: str | None = Query(None),
):
    query = db.query(User)
    if q:
        term = f"%{q.strip().lower()}%"
        query = query.filter(
            or_(User.email.ilike(term), User.name.ilike(term))
        )
    if role and role != "all":
        query = query.filter(User.role == role)
    if status and status != "all":
        query = query.filter(User.status == status)
    users = query.order_by(User.created_at.desc()).all()
    return [
        UserOut(id=u.id, name=u.name, email=u.email, role=u.role, status=u.status)
        for u in users
    ]


@router.post("/users", response_model=UserOut)
def create_user(
    body: AdminCreateUserIn,
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    email = body.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(400, "Email already registered")
    user = User(
        id=str(uuid.uuid4()),
        name=body.name.strip(),
        email=email,
        hashed_password=hash_password(body.password),
        role=body.role,
        status=body.status,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, name=user.name, email=user.email, role=user.role, status=user.status)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    body: AdminUpdateUserIn,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if body.role is not None and body.role != "admin" and user.role == "admin":
        if _admin_count(db) <= 1:
            raise HTTPException(400, "Cannot remove the only active administrator")
    if body.status == "Inactive" and user.id == admin.id:
        raise HTTPException(400, "You cannot deactivate your own account")
    if body.status == "Inactive" and user.role == "admin" and _admin_count(db) <= 1:
        raise HTTPException(400, "Cannot deactivate the only active administrator")
    if body.name is not None:
        user.name = body.name.strip()
    if body.role is not None:
        user.role = body.role
    if body.status is not None:
        user.status = body.status
    db.commit()
    db.refresh(user)
    return UserOut(id=user.id, name=user.name, email=user.email, role=user.role, status=user.status)


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    admin: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if user.id == admin.id:
        raise HTTPException(400, "You cannot delete your own account")
    if user.role == "admin" and _admin_count(db) <= 1:
        raise HTTPException(400, "Cannot delete the only active administrator")
    db.delete(user)
    db.commit()
    return {"deleted": True}


@router.post("/users/{user_id}/reset-password")
def admin_reset_password(
    user_id: str,
    body: AdminResetPasswordIn,
    _: Annotated[User, Depends(require_admin)],
    db: Annotated[Session, Depends(get_db)],
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(404, "User not found")
    if body.issue_reset_link:
        token = password_reset.create_reset_token(db, user=user)
        return {
            "mode": "link",
            "resetPath": f"/reset-password?token={token}",
            "expiresInHours": 2,
        }
    new_pw = body.password or _random_password()
    user.hashed_password = hash_password(new_pw)
    db.commit()
    return {"mode": "password", "temporaryPassword": new_pw}