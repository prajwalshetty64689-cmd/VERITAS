"""Authentication and SaaS workspace onboarding endpoints."""

import re
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from auth.deps import get_current_user
from auth.security import create_access_token, hash_password, verify_password
from database.models import User, Workspace
from database.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from database.session import get_db

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "workspace"
    return f"{base[:48]}-{uuid.uuid4().hex[:6]}"


def _to_user_response(user: User, workspace_name: str) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        workspace_id=user.workspace_id,
        workspace_name=workspace_name,
        created_at=user.created_at,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    ws_name = (payload.workspace_name or f"{payload.full_name.split()[0]}'s Workspace").strip()
    workspace = Workspace(name=ws_name, slug=_slugify(ws_name))
    db.add(workspace)
    db.flush()

    user = User(
        workspace_id=workspace.id,
        email=payload.email.lower(),
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role="admin",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    db.refresh(workspace)

    token = create_access_token(subject=user.id, workspace_id=workspace.id, extra={"email": user.email})
    return TokenResponse(access_token=token, user=_to_user_response(user, workspace.name))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower()).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    workspace = db.query(Workspace).filter(Workspace.id == user.workspace_id).first()
    ws_name = workspace.name if workspace else "Default Workspace"
    token = create_access_token(subject=user.id, workspace_id=user.workspace_id, extra={"email": user.email})
    return TokenResponse(access_token=token, user=_to_user_response(user, ws_name))


@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    workspace = db.query(Workspace).filter(Workspace.id == current_user.workspace_id).first()
    return _to_user_response(current_user, workspace.name if workspace else "Workspace")
