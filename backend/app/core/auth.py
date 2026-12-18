import logging
import uuid
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)
VALID_ROLES = {"MERCHANT", "CONSUMER", "ADMIN"}


@lru_cache(maxsize=8)
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url, timeout=5, cache_jwk_set=True, lifespan=300)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str | None = None
    dev_role: str | None = None


def _decode_supabase_token(token: str, settings: Settings) -> dict[str, Any]:
    issuer = f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None
    if settings.supabase_jwt_secret:
        return jwt.decode(
            token,
            settings.supabase_jwt_secret,
            algorithms=["HS256"],
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "sub"]},
        )
    if not settings.supabase_url:
        raise InvalidTokenError("Supabase URL is not configured")
    jwks_client = _jwks_client(f"{issuer}/.well-known/jwks.json")
    signing_key = jwks_client.get_signing_key_from_jwt(token)
    return jwt.decode(
        token,
        signing_key.key,
        algorithms=["ES256", "RS256"],
        audience="authenticated",
        issuer=issuer,
        options={"require": ["exp", "sub"]},
    )


def verify_access_token(token: str, settings: Settings) -> AuthenticatedUser:
    if (
        settings.dev_auth_enabled
        and settings.app_env.lower() == "development"
        and token.startswith("dev:")
    ):
        raw = token.removeprefix("dev:")
        dev_role: str | None = None
        if ":" in raw:
            role_part, uuid_part = raw.split(":", 1)
            candidate_role = role_part.upper()
            if candidate_role not in VALID_ROLES:
                raise InvalidTokenError("Invalid local development role")
            dev_role = candidate_role
            raw = uuid_part
        try:
            return AuthenticatedUser(id=uuid.UUID(raw), dev_role=dev_role)
        except ValueError as exc:
            raise InvalidTokenError("Malformed local development token") from exc

    claims = _decode_supabase_token(token, settings)
    try:
        user_id = uuid.UUID(claims["sub"])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidTokenError("Token subject must be a UUID") from exc
    email = claims.get("email")
    return AuthenticatedUser(id=user_id, email=email if isinstance(email, str) else None)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthenticatedUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Bearer token required"
        )
    try:
        return verify_access_token(credentials.credentials, get_settings())
    except (InvalidTokenError, jwt.PyJWKClientError, OSError) as exc:
        logger.info("Rejected invalid or expired access token: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired access token"
        ) from exc


def resolve_user_role(
    db: Session, user: AuthenticatedUser, settings: Settings | None = None
) -> str | None:
    from app.models.merchant import Merchant
    from app.models.platform import ConsumerProfile, UserRole

    cfg = settings or get_settings()
    if str(user.id).lower() in cfg.admin_user_id_set:
        return "ADMIN"
    role_row = db.scalar(select(UserRole).where(UserRole.auth_user_id == user.id))
    if role_row is not None:
        return role_row.role
    if db.scalar(select(Merchant.id).where(Merchant.auth_user_id == user.id)) is not None:
        return "MERCHANT"
    if db.scalar(select(ConsumerProfile.id).where(ConsumerProfile.auth_user_id == user.id)) is not None:
        return "CONSUMER"
    if user.dev_role in VALID_ROLES:
        return user.dev_role
    return None


def require_role(*allowed_roles: str):
    allowed = {r.upper() for r in allowed_roles}

    def _dependency(
        user: AuthenticatedUser = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> AuthenticatedUser:
        role = resolve_user_role(db, user)
        if role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to access this portal.",
            )
        return user

    return _dependency
