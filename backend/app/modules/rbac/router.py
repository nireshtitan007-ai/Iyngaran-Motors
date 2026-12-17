from fastapi import APIRouter, Depends, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.rbac.schemas import (
    MemberCreateRequest,
    MemberOut,
    MemberUpdateRequest,
    RoleOut,
    RolePermissionsUpdate,
)
from app.modules.rbac.service import RBACService

router = APIRouter(prefix="/rbac", tags=["RBAC & Team"])


@router.get("/roles", response_model=list[RoleOut])
async def list_roles(
    ctx: TenantContext = Depends(require_permission("team:read")),
) -> list[dict]:
    service = RBACService(get_database())
    return await service.list_roles(ctx)


@router.patch("/roles/{role_id}", response_model=RoleOut)
async def update_role_permissions(
    role_id: str,
    payload: RolePermissionsUpdate,
    ctx: TenantContext = Depends(require_permission("roles:manage")),
) -> dict:
    service = RBACService(get_database())
    return await service.update_role_permissions(ctx, role_id, payload)


@router.get("/members", response_model=list[MemberOut])
async def list_members(
    ctx: TenantContext = Depends(require_permission("team:read")),
) -> list[dict]:
    service = RBACService(get_database())
    return await service.list_members(ctx)


@router.post("/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
async def add_member(
    payload: MemberCreateRequest,
    ctx: TenantContext = Depends(require_permission("team:manage")),
) -> dict:
    service = RBACService(get_database())
    return await service.add_member(ctx, payload)


@router.patch("/members/{membership_id}", response_model=MemberOut)
async def update_member(
    membership_id: str,
    payload: MemberUpdateRequest,
    ctx: TenantContext = Depends(require_permission("team:manage")),
) -> dict:
    service = RBACService(get_database())
    return await service.update_member(ctx, membership_id, payload)
