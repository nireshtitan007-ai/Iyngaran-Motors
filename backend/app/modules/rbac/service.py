from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import AppError, ConflictError, NotFoundError, PermissionDeniedError
from app.core.security import hash_password
from app.modules.audit.service import AuditService
from app.modules.rbac.permissions import (
    ALL_PERMISSIONS,
    OWNER_PROTECTED_PERMISSIONS,
    ROLE_TEMPLATES,
)
from app.modules.rbac.repository import MembershipRepository, RoleRepository
from app.modules.rbac.schemas import MemberCreateRequest, MemberUpdateRequest, RolePermissionsUpdate
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class RBACService:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.role_repo = RoleRepository(db)
        self.membership_repo = MembershipRepository(db)
        self.audit = AuditService(db)

    async def seed_business_roles(
        self, business_id: str, session: Any = None
    ) -> dict[str, dict[str, Any]]:
        """Seed the 8 tenant-scoped roles from ROLE_TEMPLATES for a new business."""
        now = utc_now()
        business_oid = to_object_id(business_id)
        docs: list[dict[str, Any]] = []
        for key, tpl in ROLE_TEMPLATES.items():
            docs.append(
                {
                    "business_id": business_oid,
                    "key": key,
                    "name": tpl["name"],
                    "is_system_template": True,
                    "permissions": list(tpl["permissions"]),  # type: ignore[arg-type]
                    "created_at": now,
                    "updated_at": now,
                }
            )
        result = await self.db["roles"].insert_many(docs, session=session)
        seeded: dict[str, dict[str, Any]] = {}
        for doc, inserted_id in zip(docs, result.inserted_ids):
            doc["_id"] = inserted_id
            seeded[doc["key"]] = doc
        return seeded

    async def list_roles(self, ctx: TenantContext) -> list[dict[str, Any]]:
        return await self.role_repo.list_roles(ctx.business_id)

    async def update_role_permissions(
        self, ctx: TenantContext, role_id: str, payload: RolePermissionsUpdate
    ) -> dict[str, Any]:
        role_doc = await self.role_repo.find_by_id(ctx.business_id, role_id)
        if not role_doc:
            raise NotFoundError("Role not found")

        invalid = set(payload.permissions) - set(ALL_PERMISSIONS)
        if invalid:
            raise AppError(f"Unknown permissions: {sorted(invalid)}")

        new_perms = sorted(set(payload.permissions))
        if role_doc["key"] == "business_owner":
            missing_protected = OWNER_PROTECTED_PERMISSIONS - set(new_perms)
            if missing_protected:
                raise AppError(
                    f"Cannot remove core admin permissions from business_owner: {sorted(missing_protected)}"
                )

        updated = await self.db["roles"].find_one_and_update(
            {"_id": to_object_id(role_id), "business_id": to_object_id(ctx.business_id)},
            {"$set": {"permissions": new_perms, "updated_at": utc_now()}},
            return_document=True,
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="role.permissions_updated",
            entity_type="role",
            entity_id=role_id,
            before_summary={"permissions_count": len(role_doc.get("permissions", []))},
            after_summary={"permissions_count": len(new_perms)},
        )
        return serialize_doc(updated)  # type: ignore[return-value]

    async def list_members(self, ctx: TenantContext) -> list[dict[str, Any]]:
        memberships = await self.membership_repo.list_for_business(ctx.business_id)
        if not memberships:
            return []

        user_ids = [m["user_id"] for m in memberships]
        users_cursor = self.db["users"].find({"_id": {"$in": user_ids}})
        users_by_id = {str(u["_id"]): u for u in await users_cursor.to_list(length=len(user_ids))}

        out: list[dict[str, Any]] = []
        for m in memberships:
            # Branch manager only sees members scoped to their branches (if branch-restricted)
            if ctx.allowed_branch_ids:
                member_branches = [str(b) for b in m.get("branch_ids", [])]
                if not member_branches or not (set(member_branches) & set(ctx.allowed_branch_ids)):
                    continue
            u = users_by_id.get(str(m["user_id"]), {})
            out.append(
                {
                    "id": str(m["_id"]),
                    "business_id": str(m["business_id"]),
                    "user_id": str(m["user_id"]),
                    "user_email": u.get("email", ""),
                    "user_full_name": u.get("full_name", ""),
                    "role_id": str(m["role_id"]),
                    "role_key": m["role_key"],
                    "branch_ids": [str(b) for b in m.get("branch_ids", [])],
                    "permission_overrides": m.get("permission_overrides", {"grant": [], "revoke": []}),
                    "status": m["status"],
                    "created_at": m["created_at"],
                    "updated_at": m["updated_at"],
                }
            )
        return out

    async def add_member(self, ctx: TenantContext, payload: MemberCreateRequest) -> dict[str, Any]:
        if ctx.role_key != "business_owner" and payload.role_key == "business_owner":
            raise PermissionDeniedError("Only a Business Owner can assign the business_owner role")

        role_doc = await self.role_repo.find_by_key(ctx.business_id, payload.role_key)
        if not role_doc:
            raise NotFoundError(f"Role '{payload.role_key}' not found in this business")

        # Validate branch_ids belong to this business
        branch_oids = []
        if payload.branch_ids:
            branch_oids = [to_object_id(b) for b in payload.branch_ids]
            count = await self.db["branches"].count_documents(
                {"_id": {"$in": branch_oids}, "business_id": to_object_id(ctx.business_id)}
            )
            if count != len(set(branch_oids)):
                raise AppError("One or more branch_ids do not belong to this business")

        if ctx.allowed_branch_ids:
            if not branch_oids or not set(str(b) for b in branch_oids).issubset(set(ctx.allowed_branch_ids)):
                raise PermissionDeniedError("Branch manager can only add staff to their assigned branches")

        email_norm = payload.email.strip().lower()
        user_doc = await self.db["users"].find_one({"email": email_norm})
        now = utc_now()
        if not user_doc:
            if not payload.full_name or not payload.temporary_password:
                raise AppError(
                    "User does not exist yet; provide full_name and temporary_password to create account"
                )
            new_user = {
                "email": email_norm,
                "full_name": payload.full_name.strip(),
                "password_hash": hash_password(payload.temporary_password),
                "is_platform_super_admin": False,
                "status": "active",
                "last_login_at": None,
                "created_at": now,
                "updated_at": now,
            }
            res = await self.db["users"].insert_one(new_user)
            new_user["_id"] = res.inserted_id
            user_doc = new_user

        existing = await self.membership_repo.find_by_user_and_business(
            str(user_doc["_id"]), ctx.business_id
        )
        if existing:
            raise ConflictError("User is already a member of this business")

        membership_doc = await self.membership_repo.insert_scoped(
            ctx.business_id,
            {
                "user_id": user_doc["_id"],
                "role_id": role_doc["_id"],
                "role_key": role_doc["key"],
                "branch_ids": branch_oids,
                "permission_overrides": {"grant": [], "revoke": []},
                "status": "active",
                "invited_by": to_object_id(ctx.user_id),
            },
        )
        await self.audit.log_event(
            business_id=ctx.business_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="member.added",
            entity_type="membership",
            entity_id=str(membership_doc["_id"]),
            after_summary={"role_key": role_doc["key"], "user_email": email_norm},
        )
        return {
            "id": str(membership_doc["_id"]),
            "business_id": ctx.business_id,
            "user_id": str(user_doc["_id"]),
            "user_email": user_doc["email"],
            "user_full_name": user_doc["full_name"],
            "role_id": str(role_doc["_id"]),
            "role_key": role_doc["key"],
            "branch_ids": [str(b) for b in branch_oids],
            "permission_overrides": {"grant": [], "revoke": []},
            "status": "active",
            "created_at": membership_doc["created_at"],
            "updated_at": membership_doc["updated_at"],
        }

    async def update_member(
        self, ctx: TenantContext, membership_id: str, payload: MemberUpdateRequest
    ) -> dict[str, Any]:
        existing = await self.membership_repo.find_by_id(ctx.business_id, membership_id)
        if not existing:
            raise NotFoundError("Membership not found")

        if existing["role_key"] == "business_owner" and ctx.role_key != "business_owner":
            raise PermissionDeniedError("Cannot modify a Business Owner membership")

        updates: dict[str, Any] = {}
        if payload.role_key is not None:
            if ctx.role_key != "business_owner" and payload.role_key == "business_owner":
                raise PermissionDeniedError("Only a Business Owner can assign business_owner role")
            role_doc = await self.role_repo.find_by_key(ctx.business_id, payload.role_key)
            if not role_doc:
                raise NotFoundError(f"Role '{payload.role_key}' not found")
            updates["role_id"] = role_doc["_id"]
            updates["role_key"] = role_doc["key"]

        if payload.branch_ids is not None:
            branch_oids = [to_object_id(b) for b in payload.branch_ids]
            if branch_oids:
                count = await self.db["branches"].count_documents(
                    {"_id": {"$in": branch_oids}, "business_id": to_object_id(ctx.business_id)}
                )
                if count != len(set(branch_oids)):
                    raise AppError("Invalid branch_ids for this business")
            updates["branch_ids"] = branch_oids

        if payload.permission_overrides is not None:
            if ctx.role_key != "business_owner":
                raise PermissionDeniedError("Only Business Owner can set permission overrides")
            all_override = set(payload.permission_overrides.grant) | set(
                payload.permission_overrides.revoke
            )
            unknown = all_override - set(ALL_PERMISSIONS)
            if unknown:
                raise AppError(f"Unknown permissions in overrides: {sorted(unknown)}")
            updates["permission_overrides"] = payload.permission_overrides.model_dump()

        if payload.status is not None:
            if str(existing["user_id"]) == ctx.user_id and payload.status == "suspended":
                raise AppError("Cannot suspend your own active membership")
            updates["status"] = payload.status

        if not updates:
            raise AppError("No valid fields provided to update")

        updated = await self.membership_repo.update_membership(
            ctx.business_id, membership_id, updates
        )
        user_doc = await self.db["users"].find_one({"_id": updated["user_id"]})  # type: ignore[index]
        await self.audit.log_event(
            business_id=ctx.business_id,
            actor_user_id=ctx.user_id,
            actor_role_key=ctx.role_key,
            action="member.updated",
            entity_type="membership",
            entity_id=membership_id,
            after_summary={k: str(v) for k, v in updates.items() if k != "updated_at"},
        )
        return {
            "id": str(updated["_id"]),  # type: ignore[index]
            "business_id": str(updated["business_id"]),  # type: ignore[index]
            "user_id": str(updated["user_id"]),  # type: ignore[index]
            "user_email": user_doc.get("email", "") if user_doc else "",
            "user_full_name": user_doc.get("full_name", "") if user_doc else "",
            "role_id": str(updated["role_id"]),  # type: ignore[index]
            "role_key": updated["role_key"],  # type: ignore[index]
            "branch_ids": [str(b) for b in updated.get("branch_ids", [])],  # type: ignore[union-attr]
            "permission_overrides": updated.get("permission_overrides", {"grant": [], "revoke": []}),  # type: ignore[union-attr]
            "status": updated["status"],  # type: ignore[index]
            "created_at": updated["created_at"],  # type: ignore[index]
            "updated_at": updated["updated_at"],  # type: ignore[index]
        }
