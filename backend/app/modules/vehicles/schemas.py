from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId

VehicleCategory = Literal["motorcycle", "scooter", "electric_two_wheeler", "other"]
ConditionType = Literal["new", "used"]
FuelType = Literal["petrol", "electric", "cng", "hybrid", "other"]
AvailabilityStatus = Literal[
    "draft",
    "pending_inspection",
    "under_preparation",
    "available",
    "reserved",
    "sold",
    "delivered",
    "returned",
    "archived",
]


class OwnershipInfoSchema(BaseModel):
    owner_count: int | None = Field(default=None, ge=0, le=20)
    previous_owner_name: str | None = Field(default=None, max_length=120)
    rc_available: bool = False
    hypothecation_active: bool = False
    insurance_valid_till: str | None = Field(default=None, max_length=20)
    puc_valid_till: str | None = Field(default=None, max_length=20)


class VehicleCreateRequest(BaseModel):
    branch_id: PyObjectId
    category: VehicleCategory
    condition_type: ConditionType
    brand: str = Field(min_length=1, max_length=80)
    model: str = Field(min_length=1, max_length=100)
    variant: str | None = Field(default=None, max_length=80)
    manufacturing_year: int = Field(ge=1980, le=2035)
    registration_number: str | None = Field(default=None, max_length=32)
    engine_number: str | None = Field(default=None, max_length=50)
    chassis_number: str | None = Field(default=None, max_length=50)
    fuel_type: FuelType = "petrol"
    colour: str = Field(min_length=1, max_length=50)
    odometer_reading_km: int = Field(default=0, ge=0, le=1000000)
    ownership_info: OwnershipInfoSchema = Field(default_factory=OwnershipInfoSchema)
    acquisition_date: str | None = Field(default=None, max_length=20)
    purchase_price_paise: int = Field(default=0, ge=0)
    refurbishment_cost_paise: int = Field(default=0, ge=0)
    other_expense_paise: int = Field(default=0, ge=0)
    selling_price_paise: int = Field(ge=0)
    description: str | None = Field(default=None, max_length=2000)
    availability_status: AvailabilityStatus | None = None
    public_catalogue_approved: bool = False


class VehicleUpdateRequest(BaseModel):
    branch_id: PyObjectId | None = None
    category: VehicleCategory | None = None
    condition_type: ConditionType | None = None
    brand: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, min_length=1, max_length=100)
    variant: str | None = Field(default=None, max_length=80)
    manufacturing_year: int | None = Field(default=None, ge=1980, le=2035)
    registration_number: str | None = Field(default=None, max_length=32)
    engine_number: str | None = Field(default=None, max_length=50)
    chassis_number: str | None = Field(default=None, max_length=50)
    fuel_type: FuelType | None = None
    colour: str | None = Field(default=None, min_length=1, max_length=50)
    odometer_reading_km: int | None = Field(default=None, ge=0, le=1000000)
    ownership_info: OwnershipInfoSchema | None = None
    acquisition_date: str | None = Field(default=None, max_length=20)
    purchase_price_paise: int | None = Field(default=None, ge=0)
    refurbishment_cost_paise: int | None = Field(default=None, ge=0)
    other_expense_paise: int | None = Field(default=None, ge=0)
    selling_price_paise: int | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=2000)
    public_catalogue_approved: bool | None = None
    expected_version: int | None = Field(default=None, ge=1)


class DuplicateCheckRequest(BaseModel):
    registration_number: str | None = None
    chassis_number: str | None = None
    engine_number: str | None = None
    exclude_vehicle_id: PyObjectId | None = None


class DuplicateCheckOut(BaseModel):
    has_duplicates: bool
    conflicts: list[dict[str, str]]


class VehicleOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    vehicle_code: str
    category: str
    condition_type: str
    brand: str
    model: str
    variant: str | None = None
    manufacturing_year: int
    registration_number: str | None = None
    engine_number: str | None = None
    chassis_number: str | None = None
    fuel_type: str
    colour: str
    odometer_reading_km: int
    ownership_info: OwnershipInfoSchema
    acquisition_date: str | None = None
    purchase_price_paise: int | None = None
    refurbishment_cost_paise: int | None = None
    other_expense_paise: int | None = None
    selling_price_paise: int
    description: str | None = None
    availability_status: str
    available_since: datetime | None = None
    public_catalogue_approved: bool
    latest_inspection_id: str | None = None
    latest_inspection_status: str | None = None
    image_count: int = 0
    document_count: int = 0
    version: int
    created_by: str
    updated_by: str
    created_at: datetime
    updated_at: datetime


class VehicleMediaOut(BaseModel):
    id: str
    vehicle_id: str
    context: str | None = None
    document_type: str | None = None
    title: str | None = None
    mime_type: str
    size_bytes: int
    is_primary: bool | None = None
    signed_url: str
    created_at: datetime
