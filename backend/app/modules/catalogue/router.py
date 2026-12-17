from typing import Any

from fastapi import APIRouter, Request, status
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.database import get_database
from app.core.exceptions import NotFoundError
from app.core.rate_limit import limiter
from app.modules.auth.service import normalize_mobile
from app.shared.bson_types import to_object_id, utc_now

router = APIRouter(prefix="/public/catalogue", tags=["Public Digital Catalogue"])
_settings = get_settings()


class PublicEnquiryRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    mobile_number: str = Field(min_length=8, max_length=20)
    interested_vehicle_id: str | None = None
    notes: str | None = Field(default=None, max_length=500)


class PublicVehicleSummary(BaseModel):
    id: str
    category: str
    condition_type: str
    brand: str
    model: str
    variant: str | None = None
    manufacturing_year: int
    fuel_type: str
    colour: str
    odometer_reading_km: int
    selling_price_paise: int
    description: str | None = None


class PublicCatalogueOut(BaseModel):
    business_name: str
    business_slug: str
    contact_phone: str
    city: str
    state: str
    vehicles: list[PublicVehicleSummary]


@router.get("/{business_slug}", response_model=PublicCatalogueOut)
async def get_public_catalogue(business_slug: str) -> dict[str, Any]:
    db = get_database()
    biz = await db["businesses"].find_one(
        {
            "slug": business_slug.strip().lower(),
            "status": "active",
            "public_catalogue_enabled": True,
        }
    )
    if not biz:
        raise NotFoundError("Public dealer catalogue not found or disabled")

    cursor = db["vehicles"].find(
        {
            "business_id": biz["_id"],
            "public_catalogue_approved": True,
            "availability_status": "available",
        }
    ).sort("created_at", -1)
    docs = await cursor.to_list(length=200)

    vehicles = [
        {
            "id": str(v["_id"]),
            "category": v["category"],
            "condition_type": v["condition_type"],
            "brand": v["brand"],
            "model": v["model"],
            "variant": v.get("variant"),
            "manufacturing_year": v["manufacturing_year"],
            "fuel_type": v["fuel_type"],
            "colour": v["colour"],
            "odometer_reading_km": v.get("odometer_reading_km", 0),
            "selling_price_paise": v["selling_price_paise"],
            "description": v.get("description"),
        }
        for v in docs
    ]
    addr = biz.get("address", {})
    return {
        "business_name": biz["name"],
        "business_slug": biz["slug"],
        "contact_phone": biz["contact_phone"],
        "city": addr.get("city", ""),
        "state": addr.get("state", ""),
        "vehicles": vehicles,
    }


@router.post("/{business_slug}/enquiries", status_code=status.HTTP_201_CREATED)
@limiter.limit(_settings.rate_limit_public_enquiry)
async def submit_public_enquiry(
    request: Request, business_slug: str, payload: PublicEnquiryRequest
) -> dict[str, str]:
    db = get_database()
    biz = await db["businesses"].find_one(
        {
            "slug": business_slug.strip().lower(),
            "status": "active",
            "public_catalogue_enabled": True,
        }
    )
    if not biz:
        raise NotFoundError("Public dealer catalogue not found or disabled")

    hq_branch = await db["branches"].find_one(
        {"business_id": biz["_id"], "status": "active"}
    )
    branch_id = hq_branch["_id"] if hq_branch else biz["_id"]

    mobile_norm = normalize_mobile(payload.mobile_number)
    now = utc_now()
    cust = await db["customers"].find_one(
        {"business_id": biz["_id"], "mobile_number_norm": mobile_norm}
    )
    if not cust:
        cust_doc = {
            "business_id": biz["_id"],
            "branch_id": branch_id,
            "name": payload.name.strip(),
            "mobile_number": mobile_norm,
            "mobile_number_norm": mobile_norm,
            "email": None,
            "location": {},
            "preferred_vehicle_type": None,
            "notes": "Created from public digital catalogue",
            "created_by": biz["owner_user_id"],
            "created_at": now,
            "updated_at": now,
            "version": 1,
        }
        c_res = await db["customers"].insert_one(cust_doc)
        cust_oid = c_res.inserted_id
    else:
        cust_oid = cust["_id"]

    veh_oid = None
    brand = None
    model = None
    if payload.interested_vehicle_id:
        veh = await db["vehicles"].find_one(
            {
                "_id": to_object_id(payload.interested_vehicle_id),
                "business_id": biz["_id"],
                "public_catalogue_approved": True,
                "availability_status": "available",
            }
        )
        if veh:
            veh_oid = veh["_id"]
            brand = veh["brand"]
            model = veh["model"]

    lead_doc = {
        "business_id": biz["_id"],
        "branch_id": branch_id,
        "customer_id": cust_oid,
        "interested_vehicle_id": veh_oid,
        "interested_brand": brand,
        "interested_model": model,
        "preferred_vehicle_type": None,
        "budget_min_paise": None,
        "budget_max_paise": None,
        "lead_source": "digital_catalogue",
        "assigned_salesperson_id": biz["owner_user_id"],
        "lead_status": "new",
        "lost_reason": None,
        "follow_up_date": now.date().isoformat(),
        "notes": payload.notes,
        "interactions": [],
        "created_by": biz["owner_user_id"],
        "created_at": now,
        "updated_at": now,
        "version": 1,
    }
    await db["leads"].insert_one(lead_doc)

    # Notify business owner
    await db["notifications"].insert_one(
        {
            "business_id": biz["_id"],
            "recipient_user_id": biz["owner_user_id"],
            "type": "catalogue_lead",
            "title": "New Digital Catalogue Enquiry",
            "body": f"{payload.name.strip()} enquired via /dealer/{biz['slug']}",
            "entity_type": "lead",
            "entity_id": str(lead_doc.get("_id", "")),
            "is_read": False,
            "push_status": "pending",
            "scheduled_for": now,
            "created_at": now,
        }
    )

    return {"status": "submitted", "message": "Thank you! Our dealership team will contact you shortly."}
