from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId


class WorkItemSchema(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    parts_cost_paise: int = Field(default=0, ge=0)
    labour_cost_paise: int = Field(default=0, ge=0)


class ServiceFeedbackSchema(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)
    complaint_status: Literal["none", "open", "resolved"] = "none"


class ServiceRecordCreateRequest(BaseModel):
    branch_id: PyObjectId
    vehicle_id: PyObjectId | None = None
    vehicle_registration: str | None = Field(default=None, max_length=32)
    vehicle_brand_model: str | None = Field(default=None, max_length=120)
    customer_id: PyObjectId
    service_type: Literal["periodic", "repair", "warranty", "pre_sale_refurbishment"] = "periodic"
    appointment_date: str = Field(min_length=8, max_length=20)
    odometer_km: int = Field(default=0, ge=0)
    assigned_staff_id: PyObjectId | None = None
    work_items: list[WorkItemSchema] = Field(default_factory=list)
    next_service_due_date: str | None = Field(default=None, max_length=20)
    next_service_due_km: int | None = Field(default=None, ge=0)
    insurance_expiry_date: str | None = Field(default=None, max_length=20)
    warranty_expiry_date: str | None = Field(default=None, max_length=20)


class ServiceRecordUpdateRequest(BaseModel):
    status: Literal["scheduled", "in_progress", "completed", "cancelled"] | None = None
    odometer_km: int | None = Field(default=None, ge=0)
    work_items: list[WorkItemSchema] | None = None
    next_service_due_date: str | None = Field(default=None, max_length=20)
    next_service_due_km: int | None = Field(default=None, ge=0)
    insurance_expiry_date: str | None = Field(default=None, max_length=20)
    warranty_expiry_date: str | None = Field(default=None, max_length=20)
    customer_feedback: ServiceFeedbackSchema | None = None


class ServiceRecordOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    service_number: str
    vehicle_id: str | None = None
    vehicle_snapshot: dict
    customer_id: str
    customer_name: str | None = None
    service_type: str
    appointment_date: str
    completed_date: str | None = None
    odometer_km: int
    status: str
    assigned_staff_id: str | None = None
    work_items: list[WorkItemSchema]
    total_cost_paise: int
    next_service_due_date: str | None = None
    next_service_due_km: int | None = None
    insurance_expiry_date: str | None = None
    warranty_expiry_date: str | None = None
    customer_feedback: ServiceFeedbackSchema
    created_at: datetime
    updated_at: datetime


class ServiceReminderOut(BaseModel):
    service_record_id: str
    reminder_type: Literal["service_due", "insurance_expiry"]
    due_date: str
    customer_id: str
    customer_name: str | None = None
    customer_mobile: str | None = None
    vehicle_label: str
