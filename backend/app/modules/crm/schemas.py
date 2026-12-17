from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.shared.bson_types import PyObjectId

LeadStatus = Literal[
    "new",
    "contacted",
    "interested",
    "negotiation",
    "booking",
    "converted",
    "lost",
]
LeadSource = Literal[
    "walk_in",
    "phone",
    "whatsapp",
    "digital_catalogue",
    "referral",
    "social_media",
    "other",
]


class CustomerLocationSchema(BaseModel):
    area: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    pincode: str | None = Field(default=None, max_length=12)


class CustomerCreateRequest(BaseModel):
    branch_id: PyObjectId
    name: str = Field(min_length=2, max_length=120)
    mobile_number: str = Field(min_length=8, max_length=20)
    email: EmailStr | None = None
    location: CustomerLocationSchema = Field(default_factory=CustomerLocationSchema)
    preferred_vehicle_type: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    mobile_number: str | None = Field(default=None, min_length=8, max_length=20)
    email: EmailStr | None = None
    location: CustomerLocationSchema | None = None
    preferred_vehicle_type: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=1000)


class CustomerOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    name: str
    mobile_number: str
    email: str | None = None
    location: CustomerLocationSchema
    preferred_vehicle_type: str | None = None
    notes: str | None = None
    created_by: str
    created_at: datetime
    updated_at: datetime


class InteractionSchema(BaseModel):
    actor_user_id: str
    actor_name: str
    channel: Literal["call", "whatsapp", "showroom_visit", "email", "note"]
    summary: str
    created_at: datetime


class InteractionCreateRequest(BaseModel):
    channel: Literal["call", "whatsapp", "showroom_visit", "email", "note"] = "call"
    summary: str = Field(min_length=2, max_length=1000)


class LeadCreateRequest(BaseModel):
    branch_id: PyObjectId
    customer_id: PyObjectId
    interested_vehicle_id: PyObjectId | None = None
    interested_brand: str | None = Field(default=None, max_length=80)
    interested_model: str | None = Field(default=None, max_length=100)
    preferred_vehicle_type: str | None = Field(default=None, max_length=40)
    budget_min_paise: int | None = Field(default=None, ge=0)
    budget_max_paise: int | None = Field(default=None, ge=0)
    lead_source: LeadSource = "walk_in"
    assigned_salesperson_id: PyObjectId | None = None
    follow_up_date: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=1000)


class LeadUpdateRequest(BaseModel):
    lead_status: LeadStatus | None = None
    lost_reason: str | None = Field(default=None, max_length=300)
    assigned_salesperson_id: PyObjectId | None = None
    interested_vehicle_id: PyObjectId | None = None
    interested_brand: str | None = Field(default=None, max_length=80)
    interested_model: str | None = Field(default=None, max_length=100)
    budget_min_paise: int | None = Field(default=None, ge=0)
    budget_max_paise: int | None = Field(default=None, ge=0)
    follow_up_date: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=1000)


class LeadOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    customer_id: str
    customer_name: str | None = None
    customer_mobile: str | None = None
    interested_vehicle_id: str | None = None
    interested_brand: str | None = None
    interested_model: str | None = None
    preferred_vehicle_type: str | None = None
    budget_min_paise: int | None = None
    budget_max_paise: int | None = None
    lead_source: str
    assigned_salesperson_id: str
    lead_status: str
    lost_reason: str | None = None
    follow_up_date: str | None = None
    notes: str | None = None
    interactions: list[InteractionSchema] = Field(default_factory=list)
    created_by: str
    created_at: datetime
    updated_at: datetime
