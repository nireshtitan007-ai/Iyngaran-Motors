from fastapi import APIRouter, Depends, Query, status

from app.core.database import get_database
from app.core.dependencies import TenantContext, get_tenant_context, require_permission
from app.core.exceptions import PermissionDeniedError
from app.modules.crm.schemas import (
    CustomerCreateRequest,
    CustomerOut,
    CustomerUpdateRequest,
    InteractionCreateRequest,
    LeadCreateRequest,
    LeadOut,
    LeadUpdateRequest,
)
from app.modules.crm.service import CRMService

router = APIRouter(prefix="/crm", tags=["Customer CRM & Leads"])


def require_crm_read(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    if "crm:read_all" not in ctx.permissions and "crm:read_assigned" not in ctx.permissions:
        raise PermissionDeniedError("Missing CRM read permission")
    return ctx


@router.get("/customers", response_model=list[CustomerOut])
async def list_customers(
    search: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_crm_read),
) -> list[dict]:
    return await CRMService(get_database()).list_customers(ctx, search=search)


@router.post("/customers", response_model=CustomerOut, status_code=status.HTTP_201_CREATED)
async def create_customer(
    payload: CustomerCreateRequest,
    ctx: TenantContext = Depends(require_permission("crm:write")),
) -> dict:
    return await CRMService(get_database()).create_customer(ctx, payload)


@router.patch("/customers/{customer_id}", response_model=CustomerOut)
async def update_customer(
    customer_id: str,
    payload: CustomerUpdateRequest,
    ctx: TenantContext = Depends(require_permission("crm:write")),
) -> dict:
    return await CRMService(get_database()).update_customer(ctx, customer_id, payload)


@router.get("/leads", response_model=list[LeadOut])
async def list_leads(
    lead_status: str | None = Query(default=None),
    ctx: TenantContext = Depends(require_crm_read),
) -> list[dict]:
    return await CRMService(get_database()).list_leads(ctx, lead_status=lead_status)


@router.post("/leads", response_model=LeadOut, status_code=status.HTTP_201_CREATED)
async def create_lead(
    payload: LeadCreateRequest,
    ctx: TenantContext = Depends(require_permission("crm:write")),
) -> dict:
    return await CRMService(get_database()).create_lead(ctx, payload)


@router.patch("/leads/{lead_id}", response_model=LeadOut)
async def update_lead(
    lead_id: str,
    payload: LeadUpdateRequest,
    ctx: TenantContext = Depends(require_permission("crm:write")),
) -> dict:
    return await CRMService(get_database()).update_lead(ctx, lead_id, payload)


@router.post("/leads/{lead_id}/interactions", response_model=LeadOut)
async def add_lead_interaction(
    lead_id: str,
    payload: InteractionCreateRequest,
    ctx: TenantContext = Depends(require_permission("crm:write")),
) -> dict:
    return await CRMService(get_database()).add_interaction(ctx, lead_id, payload)
