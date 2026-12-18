"""Backend-only CLI for provisioning ADMIN roles safely with append-only audit logging."""

from __future__ import annotations

import argparse
import json
import sys
import uuid

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.platform import PlatformAuditLog, UserRole


def grant_admin_role(auth_user_id: uuid.UUID, *, operator: str = "cli") -> dict[str, str]:
    with SessionLocal() as db:
        row = db.scalar(select(UserRole).where(UserRole.auth_user_id == auth_user_id))
        previous_role = row.role if row is not None else None
        if row is None:
            db.add(UserRole(auth_user_id=auth_user_id, role="ADMIN"))
        else:
            row.role = "ADMIN"

        db.add(
            PlatformAuditLog(
                actor_auth_user_id=auth_user_id,
                actor_role="ADMIN",
                action="admin.role_provisioned",
                entity_type="user_role",
                entity_id=auth_user_id,
                details={"previous_role": previous_role, "new_role": "ADMIN", "operator": operator},
            )
        )
        db.commit()
    return {"status": "granted", "auth_user_id": str(auth_user_id), "role": "ADMIN"}


def revoke_admin_role(auth_user_id: uuid.UUID, *, fallback_role: str = "MERCHANT") -> dict[str, str]:
    normalized = fallback_role.upper()
    if normalized not in {"MERCHANT", "CONSUMER"}:
        raise ValueError("fallback_role must be MERCHANT or CONSUMER")
    with SessionLocal() as db:
        row = db.scalar(select(UserRole).where(UserRole.auth_user_id == auth_user_id))
        if row is None or row.role != "ADMIN":
            raise ValueError("User does not currently hold the ADMIN role")
        row.role = normalized
        db.add(
            PlatformAuditLog(
                actor_auth_user_id=auth_user_id,
                actor_role="ADMIN",
                action="admin.role_revoked",
                entity_type="user_role",
                entity_id=auth_user_id,
                details={"previous_role": "ADMIN", "new_role": normalized},
            )
        )
        db.commit()
    return {"status": "revoked", "auth_user_id": str(auth_user_id), "role": normalized}


def list_admin_roles() -> list[dict[str, str]]:
    with SessionLocal() as db:
        rows = list(db.scalars(select(UserRole).where(UserRole.role == "ADMIN")))
        return [{"auth_user_id": str(r.auth_user_id), "role": r.role} for r in rows]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Provision or audit ADMIN role assignments")
    sub = parser.add_subparsers(dest="command", required=True)

    p_grant = sub.add_parser("grant", help="Grant ADMIN role to a Supabase auth user UUID")
    p_grant.add_argument("--user-id", required=True, help="Target auth_user_id UUID")
    p_grant.add_argument("--operator", default="cli", help="Operator label for audit log")

    p_revoke = sub.add_parser("revoke", help="Revoke ADMIN role back to MERCHANT or CONSUMER")
    p_revoke.add_argument("--user-id", required=True, help="Target auth_user_id UUID")
    p_revoke.add_argument("--fallback-role", default="MERCHANT", choices=["MERCHANT", "CONSUMER"])

    sub.add_parser("list", help="List database-provisioned ADMIN user IDs")

    args = parser.parse_args(argv)
    try:
        if args.command == "grant":
            print(json.dumps(grant_admin_role(uuid.UUID(args.user_id), operator=args.operator)))
        elif args.command == "revoke":
            print(
                json.dumps(
                    revoke_admin_role(uuid.UUID(args.user_id), fallback_role=args.fallback_role)
                )
            )
        else:
            print(json.dumps({"admins": list_admin_roles()}))
        return 0
    except (ValueError, KeyError) as exc:
        print(json.dumps({"status": "error", "detail": str(exc)}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
