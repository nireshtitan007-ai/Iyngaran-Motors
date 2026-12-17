from typing import Any

from app.shared.base_repository import TenantScopedRepository
from app.shared.bson_types import serialize_doc, to_object_id, utc_now


class BusinessRepository:
    def __init__(self, db: Any) -> None:
        self.db = db
        self.businesses = db["businesses"]
        self.subscriptions = db["subscriptions"]

    async def find_by_id(self, business_id: str) -> dict[str, Any] | None:
        return await self.businesses.find_one({"_id": to_object_id(business_id)})

    async def find_by_slug(self, slug: str) -> dict[str, Any] | None:
        return await self.businesses.find_one({"slug": slug})

    async def create_business(self, doc: dict[str, Any], session: Any = None) -> dict[str, Any]:
        res = await self.businesses.insert_one(doc, session=session)
        doc["_id"] = res.inserted_id
        return doc

    async def update_business(self, business_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        updates["updated_at"] = utc_now()
        return await self.businesses.find_one_and_update(
            {"_id": to_object_id(business_id)},
            {"$set": updates},
            return_document=True,
        )

    async def create_subscription(self, doc: dict[str, Any], session: Any = None) -> dict[str, Any]:
        res = await self.subscriptions.insert_one(doc, session=session)
        doc["_id"] = res.inserted_id
        return doc


class BranchRepository(TenantScopedRepository):
    collection_name = "branches"

    async def list_branches(
        self, business_id: str, allowed_branch_ids: list[str] | None = None
    ) -> list[dict[str, Any]]:
        query = self._scope_filter(
            business_id,
            allowed_branch_ids=allowed_branch_ids or None,
            branch_field="_id",
        )
        cursor = self.collection.find(query).sort("is_headquarters", -1)
        return [serialize_doc(doc) for doc in await cursor.to_list(length=100)]

    async def find_by_code(self, business_id: str, code: str) -> dict[str, Any] | None:
        return await self.collection.find_one(
            self._scope_filter(business_id, {"code": code.upper()})
        )

    async def update_branch(
        self, business_id: str, branch_id: str, updates: dict[str, Any]
    ) -> dict[str, Any] | None:
        updates["updated_at"] = utc_now()
        return await self.collection.find_one_and_update(
            self._scope_filter(business_id, {"_id": to_object_id(branch_id)}),
            {"$set": updates},
            return_document=True,
        )
