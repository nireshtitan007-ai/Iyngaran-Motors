import re
from typing import Any

from app.shared.base_repository import TenantScopedRepository
from app.shared.bson_types import serialize_doc, to_object_id


def normalize_identifier(value: str | None) -> str | None:
    if not value:
        return None
    cleaned = re.sub(r"[^A-Z0-9]", "", value.strip().upper())
    return cleaned or None


class VehicleRepository(TenantScopedRepository):
    collection_name = "vehicles"

    async def next_vehicle_code(self, business_id: str) -> str:
        count = await self.collection.count_documents({"business_id": to_object_id(business_id)})
        return f"VEH-{count + 1:06d}"

    async def find_duplicates(
        self,
        business_id: str,
        *,
        reg_norm: str | None = None,
        chassis_norm: str | None = None,
        engine_norm: str | None = None,
        exclude_vehicle_id: str | None = None,
    ) -> list[dict[str, str]]:
        or_clauses: list[dict[str, Any]] = []
        if reg_norm:
            or_clauses.append({"registration_number_norm": reg_norm})
        if chassis_norm:
            or_clauses.append({"chassis_number_norm": chassis_norm})
        if engine_norm:
            or_clauses.append({"engine_number_norm": engine_norm})
        if not or_clauses:
            return []

        query: dict[str, Any] = {
            "business_id": to_object_id(business_id),
            "$or": or_clauses,
        }
        if exclude_vehicle_id:
            query["_id"] = {"$ne": to_object_id(exclude_vehicle_id)}

        cursor = self.collection.find(query)
        matches = await cursor.to_list(length=10)
        conflicts: list[dict[str, str]] = []
        for m in matches:
            if reg_norm and m.get("registration_number_norm") == reg_norm:
                conflicts.append({"field": "registration_number", "vehicle_id": str(m["_id"]), "vehicle_code": m["vehicle_code"]})
            if chassis_norm and m.get("chassis_number_norm") == chassis_norm:
                conflicts.append({"field": "chassis_number", "vehicle_id": str(m["_id"]), "vehicle_code": m["vehicle_code"]})
            if engine_norm and m.get("engine_number_norm") == engine_norm:
                conflicts.append({"field": "engine_number", "vehicle_id": str(m["_id"]), "vehicle_code": m["vehicle_code"]})
        return conflicts

    async def list_vehicles(
        self,
        business_id: str,
        *,
        allowed_branch_ids: list[str] | None = None,
        branch_id: str | None = None,
        category: str | None = None,
        condition_type: str | None = None,
        availability_status: str | None = None,
        brand: str | None = None,
        min_price_paise: int | None = None,
        max_price_paise: int | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        extra: dict[str, Any] = {}
        if branch_id:
            extra["branch_id"] = to_object_id(branch_id)
        if category:
            extra["category"] = category
        if condition_type:
            extra["condition_type"] = condition_type
        if availability_status:
            extra["availability_status"] = availability_status
        if brand:
            extra["brand"] = {"$regex": f"^{re.escape(brand.strip())}$", "$options": "i"}
        if min_price_paise is not None or max_price_paise is not None:
            price_q: dict[str, Any] = {}
            if min_price_paise is not None:
                price_q["$gte"] = min_price_paise
            if max_price_paise is not None:
                price_q["$lte"] = max_price_paise
            extra["selling_price_paise"] = price_q
        if search:
            pat = re.escape(search.strip())
            extra["$or"] = [
                {"vehicle_code": {"$regex": pat, "$options": "i"}},
                {"registration_number": {"$regex": pat, "$options": "i"}},
                {"chassis_number": {"$regex": pat, "$options": "i"}},
                {"brand": {"$regex": pat, "$options": "i"}},
                {"model": {"$regex": pat, "$options": "i"}},
            ]

        query = self._scope_filter(
            business_id, extra_filter=extra, allowed_branch_ids=allowed_branch_ids
        )
        cursor = self.collection.find(query).sort("created_at", -1).limit(limit)
        return [serialize_doc(doc) for doc in await cursor.to_list(length=limit)]  # type: ignore[misc]
