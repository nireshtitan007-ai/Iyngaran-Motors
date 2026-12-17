from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId

InspectionRating = Literal["good", "fair", "poor", "not_applicable"]
ProvenanceSource = Literal["declared", "observed", "independently_verified"]
ApprovalStatus = Literal[
    "pending",
    "in_progress",
    "submitted",
    "approved",
    "rejected",
    "revision_requested",
]


class TemplateCategorySchema(BaseModel):
    category_key: str = Field(min_length=2, max_length=60)
    label: str = Field(min_length=2, max_length=100)
    required: bool = True
    checklist_prompts: list[str] = Field(default_factory=list)


class InspectionTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    condition_type: Literal["new", "used"]
    is_default: bool = False
    categories: list[TemplateCategorySchema] = Field(min_length=1)


class InspectionTemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    is_default: bool | None = None
    categories: list[TemplateCategorySchema] | None = None


class InspectionTemplateOut(BaseModel):
    id: str
    business_id: str
    name: str
    condition_type: str
    is_default: bool
    categories: list[TemplateCategorySchema]
    created_at: datetime
    updated_at: datetime


class InspectionCategoryFinding(BaseModel):
    category_key: str
    label: str
    rating: InspectionRating = "not_applicable"
    source_type: ProvenanceSource = "observed"
    comments: str | None = Field(default=None, max_length=1000)
    image_ids: list[PyObjectId] = Field(default_factory=list)


class InspectionCreateRequest(BaseModel):
    vehicle_id: PyObjectId
    inspector_user_id: PyObjectId | None = None
    template_id: PyObjectId | None = None
    inspection_date: str | None = Field(default=None, max_length=20)
    odometer_at_inspection_km: int | None = Field(default=None, ge=0)


class InspectionUpdateRequest(BaseModel):
    odometer_at_inspection_km: int | None = Field(default=None, ge=0)
    overall_rating: Literal["good", "fair", "poor"] | None = None
    summary_notes: str | None = Field(default=None, max_length=2000)
    categories: list[InspectionCategoryFinding] | None = None


class InspectionReviewRequest(BaseModel):
    decision: Literal["approved", "rejected", "revision_requested"]
    approval_notes: str | None = Field(default=None, max_length=1000)


class InspectionOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    vehicle_id: str
    template_id: str | None = None
    inspector_user_id: str
    inspector_name: str
    assigned_by: str
    inspection_date: str
    odometer_at_inspection_km: int
    overall_rating: str | None = None
    summary_notes: str | None = None
    approval_status: str
    approved_by: str | None = None
    approved_at: datetime | None = None
    approval_notes: str | None = None
    categories: list[InspectionCategoryFinding]
    discrepancy_count: int = 0
    created_at: datetime
    updated_at: datetime
