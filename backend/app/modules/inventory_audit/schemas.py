from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId


class AuditSessionCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    branch_id: PyObjectId | None = None
    notes: str | None = Field(default=None, max_length=1000)


class AuditRecordUpsertRequest(BaseModel):
    vehicle_id: PyObjectId
    audit_status: Literal["matched", "discrepancy", "missing"]
    discrepancy_fields: list[str] = Field(default_factory=list)
    observed_odometer_km: int | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=1000)


class AuditSessionOut(BaseModel):
    id: str
    business_id: str
    branch_id: str | None = None
    title: str
    status: str
    total_checked: int = 0
    discrepancy_count: int = 0
    started_by: str
    completed_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class AuditRecordOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    audit_session_id: str
    vehicle_id: str
    audit_status: str
    discrepancy_fields: list[str]
    observed_odometer_km: int | None = None
    notes: str | None = None
    audited_by: str
    created_at: datetime


class AuditActivityLogOut(BaseModel):
    id: str
    business_id: str
    branch_id: str | None = None
    vehicle_id: str | None = None
    actor_user_id: str
    actor_name: str
    action_type: str
    previous_values: dict[str, Any]
    updated_values: dict[str, Any]
    import_batch_id: str | None = None
    approval_status: str
    reason: str | None = None
    created_at: datetime


class ImportPreviewRowOut(BaseModel):
    row_number: int
    vehicle_id: str
    vehicle_code: str
    old_values: dict[str, Any]
    new_values: dict[str, Any]
    changed_fields: list[str]
    sensitive_fields: list[str]


class ImportErrorOut(BaseModel):
    id: str
    import_batch_id: str
    row_number: int
    vehicle_identifier: str | None = None
    error_code: str
    error_message: str


class ImportBatchOut(BaseModel):
    id: str
    business_id: str
    file_name: str
    file_format: str
    status: str
    total_rows: int
    valid_rows_count: int
    error_rows_count: int
    sensitive_rows_count: int
    applied_rows_count: int
    preview_rows: list[ImportPreviewRowOut] = Field(default_factory=list)
    errors: list[ImportErrorOut] = Field(default_factory=list)
    approval_request_id: str | None = None
    uploaded_by: str
    created_at: datetime
    updated_at: datetime


class ImportConfirmRequest(BaseModel):
    allow_partial: bool = True
    reason: str = Field(default="Bulk inventory audit update", min_length=2, max_length=300)


class ApprovalRequestOut(BaseModel):
    id: str
    business_id: str
    request_type: str
    import_batch_id: str | None = None
    status: str
    requested_by: str
    requested_by_name: str
    reason: str
    changes: list[dict[str, Any]]
    reviewed_by: str | None = None
    reviewed_at: datetime | None = None
    review_notes: str | None = None
    created_at: datetime


class ApprovalReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=500)


class BranchAuditPerformance(BaseModel):
    branch_id: str
    branch_name: str
    branch_code: str
    total_vehicles: int
    audited_vehicles: int
    pending_inspections: int
    completed_inspections: int
    discrepancies: int


class AuditDashboardOut(BaseModel):
    total_vehicles_audited: int
    pending_inspections: int
    completed_inspections: int
    vehicles_with_discrepancies: int
    failed_imports: int
    pending_approvals: int
    last_audit_date: datetime | None = None
    branch_performance: list[BranchAuditPerformance]
