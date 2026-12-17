from datetime import datetime, timezone
from typing import Any

from app.core.dependencies import TenantContext
from app.core.exceptions import PermissionDeniedError
from app.shared.bson_types import to_object_id, utc_now


class AnalyticsService:
    def __init__(self, db: Any) -> None:
        self.db = db

    async def get_dashboard(
        self,
        ctx: TenantContext,
        *,
        branch_id: str | None = None,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict[str, Any]:
        if branch_id and ctx.allowed_branch_ids and branch_id not in ctx.allowed_branch_ids:
            raise PermissionDeniedError("Branch access denied")

        biz_oid = to_object_id(ctx.business_id)
        branch_filter: dict[str, Any] = {}
        if branch_id:
            branch_filter = {"branch_id": to_object_id(branch_id)}
        elif ctx.allowed_branch_ids:
            branch_filter = {"branch_id": {"$in": [to_object_id(b) for b in ctx.allowed_branch_ids]}}

        veh_query: dict[str, Any] = {"business_id": biz_oid, **branch_filter}
        if category:
            veh_query["category"] = category

        vehicles = await self.db["vehicles"].find(veh_query).to_list(length=5000)
        veh_ids_set = {v["_id"] for v in vehicles}

        customers = await self.db["customers"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)
        leads = await self.db["leads"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)
        sales = await self.db["sales"].find({"business_id": biz_oid, **branch_filter}).to_list(length=5000)

        # Filter sales by category if category filter is applied
        if category:
            sales = [s for s in sales if s["vehicle_id"] in veh_ids_set]

        # Optional ISO date range filter on sales & leads
        dt_from = datetime.fromisoformat(date_from).replace(tzinfo=timezone.utc) if date_from else None
        dt_to = datetime.fromisoformat(date_to).replace(hour=23, minute=59, second=59, tzinfo=timezone.utc) if date_to else None

        def in_date_range(dt: datetime | None) -> bool:
            if not dt:
                return True
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            if dt_from and dt < dt_from:
                return False
            if dt_to and dt > dt_to:
                return False
            return True

        filtered_sales = [
            s
            for s in sales
            if s["sale_status"] in {"booked", "confirmed", "delivered"} and in_date_range(s.get("created_at"))
        ]
        filtered_leads = [l for l in leads if in_date_range(l.get("created_at"))]

        # Ageing buckets for unsold inventory
        now = utc_now()
        ageing = {"0_15": 0, "16_30": 0, "31_60": 0, "60_plus": 0}
        for v in vehicles:
            if v["availability_status"] in {"pending_inspection", "under_preparation", "available", "reserved"}:
                ref_dt = v.get("available_since") or v.get("created_at") or now
                if ref_dt.tzinfo is None:
                    ref_dt = ref_dt.replace(tzinfo=timezone.utc)
                days = max(0, (now - ref_dt).days)
                if days <= 15:
                    ageing["0_15"] += 1
                elif days <= 30:
                    ageing["16_30"] += 1
                elif days <= 60:
                    ageing["31_60"] += 1
                else:
                    ageing["60_plus"] += 1

        # Salesperson leaderboard
        sp_ids = list(
            {s["salesperson_id"] for s in filtered_sales}
            | {l["assigned_salesperson_id"] for l in filtered_leads}
        )
        users = (
            await self.db["users"].find({"_id": {"$in": sp_ids}}).to_list(length=len(sp_ids))
            if sp_ids
            else []
        )
        user_names = {str(u["_id"]): u["full_name"] for u in users}

        perf_map: dict[str, dict[str, Any]] = {}
        for sp_oid in sp_ids:
            sid = str(sp_oid)
            perf_map[sid] = {
                "salesperson_id": sid,
                "salesperson_name": user_names.get(sid, "Staff"),
                "sales_count": 0,
                "revenue_paise": 0,
                "leads_assigned": 0,
                "leads_converted": 0,
            }
        for s in filtered_sales:
            sid = str(s["salesperson_id"])
            if sid in perf_map:
                perf_map[sid]["sales_count"] += 1
                perf_map[sid]["revenue_paise"] += int(s.get("negotiated_selling_price_paise", 0))
        for l in filtered_leads:
            sid = str(l["assigned_salesperson_id"])
            if sid in perf_map:
                perf_map[sid]["leads_assigned"] += 1
                if l["lead_status"] == "converted":
                    perf_map[sid]["leads_converted"] += 1

        can_see_financials = (
            "analytics:read_financial" in ctx.permissions or "sales:read_profit" in ctx.permissions
        )
        revenue_total = sum(int(s.get("negotiated_selling_price_paise", 0)) for s in filtered_sales)
        profit_total = sum(int(s.get("gross_profit_paise", 0)) for s in filtered_sales)
        pending_total = sum(int(s.get("pending_amount_paise", 0)) for s in filtered_sales)

        return {
            "total_vehicles": len(vehicles),
            "available_vehicles": sum(1 for v in vehicles if v["availability_status"] == "available"),
            "reserved_vehicles": sum(1 for v in vehicles if v["availability_status"] == "reserved"),
            "sold_vehicles": sum(1 for v in vehicles if v["availability_status"] in {"sold", "delivered"}),
            "new_inventory_count": sum(1 for v in vehicles if v["condition_type"] == "new"),
            "used_inventory_count": sum(1 for v in vehicles if v["condition_type"] == "used"),
            "total_customers": len(customers),
            "new_enquiries": sum(1 for l in filtered_leads if l["lead_status"] == "new"),
            "converted_leads": sum(1 for l in filtered_leads if l["lead_status"] == "converted"),
            "monthly_sales_count": len(filtered_sales),
            "revenue_paise": revenue_total,
            "gross_profit_paise": profit_total if can_see_financials else None,
            "pending_payments_paise": pending_total,
            "ageing_buckets": ageing,
            "salesperson_performance": sorted(
                perf_map.values(), key=lambda x: x["revenue_paise"], reverse=True
            ),
        }
