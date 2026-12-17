from typing import Any

from app.shared.base_repository import TenantScopedRepository
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class RoleRepository(TenantScopedRepository):
    collection_name = "roles"

    async def list_roles(self, business_id: str) -> list[dict[str, Any]]:
        query = self._scope_filter(business_id)
        cursor = self.collection.find(query).sort("key", 1)
        return [serialize_doc(doc) for doc in await cursor.to_list(length=50)]

    async def find_by_key(self, business_id: str, key: str) -> dict[str, Any] | None:
        return await self.collection.find_one(
            self._scope_filter(business_id, {"key": key})
        )


class MembershipRepository(TenantScopedRepository):
    collection_name = "memberships"

    async def find_by_user_and_business(
        self, user_id: str, business_id: str
    ) -> dict[str, Any] | None:
        return await self.collection.find_one(
            {
                "user_id": to_object_id(user_id),
                "business_id": to_object_id(business_id),
            }
        )

    async def list_for_business(self, business_id: str) -> list[dict[str, Any]]:
        query = self._scope_filter(business_id)
        cursor = self.collection.find(query).sort("created_at", -1)
        return await cursor.to_list(length=200)

    async def list_for_user(self, user_id: str) -> list[dict[str, Any]]:
        cursor = self.collection.find(
            {"user_id": to_object_id(user_id), "status": "active"}
        )
        return await cursor.to_list(length=100)

    async def update_membership(
        self, business_id: str, membership_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        updates["updated_at"] = utc_now()
        return await self.collection.find_one_and_update(
            self._scope_filter(business_id, {"_id": to_object_id(membership_id)}),
            {"$set": updates},
            return_document=True,
        )
