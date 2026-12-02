"""Authentication, preferences, and Admin user-management routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import (
    VALID_ROLES,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/api", tags=["auth-rbac"])


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=4, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    role: str = "student"  # Self-registration defaults to student; admin can promote or create teachers.


class LoginRequest(BaseModel):
    email: str
    password: str


class PreferencesUpdate(BaseModel):
    preferred_language: str | None = None
    preferred_theme: str | None = Field(default=None, pattern="^(normal|dark)$")
    preferred_layout: str | None = Field(default=None, pattern="^(split|full)$")
    preferred_voice_id: str | None = None


class AdminCreateUserRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=4, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    role: str = Field(pattern="^(student|teacher|admin)$")


class AdminRoleUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(student|teacher|admin)$")
    is_active: bool | None = None


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
        "preferred_language": user.preferred_language,
        "preferred_theme": user.preferred_theme,
        "preferred_layout": user.preferred_layout,
        "preferred_voice_id": user.preferred_voice_id,
    }


@router.post("/auth/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    role = payload.role.lower().strip()
    if role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail="Invalid role")
    # Self-registration allows student accounts; elevated roles require an existing admin unless bootstrapping first user.
    existing_count = db.scalar(select(User.id).limit(1))
    if role != "student" and existing_count is not None:
        raise HTTPException(status_code=403, detail="Only admins can register teacher or admin accounts")

    email_norm = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email_norm)):
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": _serialize_user(user)}


@router.post("/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> dict:
    email_norm = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email_norm))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is deactivated")
    return {"access_token": create_access_token(user), "token_type": "bearer", "user": _serialize_user(user)}


@router.get("/auth/me")
def me(current_user: User = Depends(get_current_user)) -> dict:
    return _serialize_user(current_user)


@router.patch("/auth/preferences")
def update_preferences(
    payload: PreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.preferred_language is not None:
        current_user.preferred_language = payload.preferred_language.strip()
    if payload.preferred_theme is not None:
        current_user.preferred_theme = payload.preferred_theme
    if payload.preferred_layout is not None:
        current_user.preferred_layout = payload.preferred_layout
    if payload.preferred_voice_id is not None:
        current_user.preferred_voice_id = payload.preferred_voice_id
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.get("/admin/users")
def list_users(
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> list[dict]:
    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    return [_serialize_user(u) for u in users]


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
def admin_create_user(
    payload: AdminCreateUserRequest,
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    email_norm = payload.email.lower().strip()
    if db.scalar(select(User).where(User.email == email_norm)):
        raise HTTPException(status_code=409, detail="Email already registered")
    user = User(
        name=payload.name.strip(),
        email=email_norm,
        password_hash=hash_password(payload.password),
        role=payload.role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _serialize_user(user)


@router.patch("/admin/users/{user_id}")
def admin_update_user(
    user_id: str,
    payload: AdminRoleUpdate,
    _: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
) -> dict:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    return _serialize_user(user)
