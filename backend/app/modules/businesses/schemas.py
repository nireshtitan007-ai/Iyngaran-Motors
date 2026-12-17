from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class AddressSchema(BaseModel):
    line1: str = Field(min_length=2, max_length=200)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=100)
    pincode: str = Field(min_length=4, max_length=12)
    country: str = Field(default="India", max_length=80)


class BusinessSettingsSchema(BaseModel):
    default_currency: str = Field(default="INR", max_length=10)
    reservation_expiry_hours: int = Field(default=48, ge=1, le=720)
    commission_mode: Literal["percentage", "fixed"] = "percentage"


class BusinessOnboardRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    slug: str | None = Field(default=None, min_length=3, max_length=80, pattern=r"^[a-z0-9-]+$")
    business_type: Literal[
        "new_dealership",
        "used_dealer",
        "multi_brand",
        "broker",
        "service_centre",
    ]
    contact_phone: str = Field(min_length=8, max_length=20)
    contact_email: EmailStr
    address: AddressSchema
    hq_branch_name: str = Field(default="Main Showroom", min_length=2, max_length=120)
    hq_branch_code: str = Field(default="HQ", min_length=2, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")


class BusinessUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=150)
    contact_phone: str | None = Field(default=None, min_length=8, max_length=20)
    contact_email: EmailStr | None = None
    address: AddressSchema | None = None
    public_catalogue_enabled: bool | None = None
    settings: BusinessSettingsSchema | None = None


class BusinessOut(BaseModel):
    id: str
    name: str
    slug: str
    business_type: str
    owner_user_id: str
    contact_phone: str
    contact_email: str
    address: AddressSchema
    public_catalogue_enabled: bool
    settings: BusinessSettingsSchema
    status: str
    created_at: datetime
    updated_at: datetime


class BranchCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=16, pattern=r"^[A-Za-z0-9_-]+$")
    phone: str = Field(min_length=8, max_length=20)
    address: AddressSchema


class BranchUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, min_length=8, max_length=20)
    address: AddressSchema | None = None
    status: Literal["active", "inactive"] | None = None


class BranchOut(BaseModel):
    id: str
    business_id: str
    name: str
    code: str
    phone: str
    address: AddressSchema
    is_headquarters: bool
    status: str
    created_at: datetime
    updated_at: datetime


class OnboardResponse(BaseModel):
    business: BusinessOut
    hq_branch: BranchOut
    role_key: str
