import logging
import uuid
from dataclasses import dataclass
from typing import Any

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    id: uuid.UUID
    email: str | None = None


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
    jwks_client = jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=5)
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
        try:
            return AuthenticatedUser(id=uuid.UUID(token.removeprefix("dev:")))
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
