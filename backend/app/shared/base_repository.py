from typing import Any

from bson import ObjectId

from app.shared.bson_types import to_object_id, utc_now


class TenantScopedRepository:
    """
    Base repository enforcing mandatory business_id (and optional branch_id) isolation.
    All tenant-owned repositories must inherit from this class and construct queries
    exclusively through _scope_filter().
    """

    collection_name: str = ""

    def __init__(self, db: Any) -> None:
        self.db = db
        self.collection = db[self.collection_name]

    def _scope_filter(
        self,
        business_id: str | ObjectId,
        extra_filter: dict[str, Any] | None = None,
        allowed_branch_ids: list[str] | None = None,
        branch_field: str = "branch_id",
    ) -> dict[str, Any]:
        query: dict[str, Any] = {"business_id": to_object_id(business_id)}
        if allowed_branch_ids:
            branch_oids = [to_object_id(b) for b in allowed_branch_ids]
            query[branch_field] = {"$in": branch_oids}
        if extra_filter:
            # Guard against callers attempting to override business_id via extra_filter
            safe_extra = {k: v for k, v in extra_filter.items() if k != "business_id"}
            query.update(safe_extra)
        return query

    async def find_by_id(
        self,
        business_id: str | ObjectId,
        record_id: str | ObjectId,
        allowed_branch_ids: list[str] | None = None,
    ) -> dict[str, Any] | None:
        query = self._scope_filter(
            business_id,
            {"_id": to_object_id(record_id)},
            allowed_branch_ids=allowed_branch_ids,
        )
        return await self.collection.find_one(query)

    async def insert_scoped(
        self,
        business_id: str | ObjectId,
        document: dict[str, Any],
        session: Any = None,
    ) -> dict[str, Any]:
        now = utc_now()
        doc = {
            **document,
            "business_id": to_object_id(business_id),
            "created_at": document.get("created_at", now),
            "updated_at": document.get("updated_at", now),
        }
        result = await self.collection.insert_one(doc, session=session)
        doc["_id"] = result.inserted_id
        return doc
