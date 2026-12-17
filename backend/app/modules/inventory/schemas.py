from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.modules.vehicles.schemas import AvailabilityStatus
from app.shared.bson_types import PyObjectId


class InventoryTransitionRequest(BaseModel):
    to_status: AvailabilityStatus
    reason: str = Field(min_length=2, max_length=300)
    expected_version: int | None = Field(default=None, ge=1)


class InventoryReserveRequest(BaseModel):
    lead_id: PyObjectId | None = None
    customer_name: str | None = Field(default=None, max_length=120)
    reason: str = Field(default="Customer reservation", max_length=300)
    expiry_hours: int = Field(default=48, ge=1, le=720)


class InventoryHistoryOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    vehicle_id: str
    from_status: str | None = None
    to_status: str
    reason: str
    reference_type: str
    reference_id: str | None = None
    actor_user_id: str
    created_at: datetime


class InventoryAgeingBucket(BaseModel):
    bucket: Literal["0_15", "16_30", "31_60", "60_plus"]
    count: int
    vehicles: list[dict]
