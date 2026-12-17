from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.shared.bson_types import PyObjectId


class ChargeItem(BaseModel):
    label: str = Field(min_length=1, max_length=80)
    amount_paise: int = Field(ge=0)


class QuotationCreateRequest(BaseModel):
    customer_id: PyObjectId
    vehicle_id: PyObjectId
    lead_id: PyObjectId | None = None
    quoted_price_paise: int = Field(ge=0)
    discount_paise: int = Field(default=0, ge=0)
    additional_charges: list[ChargeItem] = Field(default_factory=list)
    valid_until: str | None = Field(default=None, max_length=20)
    notes: str | None = Field(default=None, max_length=1000)


class QuotationOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    quote_number: str
    customer_id: str
    lead_id: str | None = None
    vehicle_id: str
    listed_price_paise: int
    quoted_price_paise: int
    discount_paise: int
    additional_charges: list[ChargeItem]
    total_quote_paise: int
    valid_until: str | None = None
    status: str
    salesperson_id: str
    notes: str | None = None
    created_at: datetime


class SaleCreateRequest(BaseModel):
    customer_id: PyObjectId
    vehicle_id: PyObjectId
    lead_id: PyObjectId | None = None
    quotation_id: PyObjectId | None = None
    salesperson_id: PyObjectId | None = None
    negotiated_selling_price_paise: int = Field(gt=0)
    booking_amount_paise: int = Field(default=0, ge=0)
    sale_status: Literal["booked", "confirmed"] = "confirmed"
    commission_rate_bps: int = Field(default=200, ge=0, le=5000)  # 200 bps = 2%
    notes: str | None = Field(default=None, max_length=1000)


class SaleDeliverRequest(BaseModel):
    odometer_at_delivery_km: int = Field(ge=0)
    receiver_name: str = Field(min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class SaleCancelRequest(BaseModel):
    reason: str = Field(min_length=2, max_length=500)
    is_return: bool = False


class CostSnapshotSchema(BaseModel):
    purchase_price_paise: int
    refurbishment_cost_paise: int
    other_expense_paise: int
    total_cost_paise: int


class SaleOut(BaseModel):
    id: str
    business_id: str
    branch_id: str
    sale_number: str
    customer_id: str
    customer_name: str | None = None
    vehicle_id: str
    vehicle_code: str | None = None
    lead_id: str | None = None
    quotation_id: str | None = None
    salesperson_id: str
    listed_price_paise: int
    negotiated_selling_price_paise: int
    booking_amount_paise: int
    verified_paid_paise: int
    pending_amount_paise: int
    payment_status: str
    sale_status: str
    cost_snapshot: CostSnapshotSchema | None = None
    gross_profit_paise: int | None = None
    commission_paise: int
    gst_invoice_compliant: bool
    delivery_record: dict | None = None
    cancellation_record: dict | None = None
    created_at: datetime
    updated_at: datetime
