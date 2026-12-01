import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import create_access_token, get_current_user, hash_password, verify_password
from ..database import get_db
from ..models import User
from ..schemas import LoginIn, PasswordResetConfirmIn, PasswordResetRequestIn, RegisterIn, TokenOut, UserOut
from ..services import password_reset

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Annotated[Session, Depends(get_db)]):
    user = db.query(User).filter(User.email == body.email.lower()).first()
    if not user or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if (user.status or "").strip().lower() != "active":
        raise HTTPException(status_code=403, detail="Account is deactivated. Contact an administrator.")
    token = create_access_token(user.id)
    return TokenOut(
        access_token=token,
        user=UserOut(id=user.id, name=user.name, email=user.email, role=user.role, status=user.status),
    )


@router.post("/register", response_model=TokenOut)
def register(body: RegisterIn, db: Annotated[Session, Depends(get_db)]):
    from ..services import runtime_settings as rs

    if not rs.get("registration_open"):
        raise HTTPException(status_code=403, detail="New registrations are closed.")
    email = body.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already registered")
    role = body.role or rs.get("default_registration_role")
    if role not in ("investor", "agent", "admin"):
        role = "investor"
    if role == "admin":
        role = "investor"
    user = User(
        id=str(uuid.uuid4()),
        name=body.name,
        email=email,
        hashed_password=hash_password(body.password),
        role=role,
        status="Active",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id)
    return TokenOut(
        access_token=token,
        user=UserOut(id=user.id, name=user.name, email=user.email, role=user.role, status=user.status),
    )


@router.get("/me", response_model=UserOut)
def me(user: Annotated[User, Depends(get_current_user)]):
    return UserOut(id=user.id, name=user.name, email=user.email, role=user.role, status=user.status)


@router.post("/password-reset/request")
def request_password_reset(body: PasswordResetRequestIn, db: Annotated[Session, Depends(get_db)]):
    """Always returns success message (no email enumeration). Token returned only when user exists (demo: share link manually)."""
    email = body.email.lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or (user.status or "").strip().lower() != "active":
        return {
            "message": "If an account exists for that email, a reset link has been created. Check with your administrator or use the link below.",
            "resetPath": None,
        }
    token = password_reset.create_reset_token(db, user=user)
    return {
        "message": "Reset link created. Use it within 2 hours.",
        "resetPath": f"/reset-password?token={token}",
    }


@router.post("/password-reset/confirm")
def confirm_password_reset(body: PasswordResetConfirmIn, db: Annotated[Session, Depends(get_db)]):
    user = password_reset.consume_reset_token(db, token=body.token)
    if not user:
        raise HTTPException(400, "Invalid or expired reset link")
    user.hashed_password = hash_password(body.password)
    user.status = "Active"
    db.commit()
    return {"message": "Password updated. You can log in now."}
