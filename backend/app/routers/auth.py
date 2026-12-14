from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models import User
from app.schemas import LoginRequest, LoginResponse, UserRead
from app.seed import hash_password

router = APIRouter(prefix="/auth", tags=["auth"])


def _issue_demo_token(user: User) -> str:
    return f"demo-token:{user.username}:{user.role}"


async def get_current_user(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve current user from bearer token or default demo employee."""
    username = "agent"
    if authorization and authorization.startswith("Bearer demo-token:"):
        parts = authorization.removeprefix("Bearer ").split(":")
        if len(parts) >= 2 and parts[1]:
            username = parts[1]
    user = (
        await db.execute(select(User).where(User.username == username))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return user


@router.post("/login", response_model=LoginResponse)
async def login(payload: LoginRequest, db: AsyncSession = Depends(get_db)) -> LoginResponse:
    user = (
        await db.execute(select(User).where(User.username == payload.username))
    ).scalar_one_or_none()
    if user is None or user.password_hash != hash_password(payload.password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    return LoginResponse(
        access_token=_issue_demo_token(user),
        user=UserRead.model_validate(user),
    )


@router.get("/me", response_model=UserRead)
async def read_me(current_user: User = Depends(get_current_user)) -> UserRead:
    return UserRead.model_validate(current_user)
