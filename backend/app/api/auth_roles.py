from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import AuthenticatedUser, get_current_user, resolve_user_role
from app.core.database import get_db
from app.models.merchant import Merchant
from app.models.platform import ConsumerProfile, PlatformAuditLog, UserRole

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


class AuthMeResponse(BaseModel):
    user_id: UUID
    email: str | None = None
    role: str
    has_merchant_profile: bool
    has_consumer_profile: bool


class RoleAssignmentRequest(BaseModel):
    role: str = Field(..., min_length=3, max_length=16)


@router.get("/me", response_model=AuthMeResponse)
def read_auth_me(
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    role = resolve_user_role(db, user) or "MERCHANT"
    has_merchant = (
        db.scalar(select(Merchant.id).where(Merchant.auth_user_id == user.id)) is not None
    )
    has_consumer = (
        db.scalar(select(ConsumerProfile.id).where(ConsumerProfile.auth_user_id == user.id))
        is not None
    )
    return AuthMeResponse(
        user_id=user.id,
        email=user.email,
        role=role,
        has_merchant_profile=has_merchant,
        has_consumer_profile=has_consumer,
    )


@router.post("/role", response_model=AuthMeResponse)
def assign_self_role(
    payload: RoleAssignmentRequest,
    user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AuthMeResponse:
    requested = payload.role.strip().upper()
    if requested == "ADMIN":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin accounts cannot be created through public registration.",
        )
    if requested not in {"MERCHANT", "CONSUMER"}:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Role must be MERCHANT or CONSUMER.",
        )

    existing = resolve_user_role(db, user)
    if existing is not None and existing != requested:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account is already registered with role {existing}.",
        )

    row = db.scalar(select(UserRole).where(UserRole.auth_user_id == user.id))
    if row is None:
        row = UserRole(auth_user_id=user.id, role=requested)
        db.add(row)
        db.add(
            PlatformAuditLog(
                actor_auth_user_id=user.id,
                actor_role=requested,
                action="auth.role_assigned",
                entity_type="user_role",
                entity_id=user.id,
                details={"role": requested},
            )
        )
        db.commit()

    return read_auth_me(user=user, db=db)
