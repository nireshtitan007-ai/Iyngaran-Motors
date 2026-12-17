from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId

PaymentMethod = Literal["cash", "upi", "bank_transfer", "card", "other"]
PaymentType = Literal["booking", "advance", "balance", "full", "refund"]
VerificationStatus = Literal["pending", "verified", "rejected", "reversed"]


class PaymentCreateRequest(BaseModel):
    sale_id: PyObjectId
    payment_method: PaymentMethod
    payment_type: PaymentType = "balance"
    amount_paise: int = Field(gt=0)
    transaction_reference: str | None = Field(default=None, max_length=120)
    payment_date: str | None = Field(default=None, max_length=30)
    notes: str | None = Field(default=None, max_length=500)


class PaymentVerifyRequest(BaseModel):
    decision: Literal["verified", "rejected", "reversed"]
    notes: str | None = Field(default=None, max_length=500)


class PaymentOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    sale_id: str
    customer_id: str
    receipt_number: str
    payment_method: str
    payment_type: str
    amount_paise: int
    transaction_reference: str | None = None
    payment_date: str
    recorded_by: str
    verification_status: str
    verified_by: str | None = None
    verified_at: datetime | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime
