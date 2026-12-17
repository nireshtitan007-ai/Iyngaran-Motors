from dataclasses import dataclass, field
from typing import Any, Callable

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.database import get_database
from app.core.exceptions import AuthenticationError, PermissionDeniedError
from app.core.security import decode_access_token
from app.shared.bson_types import to_object_id

_bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(slots=True)
class AuthenticatedUser:
    user_id: str
    email: str
    full_name: str
    is_platform_super_admin: bool


@dataclass(slots=True)
class TenantContext:
    user_id: str
    email: str
    full_name: str
    is_platform_super_admin: bool
    business_id: str
    membership_id: str
    role_key: str
    permissions: set[str] = field(default_factory=set)
    allowed_branch_ids: list[str] = field(default_factory=list)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> AuthenticatedUser:
    if credentials is None or not credentials.credentials:
        raise AuthenticationError("Missing authentication credentials")

    payload = decode_access_token(credentials.credentials)
    user_id = payload["sub"]

    db = get_database()
    user_doc = await db["users"].find_one({"_id": to_object_id(user_id)})
    if not user_doc:
        raise AuthenticationError("User account not found")
    if user_doc.get("status") != "active":
        raise AuthenticationError("User account is suspended or inactive")

    return AuthenticatedUser(
        user_id=str(user_doc["_id"]),
        email=user_doc["email"],
        full_name=user_doc["full_name"],
        is_platform_super_admin=bool(user_doc.get("is_platform_super_admin", False)),
    )


async def get_tenant_context(
    user: AuthenticatedUser = Depends(get_current_user),
    x_business_id: str | None = Header(default=None, alias="X-Business-Id"),
) -> TenantContext:
    """
    Resolve verified multi-tenant access strictly from authenticated user + active membership.
    Never trusts client-supplied business_id in request body/query without verifying membership.
    """
    if not x_business_id:
        raise PermissionDeniedError(
            "X-Business-Id header is required for tenant-scoped operations",
            code="missing_tenant_header",
        )

    try:
        business_oid = to_object_id(x_business_id)
    except ValueError as exc:
        raise PermissionDeniedError("Invalid X-Business-Id format", code="invalid_tenant_id") from exc

    db = get_database()
    business_doc = await db["businesses"].find_one({"_id": business_oid})
    if not business_doc or business_doc.get("status") != "active":
        raise PermissionDeniedError("Business not found or inactive", code="tenant_unavailable")

    membership_doc = await db["memberships"].find_one(
        {
            "user_id": to_object_id(user.user_id),
            "business_id": business_oid,
            "status": "active",
        }
    )
    if not membership_doc:
        raise PermissionDeniedError(
            "You do not have active membership in this business",
            code="tenant_access_denied",
        )

    role_doc = await db["roles"].find_one(
        {
            "_id": membership_doc["role_id"],
            "business_id": business_oid,
        }
    )
    if not role_doc:
        raise PermissionDeniedError("Assigned role definition is missing", code="role_missing")

    base_perms = set(role_doc.get("permissions", []))
    overrides: dict[str, Any] = membership_doc.get("permission_overrides", {})
    grants = set(overrides.get("grant", []))
    revokes = set(overrides.get("revoke", []))
    effective_perms = (base_perms | grants) - revokes

    branch_ids = [str(bid) for bid in membership_doc.get("branch_ids", [])]

    return TenantContext(
        user_id=user.user_id,
        email=user.email,
        full_name=user.full_name,
        is_platform_super_admin=user.is_platform_super_admin,
        business_id=str(business_oid),
        membership_id=str(membership_doc["_id"]),
        role_key=role_doc["key"],
        permissions=effective_perms,
        allowed_branch_ids=branch_ids,
    )


def require_permission(permission: str) -> Callable[..., TenantContext]:
    async def _dependency(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if permission not in ctx.permissions:
            raise PermissionDeniedError(
                f"Missing required permission: {permission}",
                code="permission_denied",
            )
        return ctx

    return _dependency


def require_super_admin(user: AuthenticatedUser = Depends(get_current_user)) -> AuthenticatedUser:
    if not user.is_platform_super_admin:
        raise PermissionDeniedError(
            "Platform Super Admin privileges required",
            code="super_admin_required",
        )
    return user
