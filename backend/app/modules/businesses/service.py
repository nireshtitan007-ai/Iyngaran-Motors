import re
import secrets
from datetime import timedelta
from typing import Any

from app.core.dependencies import AuthenticatedUser, TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.modules.audit.service import AuditService
from app.modules.businesses.repository import BranchRepository, BusinessRepository
from app.modules.businesses.schemas import (
    BranchCreateRequest,
    BranchUpdateRequest,
    BusinessOnboardRequest,
    BusinessUpdateRequest,
)
from app.modules.rbac.service import RBACService
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return base[:60] or f"dealer-{secrets.token_hex(3)}"


class BusinessService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.biz_repo = BusinessRepository(db)
        self.branch_repo = BranchRepository(db)
        self.rbac = RBACService(db)
        self.audit = AuditService(db)

    async def onboard_business(
        self, user: AuthenticatedUser, payload: BusinessOnboardRequest
    ) -> dict[str, Any]:
        requested_slug = payload.slug.lower() if payload.slug else _slugify(payload.name)
        if await self.biz_repo.find_by_slug(requested_slug):
            if payload.slug:
                raise ConflictError("Business URL slug is already taken", code="slug_exists")
            requested_slug = f"{requested_slug[:50]}-{secrets.token_hex(2)}"

        now = utc_now()
        biz_doc = {
            "name": payload.name.strip(),
            "slug": requested_slug,
            "business_type": payload.business_type,
            "owner_user_id": to_object_id(user.user_id),
            "contact_phone": payload.contact_phone.strip(),
            "contact_email": payload.contact_email.lower(),
            "address": payload.address.model_dump(),
            "gst_number": None,
            "gst_enabled": False,
            "public_catalogue_enabled": False,
            "settings": {
                "default_currency": "INR",
                "reservation_expiry_hours": 48,
                "commission_mode": "percentage",
            },
            "status": "active",
            "created_at": now,
            "updated_at": now,
        }
        created_biz = await self.biz_repo.create_business(biz_doc)
        biz_id = str(created_biz["_id"])

        hq_branch = await self.branch_repo.insert_scoped(
            biz_id,
            {
                "name": payload.hq_branch_name.strip(),
                "code": payload.hq_branch_code.strip().upper(),
                "phone": payload.contact_phone.strip(),
                "address": payload.address.model_dump(),
                "is_headquarters": True,
                "status": "active",
            },
        )

        seeded_roles = await self.rbac.seed_business_roles(biz_id)
        owner_role = seeded_roles["business_owner"]

        await self.db["memberships"].insert_one(
            {
                "business_id": created_biz["_id"],
                "user_id": to_object_id(user.user_id),
                "role_id": owner_role["_id"],
                "role_key": "business_owner",
                "branch_ids": [],
                "permission_overrides": {"grant": [], "revoke": []},
                "status": "active",
                "invited_by": to_object_id(user.user_id),
                "created_at": now,
                "updated_at": now,
            }
        )

        await self.biz_repo.create_subscription(
            {
                "business_id": created_biz["_id"],
                "plan_code": "free_mvp",
                "status": "active",
                "limits": {
                    "max_branches": 3,
                    "max_users": 15,
                    "max_vehicles": 500,
                    "storage_mb": 500,
                },
                "current_period_start": now,
                "current_period_end": now + timedelta(days=3650),
                "created_at": now,
                "updated_at": now,
            }
        )

        await self.audit.log_event(
            business_id=biz_id,
            branch_id=str(hq_branch["_id"]),
            actor_user_id=user.user_id,
            actor_role_key="business_owner",
            action="business.onboarded",
            entity_type="business",
            entity_id=biz_id,
            after_summary={"name": created_biz["name"], "slug": created_biz["slug"]},
        )

        return {
            "business": serialize_doc(created_biz),
            "hq_branch": serialize_doc(hq_branch),
            "role_key": "business_owner",
        }

    async def get_current_business(self, ctx: TenantContext) -> dict[str, Any]:
        doc = await self.biz_repo.find_by_id(ctx.business_id)
        if not doc:
            raise NotFoundError("Business not found")
        return serialize_doc(doc)  # type: ignore[return-value]

    async def update_current_business(
        self, ctx: TenantContext, payload: BusinessUpdateRequest
    ) -> dict[str, Any]:
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise AppError("No fields provided for update")
        if "contact_email" in updates:
            updates["contact_email"] = updates["contact_email"].lower()
        updated = await self.biz_repo.update_business(ctx.business_id, updates)
        if not updated:
            raise NotFoundError("Business not found")
        await self.audit.log_event(
            business_id=ctx.business_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="business.updated",
            entity_type="business",
            entity_id=ctx.business_id,
            after_summary={k: str(v) for k, v in updates.items()},
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def list_branches(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return await self.branch_repo.list_branches(
            ctx.business_id, allowed_branch_ids=ctx.allowed_branch_ids or None
        )

    async def create_branch(
        self, ctx: TenantContext, payload: BranchCreateRequest
    ) -> dict[str, Any]:
        code_norm = payload.code.strip().upper()
        if await self.branch_repo.find_by_code(ctx.business_id, code_norm):
            raise ConflictError(f"Branch code '{code_norm}' already exists in this business")

        branch = await self.branch_repo.insert_scoped(
            ctx.business_id,
            {
                "name": payload.name.strip(),
                "code": code_norm,
                "phone": payload.phone.strip(),
                "address": payload.address.model_dump(),
                "is_headquarters": False,
                "status": "active",
            },
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=str(branch["_id"]),
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="branch.created",
            entity_type="branch",
            entity_id=str(branch["_id"]),
            after_summary={"code": code_norm, "name": branch["name"]},
        )
        return serialize_doc(branch)  # type: ignore[return-value]

    async def update_branch(
        self, ctx: TenantContext, branch_id: str, payload: BranchUpdateRequest
    ) -> dict[str, Any]:
        existing = await self.branch_repo.find_by_id(ctx.business_id, branch_id)
        if not existing:
            raise NotFoundError("Branch not found")
        updates = payload.model_dump(exclude_none=True)
        if not updates:
            raise AppError("No fields provided for update")
        updated = await self.branch_repo.update_branch(ctx.business_id, branch_id, updates)
        await self.audit.log_event(
            business_id=ctx.business_id,
            branch_id=branch_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="branch.updated",
            entity_type="branch",
            entity_id=branch_id,
            after_summary={k: str(v) for k, v in updates.items()},
        )
        return serialize_doc(updated)  # type: ignore[return-value]
