from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from app.core.database import get_database
from app.core.dependencies import TenantContext, get_tenant_context
from app.core.exceptions import ConflictError, NotFoundError
from app.shared.bson_types import serialize_doc, to_object_id, utc_now

router = APIRouter(prefix="/ai/drafts", tags=["AI Gateway (Phase 6 Review Queue)"])


class AIDraftCreateRequest(BaseModel):
    draft_type: Literal["rc_ocr", "voice_vehicle_entry", "inspection_summary", "lead_priority"]
    source_reference: str | None = Field(default=None, max_length=300)
    proposed_fields: dict[str, Any]


class AIDraftReviewRequest(BaseModel):
    decision: Literal["approved", "discarded"]
    reviewer_notes: str | None = Field(default=None, max_length=500)


class AIDraftOut(BaseModel):
    id: str
    business_id: str
    draft_type: str
    review_status: str
    proposed_fields: dict[str, Any]
    disclaimer: str
    created_by: str
    reviewed_by: str | None = None
    created_at: datetime


@router.post("", response_model=AIDraftOut, status_code=status.HTTP_201_CREATED)
async def create_ai_draft(
    payload: AIDraftCreateRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    db = get_database()
    now = utc_now()
    doc = {
        "business_id": to_object_id(ctx.business_id),
        "draft_type": payload.draft_type,
        "source_reference": payload.source_reference,
        "proposed_fields": payload.proposed_fields,
        "review_status": "pending_review",
        "disclaimer": "AI-assisted draft only. Requires human verification; never certifies mechanical condition or official RC records.",
        "created_by": to_object_id(ctx.user_id),
        "reviewed_by": None,
        "reviewer_notes": None,
        "created_at": now,
    }
    res = await db["ai_drafts"].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_doc(doc)  # type: ignore[return-value]


@router.get("", response_model=list[AIDraftOut])
async def list_ai_drafts(
    ctx: TenantContext = Depends(get_tenant_context),
) -> list[dict]:
    db = get_database()
    cursor = db["ai_drafts"].find({"business_id": to_object_id(ctx.business_id)}).sort("created_at", -1)
    return [serialize_doc(d) for d in await cursor.to_list(length=100)]  # type: ignore[misc]


@router.post("/{draft_id}/review", response_model=AIDraftOut)
async def review_ai_draft(
    draft_id: str,
    payload: AIDraftReviewRequest,
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    db = get_database()
    existing = await db["ai_drafts"].find_one(
        {"_id": to_object_id(draft_id), "business_id": to_object_id(ctx.business_id)}
    )
    if not existing:
        raise NotFoundError("AI draft not found")
    if existing["review_status"] != "pending_review":
        raise ConflictError("AI draft has already been reviewed")

    updated = await db["ai_drafts"].find_one_and_update(
        {"_id": existing["_id"]},
        {
            "$set": {
                "review_status": payload.decision,
                "reviewed_by": to_object_id(ctx.user_id),
                "reviewer_notes": payload.reviewer_notes,
            }
        },
        return_document=True,
    )
    return serialize_doc(updated)  # type: ignore[return-value]
