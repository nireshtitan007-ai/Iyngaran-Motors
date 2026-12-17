from fastapi import APIRouter, Depends, status

from app.core.database import get_database
from app.core.dependencies import (
    AuthenticatedUser,
    TenantContext,
    get_current_user,
    require_permission,
)
from app.modules.businesses.schemas import (
    BranchCreateRequest,
    BranchOut,
    BranchUpdateRequest,
    BusinessOnboardRequest,
    BusinessOut,
    BusinessUpdateRequest,
    OnboardResponse,
)
from app.modules.businesses.service import BusinessService

businesses_router = APIRouter(prefix="/businesses", tags=["Businesses & Onboarding"])
branches_router = APIRouter(prefix="/branches", tags=["Branches"])


@businesses_router.post("", response_model=OnboardResponse, status_code=status.HTTP_201_CREATED)
async def onboard_business(
    payload: BusinessOnboardRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict:
    service = BusinessService(get_database())
    return await service.onboard_business(user, payload)


@businesses_router.get("/current", response_model=BusinessOut)
async def get_current_business(
    ctx: TenantContext = Depends(require_permission("business:read")),
) -> dict:
    service = BusinessService(get_database())
    return await service.get_current_business(ctx)


@businesses_router.patch("/current", response_model=BusinessOut)
async def update_current_business(
    payload: BusinessUpdateRequest,
    ctx: TenantContext = Depends(require_permission("business:manage")),
) -> dict:
    service = BusinessService(get_database())
    return await service.update_current_business(ctx, payload)


@branches_router.get("", response_model=list[BranchOut])
async def list_branches(
    ctx: TenantContext = Depends(require_permission("branches:read")),
) -> list[dict]:
    service = BusinessService(get_database())
    return await service.list_branches(ctx)


@branches_router.post("", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
async def create_branch(
    payload: BranchCreateRequest,
    ctx: TenantContext = Depends(require_permission("branches:manage")),
) -> dict:
    service = BusinessService(get_database())
    return await service.create_branch(ctx, payload)


@branches_router.patch("/{branch_id}", response_model=BranchOut)
async def update_branch(
    branch_id: str,
    payload: BranchUpdateRequest,
    ctx: TenantContext = Depends(require_permission("branches:manage")),
) -> dict:
    service = BusinessService(get_database())
    return await service.update_branch(ctx, branch_id, payload)
