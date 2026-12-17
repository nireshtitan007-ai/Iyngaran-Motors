from fastapi import APIRouter, Depends, Query

from app.core.database import get_database
from app.core.dependencies import TenantContext, require_permission
from app.modules.audit.service import AuditLogOut, AuditRepository

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogOut])
async def list_audit_logs(
    entity_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: TenantContext = Depends(require_permission("audit:read")),
) -> list[dict]:
    db = get_database()
    repo = AuditRepository(db)
    return await repo.list_logs(
        business_id=ctx.business_id,
        allowed_branch_ids=ctx.allowed_branch_ids or None,
        entity_type=entity_type,
        limit=limit,
    )
