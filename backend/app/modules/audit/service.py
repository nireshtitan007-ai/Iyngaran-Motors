from datetime import datetime
from typing import Any

from pydantic import BaseModel

from app.core.logging import redact_dict
from app.shared.base_repository import TenantScopedRepository
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class AuditLogOut(BaseModel):
    id: str
    business_id: str | None = None
    branch_id: str | None = None
    actor_user_id: str
    actor_role_key: str
    action: str
    entity_type: str
    entity_id: str
    before_summary: dict[str, Any] | None = None
    after_summary: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditRepository(TenantScopedRepository):
    collection_name = "audit_logs"

    async def list_logs(
        self,
        business_id: str,
        allowed_branch_ids: list[str] | None = None,
        entity_type: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        extra: dict[str, Any] = {}
        if entity_type:
            extra["entity_type"] = entity_type
        query = self._scope_filter(
            business_id,
            extra_filter=extra,
            allowed_branch_ids=allowed_branch_ids,
        )
        cursor = self.collection.find(query).sort("created_at", -1).limit(limit)
        return [serialize_doc(doc) for doc in await cursor.to_list(length=limit)]


class AuditService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.repo = AuditRepository(db)

    async def log_event(
        self,
        *,
        business_id: str | None,
        actor_user_id: str,
        actor_role_key: str,
        action: str,
        entity_type: str,
        entity_id: str,
        branch_id: str | None = None,
        before_summary: dict[str, Any] | None = None,
        after_summary: dict[str, Any] | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        session: Any = None,
    ) -> None:
        doc: dict[str, Any] = {
            "business_id": to_object_id(business_id) if business_id else None,
            "branch_id": to_object_id(branch_id) if branch_id else None,
            "actor_user_id": to_object_id(actor_user_id),
            "actor_role_key": actor_role_key,
            "action": action,
            "entity_type": entity_type,
            "entity_id": str(entity_id),
            "before_summary": redact_dict(before_summary) if before_summary else None,
            "after_summary": redact_dict(after_summary) if after_summary else None,
            "ip_address": ip_address,
            "user_agent": (user_agent[:200] if user_agent else None),
            "created_at": utc_now(),
        }
        await self.db["audit_logs"].insert_one(doc, session=session)
